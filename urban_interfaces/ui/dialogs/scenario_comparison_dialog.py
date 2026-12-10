from __future__ import annotations

from pathlib import Path
import math

from PyQt5.QtCore import Qt, QSize
from PyQt5.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QToolButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from matplotlib.backends.backend_qt5agg import (
    FigureCanvasQTAgg as FigureCanvas,
    NavigationToolbar2QT as NavigationToolbar,
)
from matplotlib.figure import Figure

from ...application.services.scenario_comparison_service import ScenarioComparisonService


PROPERTY_COLORS = {
    "masa_critica": "#60a5fa",
    "orden": "#f59e0b",
    "calidad": "#34d399",
    "entropia": "#a78bfa",
    "diversidad": "#f472b6",
}


class _StyledCanvas(FigureCanvas):
    """Canvas Matplotlib con lectura contextual de valores al mover el cursor."""

    def __init__(self, figure, parent=None):
        super().__init__(figure)
        if parent is not None:
            self.setParent(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.updateGeometry()
        self._readout_label = None
        self._navigation_toolbar = None
        self._plot_spec = None
        self._plot_title = "Gráfico"
        self.mpl_connect("motion_notify_event", self._on_mouse_move)
        self.mpl_connect("axes_leave_event", self._on_axes_leave)

    def set_readout_label(self, label):
        self._readout_label = label

    def wheelEvent(self, event):
        """Delega la rueda al scroll vertical para poder recorrer desde el gráfico."""
        parent = self.parentWidget()
        while parent is not None:
            if isinstance(parent, QScrollArea):
                # Matplotlib recibe normalmente la rueda para sus eventos de scroll.
                # En esta interfaz el zoom se activa desde la barra; la rueda se
                # reserva para desplazar el contenido de análisis.
                QApplication.sendEvent(parent.viewport(), event)
                return
            parent = parent.parentWidget()
        super().wheelEvent(event)

    def _on_axes_leave(self, _event):
        if self._readout_label is not None:
            self._readout_label.setText(
                "Pasá el cursor sobre una curva para consultar sus valores por tick."
            )

    def _readout_axes_for(self, event_axis):
        """Devuelve los ejes que deben participar de la lectura contextual."""
        return [event_axis]

    def _on_mouse_move(self, event):
        """Muestra el tick y los valores de las series visibles bajo el cursor."""
        label_widget = self._readout_label
        if label_widget is None:
            return
        if event.inaxes is None or event.xdata is None:
            label_widget.setText(
                "Pasá el cursor sobre una curva para consultar sus valores por tick."
            )
            return

        try:
            tick = int(round(float(event.xdata)))
        except (TypeError, ValueError, OverflowError):
            return

        values = []
        for readout_axis in self._readout_axes_for(event.inaxes):
            for line in readout_axis.get_lines():
                series_label = str(line.get_label() or "").strip()
                if not series_label or series_label.startswith("_"):
                    continue
                if "Fin del horizonte común" in series_label:
                    continue

                try:
                    x_values = list(line.get_xdata())
                    y_values = list(line.get_ydata())
                except (TypeError, ValueError):
                    continue
                if not x_values or not y_values:
                    continue

                nearest_index = None
                nearest_distance = None
                for index, x_value in enumerate(x_values[:len(y_values)]):
                    try:
                        distance = abs(float(x_value) - tick)
                    except (TypeError, ValueError):
                        continue
                    if nearest_distance is None or distance < nearest_distance:
                        nearest_index = index
                        nearest_distance = distance

                if nearest_index is None or nearest_distance is None or nearest_distance > 0.51:
                    continue
                try:
                    value = float(y_values[nearest_index])
                except (TypeError, ValueError, OverflowError):
                    continue
                if not math.isfinite(value):
                    continue
                values.append(f"{series_label}: {value:.4f}")

        if values:
            label_widget.setText(f"Tick {tick}   ·   " + "   ·   ".join(values))
        else:
            label_widget.setText(f"Tick {tick}   ·   Sin valores disponibles en este punto.")

    def _reset_navigation_history(self):
        """Descarta el historial de zoom anterior al cambiar de elemento/serie."""
        toolbar = self._navigation_toolbar
        if toolbar is not None:
            try:
                toolbar.update()
            except Exception:
                pass

    def _style_axis(self, axis):
        axis.set_facecolor("#111827")
        axis.tick_params(colors="#cbd5e1", labelsize=8)
        for spine in axis.spines.values():
            spine.set_color("#334155")
        axis.grid(True, linestyle=":", linewidth=0.6, color="#334155", alpha=0.8)

    @staticmethod
    def _style_legend(axis):
        legend = axis.legend(facecolor="#1e293b", edgecolor="#334155", fontsize=8)
        if legend:
            for text in legend.get_texts():
                text.set_color("#e2e8f0")

    def _show_empty(self, message: str):
        self._plot_spec = None
        self._plot_title = "Gráfico"
        self.figure.clear()
        axis = self.figure.add_subplot(111)
        self._style_axis(axis)
        axis.text(
            0.5, 0.5, message, color="#cbd5e1", ha="center", va="center",
            transform=axis.transAxes, fontsize=10,
        )
        axis.set_xticks([])
        axis.set_yticks([])
        self.figure.tight_layout()
        self._reset_navigation_history()
        self.draw_idle()


class _ComparisonCanvas(_StyledCanvas):
    """Gráficos de una propiedad: comparación común y evolución completa."""

    def __init__(self, parent=None):
        self._readout_all_comparison_axes = False
        # La figura conserva una altura generosa; la ventana principal permite
        # recorrerla verticalmente en lugar de comprimirla para encajar en pantalla.
        self.figure = Figure(figsize=(11.0, 6.4), tight_layout=False)
        self.figure.patch.set_facecolor("#0b1220")
        super().__init__(self.figure)
        self.setParent(parent)
        self.ax_comparison = self.figure.add_subplot(211)
        self.ax_difference = self.figure.add_subplot(212, sharex=self.ax_comparison)
        self.ax_comparison.tick_params(labelbottom=False)
        self._style_axis(self.ax_comparison)
        self._style_axis(self.ax_difference)

    def _readout_axes_for(self, event_axis):
        if self._readout_all_comparison_axes and event_axis in (
            self.ax_comparison, self.ax_difference
        ):
            return [self.ax_comparison, self.ax_difference]
        return [event_axis]

    def plot_common(self, element, property_key, property_label, horizon):
        self.figure.set_size_inches(11.0, 6.4, forward=True)
        self.updateGeometry()
        self._plot_spec = {
            "method": "plot_common",
            "args": (element, property_key, property_label, horizon),
        }
        self._plot_title = f"{element.get('label', element.get('key', 'Elemento'))} · {property_label} · ticks comunes"
        self._readout_all_comparison_axes = True
        self.figure.clear()
        self.ax_comparison = self.figure.add_subplot(211)
        self.ax_difference = self.figure.add_subplot(212, sharex=self.ax_comparison)
        self.ax_comparison.tick_params(labelbottom=False)
        self._style_axis(self.ax_comparison)
        self._style_axis(self.ax_difference)

        ticks = list(range(horizon + 1))
        values_a = element["common_series_a"][property_key]
        values_b = element["common_series_b"][property_key]
        differences = element["difference_series"][property_key]

        self.ax_comparison.plot(
            ticks[:len(values_a)], values_a, label="Ejecución A", linewidth=2.0,
            color="#60a5fa", marker="o", markersize=2.8,
        )
        self.ax_comparison.plot(
            ticks[:len(values_b)], values_b, label="Ejecución B", linewidth=2.0,
            color="#f59e0b", marker="o", markersize=2.8,
        )
        self.ax_comparison.set_title(
            f"{property_label} · horizonte común (ticks 0–{horizon})",
            color="#e2e8f0", fontsize=10, pad=8,
        )
        # El eje X se etiqueta solo en el subgráfico inferior para evitar
        # que dos rótulos "Tick" queden enfrentados cuando la figura es baja.
        self.ax_comparison.set_ylabel("Valor", color="#cbd5e1", fontsize=9)
        self._style_legend(self.ax_comparison)

        self.ax_difference.axhline(0, color="#94a3b8", linewidth=0.8, linestyle="--")
        self.ax_difference.plot(
            ticks[:len(differences)], differences, label="B − A", linewidth=1.8,
            color="#34d399", marker="o", markersize=2.6,
        )
        self.ax_difference.set_title(
            "Diferencia por tick (B − A)", color="#e2e8f0", fontsize=9, pad=6
        )
        self.ax_difference.set_xlabel("Tick", color="#cbd5e1", fontsize=9, labelpad=7)
        self.ax_difference.set_ylabel("Diferencia", color="#cbd5e1", fontsize=9, labelpad=8)
        self.figure.subplots_adjust(
            left=0.105, right=0.985, top=0.94, bottom=0.10, hspace=0.42
        )
        self._reset_navigation_history()
        self.draw_idle()

    def plot_full(self, element, property_key, property_label, ticks_a, ticks_b):
        self.figure.set_size_inches(11.0, 4.8, forward=True)
        self.updateGeometry()
        self._plot_spec = {
            "method": "plot_full",
            "args": (element, property_key, property_label, ticks_a, ticks_b),
        }
        self._plot_title = f"{element.get('label', element.get('key', 'Elemento'))} · {property_label} · historial completo"
        self._readout_all_comparison_axes = False
        self.figure.clear()
        axis = self.figure.add_subplot(111)
        self._style_axis(axis)

        values_a = element["series_a"][property_key]
        values_b = element["series_b"][property_key]
        axis.plot(
            range(len(values_a)), values_a, label=f"Ejecución A · {ticks_a} iteraciones",
            linewidth=2.0, color="#60a5fa",
        )
        axis.plot(
            range(len(values_b)), values_b, label=f"Ejecución B · {ticks_b} iteraciones",
            linewidth=2.0, color="#f59e0b",
        )
        axis.set_title(
            f"{property_label} · historial individual completo",
            color="#e2e8f0", fontsize=10, pad=8,
        )
        axis.set_xlabel("Tick", color="#cbd5e1", fontsize=8)
        axis.set_ylabel("Valor", color="#cbd5e1", fontsize=9, labelpad=8)
        self._style_legend(axis)
        self.figure.subplots_adjust(left=0.09, right=0.985, top=0.92, bottom=0.12)
        self._reset_navigation_history()
        self.draw_idle()


class _NiaCanvas(_StyledCanvas):
    """Gráfico permanente del NIA del elemento actualmente seleccionado."""

    def __init__(self, parent=None):
        self.figure = Figure(figsize=(12.0, 3.0), tight_layout=False)
        self.figure.patch.set_facecolor("#0b1220")
        super().__init__(self.figure)
        self.setParent(parent)
        self.axis = self.figure.add_subplot(111)
        self._style_axis(self.axis)

    def plot_nia(self, element, horizon: int):
        self._plot_spec = {"method": "plot_nia", "args": (element, horizon)}
        self._plot_title = f"{element.get('label', element.get('key', 'Elemento'))} · evolución del NIA"
        self.figure.clear()
        self.axis = self.figure.add_subplot(111)
        self._style_axis(self.axis)
        for run_key, label, color in (
            ("a", "Ejecución A", "#60a5fa"),
            ("b", "Ejecución B", "#f59e0b"),
        ):
            values = element.get(f"series_{run_key}", {}).get("nia", [])
            self.axis.plot(
                range(len(values)), values, label=label, color=color,
                linewidth=2.0, marker="o", markersize=2.0,
            )
        self.axis.axvline(
            horizon, color="#cbd5e1", linewidth=1.0, linestyle="--",
            label="Fin del horizonte común",
        )
        self.axis.set_title(
            f"NIA del elemento seleccionado · historial completo (ticks comunes hasta {horizon})",
            color="#e2e8f0", fontsize=9, pad=4,
        )
        self.axis.set_ylabel("NIA", color="#cbd5e1", fontsize=8)
        self.axis.set_xlabel("Tick", color="#cbd5e1", fontsize=8)
        self.axis.set_ylim(1, 7)
        self._style_legend(self.axis)
        self.figure.subplots_adjust(left=0.075, right=0.985, top=0.90, bottom=0.17)
        self._reset_navigation_history()
        self.draw_idle()


class _PropertiesOverviewCanvas(_StyledCanvas):
    """Cinco propiedades en paralelo, con un panel completo para cada corrida."""

    def __init__(self, parent=None):
        self.figure = Figure(figsize=(14.0, 6.6), tight_layout=False)
        self.figure.patch.set_facecolor("#0b1220")
        super().__init__(self.figure)
        self.setParent(parent)
        self.axes = self.figure.subplots(1, 2, sharex=True)
        for axis in self.axes:
            self._style_axis(axis)

    def plot_properties(self, element, ticks_a: int, ticks_b: int):
        self._plot_spec = {
            "method": "plot_properties",
            "args": (element, ticks_a, ticks_b),
        }
        self._plot_title = f"{element.get('label', element.get('key', 'Elemento'))} · cinco propiedades · A y B"
        self.figure.clear()
        # sharex sincroniza el zoom horizontal de A y B al explorar los historiales.
        self.axes = self.figure.subplots(1, 2, sharex=True)
        for axis, run_key, run_label, tick_count in (
            (self.axes[0], "a", "Ejecución A", ticks_a),
            (self.axes[1], "b", "Ejecución B", ticks_b),
        ):
            self._style_axis(axis)
            series = element.get(f"series_{run_key}", {})
            for prop in ScenarioComparisonService.PROPERTY_ORDER[:-1]:
                values = series.get(prop, [])
                axis.plot(
                    range(len(values)), values,
                    label=ScenarioComparisonService.PROPERTY_LABELS[prop],
                    color=PROPERTY_COLORS[prop], linewidth=1.7,
                )
            axis.set_title(
                f"{run_label} · historial completo ({tick_count} iteraciones)",
                color="#e2e8f0", fontsize=10, pad=8,
            )
            axis.set_xlabel("Tick", color="#cbd5e1", fontsize=9, labelpad=7)
            axis.set_ylabel("Valor (escala 1–7)", color="#cbd5e1", fontsize=9, labelpad=8)
            axis.set_ylim(1, 7)
            axis.set_yticks(range(1, 8))
            self._style_legend(axis)
        self.figure.subplots_adjust(
            left=0.075, right=0.99, top=0.91, bottom=0.12, wspace=0.20
        )
        self._reset_navigation_history()
        self.draw_idle()


class _CanvasPanel(QWidget):
    """Panel de gráfico con navegación integrada y espacio de lectura suficiente."""

    def __init__(self, canvas: _StyledCanvas, parent=None, minimum_canvas_height=360):
        super().__init__(parent)
        self.canvas = canvas
        self.toolbar = NavigationToolbar(canvas, self)
        self.toolbar.setIconSize(QSize(16, 16))
        self.toolbar.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.toolbar.setMaximumHeight(32)
        self.toolbar.setMinimumHeight(28)
        self.toolbar.setStyleSheet(
            "QToolBar { background: #111827; border: 1px solid #334155; "
            "border-radius: 4px; spacing: 3px; padding: 1px 3px; } "
            "QToolButton { background: #1e293b; color: #e2e8f0; border: 1px solid #334155; "
            "border-radius: 3px; padding: 2px; } "
            "QToolButton:hover { background: #334155; } "
            "QToolButton:checked { background: #1d4ed8; border-color: #3b82f6; } "
            "QToolButton:disabled { color: #64748b; }"
        )
        self._set_toolbar_tooltips()

        # La barra de configuración de subgráficos no aporta a la consulta habitual
        # y consume espacio; el resto de herramientas de Matplotlib se conserva.
        for action in list(self.toolbar.actions()):
            label = (action.text() or action.toolTip() or "").replace("&", "").lower()
            if "configure subplots" in label or "customize" in label:
                self.toolbar.removeAction(action)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(5)
        layout.addWidget(self.toolbar)

        self.canvas.setMinimumHeight(minimum_canvas_height)
        self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout.addWidget(canvas, 1)

        self.readout = QLabel(
            "Pasá el cursor sobre una curva para consultar sus valores por tick."
        )
        self.readout.setMinimumHeight(25)
        self.readout.setMaximumHeight(42)
        self.readout.setWordWrap(True)
        self.readout.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.readout.setStyleSheet(
            "background: #111827; border: 1px solid #334155; border-radius: 4px; "
            "padding: 3px 7px; color: #bfdbfe; font-size: 13px;"
        )
        layout.addWidget(self.readout)
        self.setMinimumHeight(minimum_canvas_height + 75)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.MinimumExpanding)
        canvas.set_readout_label(self.readout)
        canvas._navigation_toolbar = self.toolbar

    def _set_toolbar_tooltips(self):
        translations = {
            "home": "Restablecer vista original",
            "back": "Volver a la vista anterior",
            "forward": "Avanzar a la vista siguiente",
            "pan": "Desplazar el gráfico",
            "zoom": "Ampliar una región del gráfico",
            "save": "Guardar gráfico como imagen",
        }
        for action in self.toolbar.actions():
            text = (action.text() or action.toolTip() or "").replace("&", "").strip().lower()
            for key, tooltip in translations.items():
                if key in text:
                    action.setToolTip(tooltip)
                    action.setStatusTip(tooltip)
                    break


