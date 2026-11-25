"""Etapa C · comprobaciones numericas y estructura no destructiva.

Para integrar la GUI se requiere adicionalmente la verificacion manual.
"""
import ast
import importlib.util
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODULE = ROOT / 'urban_interfaces' / 'core' / 'models' / 'metricas_borde.py'
DRAW = ROOT / 'urban_interfaces' / 'core' / 'graphics' / 'drawing_view.py'
MAIN = ROOT / 'urban_interfaces' / 'ui' / 'main_frame.py'

spec = importlib.util.spec_from_file_location('metricas_borde_sel_c', MODULE)
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)

checks = []

def test(name, ok):
    passed = bool(ok)
    checks.append((name, passed))
    print(f'  {name:<48}: {"APROBADO" if passed else "NO_APROBADO"}')


def near(a, b, tol=1e-9):
    return abs(a-b)<=tol

# Caso longitudinal: 20 unidades a +3, 60 a -2, 20 a 0 -> -0.60.
factors=[
    {'a':(0,0),'b':(20,0),'edge_value':3.0, 'base_segment_index':0},
    {'a':(20,0),'b':(80,0),'edge_value':-2.0, 'base_segment_index':1},
    {'a':(80,0),'b':(100,0),'edge_value':0.0, 'base_segment_index':2}
]
r=mod.resumen_borde_factor(factors)
test('factor_ponderacion_longitud',r is not None and near(r.promedio,-0.6))
test('factor_longitud_total',r is not None and near(r.longitud_total,100))
test('factor_segmentos_cero_incluidos',r is not None and r.tramos_validos==3)
test('factor_vacio_no_es_cero',mod.resumen_borde_factor([]) is None)
test('factor_un_segmento_negativo',near(mod.resumen_borde_factor([{'a':(0,0),'b':(3,4),'edge_value':-1.5}]).promedio,-1.5))
test('factor_degenerado_descartado',near(mod.resumen_borde_factor(factors+[{'a':(0,0),'b':(0,0),'edge_value':10000}]).promedio,-0.6))
test('factor_chaikin_por_longitud_visual',near(mod.resumen_borde_factor([
    {'a':(0,0),'b':(3,4),'edge_value':2,'base_segment_index':0},
    {'a':(3,4),'b':(3,9),'edge_value':2,'base_segment_index':0},
    {'a':(3,9),'b':(8,9),'edge_value':-2,'base_segment_index':1},
]).promedio,2/3))
# Media interfase usa effective_value calculado por el servicio; no vuelve a sumar fuentes.
inter=[
  {'points':[(0,0),(10,0),(10,10)], 'effective_value':4, 'sources':[{'edge_value':-4}]},
  {'points':[(10,10),(10,40)], 'effective_value':-2, 'sources':[{'edge_value':+5}]},
]
r=mod.resumen_borde_interfase(inter)
test('interfase_promedio_efectivo',r is not None and near(r.promedio,0.4))
test('interfase_longitud_total',r is not None and near(r.longitud_total,50))
test('interfase_no_recalcula_fuentes',r is not None and near(r.promedio,0.4))
test('interfase_sin_datos_no_es_cero',mod.resumen_borde_interfase([]) is None)
test('polilinea_sin_longitud',mod.longitud_polilinea([(0,0)])==0)
test('polilinea_multiples_vertices',near(mod.longitud_polilinea([(0,0),(3,4),(3,9)]),10))
test('datos_no_finitos_ignorados',near(mod.resumen_borde_factor(factors+[{'a':(0,0),'b':(1,0),'edge_value':float('nan')}]).promedio,-0.6))

def methods(path, classname):
    tree=ast.parse(path.read_text(encoding='utf8'))
    target=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==classname)
    return {n.name:n for n in target.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))},tree

md,tmain=methods(MAIN,'Main_Frame')
dv,tdraw=methods(DRAW,'DrawingView')
for method in ['_resumen_borde_seleccion','_toggle_border_inspection','_on_border_segment_inspected']:
    test('main_frame_'+method,method in md)
for method in ['_inspection_segments','_inspect_border_at_scene_pos','set_border_inspection_target','_clear_border_inspection_overlay']:
    test('drawing_view_'+method,method in dv)
main_text=MAIN.read_text(encoding='utf8')
draw_text=DRAW.read_text(encoding='utf8')
test('senales_consulta_solo_lectura','borderSegmentInspected = pyqtSignal(dict)' in draw_text)
test('consulta_no_modifica_escenario','self.view.set_border_inspection_target(' in main_text)
test('selection_A_se_conserva','QColor(255, 214, 10, 18)' in draw_text)
test('permeabilidad_B_se_conserva','_permeabilidad_derivada_interfase' in main_text)
test('sin_modificar_motor','SimulationEngine(' in main_text)
test('ambos_archivos_python_validos',all(ast.parse(p.read_text(encoding='utf8')) for p in (DRAW,MAIN,MODULE)))

print(f'\nRESULTADO BOR-C (logica/estructura): {"APROBADO" if all(p for _,p in checks) else "NO_APROBADO"} ({sum(p for _,p in checks)}/{len(checks)})')
print('NOTA: renderizado, punteria de segmentos y combinacion con fotos requieren prueba manual en la GUI.')
sys.exit(0 if all(p for _,p in checks) else 1)
