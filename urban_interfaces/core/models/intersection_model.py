from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .factor_model import FactorModel, PROP_KEYS, MODEL_VALUE_MIN, role_weight


def zero_props_dict() -> Dict[str, float]:
    """
    Devuelve un estado mínimo válido para las propiedades del modelo.
    """
    return {k: MODEL_VALUE_MIN for k in PROP_KEYS}


def coerce_props_dict(raw=None, default: float = 0.0) -> Dict[str, float]:
    """
    Normaliza un diccionario de propiedades para asegurar que siempre
    existan todas las claves de PROP_KEYS.
    """
    raw = raw if isinstance(raw, dict) else {}

    out = {}

    for k in PROP_KEYS:
        try:
            out[k] = float(raw.get(k, default))
        except Exception:
            out[k] = float(default)

    return out


def weighted_parent_props(parent_models: List[FactorModel]) -> Dict[str, float]:
    """
    Calcula las propiedades iniciales de una interfase mediante el promedio
    ponderado por rol definido en la especificación matemática v1.1.

    Gestor = 3, Productor = 2, Transmisor = 1.
    """
    if not parent_models:
        return zero_props_dict()

    totals = {k: 0.0 for k in PROP_KEYS}
    total_weight = 0.0

    for model in parent_models:
        raw_props = None

        if isinstance(getattr(model, "props", None), dict):
            raw_props = model.props
        elif isinstance(getattr(model, "prev_props", None), dict):
            raw_props = model.prev_props

        props = coerce_props_dict(raw_props, default=MODEL_VALUE_MIN)
        weight = role_weight(model)

        for k in PROP_KEYS:
            totals[k] += float(props.get(k, MODEL_VALUE_MIN)) * weight

        total_weight += weight

    if total_weight <= 0.0:
        return zero_props_dict()

    return {k: totals[k] / total_weight for k in PROP_KEYS}


# Alias conservado por compatibilidad con código previo.
def average_parent_props(parent_models: List[FactorModel]) -> Dict[str, float]:
    return weighted_parent_props(parent_models)


def component_index_from_string(component_str: str) -> Optional[int]:
    """
    Extrae el índice numérico de un componente con formato:
        '1 - TRAZADO'
        '12 - ESPACIO PÚBLICO'

    No se guarda dentro de IntersectionModel.
    Solo se calcula cuando hace falta.
    """
    if not component_str:
        return None

    try:
        left = str(component_str).split("-", 1)[0].strip()
        return int(left)
    except Exception:
        return None


@dataclass(frozen=True)
class IntersectionKey:
    """
    Clave estable de intersección.

    La misma combinación de factores padres genera siempre el mismo ID,
    sin importar el orden en que se hayan dibujado o procesado.
    """
    parent_ids: Tuple[int, ...]

    @staticmethod
    def from_ids(ids: Iterable[int]) -> "IntersectionKey":
        return IntersectionKey(
            tuple(sorted(int(x) for x in ids))
        )

    @property
    def intersection_id(self) -> str:
        return "I:" + "-".join(str(i) for i in self.parent_ids)


