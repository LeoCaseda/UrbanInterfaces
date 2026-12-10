from __future__ import annotations

import csv
from copy import deepcopy
from datetime import datetime, timezone
import io
import json
import math
import os
from pathlib import Path
import tempfile
from typing import Any

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from .scenario_comparison_service import ScenarioComparisonService


class ScenarioComparisonReportError(RuntimeError):
    """Error controlado al generar el paquete de informe comparativo."""


class ScenarioComparisonReportService:
    """Genera PDF, CSV y JSON desde una comparación ya calculada.

    No vuelve a ejecutar el motor ni modifica los registros .uirun.json.
    El CSV contiene las series temporales completas de los elementos
    comparables; el JSON conserva además las configuraciones y advertencias.
    """

    REPORT_VERSION = "1.0"
    PROPERTY_KEYS = ScenarioComparisonService.PROPERTY_ORDER
    PROPERTY_LABELS = ScenarioComparisonService.PROPERTY_LABELS
    PROPERTY_COLORS = {
        "masa_critica": "#60a5fa",
        "orden": "#f59e0b",
        "calidad": "#34d399",
        "entropia": "#a78bfa",
        "diversidad": "#f472b6",
    }

    @classmethod
    def output_paths(cls, pdf_path: str | os.PathLike) -> dict[str, Path]:
        pdf = Path(pdf_path).expanduser()
        if pdf.suffix.lower() != ".pdf":
            pdf = pdf.with_suffix(".pdf")
        return {
            "pdf": pdf,
            "csv": pdf.with_name(pdf.stem + ".csv"),
            "json": pdf.with_name(pdf.stem + ".json"),
        }

    def export(
        self,
        comparison: dict[str, Any],
        pdf_path: str | os.PathLike,
        selected_element: dict[str, Any] | None = None,
    ) -> dict[str, Path]:
        self._validate_comparison(comparison)
        paths = self.output_paths(pdf_path)
        parent = paths["pdf"].parent
        try:
            parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ScenarioComparisonReportError(
                f"No se pudo crear la carpeta de destino: {exc}"
            ) from exc

        temp_dir = Path(tempfile.mkdtemp(prefix=".urbaninterfaces_report_", dir=str(parent)))
        temp_paths = {key: temp_dir / path.name for key, path in paths.items()}
        try:
            self._write_csv(comparison, temp_paths["csv"])
            self._write_json(comparison, temp_paths["json"], selected_element)
            self._write_pdf(comparison, temp_paths["pdf"], selected_element)

            # Los tres artefactos se generan primero en una carpeta temporal.
            # Solo se publican cuando todos terminaron correctamente.
            for key in ("csv", "json", "pdf"):
                os.replace(str(temp_paths[key]), str(paths[key]))
        except ScenarioComparisonReportError:
            raise
        except Exception as exc:
            raise ScenarioComparisonReportError(
                f"No se pudo completar el informe comparativo: {exc}"
            ) from exc
        finally:
            try:
                for child in temp_dir.iterdir():
                    child.unlink(missing_ok=True)
                temp_dir.rmdir()
            except OSError:
                pass

        return paths

    @staticmethod
    def _validate_comparison(comparison: dict[str, Any]) -> None:
        if not isinstance(comparison, dict):
            raise ScenarioComparisonReportError("No se recibió una comparación válida.")
        for key in ("run_a", "run_b", "common_last_tick", "comparable_elements"):
            if key not in comparison:
                raise ScenarioComparisonReportError(
                    f"La comparación no contiene el dato obligatorio '{key}'."
                )
        if not isinstance(comparison.get("comparable_elements"), list):
            raise ScenarioComparisonReportError("La lista de elementos comparables no es válida.")

    def _write_csv(self, comparison: dict[str, Any], path: Path) -> None:
        fields = [
            "ejecucion", "run_id", "run_name", "proyecto", "modalidad",
            "estado_correspondencia", "tipo_elemento", "clave_elemento", "elemento", "tick",
            "dentro_horizonte_comun", "masa_critica", "orden", "calidad",
            "entropia", "diversidad", "nia",
        ]
        common_last = int(comparison["common_last_tick"])
        mode = str(comparison.get("mode_label", comparison.get("mode", "")))
        with path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields, delimiter=";")
            writer.writeheader()

            def write_series(element, run_label, series, correspondence_status):
                run = comparison.get(f"run_{run_label.lower()}", {})
                lengths = [len(series.get(key, [])) for key in self.PROPERTY_KEYS]
                max_length = max(lengths, default=0)
                for tick in range(max_length):
                    row = {
                        "ejecucion": run_label,
                        "run_id": run.get("run_id", ""),
                        "run_name": run.get("run_name", ""),
                        "proyecto": run.get("project_name", ""),
                        "modalidad": mode,
                        "estado_correspondencia": correspondence_status,
                        "tipo_elemento": element.get("kind", ""),
                        "clave_elemento": element.get("key", ""),
                        "elemento": element.get("label", ""),
                        "tick": tick,
                        "dentro_horizonte_comun": "sí" if tick <= common_last else "no",
                    }
                    for prop in self.PROPERTY_KEYS:
                        values = series.get(prop, [])
                        value = values[tick] if tick < len(values) else None
                        row[prop] = self._format_number(value)
                    writer.writerow(row)

            for element in comparison.get("comparable_elements", []):
                write_series(element, "A", element.get("series_a", {}), "comparable")
                write_series(element, "B", element.get("series_b", {}), "comparable")

            for element in comparison.get("incomplete_elements", []):
                write_series(element, "A", element.get("series_a", {}), "incomplete")
                write_series(element, "B", element.get("series_b", {}), "incomplete")

            for element in comparison.get("only_a", []):
                write_series(element, "A", element.get("series_a", {}), "exclusive_A")
            for element in comparison.get("only_b", []):
                write_series(element, "B", element.get("series_b", {}), "exclusive_B")

    def _write_json(
        self,
        comparison: dict[str, Any],
        path: Path,
        selected_element: dict[str, Any] | None,
    ) -> None:
        common_last = int(comparison["common_last_tick"])
        payload = {
            "format": "UrbanInterfacesScenarioComparisonReport",
            "format_version": self.REPORT_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "methodology": {
                "mode": comparison.get("mode"),
                "mode_label": comparison.get("mode_label"),
                "model_version": comparison.get("model_version"),
                "tick_alignment": "integer_tick_from_zero",
                "common_horizon": {
                    "first_tick": 0,
                    "last_tick": common_last,
                    "iterations_after_initial_state": common_last,
                    "recorded_states_inclusive": common_last + 1,
                },
                "nia_definition": "promedio simple de las cinco propiedades por factor o interfase",
                "property_scale": [1, 7],
                "missing_values": "null; no se interpolan ni se sustituyen por cero",
            },
            "runs": {
                "A": {
                    "summary": deepcopy(comparison.get("run_a", {})),
                    "metadata": deepcopy(comparison.get("run_a_metadata", {})),
                },
                "B": {
                    "summary": deepcopy(comparison.get("run_b", {})),
                    "metadata": deepcopy(comparison.get("run_b_metadata", {})),
                },
            },
            "seed_comparison": {
                "equal": comparison.get("seed_equal"),
                "status": comparison.get("seed_status", ""),
            },
            "warnings": list(comparison.get("warnings", [])),
            "counts": {
                "comparable": len(comparison.get("comparable_elements", [])),
                "only_a": len(comparison.get("only_a", [])),
                "only_b": len(comparison.get("only_b", [])),
                "incomplete": len(comparison.get("incomplete_elements", [])),
            },
            "comparable_elements": deepcopy(comparison.get("comparable_elements", [])),
            "only_a": deepcopy(comparison.get("only_a", [])),
            "only_b": deepcopy(comparison.get("only_b", [])),
            "incomplete_elements": deepcopy(comparison.get("incomplete_elements", [])),
            "selected_element": (
                {
                    "key": selected_element.get("key"),
                    "label": selected_element.get("label"),
                    "kind": selected_element.get("kind"),
                }
                if isinstance(selected_element, dict)
                else None
            ),
            "csv": {
                "filename": path.with_suffix(".csv").name,
                "delimiter": ";",
                "encoding": "UTF-8 with BOM",
                "scope": "series temporales completas disponibles de elementos comparables, incompletos y exclusivos; estado_correspondencia distingue cada caso",
            },
        }
        with path.open("w", encoding="utf-8", newline="\n") as stream:
            json.dump(self._json_safe(payload), stream, ensure_ascii=False, indent=2, allow_nan=False)

    def _write_pdf(
        self,
        comparison: dict[str, Any],
        path: Path,
        selected_element: dict[str, Any] | None,
    ) -> None:
        try:
            from reportlab.lib import colors
            from reportlab.lib.enums import TA_CENTER, TA_LEFT
            from reportlab.lib.pagesizes import A4, landscape
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.units import mm
            from reportlab.platypus import (
                Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
            )
        except ImportError as exc:
            raise ScenarioComparisonReportError(
                "Para generar el PDF falta ReportLab. Instalalo con: python -m pip install reportlab"
            ) from exc

        page_size = landscape(A4)
        doc = SimpleDocTemplate(
            str(path),
            pagesize=page_size,
            rightMargin=13 * mm,
            leftMargin=13 * mm,
            topMargin=13 * mm,
            bottomMargin=15 * mm,
            title="Informe comparativo de ejecuciones - UrbanInterfaces",
            author="UrbanInterfaces",
            subject="Análisis de escenarios de simulación urbana",
        )
        styles = getSampleStyleSheet()
        styles.add(ParagraphStyle(
            name="ReportTitle", parent=styles["Title"], fontName="Helvetica-Bold",
            fontSize=19, leading=23, textColor=colors.HexColor("#17365D"),
            alignment=TA_LEFT, spaceAfter=4,
        ))
        styles.add(ParagraphStyle(
            name="ReportSubtitle", parent=styles["Normal"], fontSize=10,
            textColor=colors.HexColor("#475569"), spaceAfter=10,
        ))
        styles.add(ParagraphStyle(
            name="SectionHeading", parent=styles["Heading2"], fontSize=12,
            leading=15, textColor=colors.HexColor("#1E3A5F"), spaceBefore=8, spaceAfter=5,
        ))
        styles.add(ParagraphStyle(
            name="SmallText", parent=styles["BodyText"], fontSize=8,
            leading=10, textColor=colors.HexColor("#334155"),
        ))
        styles.add(ParagraphStyle(
            name="WarningText", parent=styles["BodyText"], fontSize=8,
            leading=10, textColor=colors.HexColor("#92400E"),
        ))
        story = []
        generated = datetime.now().astimezone().strftime("%d/%m/%Y %H:%M %Z")
        common_last = int(comparison["common_last_tick"])
        run_a = comparison.get("run_a", {})
        run_b = comparison.get("run_b", {})
        meta_a = comparison.get("run_a_metadata", {})
        meta_b = comparison.get("run_b_metadata", {})

        story.append(Paragraph("URBANINTERFACES", styles["ReportTitle"]))
        story.append(Paragraph("Informe de comparación de ejecuciones", styles["ReportSubtitle"]))
        story.append(Paragraph(f"Generado: {self._escape(generated)}", styles["SmallText"]))
        story.append(Spacer(1, 7))
        story.append(Paragraph("1. Identificación y alcance", styles["SectionHeading"]))
        run_table = [
            ["Dato", "Ejecución A", "Ejecución B"],
            ["Nombre", self._escape(run_a.get("run_name", "—")), self._escape(run_b.get("run_name", "—"))],
            ["Proyecto", self._escape(run_a.get("project_name", "—")), self._escape(run_b.get("project_name", "—"))],
            ["Último tick", str(run_a.get("last_tick", "—")), str(run_b.get("last_tick", "—"))],
            ["Estados registrados", str(run_a.get("state_count", int(run_a.get("last_tick", 0)) + 1)), str(run_b.get("state_count", int(run_b.get("last_tick", 0)) + 1))],
            ["Semilla", self._escape(run_a.get("seed", "No disponible")), self._escape(run_b.get("seed", "No disponible"))],
            ["Versión del modelo", self._escape(meta_a.get("model_version", comparison.get("model_version", "—"))), self._escape(meta_b.get("model_version", comparison.get("model_version", "—")))],
        ]
        story.append(self._table(run_table, [43 * mm, 112 * mm, 112 * mm], colors))
        story.append(Spacer(1, 6))

        story.append(Paragraph("2. Modalidad y metodología", styles["SectionHeading"]))
        story.append(Paragraph(
            f"<b>Modalidad:</b> {self._escape(comparison.get('mode_label', comparison.get('mode', 'No identificada')))}.",
            styles["SmallText"],
        ))
        story.append(Paragraph(
            f"<b>Horizonte común:</b> ticks 0–{common_last}. Esto representa {common_last} iteraciones posteriores al estado inicial y {common_last + 1} estados registrados, contando el tick 0.",
            styles["SmallText"],
        ))
        story.append(Paragraph(
            "Las comparaciones entre ejecuciones utilizan únicamente los ticks comunes. Las series completas se conservan en los archivos CSV y JSON. No se interpolan valores, no se extrapolan series y los datos faltantes no se reemplazan por cero.",
            styles["SmallText"],
        ))
        story.append(Paragraph(
            "El NIA se presenta por cada factor o interfase y corresponde al promedio simple de sus cinco propiedades: Masa Crítica, Orden, Calidad, Entropía y Diversidad. En el modelo vigente, las cinco propiedades y el NIA se expresan en una escala de 1 a 7.",
            styles["SmallText"],
        ))
        story.append(Paragraph(
            f"<b>Semillas:</b> {self._escape(comparison.get('seed_status', 'No se pudo verificar.'))}",
            styles["SmallText"],
        ))
        story.append(Paragraph(
            "Este informe documenta los resultados registrados; no implica por sí mismo una validación empírica de las hipótesis urbanas ni una interpretación causal de las diferencias.",
            styles["SmallText"],
        ))

        counts = [
            ["Elementos comparables", "Solo en A", "Solo en B", "Series incompletas"],
            [str(len(comparison.get("comparable_elements", []))), str(len(comparison.get("only_a", []))), str(len(comparison.get("only_b", []))), str(len(comparison.get("incomplete_elements", [])))],
        ]
        story.append(Spacer(1, 7))
        story.append(self._table(counts, [68 * mm, 68 * mm, 68 * mm, 68 * mm], colors, center=True))

        warnings = list(comparison.get("warnings", []))
        if warnings:
            story.append(Spacer(1, 6))
            story.append(Paragraph("Advertencias de interpretación", styles["SectionHeading"]))
            for warning in warnings:
                story.append(Paragraph(f"• {self._escape(warning)}", styles["WarningText"]))

        story.append(Paragraph("3. Elementos no comparables", styles["SectionHeading"]))
        story.append(self._non_comparable_table(comparison, styles, colors))

        elements = comparison.get("comparable_elements", [])
        if elements:
            story.append(PageBreak())
            story.append(Paragraph("4. Resultados por factor e interfase", styles["SectionHeading"]))
            story.append(Paragraph(
                "Para cada elemento se presentan los valores iniciales, los valores finales dentro del horizonte común, la variación de cada ejecución y la diferencia final B − A.",
                styles["SmallText"],
            ))
            for index, element in enumerate(elements):
                if index:
                    story.append(PageBreak())
                story.append(Paragraph(
                    f"{index + 1}. {self._escape(element.get('label', element.get('key', 'Elemento')))}",
                    styles["SectionHeading"],
                ))
                story.append(Paragraph(
                    f"Tipo: {self._escape(element.get('kind', '—'))} · Identificador: {self._escape(element.get('key', '—'))}",
                    styles["SmallText"],
                ))
                story.append(Spacer(1, 5))
                story.append(self._element_summary_table(element, common_last, colors))
                story.append(Spacer(1, 7))
                chart_bytes = self._element_chart(element, common_last)
                chart_width = page_size[0] - 28 * mm
                chart = Image(
                    io.BytesIO(chart_bytes),
                    width=chart_width,
                    height=chart_width * (3.8 / 10.4),
                )
                chart.hAlign = "CENTER"
                story.append(chart)
        else:
            story.append(Spacer(1, 10))
            story.append(Paragraph(
                "No se encontraron factores o interfases con series completas comparables en ambas ejecuciones.",
                styles["SmallText"],
            ))

        def footer(canvas, document):
            canvas.saveState()
            canvas.setStrokeColor(colors.HexColor("#CBD5E1"))
            canvas.line(13 * mm, 11 * mm, page_size[0] - 13 * mm, 11 * mm)
            canvas.setFont("Helvetica", 7)
            canvas.setFillColor(colors.HexColor("#64748B"))
            canvas.drawString(13 * mm, 7 * mm, "UrbanInterfaces · Informe comparativo")
            canvas.drawRightString(page_size[0] - 13 * mm, 7 * mm, f"Página {document.page}")
            canvas.restoreState()

        doc.build(story, onFirstPage=footer, onLaterPages=footer)

    def _element_summary_table(self, element: dict[str, Any], common_last: int, colors):
        from reportlab.lib.units import mm
        rows = [[
            "Dimensión", "A inicial", "A final", "A variación",
            "B inicial", "B final", "B variación", "Δ final B−A",
        ]]
        for key in self.PROPERTY_KEYS:
            summary = ScenarioComparisonService.summary_for(element, key, common_last)
            rows.append([
                self.PROPERTY_LABELS[key],
                f"{summary['initial_a']:.4f}",
                f"{summary['final_a']:.4f}",
                f"{summary['variation_a']:+.4f}",
                f"{summary['initial_b']:.4f}",
                f"{summary['final_b']:.4f}",
                f"{summary['variation_b']:+.4f}",
                f"{summary['difference_final_b_minus_a']:+.4f}",
            ])
        return self._table(
            rows,
            [37 * mm, 29 * mm, 29 * mm, 31 * mm, 29 * mm, 29 * mm, 31 * mm, 45 * mm],
            colors,
        )

    def _non_comparable_table(self, comparison, styles, colors):
        from reportlab.lib.units import mm
        rows = [["Categoría", "Elemento", "Detalle"]]
        for run_key, label in (("only_a", "Solo en A"), ("only_b", "Solo en B")):
            for item in comparison.get(run_key, []):
                rows.append([label, self._escape(item.get("label", item.get("key", "—"))), "No existe correspondencia en la otra ejecución."])
        for item in comparison.get("incomplete_elements", []):
            rows.append([
                "Serie incompleta",
                self._escape(item.get("label", item.get("key", "—"))),
                self._escape(f"Ticks faltantes A: {item.get('missing_ticks_a', [])}; B: {item.get('missing_ticks_b', [])}"),
            ])
        if len(rows) == 1:
            rows.append(["—", "No se detectaron elementos no comparables.", "—"])
        return self._table(rows, [42 * mm, 100 * mm, 120 * mm], colors)

    @staticmethod
    def _table(rows, widths, colors, center=False):
        from reportlab.platypus import Table, TableStyle
        from reportlab.lib.enums import TA_CENTER
        table = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
        commands = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("LEADING", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
        ]
        if center:
            commands.append(("ALIGN", (0, 0), (-1, -1), "CENTER"))
        table.setStyle(TableStyle(commands))
        return table

    def _element_chart(self, element: dict[str, Any], common_last: int) -> bytes:
        figure = Figure(figsize=(10.4, 3.8), dpi=150, facecolor="white")
        FigureCanvasAgg(figure)
        axes = figure.subplots(3, 1, sharex=False)
        for axis in axes:
            axis.set_facecolor("#F8FAFC")
            axis.grid(True, linestyle=":", linewidth=0.6, color="#CBD5E1")
            axis.tick_params(labelsize=7, colors="#334155")
            for spine in axis.spines.values():
                spine.set_color("#CBD5E1")

        ticks_common = list(range(common_last + 1))
        for run_key, label, color in (("a", "Ejecución A", "#2563EB"), ("b", "Ejecución B", "#D97706")):
            values = element.get(f"series_{run_key}", {}).get("nia", [])
            axes[0].plot(range(len(values)), values, label=label, color=color, linewidth=1.8)
        axes[0].axvline(
            common_last, color="#64748B", linewidth=1.0, linestyle="--",
            label="Fin del horizonte común",
        )
        axes[0].set_title("NIA del elemento · historial completo y horizonte común marcado", fontsize=8, color="#0F172A")
        axes[0].set_ylabel("NIA", fontsize=7)
        axes[0].set_ylim(1, 7)
        axes[0].legend(fontsize=7, loc="best")

        for axis, run_key, label in ((axes[1], "a", "Ejecución A · historial completo"), (axes[2], "b", "Ejecución B · historial completo")):
            series = element.get(f"series_{run_key}", {})
            for prop in self.PROPERTY_KEYS[:-1]:
                values = series.get(prop, [])
                axis.plot(
                    range(len(values)), values,
                    label=self.PROPERTY_LABELS[prop],
                    color=self.PROPERTY_COLORS[prop], linewidth=1.4,
                )
            axis.set_title(label, fontsize=8, color="#0F172A")
            axis.set_ylabel("Valor (1–7)", fontsize=7)
            axis.set_ylim(1, 7)
            axis.legend(fontsize=6.5, ncol=5, loc="upper center")
        axes[2].set_xlabel("Tick", fontsize=7)
        axes[1].set_xlabel("Tick", fontsize=7)
        figure.tight_layout(pad=1.4)
        buffer = io.BytesIO()
        figure.savefig(buffer, format="png", dpi=150, bbox_inches="tight")
        figure.clear()
        return buffer.getvalue()

    @staticmethod
    def _format_number(value: Any) -> str:
        if value is None:
            return ""
        try:
            number = float(value)
        except (TypeError, ValueError):
            return ""
        return f"{number:.10g}" if math.isfinite(number) else ""

    @staticmethod
    def _escape(value: Any) -> str:
        from xml.sax.saxutils import escape
        return escape(str(value if value is not None else "—"))

    @classmethod
    def _json_safe(cls, value: Any):
        if isinstance(value, dict):
            return {str(key): cls._json_safe(item) for key, item in value.items()}
        if isinstance(value, (list, tuple, set)):
            return [cls._json_safe(item) for item in value]
        if isinstance(value, Path):
            return str(value)
        if isinstance(value, float) and not math.isfinite(value):
            return None
        if value is None or isinstance(value, (str, int, float, bool)):
            return value
        return str(value)
