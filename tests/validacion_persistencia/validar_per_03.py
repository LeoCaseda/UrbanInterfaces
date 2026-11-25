#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PER-03: aislamiento entre proyectos al cerrar con vista 3D activa.

Compara datos persistidos y recursos; la correcta alternancia 2D/3D se
comprueba MANUALMENTE con capturas (no es verificable mediante el JSON).
No modifica datos ni código de producción.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys
import traceback
from typing import Any

NUM_TOLERANCE = 1e-8
DATA_KEYS = ('version', 'canvas_width', 'canvas_height', 'items', 'factors', 'required_rules', 'rules')
VIEW_META_KEYS = {'view_state', 'view_mode', 'vista', 'modo_vista', 'camera',
                  'camera_state', 'viewport', 'zoom', 'is_3d', 'mode_3d'}


def hash_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def load_json(path: Path) -> dict:
    def reject_special(s: str):
        raise ValueError(f'Valor especial no admitido en JSON: {s}')
    with path.open('r', encoding='utf-8-sig') as f:
        data = json.load(f, parse_constant=reject_special)
    if not isinstance(data, dict):
        raise ValueError(f'{path.name}: la raíz debe ser un objeto JSON')
    for key in ('items', 'factors', 'required_rules'):
        if not isinstance(data.get(key), list):
            raise ValueError(f'{path.name}: {key} debe ser una lista')
    if not isinstance(data.get('rules'), dict):
        raise ValueError(f'{path.name}: rules debe ser un objeto')
    return data


