from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    """Indica si la aplicación está ejecutándose empaquetada con PyInstaller."""
    return bool(getattr(sys, "frozen", False))


def package_root() -> Path:
    """
    Raíz del paquete ``urban_interfaces``.

    En desarrollo apunta a:
        <proyecto>/urban_interfaces

    En una build PyInstaller --onedir apunta al paquete incluido dentro de
    ``_internal``. Esto es correcto para recursos internos de la aplicación.
    """
    return Path(__file__).resolve().parents[1]


def project_root() -> Path:
    """
    Raíz operativa de la aplicación.

    - En desarrollo: carpeta donde viven ``main.py`` y ``projects/``.
    - En PyInstaller: carpeta donde está ``UrbanLab.exe``.

    De esta manera, los datos creados por el usuario no terminan dentro de
    ``_internal``.
    """
    if is_frozen():
        return Path(sys.executable).resolve().parent

    return package_root().parent


def resources_dir() -> Path:
    """
    Recursos internos de la aplicación.

    Se mantienen asociados al paquete ``urban_interfaces``; en una build
    PyInstaller pueden vivir dentro de ``_internal``.
    """
    return package_root() / "resources"


def resource_path(*parts: str) -> Path:
    return resources_dir().joinpath(*parts)


def data_dir() -> Path:
    return resources_dir() / "data"


def rules_dir(create: bool = True) -> Path:
    """
    Reglas base/internas distribuidas con la aplicación.

    Se conservan dentro de resources porque forman parte del contenido
    empaquetado. Los proyectos guardan su snapshot de reglas en su propio JSON.
    """
    path = resources_dir() / "rules"
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def projects_dir(create: bool = True) -> Path:
    """
    Carpeta de proyectos del usuario.

    Desarrollo:
        <proyecto>/projects

    Ejecutable:
        <carpeta de UrbanLab.exe>/projects
    """
    path = project_root() / "projects"
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def legacy_images_dir(create: bool = True) -> Path:
    """
    Compatibilidad temporal con la persistencia previa a 3.5.

    En una build ejecutable también se mantiene fuera de ``_internal`` para
    evitar guardar datos del usuario entre las dependencias de PyInstaller.
    """
    path = project_root() / "imagenes"
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path
