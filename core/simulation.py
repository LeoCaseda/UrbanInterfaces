#Import Modelo y gestor de factores
from core.factor_registry import FactorRegistry
from core.factor_model import FactorModel, PROP_KEYS 

from core.intersection_model import IntersectionModel
from core.intersection_registry import IntersectionRegistry

import random
import json
import os



class SimulationEngine:
    def __init__(self, factores: FactorRegistry, intersecciones: IntersectionRegistry, rules):
        self.iteracion = 0
        self.rules_db = rules          # lo que viene de generar_reglas_para_calculo()
        self.factors = factores        # FactorRegistry
        self.intersections = intersecciones  # IntersectionRegistry (no usado acá)

        # parámetros del “modelo”
        self.threshold = 0.01
        self.base_step = 0.1           # similar a tu prototipo de fuerza 0.1*(moderador/7)【turn1file8†L17-L26】

        # cache: componente -> factor_id(s) (opcional)
        # self._component_index = {}

    # -----------------------------
    # 1) Tendencias
    # -----------------------------
    def _compute_trend_vector(self, model) -> list:
        """
        Devuelve trend[5] con valores -1/0/1.
        - Si init_mode == "manual" y hay init_trends -> usa eso.
        - Si no -> calcula por delta entre props y prev_props.
        """
        trend = [0] * 5

        # manual (si existe)
        init_mode = (getattr(model, "init_mode", "auto") or "auto").strip().lower()
        init_trends = getattr(model, "init_trends", None)

        if init_mode == "manual" and isinstance(init_trends, dict):
            for k, v in init_trends.items():
                try:
                    idx = int(k)
                    if 0 <= idx < 5:
                        trend[idx] = int(v)
                except Exception:
                    pass
            return trend

        # auto por delta props vs prev_props
        prev = model.prev_props or {}
        cur = model.props or {}
        for i, prop_key in enumerate(PROP_KEYS):
            a = float(prev.get(prop_key, 0.0))
            b = float(cur.get(prop_key, 0.0))
            d = b - a
            if d > self.threshold:
                trend[i] = 1
            elif d < -self.threshold:
                trend[i] = -1
            else:
                trend[i] = 0
        return trend

    # -----------------------------
    # 2) Evaluación rules_v2
    # -----------------------------
    def _is_condition_triplet(self, x) -> bool:
        return (
            isinstance(x, list)
            and len(x) == 3
            and all(isinstance(v, (int, float)) for v in x)
        )

    def _eval_rules_v2_expr(self, expr, trend):
        """
        Evalúa expr del estilo:
          [ [eff, target, req] ]
          [ [eff, target, req], 'AND', [eff, target, req] ]
          [ [eff, target, req], 'OR',  [eff, target, req] ]
          [ [eff, target, req], 'XOR', [eff, target, req] ]

        Retorna: (ok: bool, eff: int|None)
        eff se toma del lado que “dispara” (en AND prioriza el izquierdo).
        """
        # expr puede venir como lista con 1 elemento que a su vez es un triplete
        if self._is_condition_triplet(expr):
            eff, target_raw, req = expr
            try:
                drv_idx = int(target_raw) - 1  # en tu compilación: driver_idx = target_raw - 1【turn1file2†L46-L53】
                req_i = int(req)
                eff_i = int(eff)
                if 0 <= drv_idx < 5 and trend[drv_idx] == req_i:
                    return True, eff_i
                return False, None
            except Exception:
                return False, None

        # lista wrapper: [[...]] (un solo cond)
        if isinstance(expr, list) and len(expr) == 1 and self._is_condition_triplet(expr[0]):
            return self._eval_rules_v2_expr(expr[0], trend)

        # binario: [left, OP, right]
        if isinstance(expr, list) and len(expr) == 3 and isinstance(expr[1], str):
            op = expr[1].strip().upper()
            left = expr[0]
            right = expr[2]

            ok_l, eff_l = self._eval_rules_v2_expr(left, trend)
            ok_r, eff_r = self._eval_rules_v2_expr(right, trend)

            if op == "AND":
                ok = ok_l and ok_r
                return (ok, eff_l if eff_l is not None else eff_r) if ok else (False, None)

            if op == "OR":
                ok = ok_l or ok_r
                if not ok:
                    return False, None
                # si ambos true, prioriza left
                return True, (eff_l if ok_l and eff_l is not None else eff_r)

            if op == "XOR":
                ok = (ok_l and not ok_r) or (ok_r and not ok_l)
                if not ok:
                    return False, None
                return True, (eff_l if ok_l else eff_r)

            # operador desconocido
            return False, None

        # formato inesperado
        return False, None

    # -----------------------------
    # 3) Aplicar una celda (fila,col)
    # -----------------------------
    def _apply_internal_cell(self, model, trend, row_idx_1b, col_idx_1b, cell_dict):
        """
        row_idx_1b, col_idx_1b: 1..5 (como vienen del JSON)
        cell_dict: {'type':'rules_v2','data':...,'int':...,'prob':...}
        """
        if not isinstance(cell_dict, dict):
            return

        if cell_dict.get("type") not in ("rules_v2", "rules"):
            return

        data = cell_dict.get("data", [])
        if not isinstance(data, list) or not data:
            return

        ok, eff = self._eval_rules_v2_expr(data, trend)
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

        # moderador = propiedad de la FILA
        r0 = int(row_idx_1b) - 1
        c0 = int(col_idx_1b) - 1
        if not (0 <= r0 < 5 and 0 <= c0 < 5):
            return

        prop_row = PROP_KEYS[r0]
        prop_col = PROP_KEYS[c0]

        cur = model.props or {}
        moderador = float(cur.get(prop_row, 0.0))

        # fuerza tipo prototipo: 0.1*(moderador/7)【turn1file8†L17-L26】
