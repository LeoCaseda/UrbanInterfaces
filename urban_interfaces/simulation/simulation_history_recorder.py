from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import math
from typing import Any

from ..core.models.factor_model import PROP_KEYS
from .simulation_run_result import SimulationRunResult


class SimulationHistoryRecorder:
    """Captura el estado completo de una simulación, desde tick 0.

    El registrador es deliberadamente independiente de PyQt y del motor.
    Recibe los registros de factores e interfases y toma una copia de sus
    valores actuales. No ejecuta cálculos del modelo ni modifica sus objetos.
    """

    def __init__(self, metadata: dict[str, Any] | None = None):
        self.result = SimulationRunResult(metadata=deepcopy(metadata or {}))
        self._started = False
        self._finished = False

    @property
    def history(self) -> list[dict[str, Any]]:
        return self.result.history

    @property
    def last_tick(self) -> int | None:
        if not self.result.history:
            return None
        return int(self.result.history[-1]["tick"])

    @property
    def is_started(self) -> bool:
        return self._started

    @property
    def is_finished(self) -> bool:
        return self._finished

    def start(self, factor_registry, intersection_registry) -> dict[str, Any]:
        """Registra el estado inicial como tick 0. Solo puede llamarse una vez."""
        if self._started:
            raise RuntimeError("El registro de esta ejecución ya fue iniciado.")

        snapshot = self._build_snapshot(
            0,
            factor_registry,
            intersection_registry,
        )
        self.result.history.append(snapshot)
        self._started = True
        self.result.metadata.setdefault(
            "started_at",
            datetime.now(timezone.utc).isoformat(),
        )
        self.result.metrics.update(
            {
                "initial_factor_count": len(snapshot["factors"]),
                "initial_intersection_count": len(snapshot["intersections"]),
                "recorded_ticks": 0,
                "last_tick": 0,
            }
        )
        return deepcopy(snapshot)

    def record_tick(
        self,
        tick: int,
        factor_registry,
        intersection_registry,
    ) -> dict[str, Any]:
        """Registra el estado posterior a un tick exitoso del motor."""
        if not self._started:
            raise RuntimeError("Debe registrarse el tick 0 antes de continuar.")
        if self._finished:
            raise RuntimeError("No se pueden agregar ticks a una ejecución finalizada.")

        try:
            tick = int(tick)
        except (TypeError, ValueError):
            raise ValueError("El número de tick debe ser un entero.") from None

        expected_tick = int(self.last_tick) + 1
        if tick != expected_tick:
            raise ValueError(
                f"Secuencia de ticks inválida: se esperaba {expected_tick} y se recibió {tick}."
            )

        snapshot = self._build_snapshot(
            tick,
            factor_registry,
            intersection_registry,
        )
        self.result.history.append(snapshot)
        self.result.metrics["recorded_ticks"] = tick
        self.result.metrics["last_tick"] = tick
        return deepcopy(snapshot)

    def finish(self, status: str = "stopped") -> SimulationRunResult:
        """Marca la ejecución como finalizada y devuelve su resultado."""
        if not self._started:
            raise RuntimeError("No existe una ejecución iniciada para finalizar.")

        if not self._finished:
            self.result.metadata["status"] = str(status)
            self.result.metadata["finished_at"] = datetime.now(timezone.utc).isoformat()
            self.result.metrics["last_tick"] = int(self.last_tick or 0)
            self.result.metrics["recorded_ticks"] = max(
                0,
                len(self.result.history) - 1,
            )
            self._finished = True

        return self.result

    @classmethod
    def _build_snapshot(
        cls,
        tick: int,
        factor_registry,
        intersection_registry,
    ) -> dict[str, Any]:
        if factor_registry is None or intersection_registry is None:
            raise ValueError("No están disponibles los registros de factores e interfases.")

        try:
            factor_models = list(factor_registry.all())
            intersection_models = list(intersection_registry.all())
        except Exception as exc:
            raise ValueError(f"No se pudo consultar el estado del escenario: {exc}") from exc

        factors = [
            cls._factor_snapshot(model)
            for model in sorted(
                factor_models,
                key=lambda item: int(getattr(item, "factor_id")),
            )
        ]

        intersections = [
            cls._intersection_snapshot(model, factor_registry)
            for model in sorted(
                intersection_models,
                key=lambda item: str(getattr(item, "intersection_id")),
            )
        ]

        return {
            "tick": int(tick),
            "factors": factors,
            "intersections": intersections,
        }

    @classmethod
    def _properties_snapshot(cls, model, element_label: str) -> tuple[dict[str, float], float]:
        raw = getattr(model, "props", None)
        if not isinstance(raw, dict):
            raw = getattr(model, "prev_props", None)
        if not isinstance(raw, dict):
            raise ValueError(f"{element_label}: no hay un diccionario de propiedades disponible.")

        properties: dict[str, float] = {}
        for key in PROP_KEYS:
            if key not in raw:
                raise ValueError(f"{element_label}: falta la propiedad '{key}'.")
            try:
                value = float(raw[key])
            except (TypeError, ValueError):
                raise ValueError(
                    f"{element_label}: la propiedad '{key}' no es numérica."
                ) from None
            if not math.isfinite(value):
                raise ValueError(
                    f"{element_label}: la propiedad '{key}' no es un número finito."
                )
            properties[key] = value

        nia = sum(properties.values()) / len(PROP_KEYS)
        return properties, float(nia)

    @classmethod
    def _factor_snapshot(cls, model) -> dict[str, Any]:
        try:
            factor_id = int(model.factor_id)
        except Exception:
            raise ValueError("Se encontró un factor sin un ID válido.") from None

        label = f"Factor {factor_id}"
        properties, nia = cls._properties_snapshot(model, label)

        return {
            "factor_id": factor_id,
            "nombre": str(getattr(model, "nombre", "") or ""),
            "tipo_factor": str(getattr(model, "tipo_factor", "") or ""),
            "componente": str(getattr(model, "componente", "") or ""),
            "tipo_rol": str(getattr(model, "tipo_rol", "") or ""),
            "permeabilidad": str(getattr(model, "permeabilidad", "") or ""),
            "valoracion_social": str(getattr(model, "valoracion_social", "") or ""),
            "coef_valoracion": cls._optional_float(getattr(model, "coef_valoracion", None)),
            "coef_crecimiento": cls._optional_float(getattr(model, "coef_crecimiento", None)),
            "coef_mantenimiento": cls._optional_float(getattr(model, "coef_mantenimiento", None)),
            "alive": bool(getattr(model, "alive", True)),
            "death_iter": getattr(model, "death_iter", None),
            "trends": cls._copy_trends(getattr(model, "trends", None)),
            "init_trends": cls._copy_trends(getattr(model, "init_trends", None)),
            "properties": properties,
            "nia": nia,
        }

    @classmethod
    def _intersection_snapshot(cls, model, factor_registry) -> dict[str, Any]:
        intersection_id = str(getattr(model, "intersection_id", "") or "")
        if not intersection_id:
            raise ValueError("Se encontró una interfase sin identificador.")

        properties, nia = cls._properties_snapshot(
            model,
            f"Interfase {intersection_id}",
        )

        try:
            parent_ids = [int(value) for value in getattr(model, "parent_ids", ())]
        except Exception:
            raise ValueError(
                f"Interfase {intersection_id}: los IDs de sus factores padres no son válidos."
            ) from None

        display_name = ""
        try:
            display_name = str(model.display_name(factor_registry) or "")
        except Exception:
            pass

        return {
            "intersection_id": intersection_id,
            "parent_ids": parent_ids,
            "display_name": display_name,
            "order": int(getattr(model, "order", 0) or 0),
            "exclusive": bool(getattr(model, "exclusive", False)),
            "area": cls._optional_float(getattr(model, "area", None)),
            "coef_valoracion": cls._optional_float(
                getattr(model, "coef_valoracion", None)
            ),
            "iteration": int(getattr(model, "iteration", 0) or 0),
            "trends": cls._copy_trends(getattr(model, "trends", None)),
            "properties": properties,
            "nia": nia,
        }

    @staticmethod
    def _optional_float(value):
        if value is None:
            return None
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        return number if math.isfinite(number) else None

    @staticmethod
    def _copy_trends(value) -> list[int]:
        if not isinstance(value, (list, tuple)):
            return []
        copied = []
        for item in value:
            try:
                copied.append(int(item))
            except (TypeError, ValueError):
                copied.append(0)
        return copied
