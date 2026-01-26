
import json
from typing import Any, Dict
from pathlib import Path
import os



# Subimos un nivel desde 'core' y entramos a 'data'
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, 'data')
FACTORES_FILE = os.path.join(DATA_DIR, 'factores.json')

# Lista por defecto (por si el archivo no existe o se borra)
DEFAULT_FACTORES = [
    "1 - TRAZADO", "2 - PARCELARIO", "3 - DENSIDAD EDILICIA", 
    "4 - TIPOLOGÍA EDILICIA", "5 - AREAS ESPECIALES", 
    "6 - INFRAEST. URBANA PROD.", "7 - VERDE URBANO", 
    "8 - CORREDORES VERDES", "9 - ESPACIOS VERDES", 
    "10 - INFRAESTRUCTURA DE", "11 - SERVICIOS", 
    "12 - ESPACIO PÚBLICO", "13 - MEDIO NATURAL", 
    "14 - SERVICIOS URBANOS", "15 - FLUJO VEHICULAR", 
    "16 - NORMATIVA", "17 - ARTE URBANO", 
    "18 - POBLACION/DENSIDAD", "19 - POBLACION/NSE", 
    "20 - APOB/AMBIENTE SOCIAL", "21 - ACTIV. EN EL ESPACIO PUB.", 
    "22 - EQUIPAMIENTO", "23 - COMERCIO", "24 - USO DEL SUELO", 
    "25 - FLUJO PEATONAL", "26 - FLUJO PEATONAL ESTAC.", 
    "27 - SIMBOLISMO ESPACIO PÚB.", "28 - SIMBOLISMO ACTIVIDADES", 
    "29 - SIMBOLISMO EDIFICIOS", "30 - CONFORT AMBIENTAL", 
    "31 - ACCESIBILIDAD", "32 - VALOR DEL SUELO"
]

def ensure_data_dir():
    """Asegura que la carpeta 'data' exista."""
    if not os.path.exists(DATA_DIR):
        os.makedirs(DATA_DIR)

def save_rules_file(filepath, data):
    """
    Guarda el proyecto de reglas completo (factores + matriz) en un JSON.
    data es un diccionario: {"factores": [...], "matriz": {...}}
    """
    try:
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
        return True
    except Exception as e:
        print(f"Error al guardar reglas: {e}")
        return False

def load_rules_file(filepath):
    """
    Carga un archivo de reglas JSON.
    Retorna el diccionario de datos o None si falla.
    """
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"Error al cargar reglas: {e}")
        return None
    
def save_factores(lista_factores):
    """Guarda la lista de factores en el JSON."""
    ensure_data_dir()
    try:
        with open(FACTORES_FILE, 'w', encoding='utf-8') as f:
            json.dump(lista_factores, f, indent=4, ensure_ascii=False)
    except Exception as e:
        print(f"Error al guardar factores: {e}")

def load_factores():
    """
    Carga la lista de factores desde el JSON.
    Si no existe, devuelve la lista por defecto y crea el archivo.
    """
    ensure_data_dir()
    
    if not os.path.exists(FACTORES_FILE):
        save_factores(DEFAULT_FACTORES)
        return list(DEFAULT_FACTORES)
    
    try:
        with open(FACTORES_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
            # Verificación básica de que sea una lista
            if isinstance(data, list):
                return data
            return list(DEFAULT_FACTORES)
    except Exception as e:
        print(f"Error al cargar factores: {e}")
        return list(DEFAULT_FACTORES)

def save_project(data: Dict[str, Any], path: str) -> None:
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

def load_project(path: str) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))
