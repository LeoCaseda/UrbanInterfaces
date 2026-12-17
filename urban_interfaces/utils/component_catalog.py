from __future__ import annotations

import json
from copy import deepcopy

from .paths import resource_path

CATEGORY_ORDER = ['Fisicos', 'Sociales', 'Simbolicos', 'Compuestos']
DEFAULT_FACTORS_DATA = [{'id': 1, 'nombre': 'TRAZADO', 'categoria': 'Fisicos'}, {'id': 2, 'nombre': 'PARCELARIO', 'categoria': 'Fisicos'}, {'id': 3, 'nombre': 'DENSIDAD EDILICIA', 'categoria': 'Fisicos'}, {'id': 4, 'nombre': 'TIPOLOGÍA EDILICIA', 'categoria': 'Fisicos'}, {'id': 5, 'nombre': 'AREAS ESPECIALES', 'categoria': 'Fisicos'}, {'id': 6, 'nombre': 'INFRAEST. URBANA PROD.', 'categoria': 'Fisicos'}, {'id': 7, 'nombre': 'VERDE URBANO', 'categoria': 'Fisicos'}, {'id': 8, 'nombre': 'CORREDORES VERDES', 'categoria': 'Fisicos'}, {'id': 9, 'nombre': 'ESPACIOS VERDES', 'categoria': 'Fisicos'}, {'id': 10, 'nombre': 'INFRAESTRUCTURA DE SERVICIOS', 'categoria': 'Fisicos'}, {'id': 11, 'nombre': 'SERVICIOS', 'categoria': 'Fisicos'}, {'id': 12, 'nombre': 'ESPACIO PÚBLICO', 'categoria': 'Fisicos'}, {'id': 13, 'nombre': 'MEDIO NATURAL', 'categoria': 'Fisicos'}, {'id': 14, 'nombre': 'SERVICIOS URBANOS', 'categoria': 'Fisicos'}, {'id': 15, 'nombre': 'FLUJO VEHICULAR', 'categoria': 'Fisicos'}, {'id': 16, 'nombre': 'NORMATIVA', 'categoria': 'Fisicos'}, {'id': 17, 'nombre': 'ARTE URBANO', 'categoria': 'Fisicos'}, {'id': 18, 'nombre': 'POBLACION/DENSIDAD', 'categoria': 'Sociales'}, {'id': 19, 'nombre': 'POBLACION/NSE', 'categoria': 'Sociales'}, {'id': 20, 'nombre': 'APOB/AMBIENTE SOCIAL', 'categoria': 'Sociales'}, {'id': 21, 'nombre': 'ACTIV. EN EL ESPACIO PUB.', 'categoria': 'Sociales'}, {'id': 22, 'nombre': 'EQUIPAMIENTO', 'categoria': 'Sociales'}, {'id': 23, 'nombre': 'COMERCIO', 'categoria': 'Sociales'}, {'id': 24, 'nombre': 'USO DEL SUELO', 'categoria': 'Sociales'}, {'id': 25, 'nombre': 'FLUJO PEATONAL', 'categoria': 'Sociales'}, {'id': 26, 'nombre': 'FLUJO PEATONAL ESTAC.', 'categoria': 'Sociales'}, {'id': 27, 'nombre': 'SIMBOLISMO ESPACIO PÚB.', 'categoria': 'Simbolicos'}, {'id': 28, 'nombre': 'SIMBOLISMO ACTIVIDADES', 'categoria': 'Simbolicos'}, {'id': 29, 'nombre': 'SIMBOLISMO EDIFICIOS', 'categoria': 'Simbolicos'}, {'id': 30, 'nombre': 'CONFORT AMBIENTAL', 'categoria': 'Compuestos'}, {'id': 31, 'nombre': 'ACCESIBILIDAD', 'categoria': 'Compuestos'}, {'id': 32, 'nombre': 'VALOR DEL SUELO', 'categoria': 'Compuestos'}]

FACTORES_FILE = resource_path("data", "factores_data.json")


def load_factores():
    """Carga el catálogo fijo de componentes.

    Si el recurso no existe o es inválido, devuelve una copia del catálogo
    embebido para mantener disponible la aplicación.
    """
    try:
        if FACTORES_FILE.exists():
            with FACTORES_FILE.open("r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                data = data.get("factores", [])
            if isinstance(data, list) and data:
                return data
    except (OSError, json.JSONDecodeError, TypeError):
        pass
    return deepcopy(DEFAULT_FACTORS_DATA)


def get_default_factors_dict():
    """Retorna ``{id: categoria}`` para los 32 componentes fijos."""
    return {int(f["id"]): f["categoria"] for f in load_factores()}


def get_default_factors_strings():
    """Retorna ``["1 - TRAZADO", ...]`` para el catálogo fijo."""
    return [f"{f['id']} - {f['nombre']}" for f in load_factores()]
