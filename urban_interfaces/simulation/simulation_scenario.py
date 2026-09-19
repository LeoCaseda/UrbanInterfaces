from dataclasses import dataclass, field
from typing import Any


@dataclass
class SimulationScenario:
    """Estructura H2 para condiciones iniciales y subconjunto activo."""
    initial_state: dict[str, Any] = field(default_factory=dict)
    active_factor_ids: list[int] = field(default_factory=list)
    filters: dict[str, Any] = field(default_factory=dict)
