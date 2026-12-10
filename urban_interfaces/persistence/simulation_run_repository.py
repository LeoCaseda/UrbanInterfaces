from __future__ import annotations

import json
import math
import re
import os
import tempfile
from copy import deepcopy
from pathlib import Path
from typing import Any

from ..core.models.factor_model import PROP_KEYS
from ..simulation.simulation_run_result import SimulationRunResult


class SimulationRunRepositoryError(Exception):
    """Error controlado al guardar o abrir resultados de simulación."""


class SimulationRunRepository:
    """Persistencia independiente de las ejecuciones de UrbanInterfaces.

    Los registros se almacenan como JSON UTF-8 con extensión ``.uirun.json``.
    Nunca modifica ni necesita reescribir el archivo de proyecto original.
    """

    FORMAT_NAME = "urbaninterfaces.simulation_run"
    FORMAT_VERSION = 1
    EXTENSION = ".uirun.json"

    def save(
        self,
        path: str | os.PathLike,
        result: SimulationRunResult,
    ) -> Path:
        destination = Path(path).expanduser()
        if not str(destination).lower().endswith(self.EXTENSION):
            destination = Path(str(destination) + self.EXTENSION)
        destination.parent.mkdir(parents=True, exist_ok=True)

        payload = self.to_payload(result)
        self.validate_payload(payload)

        try:
            serialized = json.dumps(
                payload,
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
                allow_nan=False,
            )
        except (TypeError, ValueError) as exc:
            raise SimulationRunRepositoryError(
                f"El resultado contiene datos que no pueden guardarse en JSON: {exc}"
            ) from exc

        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                newline="\n",
                dir=str(destination.parent),
                prefix=f".{destination.name}.",
                suffix=".tmp",
                delete=False,
            ) as stream:
                temp_path = Path(stream.name)
                stream.write(serialized)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(str(temp_path), str(destination))
        except OSError as exc:
            if temp_path is not None:
                try:
                    temp_path.unlink(missing_ok=True)
                except OSError:
                    pass
            raise SimulationRunRepositoryError(
                f"No se pudo guardar el registro de simulación: {exc}"
            ) from exc

        return destination

    def load(self, path: str | os.PathLike) -> SimulationRunResult:
        source = Path(path).expanduser()
        if not source.is_file():
            raise SimulationRunRepositoryError("El archivo de resultados no existe.")
        try:
            with source.open("r", encoding="utf-8") as stream:
                payload = json.load(stream)
        except json.JSONDecodeError as exc:
            raise SimulationRunRepositoryError(
                "El registro está corrupto o no contiene JSON válido."
            ) from exc
        except OSError as exc:
            raise SimulationRunRepositoryError(
                f"No se pudo leer el registro de simulación: {exc}"
            ) from exc

        self.validate_payload(payload)
        return SimulationRunResult(
            history=deepcopy(payload["history"]),
            metrics=deepcopy(payload.get("metrics", {})),
            metadata=deepcopy(payload["metadata"]),
        )

    @classmethod
    def to_payload(cls, result: SimulationRunResult) -> dict[str, Any]:
        if not isinstance(result, SimulationRunResult):
            raise SimulationRunRepositoryError(
                "El objeto recibido no es un resultado de simulación válido."
            )
        return {
            "format": cls.FORMAT_NAME,
            "format_version": cls.FORMAT_VERSION,
            "metadata": deepcopy(result.metadata),
            "metrics": deepcopy(result.metrics),
            "history": deepcopy(result.history),
        }

    @classmethod
    def validate_payload(cls, payload: Any) -> None:
        if not isinstance(payload, dict):
            raise SimulationRunRepositoryError(
                "El archivo no contiene un objeto de resultados válido."
            )
        if payload.get("format") != cls.FORMAT_NAME:
            raise SimulationRunRepositoryError(
                "El archivo no corresponde a un registro de UrbanInterfaces."
            )
        if payload.get("format_version") != cls.FORMAT_VERSION:
            raise SimulationRunRepositoryError(
                "La versión del formato de resultados no es compatible."
            )

        metadata = payload.get("metadata")
        history = payload.get("history")
        metrics = payload.get("metrics", {})
        if not isinstance(metadata, dict):
            raise SimulationRunRepositoryError("Faltan los metadatos de la ejecución.")
        if not isinstance(metrics, dict):
            raise SimulationRunRepositoryError("Las métricas del registro no son válidas.")
        if not isinstance(history, list) or not history:
            raise SimulationRunRepositoryError(
                "El registro no contiene un historial de simulación."
            )

        required_metadata = (
            "run_id",
            "run_name",
            "model_version",
            "scenario_snapshot",
            "rules_snapshot",
            "scenario_fingerprint",
            "rules_fingerprint",
        )
        missing = [key for key in required_metadata if key not in metadata]
        if missing:
            raise SimulationRunRepositoryError(
                "El registro está incompleto: faltan metadatos obligatorios: "
                + ", ".join(missing)
                + "."
            )
        if not isinstance(metadata.get("scenario_snapshot"), dict):
            raise SimulationRunRepositoryError("La configuración del escenario no es válida.")
        if not isinstance(metadata.get("rules_snapshot"), dict):
            raise SimulationRunRepositoryError("La configuración de reglas no es válida.")
        if not isinstance(metadata.get("model_version"), str) or not metadata["model_version"].strip():
            raise SimulationRunRepositoryError("La versión del modelo no es válida.")
        for key in ("run_id", "run_name"):
            if not isinstance(metadata.get(key), str) or not metadata[key].strip():
                raise SimulationRunRepositoryError(f"El metadato '{key}' no es válido.")
        for key in ("scenario_fingerprint", "rules_fingerprint"):
            value = metadata.get(key)
            if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
                raise SimulationRunRepositoryError(f"La huella digital '{key}' no tiene un formato válido.")
        seed = metadata.get("seed")
        if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int)):
            raise SimulationRunRepositoryError("La semilla aleatoria no es un entero válido.")

        expected_tick = 0
        for index, state in enumerate(history):
            if not isinstance(state, dict):
                raise SimulationRunRepositoryError(
                    f"El estado {index} del historial no es válido."
                )
            try:
                tick = int(state.get("tick"))
            except (TypeError, ValueError):
                raise SimulationRunRepositoryError(
                    f"El estado {index} no contiene un tick entero válido."
                ) from None
            if tick != expected_tick:
                raise SimulationRunRepositoryError(
                    f"El historial tiene un salto: se esperaba el tick {expected_tick} y se encontró {tick}."
                )
            expected_tick += 1

            factors = state.get("factors")
            intersections = state.get("intersections")
            if not isinstance(factors, list) or not isinstance(intersections, list):
                raise SimulationRunRepositoryError(
                    f"El estado del tick {tick} no contiene listas válidas de factores e interfases."
                )

            seen_factors = set()
            for factor in factors:
                if not isinstance(factor, dict):
                    raise SimulationRunRepositoryError(
                        f"Hay un factor inválido en el tick {tick}."
                    )
                try:
                    factor_id = int(factor.get("factor_id"))
                except (TypeError, ValueError):
                    raise SimulationRunRepositoryError(
                        f"Hay un factor sin identificador válido en el tick {tick}."
                    ) from None
                factor_key = factor_id
                if factor_key in seen_factors:
                    raise SimulationRunRepositoryError(
                        f"Hay factores duplicados en el tick {tick}."
                    )
                seen_factors.add(factor_key)
                cls._validate_element_values(factor, f"Factor {factor_id}", tick)

            seen_intersections = set()
            for intersection in intersections:
                if not isinstance(intersection, dict):
                    raise SimulationRunRepositoryError(
                        f"Hay una interfase inválida en el tick {tick}."
                    )
                parents = intersection.get("parent_ids")
                if not isinstance(parents, list) or not parents:
                    raise SimulationRunRepositoryError(
                        f"Hay una interfase sin factores padres válidos en el tick {tick}."
                    )
                try:
                    key = tuple(sorted(int(value) for value in parents))
                    if len(set(key)) != len(key):
                        raise ValueError("IDs de padres duplicados")
                except (TypeError, ValueError):
                    raise SimulationRunRepositoryError(
                        f"Hay una interfase con identificadores de padres inválidos en el tick {tick}."
                    ) from None
                if key in seen_intersections:
                    raise SimulationRunRepositoryError(
                        f"Hay interfases duplicadas en el tick {tick}."
                    )
                expected_id = "I:" + "-".join(str(value) for value in key)
                recorded_id = str(intersection.get("intersection_id", expected_id))
                if recorded_id != expected_id:
                    raise SimulationRunRepositoryError(
                        f"La interfase del tick {tick} no coincide con la clave de sus factores padres."
                    )
                seen_intersections.add(key)
                cls._validate_element_values(
                    intersection,
                    "Interfase I:" + "-".join(str(value) for value in key),
                    tick,
                )

    @staticmethod
    def _validate_element_values(element: dict[str, Any], label: str, tick: int) -> None:
        properties = element.get("properties")
        if not isinstance(properties, dict):
            raise SimulationRunRepositoryError(
                f"{label}, tick {tick}: faltan las propiedades."
            )
        values = []
        for key in PROP_KEYS:
            if key not in properties:
                raise SimulationRunRepositoryError(
                    f"{label}, tick {tick}: falta la propiedad '{key}'."
                )
            try:
                value = float(properties[key])
            except (TypeError, ValueError):
                raise SimulationRunRepositoryError(
                    f"{label}, tick {tick}: la propiedad '{key}' no es numérica."
                ) from None
            if not math.isfinite(value):
                raise SimulationRunRepositoryError(
                    f"{label}, tick {tick}: la propiedad '{key}' no es finita."
                )
            values.append(value)

        try:
            nia = float(element.get("nia"))
        except (TypeError, ValueError):
            raise SimulationRunRepositoryError(
                f"{label}, tick {tick}: el NIA no es numérico."
            ) from None
        if not math.isfinite(nia):
            raise SimulationRunRepositoryError(
                f"{label}, tick {tick}: el NIA no es finito."
            )
        expected_nia = sum(values) / len(values)
        if abs(nia - expected_nia) > 1e-7:
            raise SimulationRunRepositoryError(
                f"{label}, tick {tick}: el NIA no coincide con el promedio de sus propiedades."
            )
