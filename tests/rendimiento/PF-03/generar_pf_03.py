#!/usr/bin/env python3
"""PF-03: genera 50 factores sin alterar los 30 originales (escenario determinista).

Desde la raíz del repositorio:
  python tests/rendimiento/PF-03/generar_pf_03.py
  python tests/rendimiento/PF-03/generar_pf_03.py --force

Requiere sólo la biblioteca estándar. NO sustituye la prueba GUI.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ORIGINAL = ROOT / 'projects' / 'PF-01_00_escenario_30_factores.json'
DESTINO = ROOT / 'projects' / 'PF-03_00_escenario_50_factores.json'
SHA_ORIGINAL = 'e0a09a0aaffce4472f526740cbdbb625bf756072232e01ecf6bce4c1245944cc'
COMPONENTES = ('1 - TRAZADO', '2 - PARCELARIO', '3 - DENSIDAD EDILICIA')
# Diez parejas completamente independientes en la banda libre y=160..210.
# Sus geometrías no afectan las 40 interfases presentes en la referencia PF-01.
PAREJAS = ((1, 2), (1, 3), (2, 3), (1, 2), (2, 3),
           (1, 3), (1, 2), (2, 3), (1, 3), (1, 2))


def hash_bytes(data: bytes) -> str:
    return sha256(data).hexdigest()


def crear_rectangulo(fid: int, x1: float, y1: float, x2: float, y2: float) -> dict:
    pts = [[float(x1), float(y1)], [float(x2), float(y1)],
           [float(x2), float(y2)], [float(x1), float(y2)]]
    return {
        'type': 'EditablePathItem', 'id': fid,
        'shape_type': 'Polyline', 'closed': True, 'points': pts,
        'pen_color': '#00cde8', 'pen_width': 3.0, 'item_pos': [0.0, 0.0],
        'handle_pens': [{'color': '#00cde8', 'width': 3.0} for _ in pts],
        'edge_values': [0.0 for _ in pts],
    }


def generar(data: dict) -> dict:
    if len(data.get('items', [])) != 30 or len(data.get('factors', [])) != 30:
        raise ValueError('Se requieren exactamente 30 figuras y 30 factores en la línea base PF-01')
    ids_items = {int(i['id']) for i in data['items']}
    ids_factores = {int(f['factor_id']) for f in data['factors']}
    if ids_items != set(range(1, 31)) or ids_factores != set(range(1, 31)):
        raise ValueError('Los IDs del original no coinciden con 1..30')

    nuevo = deepcopy(data)
    # Copias de modelos existentes con datos y roles ya válidos para la aplicación.
    plantillas = {str(f['componente']): f for f in data['factors'] if str(f['componente']) in COMPONENTES}
    if set(plantillas) != set(COMPONENTES):
        raise ValueError('Faltan modelos representativos de los tres componentes originales')

    for grupo, (comp_a, comp_b) in enumerate(PAREJAS):
        x = 25.0 + grupo * 75.0
        # Las nuevas figuras se solapan sólo entre sí dentro de cada pareja.
        geometrias = ((x, 160.0, x + 40.0, 205.0),
                      (x + 18.0, 165.0, x + 53.0, 210.0))
        for p, componente_id in enumerate((comp_a, comp_b)):
            fid = 31 + 2 * grupo + p
            componente = COMPONENTES[componente_id - 1]
            factor = deepcopy(plantillas[componente])
            factor['factor_id'] = fid
            factor['nombre'] = f'PF-03 Factor {fid} (pareja {grupo + 1})'
            nuevo['factors'].append(factor)
            nuevo['items'].append(crear_rectangulo(fid, *geometrias[p]))

    # NO modificar reglas, catálogo, identificadores antiguos ni plano base.
    assert len(nuevo['items']) == len(nuevo['factors']) == 50
    assert nuevo['items'][:30] == data['items']
    assert nuevo['factors'][:30] == data['factors']
    assert nuevo['rules'] == data['rules']
    assert nuevo['required_rules'] == data['required_rules']
    assert nuevo.get('background_image') == data.get('background_image')
    return nuevo


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--origen', type=Path, default=ORIGINAL)
    ap.add_argument('--salida', type=Path, default=DESTINO)
    ap.add_argument('--force', action='store_true', help='Sobrescribe escenario de salida, nunca el original')
    args = ap.parse_args()
    origen = args.origen.resolve()
    salida = args.salida.resolve()
    if not origen.is_file():
        ap.error(f'No existe el original: {origen}')
    if origen == salida:
        ap.error('El escenario de salida NO puede sobrescribir el original')
    if salida.exists() and not args.force:
        ap.error(f'Ya existe {salida}; usá --force si querés regenerarlo')
    origen_bytes = origen.read_bytes()
    checksum = hash_bytes(origen_bytes)
    if checksum != SHA_ORIGINAL:
        ap.error(f'Original distinto de la referencia validada: {checksum}')
    data = json.loads(origen_bytes.decode('utf-8'))
    result = generar(data)
    salida.parent.mkdir(parents=True, exist_ok=True)
    texto = json.dumps(result, ensure_ascii=False, indent=4) + '\n'
    salida.write_text(texto, encoding='utf-8')
    if hash_bytes(origen.read_bytes()) != checksum:
        raise RuntimeError('La línea base cambió inesperadamente durante el proceso')
    print('PF-03: 50 factores; 30 originales intactos + 20 nuevos en 10 parejas')
    print('Fuente SHA256:', checksum)
    print('Salida SHA256:', hash_bytes(salida.read_bytes()))
    print('Plano base (referencia heredada):', result.get('background_image'))
    print('Salida:', salida)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
