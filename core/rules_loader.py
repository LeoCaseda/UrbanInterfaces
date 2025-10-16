
from typing import Any, Dict

def load_rules() -> Dict[str, Any]:
    """Carga las reglas del sistema.
    En esta versión de ejemplo, devolvemos un diccionario simulando reglas.
    Reemplaza esta función para leer desde JSON/DB/archivo según tu necesidad.
    """
    return {
        "version": "1.0",
        "threshold": 4.0,
        "factors_labels": ["MC", "DI", "OR", "CA", "EN"]
    }
