"""PER-B: cálculo puro + integración del método real de Main_Frame, sin abrir Qt.

La prueba estructural NO reemplaza la revisión visual de PyQt en Windows.
"""
from __future__ import annotations

import ast
import copy
import importlib.util
import pathlib
import sys
from types import SimpleNamespace

ROOT = pathlib.Path(__file__).resolve().parents[2]
METRICAS = ROOT / 'urban_interfaces/core/models/metricas_vinculo.py'
MAIN = ROOT / 'urban_interfaces/ui/main_frame.py'


def modulo_desde_archivo(ruta):
    spec = importlib.util.spec_from_file_location('per_b_metricas', ruta)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def extraer_metodo_real(code, method, namespace):
    tree = ast.parse(code)
    classes = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'Main_Frame']
    assert len(classes) == 1, 'No se encontró Main_Frame'
    methods = [n for n in classes[0].body if isinstance(n, ast.FunctionDef) and n.name == method]
    assert len(methods) == 1, f'No se encontró {method}'
    node = copy.deepcopy(methods[0])
    node.decorator_list = []
    shell = ast.ClassDef(name='Host', bases=[], keywords=[], body=[node], decorator_list=[])
    parsed = ast.fix_missing_locations(ast.Module(body=[shell], type_ignores=[]))
    exec(compile(parsed, str(MAIN), 'exec'), namespace)
    return namespace['Host']


def run():
    results = {}
    def check(key, condition, detail=''):
        results[key] = bool(condition)
        print(f'  {key:48}: {"APROBADO" if condition else "NO_APROBADO"}' + (f' · {detail}' if detail else ''))

    met = modulo_desde_archivo(METRICAS)
    Host = extraer_metodo_real(MAIN.read_text(encoding='utf-8'), '_permeabilidad_derivada_interfase', {
        'calcular_permeabilidad_interfase': met.calcular_permeabilidad_interfase
    })

    def simulate(perms, *, missing=(), bogus_intersection=False):
        ids = [i for i, _ in perms]
        factors = {int(i): SimpleNamespace(permeabilidad=str(p), alive=True) for i,p in perms}
        for fid in missing:
            factors.pop(fid, None)
        intersections = {} if bogus_intersection else {'I:'+'-'.join(map(str,ids)): SimpleNamespace(parent_ids=tuple(ids))}
        host = Host()
        host.view = SimpleNamespace(
            factor_registry=SimpleNamespace(get=factors.get),
            intersection_registry=SimpleNamespace(get=intersections.get),
        )
        before = [(i, f.permeabilidad) for i, f in factors.items()]
        output = host._permeabilidad_derivada_interfase('I:'+'-'.join(map(str,ids)))
        after = [(i, f.permeabilidad) for i, f in factors.items()]
        return output, before == after

    for key, perms, expected in [
        ('dos_abiertos', [(1,'Abierto'),(2,'Abierto')], 'Abierta (+5.00)'),
        ('dos_cerrados', [(1,'Cerrado'),(2,'Cerrado')], 'Cerrada (-5.00)'),
        ('uno_y_uno_balanceada', [(1,'Abierto'),(2,'Cerrado')], 'Balanceada (0.00)'),
        ('dos_abiertos_un_cerrado', [(1,'Abierto'),(2,'Abierto'),(3,'Cerrado')], 'Semiabierta (+1.67)'),
        ('dos_cerrados_un_abierto', [(1,'Cerrado'),(2,'Cerrado'),(3,'Abierto')], 'Semicerrada (-1.67)'),
        ('limite_abierta_2_5', [(1,'Abierto'),(2,'Abierto'),(3,'Abierto'),(4,'Cerrado')], 'Abierta (+2.50)'),
        ('limite_cerrada_menos_2_5', [(1,'Cerrado'),(2,'Cerrado'),(3,'Cerrado'),(4,'Abierto')], 'Cerrada (-2.50)'),
    ]:
        (texto, tooltip), unchanged = simulate(perms)
        check(key, texto == expected and 'Factor ' in tooltip and unchanged, texto)

    (display, tip), unchanged = simulate([(1,'Abierto'),(2,'Cerrado')])
    check('balanceada_no_equivale_a_sin_datos', display.startswith('Balanceada') and 'compensan' in tip and unchanged)
    (display, tip), unchanged = simulate([(1,'Abierto'),(2,'Cerrado')], missing=(2,))
    check('factor_faltante_no_es_balanceada', display == 'No disponible' and unchanged)
    (display, tip), unchanged = simulate([(1,'Abierto'),(2,'Indefinida')])
    check('permeabilidad_invalida_no_es_cerrada', display == 'No disponible' and unchanged)
    (display, tip), unchanged = simulate([(1,'Abierto'),(2,'Cerrado')], bogus_intersection=True)
    check('interfase_ausente_no_es_balanceada', display == 'No disponible' and unchanged)

    source = MAIN.read_text(encoding='utf-8')
    tree = ast.parse(source)
    cl = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'Main_Frame')
    panel = next(n for n in cl.body if isinstance(n, ast.FunctionDef) and n.name == '_update_properties_panel')
    panel_source = ast.get_source_segment(source, panel)
    check('panel_consulta_dinamica_de_interfase', '_permeabilidad_derivada_interfase(selected_id)' in panel_source)
    check('panel_texto_y_tooltip', 'setText(texto_perm)' in panel_source and 'setToolTip(detalle_perm)' in panel_source)
    check('panel_mantiene_valor_de_factor', 'setText(get_str("tipo_permeabilidad"))' in panel_source)
    check('panel_limpia_tooltip', 'setToolTip("")' in panel_source)

    # Media de bordes es otra etapa; aquí no se incorpora ni calcula.
    ok = all(results.values())
    print('\nRESULTADO PER-B (lógica/estructura): ' + ('APROBADO' if ok else 'NO_APROBADO'))
    print('NOTA: sigue pendiente verificar visualmente el panel en la aplicación real.')
    return int(not ok)


if __name__ == '__main__':
    sys.exit(run())
