from dataclasses import dataclass, field
from typing import Dict, Optional
import unicodedata

PROP_KEYS = ("masa_critica", "orden", "calidad", "entropia", "diversidad")

MODEL_VALUE_MIN = 1.0
MODEL_VALUE_MAX = 7.0
COEFFICIENT_MIN = 0.0
COEFFICIENT_MAX = 2.0
TREND_THRESHOLD = 0.1

ROLE_WEIGHT_MAP = {
    "gestor": 3.0,
    "productor": 2.0,
    "transmisor": 1.0,
}

PERMEABILITY_WEIGHT_MAP = {
    "abierto": 1.0,
    "cerrado": 0.5,
}

REACTIVITY_BETA_MAP = {
    "social": 0.8,
    "sociales": 0.8,
    "compuesto": 0.5,
    "compuestos": 0.5,
    "fisico": 0.3,
    "fisicos": 0.3,
    "simbolico": 0.1,
    "simbolicos": 0.1,
}


def _normalize_label(value) -> str:
    text = str(value or "").strip().lower()
    text = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def role_weight(value_or_model) -> float:
    value = getattr(value_or_model, "tipo_rol", value_or_model)
    return float(ROLE_WEIGHT_MAP.get(_normalize_label(value), 1.0))


def permeability_weight(value_or_model) -> float:
    value = getattr(value_or_model, "permeabilidad", value_or_model)
    return float(PERMEABILITY_WEIGHT_MAP.get(_normalize_label(value), 0.5))


def reactivity_beta(value_or_model) -> float:
    value = getattr(value_or_model, "tipo_factor", value_or_model)
    return float(REACTIVITY_BETA_MAP.get(_normalize_label(value), 0.5))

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
    

