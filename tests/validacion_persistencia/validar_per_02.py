#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PER-02: examinar fixtures negativos y comparar snapshot posterior a fallo A.

No abre ni manipula ventanas de Qt. La calificacion integral depende de evidencia
manual; no declara aprobado un flujo de error por tener fixtures validos.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
from typing import Any


def digest(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve(root: Path, path_str: str):
    path = Path(path_str)
    return (path if path.is_absolute() else root / path).resolve()


def eq(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isfinite(a) and math.isfinite(b) and math.isclose(a, b, rel_tol=0, abs_tol=1e-8)
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a) == set(b) and all(eq(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(eq(x, y) for x, y in zip(a, b))
    return a == b


def sha_resource(project: Path, data: dict):
    bg = data.get('background_image')
    if not isinstance(bg, str) or not bg:
        return None
    p = Path(bg)
    p = (p if p.is_absolute() else project.parent / p).resolve()
    return digest(p) if p.is_file() else None


def check():
    ap = argparse.ArgumentParser(description='Verificador estructural PER-02')
    ap.add_argument('--repo-root', type=Path, default=Path(__file__).resolve().parents[2])
    ap.add_argument('--fixtures-dir', default='tests/fixtures')
    ap.add_argument('--post-a', default='projects/PER-02_A_despues_error.json',
                    help='Archivo de prueba guardado desde el editor luego de error A (opcional).')
    ap.add_argument('--salida', default='tests/validacion_persistencia/resultados/PER-02_resultado.json')
    args = ap.parse_args()
    root = args.repo_root.resolve()
    fixtures = resolve(root, args.fixtures_dir)
    post = resolve(root, args.post_a)
    output = resolve(root, args.salida)

    report = {
        'caso': 'PER-02',
        'fecha_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'metodo': 'Inspeccion estructural de archivos negativos y snapshot opcional luego del error A',
        'observacion_gui': 'PENDIENTE_DE_COMPROBACION_MANUAL',
        'advertencia': 'El verificador NO abre los archivos desde Qt; no valida el comportamiento de la interfaz.',
        'comprobaciones_preparacion': {},
        'post_error_A': {'presente': post.is_file(), 'ruta': str(post)},
        'resultado_preparacion': 'NO_EJECUTADO',
        'resultado_integral': 'PENDIENTE_GUI',
    }
    print('\n=== PER-02 · EVIDENCIA DE APERTURAS INVALIDAS ===')
    checks = report['comprobaciones_preparacion']
    try:
        manifest_path = fixtures / 'PER-02_manifiesto.json'
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        source_path = Path(manifest['fuente'])
        source = json.loads(source_path.read_text(encoding='utf-8-sig'))
        checks['fuente_existente_e_intacta'] = (source_path.is_file() and digest(source_path) == manifest['sha256_fuente'])
        checks['plano_original_disponible'] = (sha_resource(source_path, source) == manifest['sha256_plano'])
        a = fixtures / 'PER-02_A_json_malformado.json'
        b = fixtures / 'PER-02_B_items_no_lista.json'
        c = fixtures / 'PER-02_C_plano_ausente.json'
        for key, p in [('A', a), ('B', b), ('C', c)]:
            checks[f'fixture_{key}_sin_modificaciones'] = p.is_file() and digest(p) == manifest['casos'][key]['sha256']
        try:
            json.loads(a.read_text(encoding='utf-8'))
            checks['A_sintaxis_invalida'] = False
        except json.JSONDecodeError:
            checks['A_sintaxis_invalida'] = True
        bdoc = json.loads(b.read_text(encoding='utf-8'))
        cdoc = json.loads(c.read_text(encoding='utf-8'))
        checks['B_items_no_es_lista'] = isinstance(bdoc, dict) and not isinstance(bdoc.get('items'), list)
        checks['B_plano_sigue_disponible'] = sha_resource(b, bdoc) == manifest['sha256_plano']
        checks['C_estructura_valida'] = (isinstance(cdoc.get('items'), list) and
                len(cdoc['items']) == len(source['items']) and
                isinstance(cdoc.get('factors'), list) and
                len(cdoc['factors']) == len(source['factors']))
        checks['C_plano_no_disponible'] = sha_resource(c, cdoc) is None
        checks['C_datos_originales_iguales'] = (eq(cdoc.get('items'), source.get('items')) and
                                                   eq(cdoc.get('factors'), source.get('factors')))
        if post.is_file():
            post_doc = json.loads(post.read_text(encoding='utf-8-sig'))
            data_keys = sorted(set(source) | set(post_doc) - {'background_image', 'version'})
            data_keys = [key for key in data_keys if key not in ('background_image', 'version')]
            comparisons = {key: eq(source.get(key), post_doc.get(key)) for key in data_keys}
            restored_image = sha_resource(post, post_doc)
            report['post_error_A'].update({
                'sha256': digest(post),
                'comparacion_por_seccion': comparisons,
                'mismo_contenido_funcional': all(comparisons.values()),
                'mismo_plano_base': restored_image == manifest['sha256_plano'],
            })
            # No se mezcla en precondiciones: es una observacion posterior GUI/guardar.
            report['post_error_A']['resultado'] = ('COINCIDE' if all(comparisons.values()) and
                                                    restored_image == manifest['sha256_plano'] else 'DIFERENCIAS')
        else:
            report['post_error_A']['resultado'] = 'NO_APORTADO'
        report['resultado_preparacion'] = 'APROBADO' if all(checks.values()) else 'NO_APROBADO'
        print('Proyecto original:', source_path)
        for name, good in checks.items():
            print(f'  {name:<40} : {"OK" if good else "FALLA"}')
        print('Snapshot posterior a error A:', report['post_error_A']['resultado'])
    except Exception as ex:
        report['resultado_preparacion'] = 'ERROR_DE_EJECUCION'
        report['error'] = f'{type(ex).__name__}: {ex}'
        print('ERROR:', report['error'])

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('RESULTADO PREPARACION:', report['resultado_preparacion'])
    print('RESULTADO PER-02 (integral): PENDIENTE_GUI')
    print('Archivo de evidencia:', output)
    return 0 if report['resultado_preparacion'] == 'APROBADO' else 1


if __name__ == '__main__':
    raise SystemExit(check())
