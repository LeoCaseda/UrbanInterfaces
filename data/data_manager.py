
import json
import os



# Subimos un nivel desde 'core' y entramos a 'data'
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, 'data')
FACTORES_FILE = os.path.join(DATA_DIR, 'factores_data.json')

CATEGORY_ORDER = ["Fisicos", "Sociales", "Simbolicos", "Compuestos"]

# Lista por defecto (por si el archivo no existe o se borra)
DEFAULT_FACTORS_DATA = [
    # FISICOS
    {"id": 1, "nombre": "TRAZADO", "categoria": "Fisicos"},
    {"id": 2, "nombre": "PARCELARIO", "categoria": "Fisicos"},
    {"id": 3, "nombre": "DENSIDAD EDILICIA", "categoria": "Fisicos"},
    {"id": 4, "nombre": "TIPOLOGÍA EDILICIA", "categoria": "Fisicos"},
    {"id": 5, "nombre": "AREAS ESPECIALES", "categoria": "Fisicos"},
    {"id": 6, "nombre": "INFRAEST. URBANA PROD.", "categoria": "Fisicos"},
    {"id": 7, "nombre": "VERDE URBANO", "categoria": "Fisicos"},
    {"id": 8, "nombre": "CORREDORES VERDES", "categoria": "Fisicos"},
    {"id": 9, "nombre": "ESPACIOS VERDES", "categoria": "Fisicos"},
    {"id": 10, "nombre": "INFRAESTRUCTURA DE", "categoria": "Fisicos"},
    {"id": 11, "nombre": "SERVICIOS", "categoria": "Fisicos"},
    {"id": 12, "nombre": "ESPACIO PÚBLICO", "categoria": "Fisicos"},
    {"id": 13, "nombre": "MEDIO NATURAL", "categoria": "Fisicos"},
    {"id": 14, "nombre": "SERVICIOS URBANOS", "categoria": "Fisicos"},
    {"id": 15, "nombre": "FLUJO VEHICULAR", "categoria": "Fisicos"},
    {"id": 16, "nombre": "NORMATIVA", "categoria": "Fisicos"},
    {"id": 17, "nombre": "ARTE URBANO", "categoria": "Fisicos"},
    # SOCIALES
    {"id": 18, "nombre": "POBLACION/DENSIDAD", "categoria": "Sociales"},
    {"id": 19, "nombre": "POBLACION/NSE", "categoria": "Sociales"},
    {"id": 20, "nombre": "APOB/AMBIENTE SOCIAL", "categoria": "Sociales"},
    {"id": 21, "nombre": "ACTIV. EN EL ESPACIO PUB.", "categoria": "Sociales"},
    {"id": 22, "nombre": "EQUIPAMIENTO", "categoria": "Sociales"},
    {"id": 23, "nombre": "COMERCIO", "categoria": "Sociales"},
    {"id": 24, "nombre": "USO DEL SUELO", "categoria": "Sociales"},
    {"id": 25, "nombre": "FLUJO PEATONAL", "categoria": "Sociales"},
    {"id": 26, "nombre": "FLUJO PEATONAL ESTAC.", "categoria": "Sociales"},
    # SIMBOLICOS
    {"id": 27, "nombre": "SIMBOLISMO ESPACIO PÚB.", "categoria": "Simbolicos"},
    {"id": 28, "nombre": "SIMBOLISMO ACTIVIDADES", "categoria": "Simbolicos"},
    {"id": 29, "nombre": "SIMBOLISMO EDIFICIOS", "categoria": "Simbolicos"},
    # COMPUESTOS
    {"id": 30, "nombre": "CONFORT AMBIENTAL", "categoria": "Compuestos"},
    {"id": 31, "nombre": "ACCESIBILIDAD", "categoria": "Compuestos"},
    {"id": 32, "nombre": "VALOR DEL SUELO", "categoria": "Compuestos"},
]

def get_default_factors_dict():
    """
    Retorna un diccionario {id: 'Categoria'} con los datos por defecto.
    Útil para inicializar archivos nuevos.
    """
    return {f["id"]: f["categoria"] for f in DEFAULT_FACTORS_DATA}

def get_default_factors_strings():
    """
    Retorna la lista de strings ["1 - TRAZADO", ...] por defecto.
    """
    return [f"{f['id']} - {f['nombre']}" for f in DEFAULT_FACTORS_DATA]
