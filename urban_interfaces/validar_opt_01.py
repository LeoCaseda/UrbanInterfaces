#!/usr/bin/env python3
"""OPT-01: comprobaciones estáticas y lectura del diagnóstico nuevo.

No sustituye la prueba real de carga de la GUI.
"""
from __future__ import annotations
import argparse
import ast
import hashlib
import json
from pathlib import Path

CORREGIDO_SHA = "263c5d0064a165741bc3779a15d86448a51c43e27eab58ae3c8c63c413195bab"


def encontrar_metodo(source, nombre):
    tree = ast.parse(source)
    return next((n for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name == nombre), None)


def llamadas_refresh(metodo):
    return [n for n in ast.walk(metodo)
            if isinstance(n,ast.Call)
            and isinstance(n.func,ast.Attribute)
            and n.func.attr == "refresh_intersections"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--diagnostico",default=None, help="JSON del diagnóstico nuevo ejecutado con --ticks 0")
    args = p.parse_args()
    main_file = Path('ui/main_frame.py')
    view_file = Path('core/graphics/drawing_view.py')
    if not (main_file.is_file() and view_file.is_file()):
        print('ERROR: Ejecutar desde la raíz del repositorio (faltan archivos).')
        return 2
    data=main_file.read_bytes()
    ok_hash = hashlib.sha256(data).hexdigest() == CORREGIDO_SHA
    load_main = encontrar_metodo(data.decode('utf-8'), '_load_project_from_path')
    load_view = encontrar_metodo(view_file.read_text(encoding='utf-8'), 'load_scene_from_data')
    ok_main = load_main is not None and len(llamadas_refresh(load_main)) == 0
    ok_view = load_view is not None and len(llamadas_refresh(load_view)) == 1
    try:
        compile(data, str(main_file), 'exec')
        ok_syntax = True
    except SyntaxError:
        ok_syntax=False
    for name,ok in (('hash_de_fuente_esperado',ok_hash),('main_frame_sin_refresco_redundante',ok_main),
                    ('drawing_view_mantiene_refresco',ok_view),('python_sintaxis_valida',ok_syntax)):
        print(f'{name:45}: {"APROBADO" if ok else "NO_APROBADO"}')
    static_ok = all((ok_hash,ok_main,ok_view,ok_syntax))
    if not args.diagnostico:
        print('OPT-01 (ESTRUCTURA):','APROBADO' if static_ok else 'NO_APROBADO')
        print('OPT-01 (GUI): PENDIENTE de ejecutar diagnosticar_pf_01.py --ticks 0 y cotejar el JSON.')
        return 0 if static_ok else 1
    path=Path(args.diagnostico)
    try:
        log=json.loads(path.read_text(encoding='utf-8'))
    except Exception as e:
        print('ERROR leyendo diagnóstico:',e)
        return 2
    events=log.get('refresh_intersections_durante_carga',[])
    times=log.get('tiempos_generales',{})
    checks={
        'un_solo_refresco_en_carga':len(events)==1,
        'carga_30_factores':times.get('factores_cargados')==30,
        'carga_40_interfases':times.get('interfases_cargadas')==40,
        'proyecto_intacto':log.get('proyecto_intacto') is True,
        'diagnostico_sin_errores':log.get('estado')=='COMPLETO' and not log.get('error'),
    }
    for name,ok in checks.items():
        print(f'{name:45}: {"APROBADO" if ok else "NO_APROBADO"}')
    seconds=float(times.get('carga_sincrona_ms',0))/1000
    print(f'Carga después de OPT-01: {seconds:.3f} s | base anterior: 24.281 s')
    print('OPT-01 (cotejo diagnóstico):', 'APROBADO' if static_ok and all(checks.values()) else 'NO_APROBADO')
    return 0 if static_ok and all(checks.values()) else 1


if __name__=='__main__':
    raise SystemExit(main())
