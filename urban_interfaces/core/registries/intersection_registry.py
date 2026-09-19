from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional

from ..models.intersection_model import IntersectionModel


@dataclass
class IntersectionRegistry:
    _items: Dict[str, IntersectionModel] = field(default_factory=dict)

    def clear(self) -> None:
        self._items.clear()

    def upsert(self, model: IntersectionModel) -> None:
        self._items[model.intersection_id] = model

    def upsert_many(self, models: Iterable[IntersectionModel]) -> None:
        for m in models:
            self.upsert(m)

    def get(self, intersection_id: str) -> Optional[IntersectionModel]:
        return self._items.get(intersection_id)

    def all(self) -> List[IntersectionModel]:
        return list(self._items.values())