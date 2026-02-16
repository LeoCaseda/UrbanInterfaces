from dataclasses import dataclass
from typing import Dict, Iterable, List, Tuple, Optional

from .factor_model import FactorModel, PROP_KEYS


def avg_numeric_dict(dicts: Iterable[Dict[str, float]]) -> Dict[str, float]:
    """Promedia únicamente valores numéricos por clave."""
    acc: Dict[str, float] = {}
    cnt: Dict[str, int] = {}

    for d in dicts:
        if not d:
            continue
        for k, v in d.items():
            if isinstance(v, (int, float)):
                acc[k] = acc.get(k, 0.0) + float(v)
                cnt[k] = cnt.get(k, 0) + 1

    return {k: (acc[k] / cnt[k]) for k in acc if cnt.get(k, 0) > 0}


@dataclass(frozen=True)
class IntersectionKey:
    """Clave estable (mismos padres => misma intersección)."""
    parent_ids: Tuple[int, ...]  # ordenados

    @staticmethod
    def from_ids(ids: Iterable[int]) -> "IntersectionKey":
        return IntersectionKey(tuple(sorted(int(x) for x in ids)))

    @property
    def intersection_id(self) -> str:
        # ID determinístico
        return "I:" + "-".join(str(i) for i in self.parent_ids)


@dataclass
class IntersectionModel:
    # identidad estable
    key: IntersectionKey

    # estructura
    order: int
    exclusive: bool
    name: str

    # geometría mínima
    area: float = 0.0

    # datos derivados del tick actual
    coef_valoracion: float = 0.0
    props: Dict[str, float] = None              # props agregadas (intersección)
    parents_props: List[Dict[str, float]] = None  # snapshot props de padres
    parent_names: List[str] = None
    iteration: Optional[int] = None

    @property
    def intersection_id(self) -> str:
        return self.key.intersection_id

    @staticmethod
    def build(
        parent_models: List[FactorModel],
        *,
        exclusive: bool,
        order: int,
        area: float = 0.0,
        iteration: Optional[int] = None,
    ) -> "IntersectionModel":
        if len(parent_models) < 2:
            raise ValueError("IntersectionModel.build requiere al menos 2 parent_models.")

        parent_ids = [int(m.factor_id) for m in parent_models]
        key = IntersectionKey.from_ids(parent_ids)

        parent_names = [(m.nombre or f"Factor {m.factor_id}") for m in parent_models]
        name = " ∩ ".join(parent_names)

        # coeficiente compuesto: promedio
        coefs = [float(m.coef_valoracion) for m in parent_models]
        coef_val = sum(coefs) / len(coefs) if coefs else 0.0

        # props compuestas: promedio por clave
        parents_props = [(m.prev_props or {}) for m in parent_models]
        props_avg = avg_numeric_dict(parents_props)

        # asegurar claves core
        for k in PROP_KEYS:
            props_avg.setdefault(k, 0.0)

        return IntersectionModel(
            key=key,
            order=int(order),
            exclusive=bool(exclusive),
            name=name,
            area=float(area or 0.0),
            coef_valoracion=float(coef_val),
            props=props_avg,
            parents_props=parents_props,
            parent_names=parent_names,
            iteration=iteration,
        )