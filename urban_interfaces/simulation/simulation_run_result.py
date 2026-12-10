from dataclasses import dataclass, field
from typing import Any


@dataclass
class SimulationRunResult:
    """Resultado de una ejecución, independiente del archivo de proyecto."""

    history: list[dict[str, Any]] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def last_tick(self) -> int:
        if not self.history:
            return 0
        return int(self.history[-1].get("tick", 0))
