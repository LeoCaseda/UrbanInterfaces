from typing import Dict, List, Optional
from ..models.factor_model import FactorModel
import re

class FactorRegistry:
    def __init__(self):
        self._models: Dict[int, FactorModel] = {}

    def add(self, model: FactorModel) -> None:
        self._models[int(model.factor_id)] = model

    def get(self, factor_id: int) -> Optional[FactorModel]:
        return self._models.get(int(factor_id))

    def remove(self, factor_id: int) -> None:
        try:
            self._models.pop(int(factor_id), None)
        except Exception:
            pass

    def all(self) -> List[FactorModel]:
        return list(self._models.values())

    def alive_models(self) -> List[FactorModel]:
        return [m for m in self._models.values() if m.alive]

    def get_by_item(self, item) -> Optional[FactorModel]:
        """Obtiene el FactorModel asociado a un item Qt que tenga get_id()."""
        try:
            fid = item.get_id()
            return self.get(fid) if fid is not None else None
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
        m = re.match(r"^\s*(\d+)\s*-", s)
        if m:
            return int(m.group(1))
        try:
            left = s.split("-", 1)[0].strip()
            return int(left)
        except Exception:
            return None
