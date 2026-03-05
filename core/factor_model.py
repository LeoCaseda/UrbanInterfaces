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
    tipo_factor: str = "Fisico"          # Fisicos/Sociales/Simbolicos/Compuestos
    componente: str = ""                  # uno de los 32
    nombre: str = ""                      # lo ingresa el usuario
    tipo_rol: str = "Gestor"              # Gestor/Transmisor/Productor
    permeabilidad: str = "Cerrado"        # Abierto/Cerrado
    valoracion_social: str = "Media"      # Alta/Media/Baja
    coef_valoracion: float = 0.0          # 0.9/0.5/0.2 (derivado)
    evaluacion_social: float = 0.0        # Valoracion calculado a partir del coef_valoracion

    # --- Dinámica ---
    prev_props: Dict[str, float] = None
    props: Dict[str, float] = None
    coef_crecimiento: float = 1.0
    coef_mantenimiento: float = 1.0
    init_mode: str = "auto"
    init_trends: list[int] = None
    trends: list[int] = None
    alive: bool = True
    I_raw: float = 0.0
    death_iter: Optional[int] = None

    def __post_init__(self):
        # normalizar string y mapear
        vs = (self.valoracion_social or "Media").strip()
        self.valoracion_social = vs
        self.coef_valoracion = float(DEFAULT_VALORACION_MAP.get(vs, 0.5))

    def set_valoracion_social(self, valor: str, mapping: Optional[dict] = None, default: float = 0.5) -> None:
        mapping = mapping or DEFAULT_VALORACION_MAP
        vs = (valor or "").strip()
        self.valoracion_social = vs if vs else "Media"
        self.coef_valoracion = float(mapping.get(self.valoracion_social, default))

    def compute_intelligence(self) -> float:
        vals = [float(self.props[k]) for k in PROP_KEYS]
        self.I_raw = sum(vals) / len(vals)
        self.evaluacion_social = round(float(self.coef_valoracion * self.I_raw),1)
        return self.I_raw
    

