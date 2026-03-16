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
        self.base_step = 0.01      # fuerza base (como venías usando)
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
        - coef_mantenimiento a calidad    (idx 2)

        Con probabilidad 50/50:
        - el coeficiente aumenta el valor
        - el coeficiente lo reduce
        """
        self._ensure_state(model)

        cg = float(getattr(model, "coef_crecimiento", 1.0) or 1.0)
        cm = float(getattr(model, "coef_mantenimiento", 1.0) or 1.0)

        # --------------------------------------------------
        # masa_critica
        # --------------------------------------------------
        k_mc = PROP_KEYS[0]
        v_mc = float(model.props.get(k_mc, 0.0))

        if random.random() < 0.5:
            nuevo_mc = v_mc * cg        # crecimiento
        else:
            nuevo_mc = v_mc / cg if cg != 0 else v_mc   # decrecimiento

        model.props[k_mc] = max(0.0, min(7.0, nuevo_mc))


        # --------------------------------------------------
        # calidad
        # --------------------------------------------------
        k_ca = PROP_KEYS[2]
        v_ca = float(model.props.get(k_ca, 0.0))

        if random.random() < 0.5:
            nuevo_ca = v_ca * cm        # mejora
        else:
            nuevo_ca = v_ca / cm if cm != 0 else v_ca   # deterioro

        model.props[k_ca] = max(0.0, min(7.0, nuevo_ca))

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
        numero = random.random()
        if prob < 1.0 and numero > prob:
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
        props[prop_col] = new_val
        #props[prop_col] = max(0.0, min(7.0, new_val))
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
    # 7) Helpers para intersecciones
    # ================================================================
    def _zero_props_dict(self):
        return {k: 0.0 for k in PROP_KEYS}

    def _sum_props_dicts(self, a: dict, b: dict) -> dict:
        out = self._zero_props_dict()
        for k in PROP_KEYS:
            out[k] = float(a.get(k, 0.0)) + float(b.get(k, 0.0))
        return out

    def _build_intersection_name(self, parent_models):
        names = [(m.nombre or f"Factor {m.factor_id}") for m in parent_models]
        return " ∩ ".join(names)

    # ================================================================
    # 8) Aplicar una celda direccional source -> target sobre acumulador
    # ================================================================
    def _apply_directional_cell(self, source_model, target_model, row_idx_1b, col_idx_1b, cell_dict, out_delta):
        """
        Evalúa una celda de la matriz source|target y, si dispara,
        ACUMULA el impacto en out_delta[prop_col].

        source_model: factor que dispara la regla (usa sus trends y su props como moderador)
        target_model: factor "destino" conceptual de la relación
                      (no se modifica directamente acá, pero se deja por claridad semántica)
        row_idx_1b / col_idx_1b: 1..5
        cell_dict: {'type':'rules_v2', 'data':[...], 'int':1.0, 'prob':1.0}
        out_delta: dict acumulador de impactos sobre la intersección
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
        numero = random.random()
        if prob < 1.0 and numero > prob:
            return

        intensity = float(cell_dict.get("int", 1.0) or 1.0)

        r0 = int(row_idx_1b) - 1
        c0 = int(col_idx_1b) - 1
        if not (0 <= r0 < 5 and 0 <= c0 < 5):
            return

        prop_row = PROP_KEYS[r0]   # moderador tomado del source
        prop_col = PROP_KEYS[c0]   # propiedad afectada en la interacción

        source_props = getattr(source_model, "props", None) or {}
        moderador = float(source_props.get(prop_row, 0.0))

        # Misma lógica que venías usando internamente:
        # fuerza = base_step * (moderador/7) * intensity
        #fuerza = self.base_step * (moderador / 7.0) * intensity
        fuerza = (moderador / 7.0) * intensity
        delta = float(eff) * fuerza

        out_delta[prop_col] = float(out_delta.get(prop_col, 0.0)) + delta

    # ================================================================
    # 9) Impacto dirigido entre dos factores: source -> target
    # ================================================================
    def calcular_impacto_entre_factores(self, source_model, target_model):
        """
        Calcula el impacto dirigido source -> target.

        - Busca reglas con clave: "{source.componente}|{target.componente}"
        - Evalúa usando source_model.trends
        - Usa source_model.props como moderador
        - NO modifica ni source ni target
        - Devuelve un dict con deltas por propiedad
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

        # Si no hay matriz, la relación es nula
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
                        out_delta=out_delta
                    )
                except Exception:
                    continue

        return out_delta

    # ================================================================
    # 10) Procesar UNA intersección de 2..n factores
    # ================================================================
    def procesar_interseccion(self, inter_model):
        """
        Procesa una IntersectionModel considerando TODOS los pares dirigidos
        entre sus factores padres:

            fi -> fj   para todo i != j

        Reglas:
        - cada relación usa una matriz binaria source|target
        - si la matriz no existe, impacto nulo
        - se suman todos los impactos
        - el resultado se guarda en inter_model.props
        """
        if inter_model is None or getattr(inter_model, "key", None) is None:
            return

        parent_ids = list(getattr(inter_model.key, "parent_ids", ()) or ())
        if len(parent_ids) < 2:
            inter_model.props = self._zero_props_dict()
            inter_model.parents_props = []
            inter_model.parent_names = []
            inter_model.coef_valoracion = 0.0
            inter_model.iteration = self.iteracion
            return

        parent_models = []
        for fid in parent_ids:
            fm = self.factors.get(fid)
            if fm is not None and getattr(fm, "alive", True):
                self._ensure_state(fm)
                parent_models.append(fm)

        # Si quedan menos de 2 factores válidos/vivos, la intersección no aporta
        if len(parent_models) < 2:
            inter_model.props = self._zero_props_dict()
            inter_model.parents_props = [dict(getattr(m, "props", {}) or {}) for m in parent_models]
            inter_model.parent_names = [(m.nombre or f"Factor {m.factor_id}") for m in parent_models]
            inter_model.coef_valoracion = (
                sum(float(m.coef_valoracion) for m in parent_models) / len(parent_models)
                if parent_models else 0.0
            )
            inter_model.iteration = self.iteracion
            return

        total_impact = self._zero_props_dict()

        # Todas las relaciones dirigidas fi -> fj con i != j
        n = len(parent_models)
        for i in range(n):
            source = parent_models[i]
            for j in range(n):
                if i == j:
                    continue

                target = parent_models[j]
                delta_dir = self.calcular_impacto_entre_factores(source, target)
                total_impact = self._sum_props_dicts(total_impact, delta_dir)

        # Guardar resultado en la intersección
        inter_model.props = total_impact
        inter_model.parents_props = [dict((m.props or {})) for m in parent_models]
        inter_model.parent_names = [(m.nombre or f"Factor {m.factor_id}") for m in parent_models]
        inter_model.name = self._build_intersection_name(parent_models)
        inter_model.order = len(parent_models)
        inter_model.coef_valoracion = sum(float(m.coef_valoracion) for m in parent_models) / len(parent_models)
        inter_model.iteration = self.iteracion

    # ================================================================
    # 11) Procesar TODAS las intersecciones registradas
    # ================================================================
    def procesar_intersecciones(self):
        """
        Recorre todas las IntersectionModel del registry y actualiza sus props
        según la suma de todas las interacciones binarias dirigidas entre los
        factores involucrados.
        """
        for inter in self.intersections.all():
            try:
                self.procesar_interseccion(inter)
            except Exception:
                continue
    
    
    # ================================================================
    # 12) Tick interno (todos los factores)
    # ================================================================
    def run_step_internal_only(self):
        # 1) dinámica interna de factores
        for m in self.factors.alive_models():
            self.procesar_factor_interno(m)

        # 2) dinámica de intersecciones
        self.procesar_intersecciones()

        self.iteracion += 1
        return True