<<<<<<< HEAD
        fuerza =  (moderador) * intensity
        #fuerza = self.base_step * (moderador/7) * intensity
        delta = float(eff) * fuerza

        new_val = float(cur.get(prop_col, 0.0)) + delta
        ##new_val = max(0.0, min(1500, new_val))
=======
        fuerza = self.base_step * (moderador) * intensity
        delta = float(eff) * fuerza

        new_val = float(cur.get(prop_col, 0.0)) + delta
        # new_val = max(0.0, min(7.0, new_val))
>>>>>>> 2d223e58789f0a6377998da8112cdc0c5b28d7f8
        cur[prop_col] = new_val
        model.props = cur

    # -----------------------------
    # 4) Cálculo interno por factor
    # -----------------------------
    def compute_factor_internal_changes(self):
        """
        Aplica SOLO reglas internas: 'X|X' (ej: '1 - TRAZADO|1 - TRAZADO')
        usando la estructura filtrada de generar_reglas_para_calculo().【turn1file6†L9-L50】
        """
        alive = self.factors.alive_models()  # FactorRegistry.alive_models()【turn2file1†L24-L26】

        # Fase 1: tendencias “sincrónicas”
        trends_by_id = {}
        for m in alive:
            trends_by_id[int(m.factor_id)] = self._compute_trend_vector(m)

        # Fase 2: aplicar reglas internas por factor
        for m in alive:
            comp = (m.componente or "").strip()
            if not comp:
                continue

            key = f"{comp}|{comp}"
            matrix = self.rules_db.get(key)
            if not matrix or not isinstance(matrix, dict):
                continue

            trend = trends_by_id.get(int(m.factor_id), [0]*5)

            # matrix: { "1": { "2": cell, ... }, "2": {...}, ... }
            for row_str, cols in matrix.items():
                if not isinstance(cols, dict):
                    continue
                for col_str, cell in cols.items():
                    try:
                        self._apply_internal_cell(
                            m,
                            trend,
                            row_idx_1b=int(row_str),
                            col_idx_1b=int(col_str),
                            cell_dict=cell
                        )
                    except Exception:
                        continue

            # Al final del factor: “commit” del estado para la próxima iteración
            if (self.iteracion != 0):
                m.prev_props = dict(m.props or {})
            # m.props["masa_critica"] *= m.coef_crecimiento
            # m.props["calidad"] *= m.coef_mantenimiento
            try:
                m.compute_intelligence()  # recalcula I_raw y evaluacion_social【turn2file15†L49-L53】
            except Exception:
                pass

    # -----------------------------
    # 5) Método “tick” (si querés)
    # -----------------------------
    def run_step_internal_only(self):
        self.compute_factor_internal_changes()
        self.iteracion += 1
        print(f"Iteración {self.iteracion} completada.")
        return True

    