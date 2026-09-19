from __future__ import annotations

from pathlib import Path


def package_root() -> Path:
    """Raíz del paquete ``urban_interfaces``."""
    return Path(__file__).resolve().parents[1]


def project_root() -> Path:
    """Raíz del proyecto fuente (donde viven main.py y projects/)."""
    return package_root().parent


def resources_dir() -> Path:
    return package_root() / "resources"


def resource_path(*parts: str) -> Path:
    return resources_dir().joinpath(*parts)


def data_dir() -> Path:
    return resources_dir() / "data"


def rules_dir(create: bool = True) -> Path:
    path = resources_dir() / "rules"
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def projects_dir(create: bool = True) -> Path:
    path = project_root() / "projects"
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def legacy_images_dir(create: bool = True) -> Path:
    """Compatibilidad temporal con la persistencia previa a 3.5.

    En 3.5 se sustituirá por recursos propios de cada proyecto.
    """
    path = project_root() / "imagenes"
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path
