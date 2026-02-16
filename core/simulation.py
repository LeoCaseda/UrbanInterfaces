#Import Modelo y gestor de factores
from core.factor_registry import FactorRegistry
from core.factor_model import FactorModel

from core.intersection_model import IntersectionModel
from core.intersection_registry import IntersectionRegistry

import json
import os


class FactorSimulado:
    """
    Representa un agente/factor en la simulación con memoria de su estado anterior.
    """
    def __init__(self, nombre, propiedades_iniciales):
        # propiedades_iniciales: lista de 5 floats [MC, OR, CA, EN, DI]
        self.nombre = nombre
        # Aseguramos que los valores estén en rango 0-7
        self.props = [max(0.0, min(7.0, float(v))) for v in propiedades_iniciales]
        self.prev_props = list(self.props)
        
        # Vector de tendencia: [0, 0, 0, 0, 0] (1=Sube, -1=Baja, 0=Igual)
        self.trend = [0] * 5 

    def actualizar_tendencia(self):
        """
        Calcula la dirección del cambio respecto al paso anterior.
        """
        threshold = 0.01 # Umbral de sensibilidad
        for i in range(5):
            delta = self.props[i] - self.prev_props[i]
            if delta > threshold:
                self.trend[i] = 1
            elif delta < -threshold:
                self.trend[i] = -1
            else:
                self.trend[i] = 0
        
        # Actualizamos la "memoria" para el siguiente ciclo
        self.prev_props = list(self.props)

class SimulationEngine:
    def __init__(self, factores: FactorRegistry, intersecciones: IntersectionModel, rules):
        self.iteracion = 0 # Siempre inicia en 0 y luego va aumentado segun los calculos
        self.rules_db = rules # Diccionario optimizado
        self.factors = factores # Clase con todos los factores activos
        self.intersections = intersecciones # Clase con todas las intersecciones presentes
    
    def compute_factor_simulation(self):
        # Simula una iteracion del modelo completo
        for factor in self.factors:
            return False 
     
    def compute_intersection_simulation(self):
        for intersection in self.intersections:
            return False
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    def load_rules(self, json_path):
        """
        Carga el JSON con la estructura optimizada:
        { "FactorA|FactorB": [ (row, col, driver, req, eff), ... ] }
        """
        if not os.path.exists(json_path):
            print(f"Error: No se encontró {json_path}")
            return False

        try:
            with open(json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # Asumimos que el JSON ya viene en el formato compilado desde RulesFrame
            self.rules_db = data.get("reglas", {})
            return True
        except Exception as e:
            print(f"Error cargando reglas de simulación: {e}")
            return False

    def init_factors(self, factor_names, initial_values=None):
        """
        Inicializa los factores. 
        initial_values: dict { "TRAZADO": [1,2,3,4,5] }
        """
        self.factors.clear()
        for name in factor_names:
            vals = [0]*5
            if initial_values and name in initial_values:
                vals = initial_values[name]
            self.factors[name] = FactorSimulado(name, vals)

    def run_step(self, intersecciones):
        """
        Ejecuta un paso (tick) de la simulación.
        intersecciones: Lista de tuplas [("TRAZADO", "PARCELARIO"), ...] que se tocan.
        """
        # 1. Actualizar tendencias (Fase de Análisis)
        for f in self.factors.values():
            f.actualizar_tendencia()

        # 2. Aplicar Reglas (Fase de Interacción)
        for (nombre_A, nombre_B) in intersecciones:
            # Clave de búsqueda (Ajustar separador si usas '-')
            key = f"{nombre_A}|{nombre_B}" 
            
            # Si no existe regla directa, probamos la inversa o saltamos
            # (Depende de si tus reglas son direccionales o no)
            reglas = self.rules_db.get(key)
            if not reglas:
                continue

            agent_A = self.factors.get(nombre_A)
            agent_B = self.factors.get(nombre_B)
            if not agent_A or not agent_B: continue

            # Si es una lista, es una interacción estándar
            if isinstance(reglas, list):
                for rule in reglas:
                    # DESEMPAQUETADO DE TUPLA DE 5 ENTEROS
                    # row_idx: Fila (Propiedad de A que 'modera' - Opcional para cálculo)
                    # col_idx: Columna (Propiedad de B afectada)
                    # drv_idx: Disparador (Propiedad de A cuya tendencia miramos)
                    # req:     Tendencia requerida (-1, 0, 1)
                    # eff:     Efecto a aplicar (-1, 0, 1)
                    (row_idx, col_idx, drv_idx, req, eff) = rule

                    # LÓGICA CORE:
                    # "Si la tendencia de la Propiedad Driver de A coincide con lo requerido..."
                    if agent_A.trend[drv_idx] == req:
                        
                        # CALCULO MATEMÁTICO:
                        # Usamos row_idx para ponderar la fuerza según el valor actual de A
                        # (Si A tiene mucho valor en esa fila, el impacto es más fuerte)
                        valor_moderador = agent_A.props[row_idx]
                        fuerza = 0.1 * (valor_moderador / 7.0) 
                        
                        delta = eff * fuerza # (+1 o -1) * fuerza
                        
                        # Aplicar cambio a B (en la propiedad afectada col_idx)
                        nuevo_val = agent_B.props[col_idx] + delta
                        agent_B.props[col_idx] = max(0.0, min(7.0, nuevo_val))

            # Caso especial: Coeficientes (Diccionario)
            elif isinstance(reglas, dict) and reglas.get("type") == "coefficients":
                # Aquí aplicas lógica de crecimiento interno si A == B
                pass

        return self.factors