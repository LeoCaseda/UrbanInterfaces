from dataclasses import dataclass
from typing import Dict, Iterable, Tuple

from .factor_model import FactorModel, PROP_KEYS


def zero_props_dict() -> Dict[str, float]:
    return {k: 0.0 for k in PROP_KEYS}


@dataclass(frozen=True)
class IntersectionKey:
    """Clave estable: mismos padres => misma intersección."""
    parent_ids: Tuple[int, ...]

    @staticmethod
    def from_ids(ids: Iterable[int]) -> "IntersectionKey":
        return IntersectionKey(tuple(sorted(int(x) for x in ids)))

    @property
    def intersection_id(self) -> str:
        return "I:" + "-".join(str(i) for i in self.parent_ids)


@dataclass
class IntersectionModel:
    # identidad estable
    key: IntersectionKey

    # estructura / geometría
    order: int
    exclusive: bool
    name: str
    area: float = 0.0

    # estado dinámico
    coef_valoracion: float = 0.0
    props: Dict[str, float] = None
    iteration: int = 0

    @property
    def intersection_id(self) -> str:
        return self.key.intersection_id

    @staticmethod
    def build(
        parent_models: list[FactorModel],
        *,
        exclusive: bool,
        order: int,
        area: float = 0.0,
        iteration: int = 0,
    ) -> "IntersectionModel":
        if len(parent_models) < 2:
            raise ValueError("IntersectionModel.build requiere al menos 2 parent_models.")

        parent_ids = [int(m.factor_id) for m in parent_models]
        key = IntersectionKey.from_ids(parent_ids)

        parent_names = [(m.nombre or f"Factor {m.factor_id}") for m in parent_models]
        name = " ∩ ".join(parent_names)

        coefs = [float(getattr(m, "coef_valoracion", 0.0)) for m in parent_models]
        coef_val = sum(coefs) / len(coefs) if coefs else 0.0

        return IntersectionModel(
            key=key,
            order=int(order),
            exclusive=bool(exclusive),
            name=name,
            area=float(area or 0.0),
            coef_valoracion=float(coef_val),
            props=zero_props_dict(),
            iteration=int(iteration or 0),
        )