class ScenarioComparisonDialog(QDialog):
    """Ventana de consulta comparativa de dos ejecuciones guardadas."""

    def __init__(self, comparison: dict, parent=None):
        super().__init__(parent)
        self.comparison = comparison
        self._elements = list(comparison.get("comparable_elements", []))
        self._current_element = None
        self.setWindowTitle("Comparación de escenarios")
        # QDialog no siempre muestra los controles de maximizar/minimizar por defecto.
        # Se explicitan los flags de ventana convencional sin alterar accept()/reject().
        self.setWindowFlags(
            Qt.Window
            | Qt.WindowTitleHint
            | Qt.WindowSystemMenuHint
            | Qt.WindowMinimizeButtonHint
            | Qt.WindowMaximizeButtonHint
            | Qt.WindowCloseButtonHint
        )
        self.resize(1600, 1000)
        self.setMinimumSize(1020, 700)
        self.setSizeGripEnabled(True)
        self.setWindowState(self.windowState() | Qt.WindowMaximized)
        self.setStyleSheet("""
            QDialog, QWidget { background-color: #0b1220; color: #e2e8f0; }
            QGroupBox { border: 1px solid #334155; border-radius: 7px; margin-top: 8px; padding: 8px; font-weight: bold; }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #bfdbfe; }
            QLabel { color: #e2e8f0; }
            QComboBox, QListWidget, QTableWidget { background: #111827; color: #e2e8f0; border: 1px solid #334155; border-radius: 5px; padding: 4px; }
            QComboBox QAbstractItemView { background: #111827; color: #e2e8f0; selection-background-color: #1d4ed8; }
            QListWidget::item { padding: 6px; }
            QListWidget::item:selected { background: #1d4ed8; color: white; }
            QHeaderView::section { background: #1e293b; color: #e2e8f0; padding: 5px; border: 1px solid #334155; }
            QTableWidget { gridline-color: #334155; }
            QTabWidget::pane { border: 1px solid #334155; border-radius: 5px; }
            QTabBar::tab { background: #1e293b; color: #cbd5e1; padding: 8px 14px; border: 1px solid #334155; }
            QTabBar::tab:selected { background: #1d4ed8; color: white; }
            QPushButton { background: #1d4ed8; color: white; border: 1px solid #2563eb; border-radius: 5px; padding: 8px 16px; font-weight: bold; }
            QPushButton:hover { background: #2563eb; }
            QPushButton:disabled { background: #334155; color: #94a3b8; border-color: #475569; }
        """)
        self._build_ui()
        self._populate_elements()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)

        title = QLabel("COMPARACIÓN DE EJECUCIONES")
        title.setStyleSheet("font-size: 17px; font-weight: bold; color: #f8fafc;")
        root.addWidget(title)

        common_last = int(self.comparison.get("common_last_tick", 0))
        common_states = int(self.comparison.get("common_state_count", common_last + 1))
        mode = QLabel(
            f"Modalidad: {self.comparison.get('mode_label', 'No identificada')}"
            f"     ·     Horizonte común: ticks 0–{common_last}"
            f"     ·     {common_last} iteraciones / {common_states} estados (incluye tick 0)"
        )
        mode.setWordWrap(True)
        mode.setStyleSheet("background: #13243a; border: 1px solid #315477; border-radius: 6px; padding: 9px; color: #bfdbfe; font-weight: bold;")
        root.addWidget(mode)

        warnings = self.comparison.get("warnings", [])
        if warnings:
            warning_label = QLabel(" • ".join(warnings))
            warning_label.setWordWrap(True)
            warning_label.setStyleSheet("background: #332719; border: 1px solid #8a5a20; border-radius: 5px; padding: 7px; color: #fde68a;")
            root.addWidget(warning_label)

        # El encabezado y el pie permanecen fijos. Todo el contenido de análisis
        # queda dentro de una única zona desplazable verticalmente.
        self.analysis_scroll = QScrollArea()
        self.analysis_scroll.setWidgetResizable(True)
        self.analysis_scroll.setFrameShape(QFrame.NoFrame)
        self.analysis_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.analysis_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.analysis_scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; } "
            "QScrollBar:vertical { background: #111827; width: 13px; margin: 2px; } "
            "QScrollBar::handle:vertical { background: #475569; min-height: 35px; border-radius: 5px; } "
            "QScrollBar::handle:vertical:hover { background: #64748b; } "
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }"
        )
        self.analysis_scroll.setFocusPolicy(Qt.NoFocus)

        self.analysis_content = QWidget()
        self.analysis_content.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        content_layout = QVBoxLayout(self.analysis_content)
        content_layout.setContentsMargins(2, 3, 8, 8)
        content_layout.setSpacing(10)

        run_row = QHBoxLayout()
        run_row.setSpacing(8)
        self.run_card_a = self._run_card("EJECUCIÓN A", self.comparison.get("run_a", {}))
        self.run_card_b = self._run_card("EJECUCIÓN B", self.comparison.get("run_b", {}))
        run_row.addWidget(self.run_card_a, 1)
        run_row.addWidget(self.run_card_b, 1)
        content_layout.addLayout(run_row)

        nia_group = QGroupBox("NIA · EVOLUCIÓN DEL ELEMENTO SELECCIONADO")
        nia_layout = QVBoxLayout(nia_group)
        nia_layout.setContentsMargins(8, 8, 8, 7)
        nia_layout.setSpacing(5)
        self.lbl_nia_summary = QLabel("Seleccioná un factor o una interfase para consultar su NIA.")
        self.lbl_nia_summary.setStyleSheet("font-weight: bold; color: #bfdbfe; padding: 2px;")
        self.lbl_nia_summary.setWordWrap(True)
        nia_layout.addWidget(self.lbl_nia_summary)
        self.nia_canvas = _NiaCanvas(nia_group)
        self.nia_panel = _CanvasPanel(self.nia_canvas, nia_group, minimum_canvas_height=245)
        nia_group.setMinimumHeight(330)
        nia_layout.addWidget(self.nia_panel)
        content_layout.addWidget(nia_group)

        splitter = QSplitter(Qt.Horizontal)
        left = QWidget()
        left.setMinimumWidth(220)
        left.setMinimumHeight(650)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(7)

        elements_group = QGroupBox(f"Elementos comparables ({len(self._elements)})")
        elements_layout = QVBoxLayout(elements_group)
        self.lst_elements = QListWidget()
        elements_layout.addWidget(self.lst_elements)
        left_layout.addWidget(elements_group, 3)

        non_comparable_group = QGroupBox("Elementos no comparables")
        non_comparable_layout = QVBoxLayout(non_comparable_group)
        self.lbl_non_comparable = QLabel()
        self.lbl_non_comparable.setWordWrap(True)
        self.lbl_non_comparable.setTextInteractionFlags(Qt.TextSelectableByMouse)
        non_comparable_layout.addWidget(self.lbl_non_comparable)
        left_layout.addWidget(non_comparable_group, 2)

        right = QWidget()
        right.setMinimumWidth(640)
        right.setMinimumHeight(650)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(7)

        property_row = QHBoxLayout()
        property_row.addWidget(QLabel("Propiedad:"))
        self.cmb_property = QComboBox()
        # El NIA se presenta en un panel permanente; el selector queda
        # reservado a las cinco propiedades que lo componen.
        for key in ScenarioComparisonService.PROPERTY_ORDER[:-1]:
            self.cmb_property.addItem(ScenarioComparisonService.PROPERTY_LABELS[key], key)
        self.cmb_property.currentIndexChanged.connect(self._refresh_current_view)
        property_row.addWidget(self.cmb_property, 1)
        right_layout.addLayout(property_row)

        self.lbl_selected_element = QLabel("Seleccioná un elemento comparable.")
        self.lbl_selected_element.setStyleSheet("font-weight: bold; color: #bfdbfe; padding: 3px;")
        right_layout.addWidget(self.lbl_selected_element)

        self.summary_table = QTableWidget(3, 4)
        self.summary_table.setHorizontalHeaderLabels(["Medida", "Ejecución A", "Ejecución B", "B − A"])
        self.summary_table.setVerticalHeaderLabels([])
        self.summary_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        for column in (1, 2, 3):
            self.summary_table.horizontalHeader().setSectionResizeMode(column, QHeaderView.Stretch)
        self.summary_table.verticalHeader().setVisible(False)
        self.summary_table.verticalHeader().setDefaultSectionSize(29)
        self.summary_table.horizontalHeader().setFixedHeight(32)
        self.summary_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.summary_table.setSelectionMode(QTableWidget.NoSelection)
        self.summary_table.setFocusPolicy(Qt.NoFocus)
        self.summary_table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.summary_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.summary_table.setStyleSheet("QTableWidget::item { padding: 4px 6px; }")
        for row, label in enumerate(("Valor inicial", "Valor final comparable", "Variación")):
            self.summary_table.setItem(row, 0, QTableWidgetItem(label))
            self.summary_table.setRowHeight(row, 29)
        self.summary_table.setFixedHeight(32 + (3 * 29) + 12)
        right_layout.addWidget(self.summary_table)

        self.tabs = QTabWidget()
        self.common_canvas = _ComparisonCanvas(self.tabs)
        self.full_canvas = _ComparisonCanvas(self.tabs)
        self.properties_canvas = _PropertiesOverviewCanvas(self.tabs)
        self.common_panel = _CanvasPanel(self.common_canvas, self.tabs, minimum_canvas_height=455)
        self.full_panel = _CanvasPanel(self.full_canvas, self.tabs, minimum_canvas_height=345)
        self.properties_panel = _CanvasPanel(self.properties_canvas, self.tabs, minimum_canvas_height=465)
        self.tabs.addTab(self.common_panel, "Comparación · ticks comunes")
        self.tabs.addTab(self.full_panel, "Evolución individual completa")
        self.tabs.addTab(self.properties_panel, "Cinco propiedades · A y B")
        self.tabs.setMinimumHeight(535)
        right_layout.addWidget(self.tabs, 1)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(6)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([270, 1180])
        splitter.setMinimumHeight(675)
        content_layout.addWidget(splitter)

        content_layout.addStretch(0)
        self.analysis_scroll.setWidget(self.analysis_content)
        root.addWidget(self.analysis_scroll, 1)

        footer = QHBoxLayout()
        seed_a = self.comparison.get("run_a", {}).get("seed")
        self.btn_reuse_seed = QPushButton("Usar semilla A en próxima corrida")
        self.btn_reuse_seed.setEnabled(seed_a is not None and hasattr(self.parent(), "set_next_simulation_seed"))
        self.btn_reuse_seed.clicked.connect(self._reuse_seed_a)
        footer.addWidget(self.btn_reuse_seed)
        footer.addStretch(1)
        self.btn_export_report = QPushButton("Generar informe para especialista")
        self.btn_export_report.setToolTip("Genera PDF, CSV y JSON a partir de las ejecuciones ya guardadas.")
        self.btn_export_report.clicked.connect(self._export_report)
        footer.addWidget(self.btn_export_report)
        close_button = QPushButton("Cerrar")
        close_button.clicked.connect(self.accept)
        footer.addWidget(close_button)
        root.addLayout(footer)

        self.lst_elements.currentRowChanged.connect(self._select_element)
        self._update_non_comparable_text()

    def _reuse_seed_a(self):
        seed = self.comparison.get("run_a", {}).get("seed")
        parent = self.parent()
        if seed is None or parent is None or not hasattr(parent, "set_next_simulation_seed"):
            return
        parent.set_next_simulation_seed(seed)

    def _export_report(self):
        from ...application.services.scenario_comparison_report_service import (
            ScenarioComparisonReportError,
            ScenarioComparisonReportService,
        )

        suggested = "Informe_UrbanInterfaces_Comparacion.pdf"
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar informe para especialista",
            str(Path.home() / suggested),
            "Documento PDF (*.pdf)",
        )
        if not path:
            return

        exporter = ScenarioComparisonReportService()
        paths = exporter.output_paths(path)
        existing = [str(item) for item in paths.values() if item.exists()]
        if existing:
            answer = QMessageBox.question(
                self,
                "Confirmar reemplazo",
                "Ya existen uno o más archivos del informe. ¿Querés reemplazar el PDF, CSV y JSON correspondientes?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
        try:
            generated = exporter.export(
                self.comparison,
                paths["pdf"],
                selected_element=self._current_element,
            )
        except ScenarioComparisonReportError as exc:
            QMessageBox.warning(self, "No se pudo generar el informe", str(exc))
            return
        except Exception as exc:
            QMessageBox.critical(
                self,
                "Error al generar el informe",
                f"Ocurrió un error inesperado:\n{exc}",
            )
            return

        QMessageBox.information(
            self,
            "Informe generado",
            "Se generaron los tres archivos a partir de las ejecuciones guardadas:\n\n"
            f"PDF: {generated['pdf']}\n"
            f"CSV: {generated['csv']}\n"
            f"JSON: {generated['json']}",
        )

    def _run_card(self, title, run):
        """Tarjeta plegable: en reposo solo muestra el nombre del archivo."""
        group = QGroupBox()
        group.setStyleSheet(
            "QGroupBox { border: 1px solid #334155; border-radius: 7px; padding: 5px; }"
        )
        layout = QVBoxLayout(group)
        layout.setContentsMargins(5, 4, 5, 5)
        layout.setSpacing(5)

        project_name = str(run.get("project_name") or "Proyecto sin nombre")
        run_name = str(run.get("run_name") or "Ejecución sin nombre")
        display_name = Path(project_name).name if project_name else run_name
        if not display_name or display_name == "Proyecto sin nombre":
            display_name = run_name

        toggle = QToolButton(group)
        toggle.setText(f"{title}  ·  {display_name}")
        toggle.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        toggle.setArrowType(Qt.RightArrow)
        toggle.setCheckable(True)
        toggle.setChecked(False)
        toggle.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        toggle.setMinimumHeight(30)
        toggle.setToolTip("Desplegar u ocultar los detalles de esta ejecución")
        toggle.setStyleSheet(
            "QToolButton { color: #f8fafc; font-weight: bold; text-align: left; "
            "border: none; padding: 4px 6px; } "
            "QToolButton:hover { background: #17263a; border-radius: 4px; }"
        )
        layout.addWidget(toggle)

        details = QWidget(group)
        details_layout = QVBoxLayout(details)
        details_layout.setContentsMargins(8, 2, 8, 4)
        details_layout.setSpacing(3)
        details_layout.addWidget(QLabel(f"Nombre de ejecución: {run_name}"))
        details_layout.addWidget(QLabel(f"Archivo del proyecto: {project_name}"))
        last_tick = int(run.get("last_tick", 0))
        state_count = int(run.get("state_count", last_tick + 1))
        details_layout.addWidget(
            QLabel(f"Último tick: {last_tick} · Estados registrados: {state_count}")
        )
        seed = run.get("seed")
        details_layout.addWidget(
            QLabel(f"Semilla: {seed if seed is not None else 'No disponible'}")
        )
        started_at = run.get("started_at")
        finished_at = run.get("finished_at")
        if started_at:
            details_layout.addWidget(QLabel(f"Inicio: {started_at}"))
        if finished_at:
            details_layout.addWidget(QLabel(f"Finalización: {finished_at}"))
        details.setVisible(False)
        layout.addWidget(details)

        def set_expanded(expanded):
            details.setVisible(expanded)
            toggle.setArrowType(Qt.DownArrow if expanded else Qt.RightArrow)

        toggle.toggled.connect(set_expanded)
        group.toggle_button = toggle
        group.details_widget = details
        return group

    def _populate_elements(self):
        for element in self._elements:
            item = QListWidgetItem(element.get("label", element.get("key", "Elemento")))
            item.setData(Qt.UserRole, element)
            self.lst_elements.addItem(item)
        if self._elements:
            self.lst_elements.setCurrentRow(0)
        else:
            self.lbl_selected_element.setText(
                "No hay factores ni interfases con series completas en ambas ejecuciones."
            )
            self.lbl_nia_summary.setText("NIA no disponible: no hay elementos comparables.")
            self.nia_canvas._show_empty("Sin elementos comparables")
            self.common_canvas._show_empty("Sin elementos comparables")
            self.full_canvas._show_empty("Sin elementos comparables")
            self.properties_canvas._show_empty("Sin elementos comparables")

    def _update_non_comparable_text(self):
        lines = []
        only_a = self.comparison.get("only_a", [])
        only_b = self.comparison.get("only_b", [])
        incomplete = self.comparison.get("incomplete_elements", [])
        if only_a:
            lines.append("Solo en A:")
            lines.extend(f"  • {item.get('label', item.get('key'))}" for item in only_a)
        if only_b:
            lines.append("Solo en B:")
            lines.extend(f"  • {item.get('label', item.get('key'))}" for item in only_b)
        if incomplete:
            lines.append("Series incompletas:")
            for item in incomplete:
                missing_a = item.get("missing_ticks_a", [])
                missing_b = item.get("missing_ticks_b", [])
                lines.append(
                    f"  • {item.get('label', item.get('key'))} "
                    f"(faltantes A: {missing_a}; B: {missing_b})"
                )
        if not lines:
            lines.append("No se detectaron elementos exclusivos ni series incompletas.")
        self.lbl_non_comparable.setText("\n".join(lines))

    def _select_element(self, row):
        if row < 0 or row >= len(self._elements):
            self._current_element = None
            return
        self._current_element = self._elements[row]
        self._refresh_current_view()

    def _refresh_current_view(self, *_args):
        element = self._current_element
        if element is None:
            return
        property_key = self.cmb_property.currentData()
        property_label = ScenarioComparisonService.PROPERTY_LABELS[property_key]
        horizon = int(self.comparison.get("common_last_tick", 0))
        summary = ScenarioComparisonService.summary_for(element, property_key, horizon)
        nia_summary = ScenarioComparisonService.summary_for(element, "nia", horizon)

        self.lbl_selected_element.setText(element.get("label", element.get("key", "Elemento")))
        self.lbl_nia_summary.setText(
            f"NIA inicial A/B: {nia_summary['initial_a']:.4f} / {nia_summary['initial_b']:.4f}"
            f"   ·   Final comparable A/B: {nia_summary['final_a']:.4f} / {nia_summary['final_b']:.4f}"
            f"   ·   Diferencia final B − A: {nia_summary['difference_final_b_minus_a']:+.4f}"
        )
        rows = [
            ("Valor inicial", summary["initial_a"], summary["initial_b"], summary["initial_b"] - summary["initial_a"]),
            ("Valor final comparable", summary["final_a"], summary["final_b"], summary["difference_final_b_minus_a"]),
            ("Variación", summary["variation_a"], summary["variation_b"], summary["variation_b"] - summary["variation_a"]),
        ]
        for row, values in enumerate(rows):
            for col, value in enumerate(values):
                if col == 0:
                    item = QTableWidgetItem(str(value))
                else:
                    item = QTableWidgetItem(f"{float(value):.4f}")
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.summary_table.setItem(row, col, item)

        # Mantener las tres medidas visibles simultáneamente, incluso al cambiar
        # de propiedad o al redimensionar la ventana.
        for row in range(self.summary_table.rowCount()):
            self.summary_table.setRowHeight(row, 29)

        self.nia_canvas.plot_nia(element, horizon)
        self.common_canvas.plot_common(element, property_key, property_label, horizon)
        self.full_canvas.plot_full(
            element,
            property_key,
            property_label,
            int(self.comparison["run_a"].get("last_tick", 0)),
            int(self.comparison["run_b"].get("last_tick", 0)),
        )
        self.properties_canvas.plot_properties(
            element,
            int(self.comparison["run_a"].get("last_tick", 0)),
            int(self.comparison["run_b"].get("last_tick", 0)),
        )
