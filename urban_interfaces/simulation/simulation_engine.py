from __future__ import annotations

from copy import deepcopy
import math
import random
from typing import Dict, Iterable, List, Optional, Set, Tuple

from ..core.registries.factor_registry import FactorRegistry
from ..core.models.factor_model import (
    FactorModel,
    PROP_KEYS,
    MODEL_VALUE_MIN,
    MODEL_VALUE_MAX,
    COEFFICIENT_MIN,
    COEFFICIENT_MAX,
    TREND_THRESHOLD,
    role_weight,
    permeability_weight,
    reactivity_beta,
)
from ..core.models.intersection_model import IntersectionModel
from ..core.registries.intersection_registry import IntersectionRegistry


class SimulationEngine:
    """
    Motor de simulación según la especificación técnica y matemática v1.1.

    Principios principales:
    - propiedades siempre interpretadas en escala 1..7;
    - coeficientes de crecimiento/mantenimiento en escala 0..2, con 1 neutro;
    - actualización interna calculada desde un snapshot común de t;
    - commit simultáneo de factores en t+1;
    - interfases derivadas sin homeostasis ni memoria causal;
    - probabilidad evaluada estocásticamente por regla y tick;
    - clamp final usado solo como salvaguarda computacional y diagnosticado.
    """

    # Versión explícita del modelo matemático utilizado en los registros.
    # Debe incrementarse cuando cambien las ecuaciones o el orden de actualización.
    MODEL_VERSION = "1.1"

    def __init__(
        self,
        factor_registry: FactorRegistry,
        intersection_registry: IntersectionRegistry,
        rules_db,
        *,
        seed: Optional[int] = None,
        average_external_by_emitters: bool = False,
        border_factor: float = 1.0,
    ):
        self.factors = factor_registry
        self.intersections = intersection_registry
        self.rules_db = rules_db if isinstance(rules_db, dict) else {}

        self.K_MIN = float(MODEL_VALUE_MIN)
        self.K_MAX = float(MODEL_VALUE_MAX)
        self.COEF_MIN = float(COEFFICIENT_MIN)
        self.COEF_MAX = float(COEFFICIENT_MAX)
        self.threshold = float(TREND_THRESHOLD)

        self.iteracion = 0
        self.rng = random.Random(seed)
        self.seed = seed

        # Mitigación definida en v1.1, desactivada por defecto hasta validar
        # saturación sistemática en escenarios 2x, 3x y 4x.
        self.average_external_by_emitters = bool(average_external_by_emitters)

        # Borde neutro para la versión actual. La ponderación geométrica por
        # longitud queda fuera del camino crítico según la especificación.
        try:
            self.border_factor = float(border_factor)
        except Exception:
            self.border_factor = 1.0

        self.reset_diagnostics()

    # ================================================================
    # 0) Diagnóstico y utilidades numéricas
    # ================================================================
    def reset_diagnostics(self) -> None:
        self._diagnostics = {
            "clamp_events_total": 0,
            "clamp_events_factors": 0,
            "clamp_events_intersections": 0,
            "clamp_by_property": {k: 0 for k in PROP_KEYS},
            "recent_clamp_events": [],
        }

    def get_diagnostics(self) -> dict:
        """
        Devuelve una copia segura del diagnóstico de la corrida actual.

        Además de los eventos de clamp, incorpora la configuración relevante
        para que Main_Frame pueda mostrar un resumen reproducible de la
        simulación sin acceder directamente a detalles internos del motor.
        """
        data = deepcopy(self._diagnostics)
        data.update(
            {
                "iterations": int(self.iteracion),
                "seed": self.seed,
                "average_external_by_emitters": bool(
                    self.average_external_by_emitters
                ),
                "border_factor": float(self.border_factor),
                "trend_threshold": float(self.threshold),
                "value_range": [float(self.K_MIN), float(self.K_MAX)],
                "coefficient_range": [float(self.COEF_MIN), float(self.COEF_MAX)],
            }
        )
        return data

    def _safe_float(self, value, default: float) -> float:
        try:
            out = float(value)
        except Exception:
            return float(default)

        if math.isnan(out) or math.isinf(out):
            return float(default)

        return out

    def _clamp_unit(self, value, default: float = 1.0) -> float:
        x = self._safe_float(value, default)
        return max(0.0, min(1.0, x))

    def _record_clamp(
        self,
        *,
        entity_kind: str,
        entity_id,
        prop: str,
        raw_value: float,
        clamped_value: float,
    ) -> None:
        d = self._diagnostics
        d["clamp_events_total"] += 1

        if entity_kind == "factor":
            d["clamp_events_factors"] += 1
        elif entity_kind == "intersection":
            d["clamp_events_intersections"] += 1

        if prop in d["clamp_by_property"]:
            d["clamp_by_property"][prop] += 1

        events = d["recent_clamp_events"]
        events.append(
            {
                "iteration": int(self.iteracion) + 1,
                "entity_kind": entity_kind,
                "entity_id": str(entity_id),
                "property": prop,
                "raw_value": float(raw_value),
                "clamped_value": float(clamped_value),
            }
        )
        # El diagnóstico es acotado: no se usa como historial de simulación.
        if len(events) > 100:
            del events[:-100]

    def _clamp_model_value(
        self,
        value: float,
        *,
        entity_kind: str,
        entity_id,
        prop: str,
    ) -> float:
        raw = self._safe_float(value, self.K_MIN)
        clamped = max(self.K_MIN, min(self.K_MAX, raw))

        if abs(clamped - raw) > 1e-12:
            self._record_clamp(
                entity_kind=entity_kind,
                entity_id=entity_id,
                prop=prop,
                raw_value=raw,
                clamped_value=clamped,
            )

        return clamped

    def _trend_from_delta(self, delta: float) -> int:
        if delta > self.threshold:
            return 1
        if delta < -self.threshold:
            return -1
        return 0

    def _zero_props_dict(self) -> Dict[str, float]:
        return {k: 0.0 for k in PROP_KEYS}

    def _ensure_factor_state(self, model: FactorModel) -> None:
        if not isinstance(getattr(model, "props", None), dict):
            model.props = {}

        for k in PROP_KEYS:
            if k not in model.props:
                model.props[k] = 4.0

        if not isinstance(getattr(model, "prev_props", None), dict):
            model.prev_props = dict(model.props)

        for k in PROP_KEYS:
            if k not in model.prev_props:
                model.prev_props[k] = float(model.props[k])

        if not isinstance(getattr(model, "trends", None), list) or len(model.trends) != 5:
            model.trends = [0, 0, 0, 0, 0]

    def _factor_snapshot(self, model: FactorModel) -> dict:
        self._ensure_factor_state(model)
        return {
            "props": {
                k: self._safe_float(model.props.get(k, 4.0), 4.0)
                for k in PROP_KEYS
            },
            "trends": [int(x) for x in list(model.trends)[:5]],
            "coef_crecimiento": self._safe_float(
                getattr(model, "coef_crecimiento", 1.0), 1.0
            ),
            "coef_mantenimiento": self._safe_float(
                getattr(model, "coef_mantenimiento", 1.0), 1.0
            ),
        }

    def validate_model_domain(self) -> List[str]:
        """
        Valida el dominio de los factores antes de simular.

        No corrige silenciosamente proyectos incompatibles: devuelve una lista
        de problemas para que la capa de UI pueda informar al usuario.
        """
        issues: List[str] = []

        for model in self.factors.alive_models():
            fid = getattr(model, "factor_id", "?")
            self._ensure_factor_state(model)

            for prop in PROP_KEYS:
                raw = model.props.get(prop)
                try:
                    value = float(raw)
                except Exception:
                    issues.append(f"Factor {fid}: {prop} no es numérico.")
                    continue

                if math.isnan(value) or math.isinf(value) or not (self.K_MIN <= value <= self.K_MAX):
                    issues.append(
                        f"Factor {fid}: {prop}={raw} fuera del rango "
                        f"[{self.K_MIN:.1f}, {self.K_MAX:.1f}]."
                    )

            for attr, label in (
                ("coef_crecimiento", "coef_crecimiento"),
                ("coef_mantenimiento", "coef_mantenimiento"),
            ):
                raw = getattr(model, attr, None)
                try:
                    value = float(raw)
                except Exception:
                    issues.append(f"Factor {fid}: {label} no es numérico.")
                    continue

                if math.isnan(value) or math.isinf(value) or not (self.COEF_MIN <= value <= self.COEF_MAX):
                    issues.append(
                        f"Factor {fid}: {label}={raw} fuera del rango "
                        f"[{self.COEF_MIN:.1f}, {self.COEF_MAX:.1f}]."
                    )

        return issues

    def _assert_model_domain(self) -> None:
        issues = self.validate_model_domain()
        if not issues:
            return

        preview = "\n".join(f"• {x}" for x in issues[:8])
        extra = "" if len(issues) <= 8 else f"\n… y {len(issues) - 8} problema(s) más."
        raise ValueError(
            "El escenario contiene valores incompatibles con la especificación "
            "del motor v1.1. Corrija los datos antes de simular:\n\n"
            f"{preview}{extra}"
        )

    # ================================================================
    # 1) Evaluación rules_v2
    # ================================================================
    def _is_triplet(self, x) -> bool:
        return (
            isinstance(x, list)
            and len(x) == 3
            and all(isinstance(v, (int, float)) for v in x)
        )

    def _cond_eval(self, triplet, trend):
        try:
            eff, driver_raw, req = triplet
            idx = int(driver_raw) - 1
            req = int(req)
            eff = int(eff)

            if 0 <= idx < 5 and int(trend[idx]) == req:
                return True, eff

            return False, None
        except Exception:
            return False, None

    def _to_postfix(self, tokens):
        # Se conserva la precedencia histórica del editor: AND > XOR > OR.
        prec = {"OR": 1, "XOR": 2, "AND": 3}
        output = []
        ops = []

        for tok in tokens:
            if isinstance(tok, str):
                op = tok.strip().upper()
                if op not in prec:
                    continue

                while ops and prec.get(ops[-1], 0) >= prec[op]:
                    output.append(ops.pop())
                ops.append(op)
            else:
                output.append(tok)

        while ops:
            output.append(ops.pop())

        return output

    def _eval_postfix(self, postfix, trend):
        stack = []

        for tok in postfix:
            if isinstance(tok, str):
                if len(stack) < 2:
                    return False, None

                right_ok, right_eff = stack.pop()
                left_ok, left_eff = stack.pop()

                if tok == "AND":
                    if left_ok and right_ok:
                        stack.append(
                            (True, left_eff if left_eff is not None else right_eff)
                        )
                    else:
                        stack.append((False, None))

                elif tok == "OR":
                    if left_ok:
                        stack.append((True, left_eff))
                    elif right_ok:
                        stack.append((True, right_eff))
                    else:
                        stack.append((False, None))

                elif tok == "XOR":
                    if left_ok ^ right_ok:
                        stack.append((True, left_eff if left_ok else right_eff))
                    else:
                        stack.append((False, None))
                else:
                    return False, None
            else:
                cond = tok
                if isinstance(cond, list) and len(cond) == 1 and self._is_triplet(cond[0]):
                    cond = cond[0]

                if not self._is_triplet(cond):
                    stack.append((False, None))
                else:
                    stack.append(self._cond_eval(cond, trend))

        if len(stack) != 1:
            return False, None
        return stack[0]

    def eval_rules_v2_data(self, data, trend):
        if not isinstance(data, list) or not data:
            return False, None

        if len(data) == 1:
            x = data[0]
            if isinstance(x, list) and len(x) == 1 and self._is_triplet(x[0]):
                return self._cond_eval(x[0], trend)
            if self._is_triplet(x):
                return self._cond_eval(x, trend)

        return self._eval_postfix(self._to_postfix(data), trend)

    def _rule_fires(self, cell_dict: dict, trend: list) -> Tuple[bool, Optional[int], float]:
        if not isinstance(cell_dict, dict):
            return False, None, 0.0

        if cell_dict.get("type") not in ("rules_v2", "rules"):
            return False, None, 0.0

        ok, eff = self.eval_rules_v2_data(cell_dict.get("data", []), trend)
        if not ok or eff is None:
            return False, None, 0.0

        # Probabilidad estocástica por regla/tick. Se preserva correctamente 0.0.
        prob_raw = cell_dict.get("prob", 1.0)
        prob = self._clamp_unit(1.0 if prob_raw is None else prob_raw, 1.0)
        if not (self.rng.random() < prob):
            return False, None, 0.0

        intensity_raw = cell_dict.get("int", 1.0)
        intensity = self._clamp_unit(
            1.0 if intensity_raw is None else intensity_raw,
            1.0,
        )

        return True, int(eff), float(intensity)

    # ================================================================
    # 2) Fase 1 - dinámica interna de factores
    # ================================================================
    def _coefficient_base_value(self, value: float, coefficient: float, beta: float) -> float:
        """Fórmula de tendencia base definida en la especificación v1.1."""
        x = self._safe_float(value, 4.0)
        coef = self._safe_float(coefficient, 1.0)
        beta = self._safe_float(beta, 0.5)

        if abs(coef - 1.0) <= 1e-12:
            return x

        limit = self.K_MAX if coef > 1.0 else self.K_MIN
        return x + (((x * coef) - x) * (abs(limit - x) / 6.0) * beta)

    def _apply_internal_force_once(self, base_value: float, net_force: float) -> float:
        """
        Aplica una única vez la suma neta de fuerzas internas sobre el valor base.
        De este modo el resultado no depende del orden de recorrido de las reglas.
        """
        base = self._safe_float(base_value, 4.0)
        force = self._safe_float(net_force, 0.0)

        if abs(force) <= 1e-15:
            return base

        limit = self.K_MAX if force > 0.0 else self.K_MIN
        return base + (force * (abs(limit - base) / 6.0))

    def calcular_fuerzas_internas(
        self,
        model: FactorModel,
        *,
        props_snapshot: Optional[dict] = None,
        trends_snapshot: Optional[list] = None,
    ) -> Dict[str, float]:
        """
        Calcula la suma neta de reglas A|A sin modificar el modelo.

        Las celdas de la diagonal principal (P -> P) se ignoran de plano.
        """
        self._ensure_factor_state(model)
        props = props_snapshot if isinstance(props_snapshot, dict) else model.props
        trend = trends_snapshot if isinstance(trends_snapshot, list) else model.trends

        out = self._zero_props_dict()
        comp = str(getattr(model, "componente", "") or "").strip()
        if not comp:
            return out

        matrix = self.rules_db.get(f"{comp}|{comp}")
        if not isinstance(matrix, dict):
            return out

        for row_str, cols in matrix.items():
            if not isinstance(cols, dict):
                continue

            for col_str, cell in cols.items():
                try:
                    r0 = int(row_str) - 1
                    c0 = int(col_str) - 1
                except Exception:
                    continue

                if not (0 <= r0 < len(PROP_KEYS) and 0 <= c0 < len(PROP_KEYS)):
                    continue

                # Regla autorreforzante interna: excluida por especificación.
                if r0 == c0:
                    continue

                fired, eff, intensity = self._rule_fires(cell, trend)
                if not fired or eff is None:
                    continue

                source_prop = PROP_KEYS[r0]
                target_prop = PROP_KEYS[c0]
                source_value = self._safe_float(props.get(source_prop, 4.0), 4.0)

                fuerza = source_value * float(eff) * intensity
                out[target_prop] += fuerza

        return out

    def calcular_siguiente_estado_factor(
        self,
        model: FactorModel,
        snapshot: Optional[dict] = None,
    ) -> Dict[str, float]:
        """Calcula t+1 para un factor sin modificarlo."""
        snap = snapshot if isinstance(snapshot, dict) else self._factor_snapshot(model)
        props_t = snap["props"]
        trends_t = snap["trends"]
        beta = reactivity_beta(model)

        bases = dict(props_t)
        bases["masa_critica"] = self._coefficient_base_value(
            props_t["masa_critica"], snap["coef_crecimiento"], beta
        )
        bases["calidad"] = self._coefficient_base_value(
            props_t["calidad"], snap["coef_mantenimiento"], beta
        )

        fuerzas = self.calcular_fuerzas_internas(
            model,
            props_snapshot=props_t,
            trends_snapshot=trends_t,
        )

        next_props = {}
        fid = getattr(model, "factor_id", "?")

        for prop in PROP_KEYS:
            raw = self._apply_internal_force_once(bases[prop], fuerzas[prop])
            next_props[prop] = self._clamp_model_value(
                raw,
                entity_kind="factor",
                entity_id=fid,
                prop=prop,
            )

        return next_props

    def procesar_factor_interno(self, model: FactorModel):
        """
        Compatibilidad con llamadas previas: calcula y hace commit de un solo factor.

        El tick principal NO usa este método para evitar dependencia del orden; usa
        snapshot global + commit simultáneo.
        """
        snap = self._factor_snapshot(model)
        next_props = self.calcular_siguiente_estado_factor(model, snap)

        model.prev_props = dict(snap["props"])
        model.props = dict(next_props)
        model.trends = [
            self._trend_from_delta(next_props[prop] - snap["props"][prop])
            for prop in PROP_KEYS
        ]

        try:
            model.compute_intelligence()
        except Exception:
            pass

        return next_props

    # ================================================================
    # 3) Fase 2 - interfases derivadas
    # ================================================================
    def calcular_base_interfase(self, parent_models: Iterable[FactorModel]) -> Dict[str, float]:
        """Promedio ponderado por rol generalizado a una interfase de orden n."""
        parents = [m for m in parent_models if m is not None]
        if not parents:
            return {k: self.K_MIN for k in PROP_KEYS}

        totals = self._zero_props_dict()
        total_weight = 0.0

        for model in parents:
            self._ensure_factor_state(model)
            w = role_weight(model)
            total_weight += w

            for prop in PROP_KEYS:
                totals[prop] += self._safe_float(model.props.get(prop, 4.0), 4.0) * w

        if total_weight <= 0.0:
            return {k: self.K_MIN for k in PROP_KEYS}

        return {k: totals[k] / total_weight for k in PROP_KEYS}

    def _calculate_directional_impact_detail(
        self,
        source_model: FactorModel,
        target_model: FactorModel,
    ) -> Tuple[Dict[str, float], Set[str]]:
        """
        Calcula impactos source -> target usando el estado ya comprometido en t+1.

        Devuelve también las propiedades sobre las que el emisor ejerció presión,
        dato necesario para la mitigación opcional por emisores distintos.
        """
        self._ensure_factor_state(source_model)
        self._ensure_factor_state(target_model)

        out = self._zero_props_dict()
        active_props: Set[str] = set()

        source_comp = str(getattr(source_model, "componente", "") or "").strip()
        target_comp = str(getattr(target_model, "componente", "") or "").strip()
        if not source_comp or not target_comp:
            return out, active_props

        matrix = self.rules_db.get(f"{source_comp}|{target_comp}")
        if not isinstance(matrix, dict):
            return out, active_props

        source_trends = getattr(source_model, "trends", [0, 0, 0, 0, 0])
        role = role_weight(source_model)
        permeability = permeability_weight(target_model)

        for row_str, cols in matrix.items():
            if not isinstance(cols, dict):
                continue

            for col_str, cell in cols.items():
                try:
                    r0 = int(row_str) - 1
                    c0 = int(col_str) - 1
                except Exception:
                    continue

                if not (0 <= r0 < len(PROP_KEYS) and 0 <= c0 < len(PROP_KEYS)):
                    continue

                # A diferencia de A|A, una relación cruzada CA_A -> CA_B sí es válida.
                fired, eff, intensity = self._rule_fires(cell, source_trends)
                if not fired or eff is None:
                    continue

                source_prop = PROP_KEYS[r0]
                target_prop = PROP_KEYS[c0]
                source_value = self._safe_float(
                    source_model.props.get(source_prop, 4.0), 4.0
                )

                impacto = (
                    source_value
                    * float(eff)
                    * intensity
                    * role
                    * permeability
                )

                out[target_prop] += impacto
                if abs(impacto) > 1e-15:
                    active_props.add(target_prop)

        return out, active_props

    def calcular_impacto_entre_factores(
        self,
        source_model: FactorModel,
        target_model: FactorModel,
    ) -> Dict[str, float]:
        out, _ = self._calculate_directional_impact_detail(source_model, target_model)
        return out

    def procesar_interseccion(self, inter_model: IntersectionModel, *, iteration: Optional[int] = None):
        """
        Recalcula una interfase desde cero a partir de sus padres actuales.

        El valor anterior se conserva únicamente como referencia descriptiva para
        calcular tendencias visuales; nunca participa causalmente en el nuevo valor.
        """
        if inter_model is None or getattr(inter_model, "key", None) is None:
            return None

        parent_ids = list(getattr(inter_model.key, "parent_ids", ()) or ())
        parents: List[FactorModel] = []

        for fid in parent_ids:
            model = self.factors.get(fid)
            if model is not None and getattr(model, "alive", True):
                self._ensure_factor_state(model)
                parents.append(model)

        if len(parents) < 2:
            return None

        old_props_raw = getattr(inter_model, "props", None)
        old_props = (
            {
                k: self._safe_float(old_props_raw.get(k, self.K_MIN), self.K_MIN)
                for k in PROP_KEYS
            }
            if isinstance(old_props_raw, dict)
            else None
        )

        base = self.calcular_base_interfase(parents)
        total_impacts = self._zero_props_dict()
        emitters_by_prop = {k: set() for k in PROP_KEYS}

        n = len(parents)
        for i in range(n):
            source = parents[i]
            for j in range(n):
                if i == j:
                    continue

                target = parents[j]
                delta, active_props = self._calculate_directional_impact_detail(
                    source,
                    target,
                )

                for prop in PROP_KEYS:
                    total_impacts[prop] += delta[prop]

                for prop in active_props:
                    emitters_by_prop[prop].add(int(source.factor_id))

        if self.average_external_by_emitters:
            for prop in PROP_KEYS:
                n_emitters = len(emitters_by_prop[prop])
                if n_emitters > 0:
                    total_impacts[prop] /= n_emitters

        iid = getattr(inter_model, "intersection_id", "?")
        new_props = {}

        for prop in PROP_KEYS:
            raw = base[prop] + (total_impacts[prop] * self.border_factor)
            new_props[prop] = self._clamp_model_value(
                raw,
                entity_kind="intersection",
                entity_id=iid,
                prop=prop,
            )

        # Sin memoria causal: props se reemplaza por el cálculo derivado actual.
        inter_model.prev_props = dict(old_props) if old_props is not None else dict(new_props)
        inter_model.props = dict(new_props)

        if old_props is None:
            inter_model.trends = [0, 0, 0, 0, 0]
        else:
            inter_model.trends = [
                self._trend_from_delta(new_props[prop] - old_props[prop])
                for prop in PROP_KEYS
            ]

        coefs = [self._safe_float(getattr(m, "coef_valoracion", 0.0), 0.0) for m in parents]
        inter_model.coef_valoracion = sum(coefs) / len(coefs) if coefs else 0.0
        inter_model.order = len(parents)
        inter_model.iteration = int(self.iteracion + 1 if iteration is None else iteration)

        return new_props

    def procesar_intersecciones(self, *, iteration: Optional[int] = None):
        for inter in self.intersections.all():
            self.procesar_interseccion(inter, iteration=iteration)

    # ================================================================
    # 4) Tick completo t -> t+1
    # ================================================================
    def run_step_internal_only(self):
        """
        Ejecuta un tick completo según el pipeline formalizado:

        1. Snapshot común de todos los factores vivos en t.
        2. Cálculo interno de todos los factores sin mutar el registro.
        3. Commit simultáneo de factores en t+1 y cálculo de tendencias.
        4. Recalculo de interfases usando exclusivamente factores en t+1.
        5. Cierre del tick.

        Se conserva el nombre histórico del método para compatibilidad con Main_Frame.
        """
        self._assert_model_domain()
        alive_models = list(self.factors.alive_models())

        snapshots = {
            int(model.factor_id): self._factor_snapshot(model)
            for model in alive_models
        }

        next_states = {
            int(model.factor_id): self.calcular_siguiente_estado_factor(
                model,
                snapshots[int(model.factor_id)],
            )
            for model in alive_models
        }

        # Commit simultáneo.
        for model in alive_models:
            fid = int(model.factor_id)
            snap = snapshots[fid]
            new_props = next_states[fid]

            model.prev_props = dict(snap["props"])
            model.props = dict(new_props)
            model.trends = [
                self._trend_from_delta(new_props[prop] - snap["props"][prop])
                for prop in PROP_KEYS
            ]

            try:
                model.compute_intelligence()
            except Exception:
                pass

        target_iteration = self.iteracion + 1
        self.procesar_intersecciones(iteration=target_iteration)
        self.iteracion = target_iteration

        return True
