#Import Modelo y gestor de factores
from core.factor_registry import FactorRegistry
from core.factor_model import FactorModel, PROP_KEYS 

from core.intersection_model import IntersectionModel
from core.intersection_registry import IntersectionRegistry

import random
import json
import os



class SimulationEngine:
    def __init__(self, factor_registry: FactorRegistry, intersection_registry: IntersectionRegistry, rules_db):
        self.factors = factor_registry
        self.intersections = intersection_registry
        self.rules_db = rules_db  # dict: {"COMP|COMP": {"1": {"2": {...}, ...}, ...}, ...}

        # parámetros
        self.threshold = 0.1
        self.base_step = 0.1      # fuerza base (como venías usando)
        self.iteracion = 0

    # ================================================================
    # 0) Estado mínimo
    # ================================================================
    def _ensure_state(self, model):
        if not isinstance(getattr(model, "props", None), dict):
            model.props = {}

        if not isinstance(getattr(model, "prev_props", None), dict) or not model.prev_props:
            model.prev_props = dict(model.props)

        if not isinstance(getattr(model, "trends", None), list) or len(model.trends) != 5:
            # si por algún motivo falta, arrancamos con ceros
            model.trends = [0, 0, 0, 0, 0]

    # ================================================================
    # 1) Coeficientes
    # ================================================================
    def aplicar_coeficientes(self, model):
        """
        Aplica:
        - coef_crecimiento a masa_critica (idx 0)
        - coef_mantenimiento a calidad      (idx 2)

        Fórmula (simple): v = v * coef
        """
        self._ensure_state(model)

        cg = float(getattr(model, "coef_crecimiento", 1.0) or 1.0)
        cm = float(getattr(model, "coef_mantenimiento", 1.0) or 1.0)

        # masa_critica
        k_mc = PROP_KEYS[0]
        v_mc = float(model.props.get(k_mc, 0.0))
        model.props[k_mc] = max(0.0, min(7.0, v_mc * cg))  # Limita a 7 el valor de la masa critica

        # calidad
        k_ca = PROP_KEYS[2]
        v_ca = float(model.props.get(k_ca, 0.0))
        model.props[k_ca] = max(0.0, min(7.0, v_ca * cm))  # Limita a 7 el valor de la calidad

    # ================================================================
    # 2) Tendencias + commit
    # ================================================================
    def actualizar_tendencias_y_commit(self, model, threshold: float = None) -> list:
        """
        - Calcula trends comparando props vs prev_props
        - Guarda model.trends
        - Commit: model.prev_props = copia(model.props)
        """
        self._ensure_state(model)
        thr = self.threshold if threshold is None else threshold

        prev = model.prev_props
        cur = model.props

        trends = [0] * 5
        for i, key in enumerate(PROP_KEYS):
            a = float(prev.get(key, 0.0))
            b = float(cur.get(key, 0.0))
            d = b - a

            if d > thr:
                trends[i] = 1
            elif d < -thr:
                trends[i] = -1
            else:
                trends[i] = 0

        model.trends = trends
        model.prev_props = dict(model.props)  # commit (copia)
        return trends

    # ================================================================
    # 3) Evaluación rules_v2 (N condiciones + conectores mezclados)
    #    data ejemplo:
    #      [[-1,1,1]]
    #      [[1,1,1], 'OR', [-1,1,1]]
    #      [[1,1,1], 'AND', [1,3,-1], 'AND', [1,2,-1]]
    # ================================================================
    def _is_triplet(self, x) -> bool:
        return isinstance(x, list) and len(x) == 3 and all(isinstance(v, (int, float)) for v in x)

    def _cond_eval(self, triplet, trend):
        """
        triplet = [eff, driver, req]
          driver: 1..5 (indice 1-based)
          req: -1/0/1
        """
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
        Shunting-yard: infix -> postfix
        Precedencia elegida: AND > XOR > OR
        """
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
        """
        Stack items: (ok: bool, eff: int|None)
        Reglas para elegir eff:
          - OR: si ambos true, prioridad izquierda
          - AND: si ambos true, prioridad izquierda
          - XOR: true si exactamente uno true, eff del que disparó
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
                # algunos datos pueden venir como [[triplet]]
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

        # casos simples
        if len(data) == 1:
            x = data[0]
            if isinstance(x, list) and len(x) == 1 and self._is_triplet(x[0]):
                return self._cond_eval(x[0], trend)
            if self._is_triplet(x):
                return self._cond_eval(x, trend)

        postfix = self._to_postfix(data)
        return self._eval_postfix(postfix, trend)

    # ================================================================
    # 4) Aplicar una celda interna (fila, columna) con prob / int
    # ================================================================
    def _apply_internal_cell(self, model, trend, row_idx_1b, col_idx_1b, cell_dict):
        """
        model: FactorModel
        trend: model.trends (vigente)
        row_idx_1b / col_idx_1b: 1..5
        cell_dict: {'type':'rules_v2', 'data': [...], 'int':1.0, 'prob':1.0}
        """
        if not isinstance(cell_dict, dict):
            return
        if cell_dict.get("type") != "rules_v2":
            return

        data = cell_dict.get("data", [])
        ok, eff = self.eval_rules_v2_data(data, trend)
        if not ok or eff is None:
            return

        # probabilidad
        prob = float(cell_dict.get("prob", 1.0) or 1.0)
        print("Probabilidad de disparo:", prob)
        numero = random.random()
        if prob < 1.0 and numero > prob:
            print(numero)
            return

        intensity = float(cell_dict.get("int", 1.0) or 1.0)

        r0 = int(row_idx_1b) - 1
        c0 = int(col_idx_1b) - 1
        if not (0 <= r0 < 5 and 0 <= c0 < 5):
            return

        prop_row = PROP_KEYS[r0]  # moderador
        prop_col = PROP_KEYS[c0]  # afectada

        props = model.props
        moderador = float(props.get(prop_row, 0.0))

        # fuerza como habíamos usado: base_step * (moderador/7) * intensity
        fuerza = self.base_step * (moderador / 7.0) * intensity
        delta = float(eff) * fuerza

        new_val = float(props.get(prop_col, 0.0)) + delta
        props[prop_col] = max(0.0, min(7.0, new_val))
        model.props = props

    # ================================================================
    # 5) Reglas internas A|A
    # ================================================================
    def aplicar_reglas_internas(self, model):
        self._ensure_state(model)

        comp = (getattr(model, "componente", None) or "").strip()
        if not comp:
            return

        key = f"{comp}|{comp}"
        matrix = self.rules_db.get(key)
        if not isinstance(matrix, dict):
            return

        trend = model.trends  # USAR tendencias vigentes del factor

        for row_str, cols in matrix.items():
            if not isinstance(cols, dict):
                continue
            for col_str, cell in cols.items():
                try:
                    self._apply_internal_cell(
                        model,
                        trend,
                        row_idx_1b=int(row_str),
                        col_idx_1b=int(col_str),
                        cell_dict=cell
                    )
                except Exception:
                    continue

    # ================================================================
    # 6) Paso completo por factor (lo que llamás cada iteración)
    # ================================================================
    def procesar_factor_interno(self, model):
        """
        Flujo:
          1) coeficientes (MC y Calidad)
          2) reglas internas (A|A) usando model.trends vigente
          3) actualizar tendencias por delta (prev_props vs props) y commit
        """
        self._ensure_state(model)

        self.aplicar_coeficientes(model)
        self.aplicar_reglas_internas(model)
        self.actualizar_tendencias_y_commit(model)

        # opcional
        try:
            model.compute_intelligence()
        except Exception:
            pass

    # ================================================================
    # 7) Tick interno (todos los factores)
    # ================================================================
    def run_step_internal_only(self):
        for m in self.factors.alive_models():
            self.procesar_factor_interno(m)
        self.iteracion += 1
        print(f"Iteración {self.iteracion} completada.")
        return True