from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class ProjectSession:
    """Estado coordinador previsto en H2.

    Estructura preparada para la etapa de integración 3.6. Todavía no reemplaza
    el estado local de las ventanas actuales.
    """
    project_path: Optional[str] = None
    valid: bool = False
    factors: list[Any] = field(default_factory=list)
    required_rules: set[Any] = field(default_factory=set)
    missing_rules: set[Any] = field(default_factory=set)
    rules_complete: bool = False
    simulation_ready: bool = False
    active_scenario: Any = None
    active_result: Any = None
