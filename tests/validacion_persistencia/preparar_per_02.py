#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PER-02: generar casos de apertura defectuosa sin modificar el proyecto fuente."""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(131072), b''):
            h.update(block)
    return h.hexdigest()


def canonical_path(root: Path, value: str) -> Path:
    p = Path(value)
    return (p if p.is_absolute() else root / p).resolve()


def write_if_new(path: Path, payload: bytes):
    # Nunca sobrescribir una evidencia ya existente cuyo contenido difiera.
    if path.exists():
        if path.read_bytes() != payload:
            raise FileExistsError(
                f'Ya existe {path} y su contenido difiere. Mover el caso anterior '
                'a archivo historico antes de preparar un nuevo lote.'
            )
        return 'YA_EXISTIA_IDENTICO'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return 'CREADO'


def serial(obj) -> bytes:
    return (json.dumps(obj, indent=2, ensure_ascii=False) + '\n').encode('utf-8')


def main():
    p = argparse.ArgumentParser(description='Generador de casos PER-02')
    p.add_argument('--repo-root', type=Path, default=Path(__file__).resolve().parents[2])
    p.add_argument('--original', default='projects/PER-01_01_guardado.json')
    p.add_argument('--fixtures-dir', default='tests/fixtures')
    args = p.parse_args()
    root = args.repo_root.resolve()
    original = canonical_path(root, args.original)
    out_dir = canonical_path(root, args.fixtures_dir)

    print('\n=== PER-02 · PREPARACION DE CASOS NEGATIVOS ===')
    print('Original:', original)
    if not original.is_file():
        raise FileNotFoundError(f'No se encontro el original: {original}')
    source_sha_before = digest(original)
    source = json.loads(original.read_text(encoding='utf-8-sig'))
    if not isinstance(source, dict) or not isinstance(source.get('items'), list) or not isinstance(source.get('factors'), list):
        raise ValueError('El original no es un proyecto valido para la prueba (items y factors listas).')
    if len(source['items']) < 1 or len(source['factors']) < 1:
        raise ValueError('El original debe incluir al menos una figura y un factor.')
    img = source.get('background_image')
    if not isinstance(img, str) or not img.strip():
        raise ValueError('El original no declara un plano base. PER-02 requiere un plano existente.')
    original_img = Path(img)
    original_img = (original_img if original_img.is_absolute() else original.parent / original_img).resolve()
    if not original_img.is_file():
        raise FileNotFoundError(f'El plano original no es accesible: {original_img}')
    original_img_sha = digest(original_img)

    out_dir.mkdir(parents=True, exist_ok=True)
    # El cargador resuelve el recurso relativo a cada archivo JSON: ajustar solo
    # las copias negativas para NO generar un falso negativo por cambio de carpeta.
    relative_bg = os.path.relpath(original_img, start=out_dir).replace('\\', '/')
    variant_base = copy.deepcopy(source)
    variant_base['background_image'] = relative_bg

    # A: JSON sintacticamente malformado. json.load lanza antes de limpiar la escena.
    a_path = out_dir / 'PER-02_A_json_malformado.json'
    a_bytes = b'{"version":"2.1", "items": [ { "id": 2, "points": [ ] }'  # faltan cierres

    # B: JSON valido, pero 'items' no es lista; el cargador actual puede haber
    # limpiado la escena antes de advertirlo.
    b = copy.deepcopy(variant_base)
    b['items'] = {'error_inyectado': 'items debe ser una lista'}
    b_path = out_dir / 'PER-02_B_items_no_lista.json'

    # C: JSON valido, figuras/factores correctos, imagen declarada inexistente.
    c = copy.deepcopy(variant_base)
    c['background_image'] = 'PER-02_C_recurso_inexistente/no_existe_plano_base.jpg'
    c_path = out_dir / 'PER-02_C_plano_ausente.json'
    absent = (out_dir / c['background_image']).resolve()
    if absent.exists():
        raise ValueError(f'La ruta artificialmente ausente existe: {absent}')

    specs = [('A', a_path, a_bytes), ('B', b_path, serial(b)), ('C', c_path, serial(c))]
    manifest_path = out_dir / 'PER-02_manifiesto.json'
    details = {}
    for key, file_path, content in specs:
        status = write_if_new(file_path, content)
        details[key] = {'archivo': str(file_path), 'sha256': digest(file_path), 'estado': status}
        print(f'{key}: {file_path} ({status})')

    manifest = {
        'caso': 'PER-02',
        'fecha_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'fuente': str(original),
        'sha256_fuente': source_sha_before,
        'plano_fuente': str(original_img),
        'sha256_plano': original_img_sha,
        'cantidad_figuras_fuente': len(source['items']),
        'cantidad_factores_fuente': len(source['factors']),
        'casos': details,
        'nota': 'Generador de casos intencionalmente defectuosos; no se evaluo la GUI.'
    }
    if manifest_path.exists():
        # Una re-ejecucion con fixtures identicos no debe modificar la trazabilidad.
        existing = json.loads(manifest_path.read_text(encoding='utf-8'))
        for k in ('fuente', 'sha256_fuente', 'sha256_plano'):
            if existing.get(k) != manifest[k]:
                raise FileExistsError('Existe un manifiesto anterior de otro proyecto: moverlo antes de repetir.')
        print('Manifiesto existente reutilizado:', manifest_path)
    else:
        manifest_path.write_bytes(serial(manifest))
        print('Manifiesto creado:', manifest_path)

    if digest(original) != source_sha_before:
        raise RuntimeError('El archivo fuente cambio durante la preparacion: revisar.')
    print('Proyecto original intacto (SHA-256):', source_sha_before)
    print('RESULTADO PREPARACION PER-02: LISTO_PARA_PRUEBAS_GUI')


if __name__ == '__main__':
    main()
