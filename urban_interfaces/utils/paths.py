from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    """Indica si la aplicación se ejecuta empaquetada/compilada."""
    # PyInstaller define ``sys.frozen``. Nuitka expone ``__compiled__`` en los
    # módulos compilados. Soportamos ambos para no acoplar las rutas a una sola
    # herramienta de distribución.
    return bool(getattr(sys, "frozen", False) or "__compiled__" in globals())


def package_root() -> Path:
    """
    Raíz del paquete ``urban_interfaces``.

    En desarrollo apunta a:
        <proyecto>/urban_interfaces

    En builds empaquetadas/compiladas apunta a la ubicación del paquete o a la
    carpeta temporal de recursos utilizada por la herramienta de distribución.
    """
    return Path(__file__).resolve().parents[1]


def project_root() -> Path:
    """
    Raíz operativa de la aplicación.

    - En desarrollo: carpeta padre del paquete ``urban_interfaces``.
    - En Nuitka standalone/onefile: carpeta que contiene el ejecutable
      distribuido ORIGINAL, no la carpeta de extracción interna del onefile.
    - En PyInstaller: carpeta que contiene el ejecutable distribuido.

    Es importante distinguir el ejecutable original de la carpeta temporal o
    de caché utilizada por Nuitka onefile. Los datos modificables del usuario
    (``projects/``, ``rules/``, ``imagenes/`` y un ``license.json`` externo)
    deben quedar al lado del .exe que recibió el usuario.
    """
    # Nuitka >= 2.0 expone ``__compiled__.containing_dir`` precisamente para
    # localizar la carpeta del binario distribuido tanto en standalone como
    # en onefile. A diferencia de ``__file__``/``sys.executable`` en onefile,
    # no apunta a la carpeta interna donde el bootstrap desempaqueta recursos.
    try:
        compiled = globals().get("__compiled__")
        containing_dir = getattr(compiled, "containing_dir", None)
        if containing_dir:
            return Path(containing_dir).resolve()
    except Exception:
        pass

    # PyInstaller y otros empaquetadores compatibles.
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent

    return package_root().parent


def resources_dir() -> Path:
    """
    Recursos internos de la aplicación.

    Permanecen asociados al paquete. En una build standalone/onefile deben
    incluirse mediante la configuración de la herramienta de compilación.
    """
    return package_root() / "resources"


def resource_path(*parts: str) -> Path:
    return resources_dir().joinpath(*parts)


def data_dir() -> Path:
    return resources_dir() / "data"


def calculators_dir() -> Path:
    """Recursos HTML de las calculadoras entregadas por Zárate."""
    return resources_dir() / "calculators"


def calculators_index_path() -> Path:
    """Menú integrador local de las calculadoras del modelo."""
    return calculators_dir() / "index.html"


def bundled_rules_dir() -> Path:
    """
    Reglas de ejemplo o plantillas distribuidas con la aplicación.

    Esta carpeta pertenece a ``resources`` y, por lo tanto, debe tratarse como
    contenido interno/de solo lectura en una build compilada. No se usa como
    destino para archivos creados por el usuario.
    """
    return resources_dir() / "rules"


def rules_dir(create: bool = True) -> Path:
    """
    Carpeta de bibliotecas de reglas creadas o guardadas por el usuario.

    Desarrollo:
        <proyecto>/rules

    Ejecutable:
        <carpeta del ejecutable>/rules

    Se mantiene separada de ``resources/rules`` para no mezclar datos
    modificables del usuario con recursos internos de la aplicación.
    """
    path = project_root() / "rules"
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def projects_dir(create: bool = True) -> Path:
    """
    Carpeta de proyectos del usuario.

    Desarrollo:
        <proyecto>/projects

    Ejecutable:
        <carpeta del ejecutable>/projects
    """
    path = project_root() / "projects"
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def legacy_images_dir(create: bool = True) -> Path:
    """
    Compatibilidad temporal con la persistencia previa a 3.5.

    En una build ejecutable también se mantiene fuera de los recursos internos
    para no mezclar datos del usuario con dependencias compiladas.
    """
    path = project_root() / "imagenes"
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path
