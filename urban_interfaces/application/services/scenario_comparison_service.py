from __future__ import annotations

import hashlib
from copy import deepcopy
import json
import math
from typing import Any


class ScenarioComparisonError(ValueError):
    """La comparación no puede realizarse como análisis controlado."""


class ScenarioComparisonService:
    """Valida y compara dos ejecuciones guardadas sin alterar sus datos."""

    PROPERTY_LABELS = {
        "masa_critica": "Masa Crítica",
        "orden": "Orden",
        "calidad": "Calidad",
        "entropia": "Entropía",
        "diversidad": "Diversidad",
        "nia": "NIA",
    }
    PROPERTY_ORDER = (
        "masa_critica",
        "orden",
        "calidad",
        "entropia",
        "diversidad",
        "nia",
    )

    @staticmethod
    def fingerprint(value: Any) -> str:
        try:
            normalized = json.dumps(
                value,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            )
        except (TypeError, ValueError) as exc:
            raise ScenarioComparisonError(
                f"No se pudo normalizar la configuración para compararla: {exc}"
            ) from exc
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    @staticmethod
    def normalize_scenario_snapshot(scenario_snapshot: dict[str, Any]) -> dict[str, Any]:
        """Devuelve una copia compacta del escenario con geometría y datos útiles."""
        normalized = deepcopy(scenario_snapshot)
        if not isinstance(normalized, dict):
            raise ScenarioComparisonError("La configuración del escenario no es un objeto válido.")

        # El aspecto gráfico del contorno no define el escenario. Se conservan
        # geometría, posición y valores de borde, que sí pueden incidir en el modelo.
        items = normalized.get("items", [])
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict):
                    for visual_key in ("pen_color", "pen_width", "handle_pens", "freehand"):
                        item.pop(visual_key, None)
        return normalized

    @classmethod
    def scenario_fingerprint(cls, scenario_snapshot: dict[str, Any]) -> str:
        """Calcula la identidad del escenario sin usar nombres descriptivos.

        Los nombres de factores pueden cambiar entre corridas sin invalidar
        automáticamente su correspondencia. Sí forman parte de la identidad
        las geometrías, IDs, componentes, tipos, condiciones iniciales y
        parámetros conceptuales del factor.
        """
        normalized = cls.normalize_scenario_snapshot(scenario_snapshot)
        factors = normalized.get("factors", [])
        if isinstance(factors, list):
            for factor in factors:
                if isinstance(factor, dict):
                    factor.pop("nombre", None)
                    factor.pop("nombre_factor", None)
                    factor.pop("display_name", None)
        return cls.fingerprint(normalized)

    def compare(self, run_a, run_b) -> dict[str, Any]:
        metadata_a = self._metadata(run_a, "A")
        metadata_b = self._metadata(run_b, "B")

        version_a = str(metadata_a.get("model_version", "")).strip()
        version_b = str(metadata_b.get("model_version", "")).strip()
        if not version_a or version_a != version_b:
            raise ScenarioComparisonError(
                "Las ejecuciones utilizan versiones incompatibles del modelo de simulación. "
                f"Versión A: {version_a or 'desconocida'}; versión B: {version_b or 'desconocida'}."
            )

        scenario_hash_a = self.scenario_fingerprint(metadata_a["scenario_snapshot"])
        scenario_hash_b = self.scenario_fingerprint(metadata_b["scenario_snapshot"])
        rules_hash_a = self.fingerprint(metadata_a["rules_snapshot"])
        rules_hash_b = self.fingerprint(metadata_b["rules_snapshot"])

        self._check_stored_fingerprint(metadata_a, "scenario_fingerprint", scenario_hash_a, "A")
        self._check_stored_fingerprint(metadata_b, "scenario_fingerprint", scenario_hash_b, "B")
        self._check_stored_fingerprint(metadata_a, "rules_fingerprint", rules_hash_a, "A")
        self._check_stored_fingerprint(metadata_b, "rules_fingerprint", rules_hash_b, "B")

        if rules_hash_a == rules_hash_b:
            mode = "same_rules"
            mode_label = "Mismas reglas · escenarios diferentes o equivalentes"
        elif scenario_hash_a == scenario_hash_b:
            mode = "same_scenario"
            mode_label = "Mismo escenario · reglas diferentes"
        else:
            raise ScenarioComparisonError(
                "No se puede realizar una comparación controlada: cambiaron tanto el escenario "
                "como las reglas. Para aislar el efecto de una dimensión, mantené constantes "
                "las reglas o el escenario."
            )

        ticks_a = self._validate_history(run_a.history, "A")
        ticks_b = self._validate_history(run_b.history, "B")
        common_last_tick = min(ticks_a[-1], ticks_b[-1])
        common_ticks = list(range(common_last_tick + 1))

        factors_a = self._initial_factor_map(run_a.history[0], "A")
        factors_b = self._initial_factor_map(run_b.history[0], "B")
        intersections_a = self._initial_intersection_map(run_a.history[0], "A")
        intersections_b = self._initial_intersection_map(run_b.history[0], "B")

        comparable = []
        incomplete = []
        only_a = []
        only_b = []

        self._append_element_group(
            comparable,
            incomplete,
            only_a,
            only_b,
            "factor",
            factors_a,
            factors_b,
            run_a.history,
            run_b.history,
            common_ticks,
        )
        self._append_element_group(
            comparable,
            incomplete,
            only_a,
            only_b,
            "intersection",
            intersections_a,
            intersections_b,
            run_a.history,
            run_b.history,
            common_ticks,
        )

        seed_a = metadata_a.get("seed")
        seed_b = metadata_b.get("seed")
        if seed_a is None or seed_b is None:
            seed_status = "No se pudo verificar si las semillas coinciden."
            seed_equal = None
        elif seed_a == seed_b:
            seed_status = "Ambas ejecuciones utilizaron la misma semilla aleatoria."
            seed_equal = True
        else:
            seed_status = (
                "Las semillas aleatorias son diferentes; la variabilidad estocástica "
                "no está controlada de la misma manera."
            )
            seed_equal = False

        warnings = []
        if seed_equal is not True:
            warnings.append(seed_status)
        if incomplete:
            warnings.append(
                f"Hay {len(incomplete)} elementos presentes en ambas ejecuciones "
                "cuyas series tienen estados faltantes; no se grafican como comparables."
            )
        if only_a or only_b:
            warnings.append(
                "Los elementos exclusivos de una ejecución se informan por separado "
                "y no se interpretan como valores cero en la otra."
            )

        return {
            "mode": mode,
            "mode_label": mode_label,
            "model_version": version_a,
            "run_a": self._run_summary(metadata_a, ticks_a[-1]),
            "run_b": self._run_summary(metadata_b, ticks_b[-1]),
            # Se conserva la configuración original para que el informe pueda
            # documentar el escenario, las reglas y los parámetros del motor
            # sin volver a abrir los archivos .uirun.json.
            "run_a_metadata": deepcopy(metadata_a),
            "run_b_metadata": deepcopy(metadata_b),
            "common_last_tick": common_last_tick,
            "common_iterations": common_last_tick,
            "common_state_count": common_last_tick + 1,
            "common_ticks": common_ticks,
            "comparable_elements": comparable,
            "only_a": only_a,
            "only_b": only_b,
            "incomplete_elements": incomplete,
            "seed_equal": seed_equal,
            "seed_status": seed_status,
            "warnings": warnings,
        }

    @staticmethod
    def _metadata(run, label: str) -> dict[str, Any]:
        metadata = getattr(run, "metadata", None)
        if not isinstance(metadata, dict):
            raise ScenarioComparisonError(f"La ejecución {label} no contiene metadatos válidos.")
        for key in ("scenario_snapshot", "rules_snapshot", "model_version"):
            if key not in metadata:
                raise ScenarioComparisonError(
                    f"La ejecución {label} no contiene '{key}'. No puede compararse con seguridad."
                )
        if not isinstance(metadata["scenario_snapshot"], dict) or not isinstance(metadata["rules_snapshot"], dict):
            raise ScenarioComparisonError(
                f"La ejecución {label} contiene configuraciones de escenario o reglas inválidas."
            )
        return metadata

    @staticmethod
    def _check_stored_fingerprint(metadata, key: str, actual: str, label: str) -> None:
        stored = metadata.get(key)
        if not isinstance(stored, str) or stored != actual:
            raise ScenarioComparisonError(
                f"La huella digital '{key}' de la ejecución {label} no coincide con su configuración. "
                "El archivo pudo haber sido alterado o está incompleto."
            )

    @staticmethod
    def _validate_history(history, label: str) -> list[int]:
        if not isinstance(history, list) or not history:
            raise ScenarioComparisonError(f"La ejecución {label} no contiene historial.")
        ticks = []
        for index, state in enumerate(history):
            if not isinstance(state, dict):
                raise ScenarioComparisonError(f"La ejecución {label} tiene un estado inválido.")
            try:
                tick = int(state.get("tick"))
            except (TypeError, ValueError):
                raise ScenarioComparisonError(
                    f"La ejecución {label} tiene un tick no válido en la posición {index}."
                ) from None
            ticks.append(tick)
        expected = list(range(len(ticks)))
        if ticks != expected:
            raise ScenarioComparisonError(
                f"La ejecución {label} no tiene una secuencia completa desde el tick 0. "
                "No se interpolarán ni completarán estados faltantes."
            )
        return ticks

    @staticmethod
    def _initial_factor_map(state, label: str) -> dict[tuple, dict[str, Any]]:
        result = {}
        seen_ids = set()
        for factor in state.get("factors", []):
            try:
                factor_id = int(factor["factor_id"])
                component = str(factor.get("componente", "")).strip()
                factor_type = str(factor.get("tipo_factor", "")).strip()
                if not component or not factor_type:
                    raise ScenarioComparisonError(
                        f"La ejecución {label} contiene un factor sin componente o tipo; "
                        "no puede identificarse con seguridad."
                    )
                key = (factor_id, component, factor_type)
            except ScenarioComparisonError:
                raise
            except (KeyError, TypeError, ValueError):
                raise ScenarioComparisonError(
                    f"La ejecución {label} contiene un factor sin identificación suficiente."
                ) from None
            if factor_id in seen_ids or key in result:
                raise ScenarioComparisonError(f"La ejecución {label} contiene factores duplicados.")
            seen_ids.add(factor_id)
            result[key] = factor
        return result

    @staticmethod
    def _initial_intersection_map(state, label: str) -> dict[tuple[int, ...], dict[str, Any]]:
        result = {}
        for intersection in state.get("intersections", []):
            try:
                key = tuple(sorted(int(value) for value in intersection["parent_ids"]))
            except (KeyError, TypeError, ValueError):
                raise ScenarioComparisonError(
                    f"La ejecución {label} contiene una interfase sin clave estable."
                ) from None
            if key in result:
                raise ScenarioComparisonError(f"La ejecución {label} contiene interfases duplicadas.")
            result[key] = intersection
        return result

    def _append_element_group(
        self,
        comparable,
        incomplete,
        only_a,
        only_b,
        kind,
        initial_a,
        initial_b,
        history_a,
        history_b,
        common_ticks,
    ) -> None:
        keys_a = set(initial_a)
        keys_b = set(initial_b)
        for key in sorted(keys_a - keys_b, key=str):
            only_a.append(
                self._exclusive_element(kind, key, initial_a[key], "A", history_a, common_ticks)
            )
        for key in sorted(keys_b - keys_a, key=str):
            only_b.append(
                self._exclusive_element(kind, key, initial_b[key], "B", history_b, common_ticks)
            )

        for key in sorted(keys_a & keys_b, key=str):
            series_a, missing_a = self._element_series(kind, key, history_a, common_ticks)
            series_b, missing_b = self._element_series(kind, key, history_b, common_ticks)
            base_a = initial_a[key]
            base_b = initial_b[key]
            element = {
                "kind": kind,
                "key": self._display_key(kind, key),
                "identity": key,
                "label": self._element_label(kind, key, base_a, base_b),
                "metadata_a": base_a,
                "metadata_b": base_b,
            }
            if missing_a or missing_b:
                # Aunque el elemento no pueda compararse tick a tick, se
                # conservan sus observaciones reales para el informe y CSV.
                # Nunca se rellenan huecos ni se interpolan valores.
                element["series_a"] = series_a
                element["series_b"] = series_b
                element["missing_ticks_a"] = missing_a
                element["missing_ticks_b"] = missing_b
                incomplete.append(element)
                continue

            element["series_a"] = series_a
            element["series_b"] = series_b
            element["common_series_a"] = {
                prop: values[: len(common_ticks)] for prop, values in series_a.items()
            }
            element["common_series_b"] = {
                prop: values[: len(common_ticks)] for prop, values in series_b.items()
            }
            element["difference_series"] = {
                prop: [b - a for a, b in zip(
                    element["common_series_a"][prop],
                    element["common_series_b"][prop],
                )]
                for prop in self.PROPERTY_ORDER
            }
            comparable.append(element)

    def _element_series(self, kind, key, history, common_ticks):
        missing_ticks = []
        # Validar todos los ticks del horizonte común: si falta un estado no
        # se completa con cero ni se interpola.
        for tick in common_ticks:
            item = self._find_element(kind, key, history[tick])
            if item is None:
                missing_ticks.append(tick)
                continue
            properties = item.get("properties", {})
            try:
                values = [float(properties[prop]) for prop in self.PROPERTY_ORDER[:-1]]
                nia = float(item.get("nia"))
            except (KeyError, TypeError, ValueError):
                missing_ticks.append(tick)
                continue
            if not all(math.isfinite(value) for value in values) or not math.isfinite(nia):
                missing_ticks.append(tick)

        # Conservar la extensión completa de cada ejecución. Las ausencias
        # posteriores al horizonte común se representan como None (hueco),
        # nunca como un valor numérico inventado.
        full_series = {prop: [] for prop in self.PROPERTY_ORDER}
        for tick in range(len(history)):
            item = self._find_element(kind, key, history[tick])
            if item is None:
                for prop in self.PROPERTY_ORDER:
                    full_series[prop].append(None)
                continue
            properties = item.get("properties", {})
            try:
                values = {prop: float(properties[prop]) for prop in self.PROPERTY_ORDER[:-1]}
                nia = float(item.get("nia"))
            except (KeyError, TypeError, ValueError):
                for prop in self.PROPERTY_ORDER:
                    full_series[prop].append(None)
                continue
            if not all(math.isfinite(value) for value in values.values()) or not math.isfinite(nia):
                for prop in self.PROPERTY_ORDER:
                    full_series[prop].append(None)
                continue
            for prop, value in values.items():
                full_series[prop].append(value)
            full_series["nia"].append(nia)
        return full_series, sorted(set(missing_ticks))

    @staticmethod
    def _find_element(kind, key, state):
        if kind == "factor":
            for item in state.get("factors", []):
                try:
                    item_key = (
                        int(item.get("factor_id")),
                        str(item.get("componente", "")),
                        str(item.get("tipo_factor", "")),
                    )
                except (TypeError, ValueError):
                    continue
                if item_key == key:
                    return item
        else:
            for item in state.get("intersections", []):
                try:
                    item_key = tuple(sorted(int(value) for value in item.get("parent_ids", [])))
                except (TypeError, ValueError):
                    continue
                if item_key == key:
                    return item
        return None

    @staticmethod
    def _display_key(kind, key) -> str:
        if kind == "factor":
            return f"F:{key[0]}"
        return "I:" + "-".join(str(value) for value in key)

    @staticmethod
    def _element_label(kind, key, item_a, item_b) -> str:
        if kind == "factor":
            name_a = str(item_a.get("nombre") or "Sin nombre")
            name_b = str(item_b.get("nombre") or "Sin nombre")
            if name_a != name_b:
                return f"Factor {key[0]} · {name_a} ↔ {name_b}"
            return f"Factor {key[0]} · {name_a}"
        return "Interfase I:" + "-".join(str(value) for value in key)

    def _exclusive_element(
        self, kind, key, item, run_label: str, history, common_ticks
    ) -> dict[str, Any]:
        series, missing_ticks = self._element_series(kind, key, history, common_ticks)
        result = {
            "kind": kind,
            "key": self._display_key(kind, key),
            "identity": key,
            "label": self._element_label(kind, key, item, item),
            "run": run_label,
            "metadata": item,
            "missing_ticks": missing_ticks,
        }
        result[f"series_{run_label.lower()}"] = series
        return result

    @staticmethod
    def _run_summary(metadata: dict[str, Any], last_tick: int) -> dict[str, Any]:
        return {
            "run_id": metadata.get("run_id", ""),
            "run_name": metadata.get("run_name", "Ejecución sin nombre"),
            "project_name": metadata.get("project_name", "Proyecto sin nombre"),
            "started_at": metadata.get("started_at", ""),
            "finished_at": metadata.get("finished_at", ""),
            "seed": metadata.get("seed"),
            # El tick 0 representa el estado inicial; N ticks posteriores
            # equivalen a N iteraciones y N+1 estados registrados.
            "last_tick": int(last_tick),
            "iterations": int(last_tick),
            "state_count": int(last_tick) + 1,
        }

    @classmethod
    def summary_for(cls, element: dict[str, Any], property_key: str, common_last_tick: int) -> dict[str, float]:
        if property_key not in cls.PROPERTY_ORDER:
            raise KeyError(property_key)
        values_a = element["common_series_a"][property_key]
        values_b = element["common_series_b"][property_key]
        final_a = float(values_a[common_last_tick])
        final_b = float(values_b[common_last_tick])
        initial_a = float(values_a[0])
        initial_b = float(values_b[0])
        return {
            "initial_a": initial_a,
            "final_a": final_a,
            "variation_a": final_a - initial_a,
            "initial_b": initial_b,
            "final_b": final_b,
            "variation_b": final_b - initial_b,
            "difference_final_b_minus_a": final_b - final_a,
        }
