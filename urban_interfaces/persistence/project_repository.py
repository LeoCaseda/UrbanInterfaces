from __future__ import annotations

import json
import os
import shutil
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, Optional


class ProjectRepositoryError(Exception):
    """Error controlado de persistencia de proyectos."""


class ProjectRepository:
    """Persistencia autocontenida del proyecto definida en H2.

    Responsabilidades:
    - leer/escribir el JSON del proyecto;
    - incorporar el snapshot de reglas del proyecto;
    - gestionar recursos propios (por ahora, el plano base);
    - mantener rutas relativas y portables entre JSON y assets.

    No persiste interfases ni historial de simulación: ambos son datos derivados
    o de ejecución y se reconstruyen/gestionan fuera del repositorio.
    """

    FORMAT_VERSION = "2.1"
    ASSETS_SUFFIX = "_assets"
    BACKGROUND_BASENAME = "plano_base"

    def save(
        self,
        project_path: str | os.PathLike,
        project_data: Dict[str, Any],
        *,
        background_source: Optional[str | os.PathLike] = None,
        rules: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        path = self._normalize_project_path(project_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        if not isinstance(project_data, dict):
            raise ProjectRepositoryError("Los datos del proyecto deben ser un diccionario.")

        data = deepcopy(project_data)
        data["version"] = self.FORMAT_VERSION

        # Snapshot completo de la biblioteca asociada al proyecto. Puede estar
        # vacío si las reglas todavía no fueron configuradas.
        data["rules"] = deepcopy(rules) if isinstance(rules, dict) else {}

        # El historial de simulación no forma parte del proyecto persistente.
        data.pop("simulation_history", None)
        data.pop("run_history", None)
        data.pop("simulation_results", None)

        bg = Path(background_source).expanduser().resolve() if background_source else None
        if bg and bg.is_file():
            assets_dir = self.assets_dir_for(path, create=True)
            suffix = bg.suffix.lower() or ".png"
            destination = assets_dir / f"{self.BACKGROUND_BASENAME}{suffix}"

            # Eliminar una versión previa del plano con otra extensión para
            # evitar recursos obsoletos dentro del paquete del proyecto.
            for old in assets_dir.glob(f"{self.BACKGROUND_BASENAME}.*"):
                if old.resolve() != destination.resolve():
                    try:
                        old.unlink()
                    except OSError:
                        pass

            try:
                if bg != destination.resolve():
                    shutil.copy2(str(bg), str(destination))
            except OSError as exc:
                raise ProjectRepositoryError(f"No se pudo copiar el plano base: {exc}") from exc

            data["background_image"] = destination.relative_to(path.parent).as_posix()
        else:
            # Evitar guardar una referencia rota heredada del estado anterior.
            data.pop("background_image", None)

        self._atomic_write_json(path, data)
        return data

    def load(self, project_path: str | os.PathLike) -> Dict[str, Any]:
        """Lee y valida completamente un proyecto antes de devolverlo.

        La carga es deliberadamente transaccional desde la perspectiva de la UI:
        el repositorio primero parsea y valida la estructura mínima del archivo y
        solo entonces devuelve los datos para que ``Drawing_Frame`` reconstruya
        la escena. De este modo, un JSON sintácticamente válido pero incompleto no
        puede provocar una carga parcial ni modificar el estado actual del editor.
        """
        path = self._normalize_project_path(project_path, require_exists=True)

        try:
            with path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ProjectRepositoryError(
                "El archivo de proyecto está corrupto o no contiene JSON válido."
            ) from exc
        except OSError as exc:
            raise ProjectRepositoryError(f"No se pudo leer el proyecto: {exc}") from exc

        self._validate_project_structure(data)
        return data

    def _validate_project_structure(self, data: Dict[str, Any]) -> None:
        """Valida la estructura mínima necesaria para reconstruir un proyecto.

        ``background_image`` es opcional: un proyecto puede existir sin plano
        base. En cambio, canvas, figuras y factores forman parte del contrato
        mínimo. Desde el formato 2.1 también es obligatorio el snapshot ``rules``.

        Se conserva compatibilidad con formatos anteriores identificados mediante
        una versión menor a 2.1: en esos archivos ``rules`` puede no existir y la
        sesión mantiene las reglas que ya tuviera cargadas.
        """
        if not isinstance(data, dict):
            raise ProjectRepositoryError(
                "Proyecto incompatible o incompleto: el archivo no contiene una estructura de proyecto válida."
            )

        required_common = ("version", "canvas_width", "canvas_height", "items", "factors")
        missing = [key for key in required_common if key not in data]
        if missing:
            raise ProjectRepositoryError(
                "Proyecto incompatible o incompleto: faltan campos obligatorios: "
                + ", ".join(missing)
                + "."
            )

        version = data.get("version")
        if not isinstance(version, (str, int, float)) or str(version).strip() == "":
            raise ProjectRepositoryError(
                "Proyecto incompatible o incompleto: el campo 'version' no es válido."
            )

        try:
            canvas_width = float(data.get("canvas_width"))
            canvas_height = float(data.get("canvas_height"))
        except (TypeError, ValueError) as exc:
            raise ProjectRepositoryError(
                "Proyecto incompatible o incompleto: las dimensiones del canvas no son válidas."
            ) from exc

        if canvas_width <= 0 or canvas_height <= 0:
            raise ProjectRepositoryError(
                "Proyecto incompatible o incompleto: las dimensiones del canvas deben ser mayores que cero."
            )

        items = data.get("items")
        factors = data.get("factors")
        if not isinstance(items, list):
            raise ProjectRepositoryError(
                "Proyecto incompatible o incompleto: el campo 'items' debe ser una lista."
            )
        if not isinstance(factors, list):
            raise ProjectRepositoryError(
                "Proyecto incompatible o incompleto: el campo 'factors' debe ser una lista."
            )

        # La versión actual 2.1 hace al proyecto autocontenido e incluye reglas.
        # Para formatos anteriores se mantiene la compatibilidad histórica.
        if self._requires_rules_snapshot(version):
            if "rules" not in data:
                raise ProjectRepositoryError(
                    "Proyecto incompatible o incompleto: falta el snapshot de reglas ('rules')."
                )
            if not isinstance(data.get("rules"), dict):
                raise ProjectRepositoryError(
                    "Proyecto incompatible o incompleto: el campo 'rules' debe ser un objeto JSON."
                )
        elif "rules" in data and not isinstance(data.get("rules"), dict):
            raise ProjectRepositoryError(
                "Proyecto incompatible o incompleto: el snapshot de reglas del proyecto no es válido."
            )

        # Metadata opcional incorporada en 3.6 para poder recuperar de forma
        # directa el alcance de cobertura sin persistir las interfases derivadas.
        if "required_rules" in data:
            required_rules = data.get("required_rules")
            if not isinstance(required_rules, list) or not all(isinstance(x, str) for x in required_rules):
                raise ProjectRepositoryError(
                    "Proyecto incompatible o incompleto: el campo 'required_rules' debe ser una lista de textos."
                )

        # Validaciones de coherencia básicas. No se intenta validar aquí toda la
        # semántica gráfica, pero sí evitar estados claramente parciales.
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                raise ProjectRepositoryError(
                    f"Proyecto incompatible o incompleto: el elemento items[{index}] no es válido."
                )

        for index, factor in enumerate(factors):
            if not isinstance(factor, dict):
                raise ProjectRepositoryError(
                    f"Proyecto incompatible o incompleto: el elemento factors[{index}] no es válido."
                )

    @classmethod
    def _requires_rules_snapshot(cls, version: Any) -> bool:
        """Indica si la versión declarada exige ``rules``.

        El formato 2.1 introdujo el snapshot autocontenido de reglas. Si la
        versión no puede interpretarse numéricamente, se considera formato actual
        y se aplica la validación estricta en lugar de aceptar silenciosamente un
        archivo potencialmente incompatible.
        """
        try:
            parts = str(version).strip().split(".")
            major = int(parts[0])
            minor = int(parts[1]) if len(parts) > 1 else 0
            return (major, minor) >= (2, 1)
        except (TypeError, ValueError):
            return True


    def update_rules_snapshot(
        self,
        project_path: str | os.PathLike,
        rules: Dict[str, Any],
        *,
        required_rules: Optional[list[str] | set[str] | tuple[str, ...]] = None,
    ) -> Dict[str, Any]:
        """Actualiza únicamente el snapshot de reglas de un proyecto existente.

        No reconstruye la escena ni toca los assets. Se usa desde el flujo de
        integración cuando el usuario configura reglas después de haber guardado
        el proyecto.
        """
        path = self._normalize_project_path(project_path, require_exists=True)
        data = self.load(path)

        if not isinstance(rules, dict):
            raise ProjectRepositoryError("Las reglas del proyecto deben ser un diccionario.")

        data = deepcopy(data)
        data["rules"] = deepcopy(rules)

        if required_rules is not None:
            normalized = sorted({str(x).strip() for x in required_rules if str(x).strip()})
            data["required_rules"] = normalized

        self._atomic_write_json(path, data)
        return data

    def assets_dir_for(self, project_path: str | os.PathLike, *, create: bool = False) -> Path:
        path = self._normalize_project_path(project_path)
        assets = path.parent / f"{path.stem}{self.ASSETS_SUFFIX}"
        if create:
            assets.mkdir(parents=True, exist_ok=True)
        return assets

    def resolve_background_path(
        self,
        project_path: str | os.PathLike,
        project_data: Dict[str, Any],
    ) -> Optional[Path]:
        path = self._normalize_project_path(project_path)
        raw = project_data.get("background_image") if isinstance(project_data, dict) else None
        if not raw:
            return None

        candidate = Path(str(raw)).expanduser()
        if not candidate.is_absolute():
            candidate = path.parent / candidate

        try:
            candidate = candidate.resolve()
        except OSError:
            candidate = candidate.absolute()

        return candidate if candidate.is_file() else None

    @staticmethod
    def project_base_dir(project_path: str | os.PathLike) -> str:
        return str(Path(project_path).expanduser().resolve().parent)

    def _normalize_project_path(
        self,
        project_path: str | os.PathLike,
        *,
        require_exists: bool = False,
    ) -> Path:
        if not project_path:
            raise ProjectRepositoryError("No se indicó una ruta de proyecto.")

        path = Path(project_path).expanduser()
        if path.suffix.lower() != ".json":
            path = path.with_suffix(".json")

        try:
            path = path.resolve()
        except OSError:
            path = path.absolute()

        if require_exists and not path.is_file():
            raise ProjectRepositoryError(f"No existe el proyecto: {path}")
        return path

    @staticmethod
    def _atomic_write_json(path: Path, data: Dict[str, Any]) -> None:
        tmp_path = path.with_name(path.name + ".tmp")
        try:
            with tmp_path.open("w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=4, ensure_ascii=False)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, path)
        except (OSError, TypeError, ValueError) as exc:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass
            raise ProjectRepositoryError(f"No se pudo guardar el proyecto: {exc}") from exc
