from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional

PROP_KEYS = ("masa_critica", "orden", "calidad", "entropia", "diversidad")
TREND_KEYS = ("masa_critica", "diversidad", "orden", "entropia", "calidad")

DEFAULT_VALORACION_MAP = {
    "Alta": 0.9,
    "Media": 0.5,
    "Baja": 0.2,
}


def _default_props() -> Dict[str, float]:
    return {key: 0.0 for key in PROP_KEYS}


def _normalize_props(raw) -> Dict[str, float]:
    source = raw if isinstance(raw, dict) else {}
    normalized = _default_props()
    for key in PROP_KEYS:
        try:
            normalized[key] = float(source.get(key, 0.0))
        except (TypeError, ValueError):
            normalized[key] = 0.0
    return normalized


def _default_trends() -> list[int]:
    return [0, 0, 0, 0, 0]


def _normalize_trends(raw) -> list[int]:
    if isinstance(raw, dict):
        values = [raw.get(key, 0) for key in TREND_KEYS]
    elif isinstance(raw, (list, tuple)):
        values = list(raw[:5])
    else:
        values = []

    out = _default_trends()
    for i, value in enumerate(values[:5]):
        try:
            out[i] = int(value)
        except (TypeError, ValueError):
            out[i] = 0
    return out


@dataclass
class FactorModel:
    factor_id: int

    # --- Metadata del factor ---
    tipo_factor: str = "Fisicos"
    componente: str = ""
    nombre: str = ""
    tipo_rol: str = "Gestor"
    permeabilidad: str = "Cerrado"
    valoracion_social: str = "Media"
    coef_valoracion: float = 0.0
    evaluacion_social: float = 0.0

    # --- Dinámica ---
    prev_props: Dict[str, float] = field(default_factory=_default_props)
    props: Dict[str, float] = field(default_factory=_default_props)
    coef_crecimiento: float = 1.0
    coef_mantenimiento: float = 1.0
    init_mode: str = "auto"
    init_trends: list[int] = field(default_factory=_default_trends)
    trends: list[int] = field(default_factory=_default_trends)
    alive: bool = True
    I_raw: float = 0.0
    death_iter: Optional[int] = None

    def __post_init__(self):
        self.factor_id = int(self.factor_id)

        self.props = _normalize_props(self.props)
        # Si no existe un estado previo explícito, usar el estado actual como
        # referencia inicial. Evita modelos parcialmente inicializados.
        if self.prev_props is None:
            self.prev_props = dict(self.props)
        else:
            self.prev_props = _normalize_props(self.prev_props)

        self.init_trends = _normalize_trends(self.init_trends)
        if self.trends is None:
            self.trends = list(self.init_trends)
        else:
            self.trends = _normalize_trends(self.trends)

        try:
            self.coef_crecimiento = float(self.coef_crecimiento)
        except (TypeError, ValueError):
            self.coef_crecimiento = 1.0

        try:
            self.coef_mantenimiento = float(self.coef_mantenimiento)
        except (TypeError, ValueError):
            self.coef_mantenimiento = 1.0

        self.init_mode = str(self.init_mode or "auto")
        self.alive = bool(self.alive)

        # Normalizar valoración social y mantener su coeficiente derivado.
        self.set_valoracion_social(self.valoracion_social)

    def set_valoracion_social(self, valor: str, mapping: Optional[dict] = None, default: float = 0.5) -> None:
        mapping = mapping or DEFAULT_VALORACION_MAP
        vs = (valor or "").strip()
        self.valoracion_social = vs if vs else "Media"
        self.coef_valoracion = float(mapping.get(self.valoracion_social, default))

    def compute_intelligence(self) -> float:
        vals = [float(self.props.get(k, 0.0)) for k in PROP_KEYS]
        self.I_raw = sum(vals) / len(vals)
        self.evaluacion_social = round(float(self.coef_valoracion * self.I_raw), 1)
        return self.I_raw
