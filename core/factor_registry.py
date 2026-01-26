from typing import Dict, List
from .factor_model import FactorModel

class FactorRegistry:
    def __init__(self):
        self._models: Dict[str, FactorModel] = {}

    def add(self, model: FactorModel) -> None:
        self._models[model.factor_id] = model

    def get(self, factor_id: str) -> FactorModel:
        return self._models[factor_id]

    def all(self) -> List[FactorModel]:
        return list(self._models.values())

    def alive_models(self) -> List[FactorModel]:
        return [m for m in self._models.values() if m.alive]