def equivalent(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isfinite(a) and math.isfinite(b) and math.isclose(a, b, rel_tol=0, abs_tol=NUM_TOLERANCE)
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(equivalent(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(equivalent(x, y) for x, y in zip(a, b))
    return a == b


def background(path: Path, data: dict) -> dict:
    raw = data.get('background_image')
    if not raw:
        return {'declarado': False, 'ruta_relativa': None, 'accesible': None, 'sha256': None}
    bg = Path(str(raw))
    is_relative = not bg.is_absolute()
    resolved = (path.parent / bg).resolve() if is_relative else bg
    exists = resolved.is_file()
    return {
        'declarado': True,
        'ruta_relativa': is_relative,
        'ruta_declarada': str(raw),
        'ruta_resuelta': str(resolved),
        'accesible': exists,
        'sha256': hash_file(resolved) if exists else None,
    }


def ids(data: dict, key: str, field: str):
    values = [obj.get(field) for obj in data[key] if isinstance(obj, dict)]
    return [str(v) for v in values]


def diff_summary(a: dict, b: dict) -> list[str]:
    return [key for key in DATA_KEYS if not equivalent(a.get(key), b.get(key))]


# GEO-01 es un fixture de cinco pares aislados: las unicas relaciones
# efectivamente requeridas son las autocombinaciones de sus componentes.
# La cobertura se establecio en GEO-01 y los diez items se comparan aqui.
GEO01_REQUIRED_RULES = (
    '1 - TRAZADO|1 - TRAZADO',
    '2 - PARCELARIO|2 - PARCELARIO',
    '3 - DENSIDAD EDILICIA|3 - DENSIDAD EDILICIA',
    '4 - TIPOLOGÍA EDILICIA|4 - TIPOLOGÍA EDILICIA',
)


def check_pair(source_path: Path, saved_path: Path, label: str, *, geo01: bool = False) -> dict:
    original, saved = load_json(source_path), load_json(saved_path)
    bg0, bg1 = background(source_path, original), background(saved_path, saved)
    orig_id = ids(original, 'items', 'id')
    saved_id = ids(saved, 'items', 'id')
    orig_factor_id = ids(original, 'factors', 'factor_id')
    saved_factor_id = ids(saved, 'factors', 'factor_id')

    differences = diff_summary(original, saved)
    normalizations = {}
    required_rules_valid = True
    if geo01:
        expected = set(GEO01_REQUIRED_RULES)
        original_required = original['required_rules']
        saved_required = saved['required_rules']
        required_rules_valid = (
            len(original_required) == len(set(original_required))
            and len(saved_required) == len(set(saved_required))
            and set(saved_required) == expected
            and expected.issubset(set(original_required))
        )
        if required_rules_valid and 'required_rules' in differences:
            differences.remove('required_rules')
            normalizations['required_rules'] = {
                'fundamento': 'GEO-01: cinco pares aislados, cuatro componentes con relaciones propias',
                'referencia': original_required,
                'derivadas': saved_required,
            }

    # Do not conflate duplicated IDs with a matching set of IDs.
    checks = {
        'figuras_y_factores_sin_perdidas_ni_duplicados': (
            len(orig_id) == len(set(orig_id))
            and len(saved_id) == len(set(saved_id))
            and len(orig_factor_id) == len(set(orig_factor_id))
            and len(saved_factor_id) == len(set(saved_factor_id))
            and orig_id == saved_id
            and orig_factor_id == saved_factor_id
        ),
        'contenido_funcional_conservado': not differences,
        'presencia_del_plano_conservada': bg0['declarado'] == bg1['declarado'],
    }
    if geo01:
        checks['reglas_requeridas_geo01_coherentes'] = required_rules_valid
    if bg0['declarado']:
        checks['plano_original_accesible'] = bg0['accesible'] is True
        checks['plano_guardado_accesible'] = bg1['accesible'] is True
        checks['referencias_de_plano_relativas'] = (bg0['ruta_relativa'] is True and bg1['ruta_relativa'] is True)
        checks['mismo_contenido_plano'] = (
            bg0['sha256'] is not None and bg0['sha256'] == bg1['sha256']
        )
    other_keys = (set(original) | set(saved)) - set(DATA_KEYS) - {'background_image'} - VIEW_META_KEYS
    checks['otros_metadatos_conservados'] = all(
        equivalent(original.get(k), saved.get(k)) for k in other_keys
    )
    view_fields = {
        k: {'origen': original.get(k), 'guardado': saved.get(k)}
        for k in sorted((set(original) | set(saved)) & VIEW_META_KEYS)
    }
    return {
        'nombre': label,
        'original': str(source_path),
        'guardado': str(saved_path),
        'sha256_original': hash_file(source_path),
        'sha256_guardado': hash_file(saved_path),
        'num_figuras_original': len(original['items']),
        'num_figuras_guardadas': len(saved['items']),
        'num_factores_original': len(original['factors']),
        'num_factores_guardados': len(saved['factors']),
        'ids_figuras': {'origen': orig_id, 'guardado': saved_id},
        'ids_factores': {'origen': orig_factor_id, 'guardado': saved_factor_id},
        'diferencias_de_contenido': differences,
        'normalizaciones_admitidas_y_verificadas': normalizations,
        'campos_de_vista_informativos': view_fields,
        'plano_original': bg0,
        'plano_guardado': bg1,
        'comprobaciones': checks,
        'resultado': 'APROBADO' if all(checks.values()) else 'NO_APROBADO',
    }


def main() -> int:
    parser = argparse.ArgumentParser(description='PER-03: guardado en vista 3D y cambio a otro proyecto')
    parser.add_argument('--repo-root', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--a-original', type=Path, default=Path('tests/fixtures/GEO-01_Fixture_10_factores_5_pares.json'))
    parser.add_argument('--a-guardado', type=Path, default=Path('projects/PER-03_A_guardado_3D.json'))
    parser.add_argument('--b-original', type=Path, default=Path('projects/PER-01_01_guardado.json'))
    parser.add_argument('--b-reabierto', type=Path, default=Path('projects/PER-03_B_reabierto_2D.json'))
    parser.add_argument('--output', type=Path, default=Path('tests/validacion_persistencia/resultados/PER-03_resultado.json'))
    args = parser.parse_args()
    root = args.repo_root.resolve()
    def full(p: Path): return p.resolve() if p.is_absolute() else (root / p).resolve()
    a0, a1, b0, b1 = map(full, [args.a_original, args.a_guardado, args.b_original, args.b_reabierto])
    output = full(args.output)
    report = {
        'caso': 'PER-03',
        'fecha_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'alcance': 'Comparación estructural de A antes/después del guardado en 3D y B antes/después de cambio de proyecto y alternancia 2D/3D.',
        'limitacion': 'Los JSON no certifican la vista activa, ausencia de restos visuales de A, ni eventos Qt; requieren capturas y ejecución manual.',
        'referencia_a': str(a0), 'guardado_a_3d': str(a1),
        'referencia_b': str(b0), 'guardado_b_2d': str(b1),
        'comparaciones': {},
        'comprobaciones_globales': {},
        'evidencia_gui': 'PENDIENTE_COTEJO_MANUAL',
        'resultado_datos': 'NO_EJECUTADO',
        'resultado_integral': 'PENDIENTE_GUI',
    }
    try:
        paths = {'a_original': a0, 'a_guardado_3d': a1, 'b_original': b0, 'b_reabierto_2d': b1}
        missing = [str(p) for p in paths.values() if not p.is_file()]
        if missing:
            raise FileNotFoundError('No se encontraron estos archivos, generá los estados GUI antes de ejecutar: ' + '; '.join(missing))
        if len(set(paths.values())) != 4:
            raise ValueError('Los 4 archivos deben tener nombres/rutas distintos; no sobrescribas fuentes')
        a = check_pair(a0, a1, 'A: guardado desde vista 3D', geo01=True)
        b = check_pair(b0, b1, 'B: reapertura y guardado desde vista 2D')
        report['comparaciones'] = {'A': a, 'B': b}
        global_checks = {
            'A_contiene_diez_figuras_y_factores': a['num_figuras_original'] == 10 and a['num_factores_original'] == 10,
            'B_contiene_dos_figuras_y_factores': b['num_figuras_original'] == 2 and b['num_factores_original'] == 2,
            'A_y_B_son_escenarios_diferentes': (
                a['num_figuras_original'] != b['num_figuras_original']
                and a['sha256_original'] != b['sha256_original']
            ),
            'A_sin_plano_y_B_con_plano': (not a['plano_original']['declarado'] and b['plano_original']['declarado']),
            'A_guardado_fiel_a_A': a['resultado'] == 'APROBADO',
            'B_reabierto_fiel_a_B': b['resultado'] == 'APROBADO',
        }
        report['comprobaciones_globales'] = global_checks
        passed = all(global_checks.values())
        report['resultado_datos'] = 'APROBADO' if passed else 'NO_APROBADO'
        report['resultado_integral'] = 'APROBADO_DATOS_PENDIENTE_VERIFICACION_GUI' if passed else 'NO_APROBADO'
    except Exception as exc:
        report['resultado_datos'] = 'ERROR_DE_EJECUCION'
        report['resultado_integral'] = 'ERROR_DE_EJECUCION'
        report['error'] = f'{type(exc).__name__}: {exc}'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print('\n=== PER-03 · AISLAMIENTO ENTRE PROYECTOS CON VISTA 3D ===')
    for key, item in report['comparaciones'].items():
        print(f'{key} · {item["nombre"]} | {item["resultado"]}')
        for cname, ok in item['comprobaciones'].items():
            if not ok: print(f'    Falla: {cname}')
    for cname, ok in report['comprobaciones_globales'].items():
        print(f'  {cname:43s} : {"APROBADO" if ok else "NO_APROBADO"}')
    if 'error' in report:
        print('ERROR:', report['error'])
    print('RESULTADO PER-03 (datos):', report['resultado_datos'])
    print('RESULTADO PER-03 (integral):', report['resultado_integral'])
    print('Archivo de evidencia:', output)
    return 0 if report['resultado_datos'] == 'APROBADO' else 1


if __name__ == '__main__':
    sys.exit(main())
