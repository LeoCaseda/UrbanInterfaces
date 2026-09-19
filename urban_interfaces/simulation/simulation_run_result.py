from dataclasses import dataclass, field
from typing import Any


@dataclass
class SimulationRunResult:
    """Resultado de ejecución en memoria previsto en H2; no se persiste en el proyecto."""
    history: list[Any] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