@dataclass
class IntersectionModel:
    """
    Modelo lógico de una interfase/intersección.

    Guarda solo información propia de la intersección:

    - identidad estable;
    - IDs de factores padres;
    - orden;
    - área;
    - coeficiente de valoración;
    - propiedades dinámicas;
    - tendencias;
    - iteración.

    No guarda nombres ni componentes de factores padres, porque esos datos
    se obtienen dinámicamente desde FactorRegistry.
    """

    key: IntersectionKey

    order: int
    exclusive: bool
    area: float = 0.0

    coef_valoracion: float = 0.0

    props: Dict[str, float] = None
    prev_props: Dict[str, float] = None

    # Opción A:
    # La intersección no hereda tendencias de los padres.
    # Arranca neutral y la simulación decide cómo evoluciona.
    trends: List[int] = None

    iteration: int = 0

    @property
    def intersection_id(self) -> str:
        return self.key.intersection_id

    @property
    def parent_ids(self) -> Tuple[int, ...]:
        return self.key.parent_ids

    @property
    def name(self) -> str:
        """
        Propiedad de compatibilidad.

        Devuelve un nombre básico sin consultar FactorRegistry.
        Para mostrar nombres reales actualizados, usar:
            display_name(factor_registry)
        """
        return self.display_name(factor_registry=None)

    def __post_init__(self):
        self.order = int(self.order)
        self.exclusive = bool(self.exclusive)
        self.area = float(self.area or 0.0)
        self.coef_valoracion = float(self.coef_valoracion or 0.0)
        self.iteration = int(self.iteration or 0)

        self.props = coerce_props_dict(self.props, default=MODEL_VALUE_MIN)
        self.prev_props = coerce_props_dict(
            self.prev_props if self.prev_props is not None else self.props,
            default=MODEL_VALUE_MIN
        )

        if not isinstance(self.trends, list) or len(self.trends) != 5:
            self.trends = [0, 0, 0, 0, 0]

    @staticmethod
    def build(
        parent_models: List[FactorModel],
        *,
        exclusive: bool,
        order: int,
        area: float = 0.0,
        iteration: int = 0,
    ) -> "IntersectionModel":
        """
        Construye una intersección a partir de sus factores padres.
        """
        if len(parent_models) < 2:
            raise ValueError(
                "IntersectionModel.build requiere al menos 2 parent_models."
            )

        parent_models = sorted(
            parent_models,
            key=lambda m: int(m.factor_id)
        )

        parent_ids = tuple(int(m.factor_id) for m in parent_models)
        key = IntersectionKey.from_ids(parent_ids)

        coefs = [
            float(getattr(m, "coef_valoracion", 0.0))
            for m in parent_models
        ]

        coef_val = sum(coefs) / len(coefs) if coefs else 0.0

        initial_props = weighted_parent_props(parent_models)

        return IntersectionModel(
            key=key,
            order=int(order),
            exclusive=bool(exclusive),
            area=float(area or 0.0),
            coef_valoracion=float(coef_val),
            props=dict(initial_props),
            prev_props=dict(initial_props),
            trends=[0, 0, 0, 0, 0],
            iteration=int(iteration or 0),
        )

    def _parent_models_from_registry(self, factor_registry) -> List[FactorModel]:
        """
        Obtiene los FactorModel padres desde FactorRegistry.

        No guarda esos datos en la intersección.
        Solo los consulta cuando hace falta mostrar información.
        """
        if factor_registry is None:
            return []

        models = []

        for fid in self.parent_ids:
            try:
                model = factor_registry.get(int(fid))

                if model is not None:
                    models.append(model)

            except Exception:
                pass

        models = sorted(
            models,
            key=lambda m: int(m.factor_id)
        )

        return models

    def display_name(self, factor_registry=None) -> str:
        """
        Nombre visible de la intersección.

        Si recibe FactorRegistry:
            usa nombres actuales de los factores.

        Si no recibe FactorRegistry:
            usa fallback por ID.
        """
        models = self._parent_models_from_registry(factor_registry)

        if models:
            names = [
                getattr(m, "nombre", "") or f"Factor {m.factor_id}"
                for m in models
            ]
        else:
            names = [
                f"Factor {fid}"
                for fid in self.parent_ids
            ]

        return " ∩ ".join(names)

    def component_label(self, factor_registry=None) -> str:
        """
        Componentes visibles de los factores padres.

        No se guardan en IntersectionModel.
        Se consultan dinámicamente desde FactorRegistry.
        """
        models = self._parent_models_from_registry(factor_registry)

        components = []

        for m in models:
            comp = str(getattr(m, "componente", "") or "").strip()

            if comp:
                components.append(comp)

        return " ∩ ".join(components)

    def component_indices(self, factor_registry=None) -> List[Optional[int]]:
        """
        Índices de componentes padres calculados dinámicamente.
        """
        models = self._parent_models_from_registry(factor_registry)

        indices = []

        for m in models:
            comp = str(getattr(m, "componente", "") or "")
            indices.append(component_index_from_string(comp))

        return indices

    def intelligence_raw(self) -> float:
        """
        Promedio simple de las propiedades principales.
        """
        props = coerce_props_dict(self.props, default=0.0)
        vals = [float(props[k]) for k in PROP_KEYS]

        if not vals:
            return 0.0

        return sum(vals) / len(vals)

    def social_evaluation(self) -> float:
        """
        Evaluación social aproximada de la intersección.
        """
        return round(
            float(self.coef_valoracion) * self.intelligence_raw(),
            2
        )

    def to_panel_dict(self, factor_registry=None) -> dict:
        """
        Devuelve datos listos para el panel lateral.

        Los nombres y componentes se resuelven dinámicamente desde FactorRegistry.
        """
        props = coerce_props_dict(self.props, default=0.0)

        componentes = self.component_label(factor_registry)

        if not componentes:
            componentes = f"Intersección de orden {self.order}"

        return {
            "tipo": "interseccion",
            "id": self.intersection_id,

            "nombre_factor": self.display_name(factor_registry),
            "tipo_factor": "Intersección",
            "componente": componentes,

            "masa_critica": float(props.get("masa_critica", 0.0)),
            "diversidad": float(props.get("diversidad", 0.0)),
            "orden": float(props.get("orden", 0.0)),
            "entropia": float(props.get("entropia", 0.0)),
            "calidad": float(props.get("calidad", 0.0)),

            "coef_valoracion": float(self.coef_valoracion),
            "evaluacion_social": self.social_evaluation(),

            "area": float(self.area),
            "order": int(self.order),
            "parent_ids": list(self.parent_ids),
            "parent_component_indices": self.component_indices(factor_registry),
            "iteration": int(self.iteration),
        }