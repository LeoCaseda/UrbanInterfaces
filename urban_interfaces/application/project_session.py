from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Optional


@dataclass
class ProjectSession:
    """Estado compartido de la sesión de trabajo.

    Coordina el proyecto activo, el alcance de reglas y la disponibilidad de
    simulación sin acoplar entre sí las ventanas principales.
    """

    current_project_path: Optional[str] = None
    project_loaded: bool = False
    project_valid: bool = False
    has_factors: bool = False

    factors: list[Any] = field(default_factory=list)

    required_rules: set[str] = field(default_factory=set)
    missing_rules: set[str] = field(default_factory=set)
    rule_scope_known: bool = False
    rules_complete: bool = False
    simulation_ready: bool = False

    active_scenario: Any = None
    simulation_results: list[Any] = field(default_factory=list)

    def update_project_state(
        self,
        project_path: Optional[str],
        *,
        factors: Optional[Iterable[Any]] = None,
        valid: bool = True,
    ) -> None:
        self.current_project_path = str(project_path) if project_path else None
        self.project_loaded = bool(self.current_project_path)
        self.project_valid = bool(valid and self.project_loaded)

        if factors is not None:
            self.factors = list(factors)

        self.has_factors = bool(self.factors)

        if not self.project_valid or not self.has_factors:
            self.required_rules.clear()
            self.missing_rules.clear()
            self.rule_scope_known = False
            self.rules_complete = False
            self.simulation_ready = False
        else:
            self.simulation_ready = bool(
                self.project_valid
                and self.has_factors
                and self.rule_scope_known
                and self.rules_complete
            )

    def update_rule_coverage(
        self,
        required: Iterable[str],
        missing: Iterable[str],
        *,
        scope_known: bool = True,
    ) -> None:
        self.required_rules = set(required or ())
        self.missing_rules = set(missing or ())
        self.rule_scope_known = bool(scope_known)

        self.rules_complete = bool(
            self.project_valid
            and self.has_factors
            and self.rule_scope_known
            and self.required_rules
            and not self.missing_rules
        )

        self.simulation_ready = bool(
            self.project_valid
            and self.has_factors
            and self.rule_scope_known
            and self.rules_complete
        )

    def set_active_scenario(self, scenario: Any) -> None:
        self.active_scenario = scenario

    def add_simulation_result(self, result: Any) -> None:
        if result is not None:
            self.simulation_results.append(result)

    def results_for_project(self, project_ref: str) -> list[Any]:
        out = []
        for result in self.simulation_results:
            if getattr(result, "project_ref", None) == project_ref:
                out.append(result)
        return out

    def can_edit_rules(self) -> bool:
        """Solo se editan reglas cuando el alcance del proyecto es conocido."""
        return bool(
            self.project_loaded
            and self.project_valid
            and self.has_factors
            and self.rule_scope_known
        )

    def can_open_simulator(self) -> bool:
        return bool(self.simulation_ready)

    def can_simulate(self) -> bool:
        return bool(self.simulation_ready)

    def clear_project_state(self) -> None:
        self.current_project_path = None
        self.project_loaded = False
        self.project_valid = False
        self.has_factors = False
        self.factors.clear()
        self.required_rules.clear()
        self.missing_rules.clear()
        self.rule_scope_known = False
        self.rules_complete = False
        self.simulation_ready = False
        self.active_scenario = None

    @property
    def project_path(self) -> Optional[str]:
        return self.current_project_path

    @project_path.setter
    def project_path(self, value: Optional[str]) -> None:
        self.current_project_path = value
        self.project_loaded = bool(value)

    @property
    def valid(self) -> bool:
        return self.project_valid

    @valid.setter
    def valid(self, value: bool) -> None:
        self.project_valid = bool(value)
