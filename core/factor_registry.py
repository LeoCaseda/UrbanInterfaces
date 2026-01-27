from typing import Dict, List, Optional
from .factor_model import FactorModel
import re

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
    
    def get_by_item(self, item) -> Optional["FactorModel"]:
        """Obtiene el FactorModel asociado a un item Qt que tenga get_id()."""
        try:
            fid = item.get_id()
            return self.get(int(fid)) if fid is not None else None
        except Exception:
            return None

    @staticmethod
    def component_index(component_str: str) -> Optional[int]:
        """
        Extrae el índice numérico de un componente tipo '12 - ESPACIO PÚBLICO'.
        Devuelve int o None.
        """
        if not component_str:
            return None
        s = str(component_str).strip()
        # match número al inicio
        m = re.match(r"^\s*(\d+)\s*-", s)
        if m:
            return int(m.group(1))
        # fallback: intentar con split
        try:
            left = s.split("-", 1)[0].strip()
            return int(left)
        except Exception:
            return None

