from dataclasses import dataclass, field
from typing import Dict, Optional

PROP_KEYS = ("masa_critica", "orden", "calidad", "entropia", "diversidad")
# core/config.py deberiamos inventar algo asi
DEFAULT_VALORACION_MAP = {
    "Alta": 0.9,
    "Media": 0.5,
    "Baja": 0.2,
}

@dataclass
class FactorModel:
    factor_id: int

    # --- Metadata del factor ---
    tipo_factor: str = "Fisicos"          # Fisicos/Sociales/Simbolicos/Compuestos
    componente: str = ""                  # uno de los 32
    nombre: str = ""                      # lo ingresa el usuario
    tipo_rol: str = "Gestor"              # Gestor/Transmisor/Productor
    permeabilidad: str = "Cerrado"        # Abierto/Cerrado
    valoracion_social: str = "Media"      # Alta/Media/Baja
    coef_valoracion: float = DEFAULT_VALORACION_MAP[valoracion_social]    # 0.9/0.5/0.2 (derivado)

    # --- Dinámica ---
    prev_props: Dict[str, float] = None
    props: Dict[str, float] = None
    coef_crecimiento: float = 1.0
    coef_mantenimiento: float = 1.0
    init_mode: str = "auto"
    init_trends: Optional[Dict[str, int]] = None
    alive: bool = True
    I_raw: float = 0.0
    death_iter: Optional[int] = None

    def compute_intelligence(self) -> float:
        vals = [float(self.props[k]) for k in PROP_KEYS]
        self.I_raw = sum(vals) / len(vals)
        return self.I_raw
    

