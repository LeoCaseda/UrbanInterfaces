from core.factor_registry import FactorRegistry
from core.factor_model import FactorModel, PROP_KEYS

from core.intersection_model import IntersectionModel
from core.intersection_registry import IntersectionRegistry

import random
import math
import json
import os


class SimulationEngine:
    def __init__(self, factor_registry: FactorRegistry, intersection_registry: IntersectionRegistry, rules_db):
        self.factors = factor_registry
        self.intersections = intersection_registry
        self.rules_db = rules_db  # dict: {"COMP|COMP": {"1": {"2": {...}, ...}, ...}, ...}

        # Parámetros globales
        self.threshold = 0.1
        self.base_step = 0.006
        self.iteracion = 0

        # Escala del modelo
        self.K_MAX = 7.0
        self.K_MIN = 1.0
        self.E_EQUILIBRIO = 4.0

        # Protección numérica para exp().
        # No es un recorte de escala del modelo; evita overflow matemático.
        self.EXP_FORCE_LIMIT = 100.0

    # ================================================================
    # 0) Estado mínimo y helpers
    # ================================================================
    def _ensure_state(self, model):
        """
        Garantiza que el modelo tenga:
        - props
        - prev_props
        - trends

        No aplica reescalado iterativo. Solo inicializa estructuras faltantes.
        """
        if not isinstance(getattr(model, "props", None), dict):
            model.props = {}

        for k in PROP_KEYS:
            if k not in model.props:
                model.props[k] = self.E_EQUILIBRIO

        if not isinstance(getattr(model, "prev_props", None), dict) or not model.prev_props:
            model.prev_props = dict(model.props)

        for k in PROP_KEYS:
            if k not in model.prev_props:
                model.prev_props[k] = float(model.props.get(k, self.E_EQUILIBRIO))

        if not isinstance(getattr(model, "trends", None), list) or len(model.trends) != 5:
            model.trends = [0, 0, 0, 0, 0]

    def _zero_props_dict(self):
        return {k: 0.0 for k in PROP_KEYS}

    def _equilibrium_props_dict(self):
        return {k: self.E_EQUILIBRIO for k in PROP_KEYS}

    def _sum_props_dicts(self, a: dict, b: dict) -> dict:
        out = self._zero_props_dict()
        for k in PROP_KEYS:
            out[k] = float(a.get(k, 0.0)) + float(b.get(k, 0.0))
        return out

    def _build_intersection_name(self, parent_models):
        names = [(m.nombre or f"Factor {m.factor_id}") for m in parent_models]
        return " ∩ ".join(names)

    def _avg_coef_valoracion(self, models):
        if not models:
            return 0.0
        return sum(float(getattr(m, "coef_valoracion", 0.0)) for m in models) / len(models)

    def _delta_has_signal(self, delta: dict, eps: float = 1e-12) -> bool:
        """
        True si el dict delta tiene al menos una componente con magnitud apreciable.
        """
        for k in PROP_KEYS:
            if abs(float(delta.get(k, 0.0))) > eps:
                return True
        return False

    def _sanitize_input_value(self, x: float) -> float:
        """
        Protección para datos iniciales corruptos o proyectos viejos.

        Importante:
        Esto no es la lógica principal del modelo.
        La escala se respeta por construcción en _bounded_step().
        """
        x = float(x)

        if math.isnan(x):
            return self.E_EQUILIBRIO

        if math.isinf(x):
            return self.K_MAX if x > 0 else self.K_MIN

        if x < self.K_MIN:
            return self.K_MIN

        if x > self.K_MAX:
            return self.K_MAX

        return x

    def _bounded_step(self, valor_actual: float, fuerza: float) -> float:
        """
        Actualización intrínsecamente acotada en [K_MIN, K_MAX].

        Propiedad matemática:

        - Si fuerza > 0:
          el valor se acerca a K_MAX de forma asintótica, sin superarlo.

        - Si fuerza < 0:
          el valor se acerca a K_MIN de forma asintótica, sin cruzarlo.

        - Si fuerza = 0:
          el valor permanece igual.

        No usa clamp final para corregir el resultado.
        """
        x = self._sanitize_input_value(valor_actual)

        F = float(fuerza)

        if math.isnan(F) or math.isinf(F):
            F = 0.0

        # Evita overflow en math.exp().
        # No deforma la escala 0..7; solo limita una fuerza numéricamente absurda.
        if F > self.EXP_FORCE_LIMIT:
            F = self.EXP_FORCE_LIMIT
        elif F < -self.EXP_FORCE_LIMIT:
            F = -self.EXP_FORCE_LIMIT

        if F > 0:
            return self.K_MAX - (self.K_MAX - x) * math.exp(-F)

        if F < 0:
            return self.K_MIN + (x - self.K_MIN) * math.exp(F)

        return x

    def _trend_from_delta(self, delta: float) -> int:
        """
        Convierte un delta real de propiedad en tendencia:
        1  -> sube
        0  -> estable
        -1 -> baja
        """
        if delta > self.threshold:
            return 1
        if delta < -self.threshold:
            return -1
        return 0

    # ================================================================
    # 1) Evaluación rules_v2
    # ================================================================
    def _is_triplet(self, x) -> bool:
        return isinstance(x, list) and len(x) == 3 and all(isinstance(v, (int, float)) for v in x)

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
        """
        Convierte una expresión infija con AND/OR/XOR a postfix.

        Precedencia:
        AND > XOR > OR
        """
        prec = {
            "OR": 1,
            "XOR": 2,
            "AND": 3,
        }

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
        """
        Evalúa reglas en postfix.

        Cada condición devuelve:
        - ok: si se cumplió
        - eff: efecto asociado (-1, 0, 1)

        Reglas:
        - AND: verdadero si ambas condiciones son verdaderas.
        - OR: verdadero si al menos una es verdadera.
        - XOR: verdadero si exactamente una es verdadera.
        """
        stack = []

        for tok in postfix:
            if isinstance(tok, str):
                op = tok

                if len(stack) < 2:
                    return False, None

                right_ok, right_eff = stack.pop()
                left_ok, left_eff = stack.pop()

                if op == "AND":
                    if left_ok and right_ok:
                        stack.append((True, left_eff if left_eff is not None else right_eff))
                    else:
                        stack.append((False, None))

                elif op == "OR":
                    if left_ok:
                        stack.append((True, left_eff))
                    elif right_ok:
                        stack.append((True, right_eff))
                    else:
                        stack.append((False, None))

                elif op == "XOR":
                    if left_ok ^ right_ok:
                        stack.append((True, left_eff if left_ok else right_eff))
                    else:
                        stack.append((False, None))

                else:
                    return False, None

            else:
                cond = tok

                # Algunos datos pueden venir como [[triplet]]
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

        # Caso simple: una sola condición
        if len(data) == 1:
            x = data[0]

            if isinstance(x, list) and len(x) == 1 and self._is_triplet(x[0]):
                return self._cond_eval(x[0], trend)

            if self._is_triplet(x):
                return self._cond_eval(x, trend)

        postfix = self._to_postfix(data)
        return self._eval_postfix(postfix, trend)

    # ================================================================
    # 2) Reglas internas A|A
    # ================================================================
    def _apply_internal_cell(self, model, trend, row_idx_1b, col_idx_1b, cell_dict, out_fuerzas):
        """
        Evalúa una celda de la matriz interna A|A y acumula su fuerza.

        La celda no modifica directamente la propiedad.
        Solo aporta fuerza al sistema dinámico.
        """
        if not isinstance(cell_dict, dict):
            return

        if cell_dict.get("type") != "rules_v2":
            return

        data = cell_dict.get("data", [])
        ok, eff = self.eval_rules_v2_data(data, trend)

        if not ok or eff is None:
            return

        prob = float(cell_dict.get("prob", 1.0) or 1.0)

        if prob < 1.0 and random.random() > prob:
            return

        intensity = float(cell_dict.get("int", 1.0) or 1.0)

        r0 = int(row_idx_1b) - 1
        c0 = int(col_idx_1b) - 1

        if not (0 <= r0 < 5 and 0 <= c0 < 5):
            return

        prop_row = PROP_KEYS[r0]  # propiedad moderadora
        prop_col = PROP_KEYS[c0]  # propiedad afectada

        moderador = float(model.prev_props.get(prop_row, self.E_EQUILIBRIO))
        moderador = self._sanitize_input_value(moderador)

        fuerza = self.base_step * (moderador / self.K_MAX) * intensity
        delta_fuerza = float(eff) * fuerza

        out_fuerzas[prop_col] += delta_fuerza

    def aplicar_reglas_internas(self, model):
        """
        Devuelve un dict con las fuerzas netas generadas por reglas internas A|A.
        """
        self._ensure_state(model)

        fuerzas = self._zero_props_dict()

        comp = (getattr(model, "componente", None) or "").strip()

        if not comp:
            return fuerzas

        key = f"{comp}|{comp}"
        matrix = self.rules_db.get(key)

        if not isinstance(matrix, dict):
            return fuerzas

        trend = model.trends

        for row_str, cols in matrix.items():
            if not isinstance(cols, dict):
                continue

            for col_str, cell in cols.items():
                try:
                    self._apply_internal_cell(
                        model=model,
                        trend=trend,
                        row_idx_1b=int(row_str),
                        col_idx_1b=int(col_str),
                        cell_dict=cell,
                        out_fuerzas=fuerzas,
                    )
                except Exception:
                    continue

        return fuerzas

    # ================================================================
    # 3) Dinámica homeostática de factores
    # ================================================================
    def _compute_lambda_factor(self, model) -> float:
        """
        Calcula resiliencia dinámica del factor.

        Interpretación:
        - coef_mantenimiento alto: más capacidad de conservar/recuperar estabilidad.
        - coef_valoracion alto: mayor peso ambiental/social del factor.
        - masa crítica alta: mayor inercia sistémica.
        """
        c_mant = float(getattr(model, "coef_mantenimiento", 1.0) or 1.0)
        c_val = float(getattr(model, "coef_valoracion", 0.5) or 0.5)

        mc_actual = float(model.prev_props.get("masa_critica", self.E_EQUILIBRIO))
        mc_actual = self._sanitize_input_value(mc_actual)

        lambda_dinamico = (
            0.015
            * c_mant
            * (1.0 + c_val)
            * max(0.5, mc_actual / self.E_EQUILIBRIO)
        )

        return max(0.0, lambda_dinamico)

    def procesar_factor_interno(self, model):
        """
        Procesa una iteración interna del factor.

        Flujo:
        1. Guarda snapshot previo.
        2. Calcula fuerzas internas A|A según reglas.
        3. Calcula fuerza homeostática hacia equilibrio.
        4. Aplica integrador acotado por construcción.
        5. Calcula tendencias por delta real.
        """
        self._ensure_state(model)

        # Snapshot estable de la iteración anterior
        model.prev_props = dict(model.props)

        fuerzas_externas = self.aplicar_reglas_internas(model)
        lambda_dinamico = self._compute_lambda_factor(model)

        nuevas_props = {}

        for i, prop in enumerate(PROP_KEYS):
            valor_actual = float(model.prev_props.get(prop, self.E_EQUILIBRIO))
            valor_actual = self._sanitize_input_value(valor_actual)

            F_neto = float(fuerzas_externas.get(prop, 0.0))

            # Fuerza restauradora:
            # si valor_actual > equilibrio, empuja hacia abajo.
            # si valor_actual < equilibrio, empuja hacia arriba.
            F_res = -lambda_dinamico * (valor_actual - self.E_EQUILIBRIO)

            F_efectiva = F_neto + F_res

            nuevo_valor = self._bounded_step(valor_actual, F_efectiva)
            nuevas_props[prop] = nuevo_valor

            delta_real = nuevo_valor - valor_actual
            model.trends[i] = self._trend_from_delta(delta_real)

        model.props.update(nuevas_props)

        try:
            model.compute_intelligence()
        except Exception:
            pass

    # ================================================================
    # 4) Reglas direccionales A|B
    # ================================================================
    def _apply_directional_cell(self, source_model, target_model, row_idx_1b, col_idx_1b, cell_dict, out_delta):
        """
        Evalúa una celda de la matriz source|target.

        No modifica directamente la intersección.
        Solo acumula fuerza sobre out_delta.
        """
        if not isinstance(cell_dict, dict):
            return

        if cell_dict.get("type") != "rules_v2":
            return

        trend = getattr(source_model, "trends", None)

        if not isinstance(trend, list) or len(trend) != 5:
            trend = [0, 0, 0, 0, 0]

        data = cell_dict.get("data", [])
        ok, eff = self.eval_rules_v2_data(data, trend)

        if not ok or eff is None:
            return

        prob = float(cell_dict.get("prob", 1.0) or 1.0)

        if prob < 1.0 and random.random() > prob:
            return

        intensity = float(cell_dict.get("int", 1.0) or 1.0)

        r0 = int(row_idx_1b) - 1
        c0 = int(col_idx_1b) - 1

        if not (0 <= r0 < 5 and 0 <= c0 < 5):
            return

        prop_row = PROP_KEYS[r0]
        prop_col = PROP_KEYS[c0]

        source_prev = getattr(source_model, "prev_props", None) or {}
        moderador = float(source_prev.get(prop_row, self.E_EQUILIBRIO))
        moderador = self._sanitize_input_value(moderador)

        fuerza = self.base_step * (moderador / self.K_MAX) * intensity
        delta_fuerza = float(eff) * fuerza

        out_delta[prop_col] = float(out_delta.get(prop_col, 0.0)) + delta_fuerza

    def calcular_impacto_entre_factores(self, source_model, target_model):
        """
        Devuelve las fuerzas generadas por source_model hacia target_model.
        """
        self._ensure_state(source_model)
        self._ensure_state(target_model)

        out_delta = self._zero_props_dict()

        source_comp = (getattr(source_model, "componente", None) or "").strip()
        target_comp = (getattr(target_model, "componente", None) or "").strip()

        if not source_comp or not target_comp:
            return out_delta

        key = f"{source_comp}|{target_comp}"
        matrix = self.rules_db.get(key)

        if not isinstance(matrix, dict):
            return out_delta

        for row_str, cols in matrix.items():
            if not isinstance(cols, dict):
                continue

            for col_str, cell in cols.items():
                try:
                    self._apply_directional_cell(
                        source_model=source_model,
                        target_model=target_model,
                        row_idx_1b=int(row_str),
                        col_idx_1b=int(col_str),
                        cell_dict=cell,
                        out_delta=out_delta,
                    )
                except Exception:
                    continue

        return out_delta

    # ================================================================
    # 5) Dinámica homeostática de intersecciones
    # ================================================================
    def _ensure_intersection_state(self, inter_model):
        """
        Inicializa o normaliza el estado dinámico de una intersección.

        IntersectionModel ya declara props, prev_props y trends,
        pero este método se conserva como defensa ante proyectos viejos,
        datos incompletos o reconstrucciones parciales.
        """
        if getattr(inter_model, "props", None) is None or not isinstance(inter_model.props, dict):
            inter_model.props = self._equilibrium_props_dict()

        for k in PROP_KEYS:
            if k not in inter_model.props:
                inter_model.props[k] = self.E_EQUILIBRIO

        if not isinstance(getattr(inter_model, "prev_props", None), dict) or not inter_model.prev_props:
            inter_model.prev_props = dict(inter_model.props)

        for k in PROP_KEYS:
            if k not in inter_model.prev_props:
                inter_model.prev_props[k] = float(inter_model.props.get(k, self.E_EQUILIBRIO))

        if not isinstance(getattr(inter_model, "trends", None), list) or len(inter_model.trends) != 5:
            inter_model.trends = [0, 0, 0, 0, 0]

    def _compute_lambda_intersection(self, inter_model, parent_models) -> float:
        """
        Resiliencia dinámica de la intersección heredada de los padres.
        """
        c_mant_padres = [
            float(getattr(m, "coef_mantenimiento", 1.0) or 1.0)
            for m in parent_models
        ]

        c_mant = sum(c_mant_padres) / len(c_mant_padres) if c_mant_padres else 1.0
        c_val = self._avg_coef_valoracion(parent_models)

        mc_actual = float(inter_model.prev_props.get("masa_critica", self.E_EQUILIBRIO))
        mc_actual = self._sanitize_input_value(mc_actual)

        lambda_dinamico = (
            0.015
            * c_mant
            * (1.0 + c_val)
            * max(0.5, mc_actual / self.E_EQUILIBRIO)
        )

        return max(0.0, lambda_dinamico)

    def procesar_interseccion(self, inter_model):
        """
        Procesa una intersección.

        La intersección recibe fuerzas desde todas las relaciones direccionales
        entre sus factores padre, y luego se actualiza con la misma lógica
        acotada-homeostática que los factores.
        """
        if inter_model is None or getattr(inter_model, "key", None) is None:
            return

        parent_ids = list(getattr(inter_model.key, "parent_ids", ()) or ())

        parent_models = []

        for fid in parent_ids:
            fm = self.factors.get(fid)

            if fm is not None and getattr(fm, "alive", True):
                self._ensure_state(fm)
                parent_models.append(fm)

        if len(parent_models) < 2:
            return

        self._ensure_intersection_state(inter_model)

        # Snapshot estable de la iteración anterior
        inter_model.prev_props = dict(inter_model.props)

        # 1. Acumular fuerzas de todas las relaciones cruzadas
        total_balance = self._zero_props_dict()
        relation_count = 0

        n = len(parent_models)

        for i in range(n):
            for j in range(n):
                if i == j:
                    continue

                delta_dir = self.calcular_impacto_entre_factores(
                    parent_models[i],
                    parent_models[j],
                )

                if self._delta_has_signal(delta_dir):
                    total_balance = self._sum_props_dicts(total_balance, delta_dir)
                    relation_count += 1

        # 2. Promediar impactos para evitar que las intersecciones de mayor orden
        # exploten solo por tener más relaciones.
        fuerzas_externas = self._zero_props_dict()

        if relation_count > 0:
            for k in PROP_KEYS:
                fuerzas_externas[k] = total_balance[k] / relation_count

        # 3. Resiliencia heredada
        c_val = self._avg_coef_valoracion(parent_models)
        lambda_dinamico = self._compute_lambda_intersection(inter_model, parent_models)

        nuevas_props = {}

        for i, prop in enumerate(PROP_KEYS):
            valor_actual = float(inter_model.prev_props.get(prop, self.E_EQUILIBRIO))
            valor_actual = self._sanitize_input_value(valor_actual)

            F_neto = float(fuerzas_externas.get(prop, 0.0))

            F_res = -lambda_dinamico * (valor_actual - self.E_EQUILIBRIO)

            F_efectiva = F_neto + F_res

            nuevo_valor = self._bounded_step(valor_actual, F_efectiva)
            nuevas_props[prop] = nuevo_valor

            delta_real = nuevo_valor - valor_actual
            inter_model.trends[i] = self._trend_from_delta(delta_real)

        inter_model.props.update(nuevas_props)

        inter_model.name = self._build_intersection_name(parent_models)
        inter_model.order = len(parent_models)
        inter_model.coef_valoracion = c_val
        inter_model.iteration = self.iteracion

    def procesar_intersecciones(self):
        for inter in self.intersections.all():
            try:
                self.procesar_interseccion(inter)
            except Exception:
                continue

    # ================================================================
    # 6) Tick interno principal
    # ================================================================
    def run_step_internal_only(self):
        """
        Ejecuta un tick completo del motor:

        1. Procesa factores vivos.
        2. Procesa intersecciones.
        3. Incrementa iteración.
        """
        for m in self.factors.alive_models():
            self.procesar_factor_interno(m)

        self.procesar_intersecciones()

        self.iteracion += 1
        print(f"Iteración {self.iteracion} completada (Modelo Homeostático Acotado).")

        return True