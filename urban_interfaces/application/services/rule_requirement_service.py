from __future__ import annotations

from itertools import combinations
from typing import Any, Iterable, Optional, Set, Tuple


class RuleRequirementService:
    """Deriva las relaciones necesarias y valida su cobertura.

    Reglas de integración 3.6:
    - cada componente activo requiere una relación interna A|A;
    - cada interfase activa entre componentes distintos requiere relaciones
      direccionales A|B y B|A;
    - las relaciones externas pueden estar explícitamente vacías: una clave
      A|B presente con matriz sin condiciones significa "sin impacto" y cuenta
      como relación resuelta;
    - las relaciones internas A|A son obligatorias y, además de existir, deben
      contener al menos una regla de interacción efectiva.

    El servicio no modifica UI ni archivos.
    """

    @staticmethod
    def _normalize_active_ids(active_factor_ids: Optional[Iterable[int]]) -> Optional[set[int]]:
        if active_factor_ids is None:
            return None

        out: set[int] = set()
        for raw in active_factor_ids:
            try:
                out.add(int(raw))
            except (TypeError, ValueError):
                continue
        return out

    @staticmethod
    def _component(model: Any) -> str:
        if model is None:
            return ""
        if isinstance(model, dict):
            return str(model.get("componente", "") or "").strip()
        return str(getattr(model, "componente", "") or "").strip()

    @staticmethod
    def _factor_id(model: Any) -> Optional[int]:
        try:
            if isinstance(model, dict):
                return int(model.get("factor_id", model.get("id")))
            return int(getattr(model, "factor_id"))
        except (TypeError, ValueError, AttributeError):
            return None

    @staticmethod
    def _all_models(registry: Any) -> list[Any]:
        if registry is None or not hasattr(registry, "all"):
            return []
        try:
            return list(registry.all())
        except Exception:
            return []

    @staticmethod
    def split_rule_key(key: str) -> Tuple[str, str]:
        parts = str(key or "").split("|", 1)
        if len(parts) != 2:
            return "", ""
        return parts[0].strip(), parts[1].strip()

    @classmethod
    def is_internal_key(cls, key: str) -> bool:
        a, b = cls.split_rule_key(key)
        return bool(a and a == b)

    def required_internal_keys(
        self,
        factor_registry: Any,
        active_factor_ids: Optional[Iterable[int]] = None,
    ) -> Set[str]:
        """Relaciones internas A|A para los componentes activos."""
        active_ids = self._normalize_active_ids(active_factor_ids)
        components: set[str] = set()

        for model in self._all_models(factor_registry):
            fid = self._factor_id(model)
            if active_ids is not None and fid not in active_ids:
                continue

            component = self._component(model)
            if component:
                components.add(component)

        return {f"{component}|{component}" for component in components}

    def required_internal_keys_from_project_data(self, project_data: Any) -> Set[str]:
        """Obtiene A|A directamente del JSON, sin reconstruir geometría."""
        if not isinstance(project_data, dict):
            return set()

        components: set[str] = set()
        factors = project_data.get("factors", [])
        if not isinstance(factors, list):
            return set()

        for model in factors:
            component = self._component(model)
            if component:
                components.add(component)

        return {f"{component}|{component}" for component in components}

    def required_interaction_keys(
        self,
        intersection_registry: Any,
        factor_registry: Any,
        active_factor_ids: Optional[Iterable[int]] = None,
    ) -> Set[str]:
        """Relaciones A|B y B|A realmente utilizadas por interfases activas."""
        active_ids = self._normalize_active_ids(active_factor_ids)
        required: set[str] = set()

        for intersection in self._all_models(intersection_registry):
            try:
                parent_ids = [int(x) for x in getattr(intersection, "parent_ids", ())]
            except Exception:
                continue

            if active_ids is not None:
                parent_ids = [fid for fid in parent_ids if fid in active_ids]

            if len(parent_ids) < 2:
                continue

            components: list[str] = []
            for fid in parent_ids:
                try:
                    model = factor_registry.get(fid)
                except Exception:
                    model = None

                component = self._component(model)
                if component and component not in components:
                    components.append(component)

            for comp_a, comp_b in combinations(components, 2):
                if comp_a == comp_b:
                    continue
                required.add(f"{comp_a}|{comp_b}")
                required.add(f"{comp_b}|{comp_a}")

        return required

    def required_rule_keys(
        self,
        factor_registry: Any,
        intersection_registry: Any,
        active_factor_ids: Optional[Iterable[int]] = None,
    ) -> Set[str]:
        required = self.required_internal_keys(
            factor_registry,
            active_factor_ids,
        )
        required.update(
            self.required_interaction_keys(
                intersection_registry,
                factor_registry,
                active_factor_ids,
            )
        )
        return required

    def required_rule_keys_for_scenario(
        self,
        scenario: Any,
        factor_registry: Any,
        intersection_registry: Any,
    ) -> Set[str]:
        active_ids = getattr(scenario, "active_factor_ids", None)
        return self.required_rule_keys(
            factor_registry,
            intersection_registry,
            active_ids,
        )

    @staticmethod
    def _rules_mapping(rules_db: Any) -> dict:
        """Acepta tanto el JSON completo como directamente el bloque 'reglas'."""
        if not isinstance(rules_db, dict):
            return {}

        nested = rules_db.get("reglas")
        if isinstance(nested, dict):
            return nested

        return rules_db

    @staticmethod
    def _cell_has_effective_rule(cell: Any) -> bool:
        """True si una celda contiene una condición real ejecutable."""
        if isinstance(cell, list):
            return any(isinstance(x, list) and len(x) == 3 for x in cell)

        if not isinstance(cell, dict):
            return False

        if cell.get("type") not in ("rules", "rules_v2"):
            return False

        data = cell.get("data", [])
        if not isinstance(data, list):
            return False

        return any(isinstance(x, list) and len(x) == 3 for x in data)

    @classmethod
    def internal_matrix_has_effective_rule(cls, matrix: Any) -> bool:
        """Una relación interna es válida si tiene al menos una regla real.

        Los marcadores autoreforzantes y los coeficientes fijos de la diagonal no
        alcanzan por sí solos para considerar configurada la dinámica interna.
        """
        if not isinstance(matrix, dict):
            return False

        for cols in matrix.values():
            if not isinstance(cols, dict):
                continue
            for cell in cols.values():
                if cls._cell_has_effective_rule(cell):
                    return True
        return False

    def is_rule_key_resolved(self, key: str, rules_db: Any) -> bool:
        """Indica si una relación requerida está resuelta.

        Externa A|B:
            basta con que la clave exista. Una matriz vacía representa
            explícitamente "sin impacto".

        Interna A|A:
            debe existir y contener al menos una regla efectiva.
        """
        rules = self._rules_mapping(rules_db)
        if key not in rules:
            return False

        if self.is_internal_key(key):
            return self.internal_matrix_has_effective_rule(rules.get(key))

        return True

    def missing_rule_keys(self, required_keys: Iterable[str], rules_db: Any) -> Set[str]:
        required = set(required_keys or ())
        return {key for key in required if not self.is_rule_key_resolved(key, rules_db)}

    def missing_internal_rule_keys(self, required_keys: Iterable[str], rules_db: Any) -> Set[str]:
        required_internal = {key for key in set(required_keys or ()) if self.is_internal_key(key)}
        return {key for key in required_internal if not self.is_rule_key_resolved(key, rules_db)}

    def has_full_coverage(self, required_keys: Iterable[str], rules_db: Any) -> bool:
        required = set(required_keys or ())
        return bool(required) and not self.missing_rule_keys(required, rules_db)

    def filter_rules_for_scope(self, required_keys: Iterable[str], rules_db: Any) -> dict:
        required = set(required_keys or ())
        rules = self._rules_mapping(rules_db)
        return {key: rules[key] for key in required if key in rules}
