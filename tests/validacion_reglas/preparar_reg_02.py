#!/usr/bin/env python3
"""REG-02: prepara una copia incompleta del proyecto REG-01 aprobado.
No modifica archivos originales ni sobrescribe evidencias existentes.
"""
from __future__ import annotations
import argparse
import json
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ORIGINAL = ROOT / 'projects' / 'REG-01_01_configurado_2_factores.json'
TRABAJO = ROOT / 'projects' / 'REG-02_00_trabajo.json'
PENDIENTE = ROOT / 'projects' / 'REG-02_01_pendiente.json'
KEY_INTERNA = '1 - TRAZADO|1 - TRAZADO'
KEYS = {
    '1 - TRAZADO|1 - TRAZADO',
    '2 - PARCELARIO|2 - PARCELARIO',
    '1 - TRAZADO|2 - PARCELARIO',
    '2 - PARCELARIO|1 - TRAZADO',
}

def has_conditions(matrix: dict) -> bool:
    if not isinstance(matrix, dict):
        return False
    return any(
        isinstance(cell, dict) and any(
            isinstance(condition, list) and len(condition) == 3
            for condition in cell.get('data', [])
        )
        for row in matrix.values() if isinstance(row, dict)
        for cell in row.values()
    )

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--origen', type=Path, default=ORIGINAL, help='REG-01 aprobado (no se modifica)')
    args = parser.parse_args()
    source = args.origen.expanduser().resolve()
    if not source.is_file():
        print(f'ERROR: no existe el origen: {source}')
        return 2
    if TRABAJO.exists() or PENDIENTE.exists():
        print('SEGURIDAD: ya existen archivos REG-02. No se sobrescribio ninguno.')
        print('  trabajo  :', TRABAJO, '(existe:', TRABAJO.exists(), ')')
        print('  pendiente:', PENDIENTE, '(existe:', PENDIENTE.exists(), ')')
        return 2
    try:
        data = json.loads(source.read_text(encoding='utf-8-sig'))
        if not isinstance(data, dict):
            raise ValueError('el origen no es un objeto JSON')
        factors = data['factors']
        rules = data['rules']['reglas']
        required = data['required_rules']
        if len(data['items']) != 2 or len(factors) != 2:
            raise ValueError('se requieren exactamente dos figuras y dos factores')
        if {f.get('componente') for f in factors} != {'1 - TRAZADO', '2 - PARCELARIO'}:
            raise ValueError('los componentes deben ser Trazado y Parcelario')
        if set(required) != KEYS or not KEYS.issubset(rules.keys()):
            raise ValueError('el alcance de las cuatro relaciones de REG-01 no coincide')
        for key in KEYS:
            if not has_conditions(rules[key]):
                raise ValueError(f'el origen no contiene una condicion activa en {key}')
        target = rules[KEY_INTERNA]['1']['2']
        if target.get('data') != [[1, 2, -1]] or abs(float(target.get('int', 0))-0.60)>1e-9 or abs(float(target.get('prob',0))-0.75)>1e-9:
            raise ValueError('la condicion base Trazado/Orden no coincide con REG-01 aprobado')
        incomplete = deepcopy(data)
        incomplete_cell = incomplete['rules']['reglas'][KEY_INTERNA]['1']['2']
        incomplete_cell['data'] = []
        incomplete_cell['int'] = 1.0
        incomplete_cell['prob'] = 1.0
        if has_conditions(incomplete['rules']['reglas'][KEY_INTERNA]):
            raise ValueError('el proyecto incompleto conserva otras condiciones internas Trazado')
        TRABAJO.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(incomplete, ensure_ascii=False, indent=4) + '\n'
        # Escritura con modo exclusivo: nunca reemplazar una evidencia.
        with TRABAJO.open('x', encoding='utf-8') as fh:
            fh.write(payload)
        with PENDIENTE.open('x', encoding='utf-8') as fh:
            fh.write(payload)
    except Exception as exc:
        if TRABAJO.exists() and not PENDIENTE.exists():
            TRABAJO.unlink()
        print(f'ERROR: {exc}')
        return 1
    print('=== REG-02 · ESCENARIO INCOMPLETO PREPARADO ===')
    print('Origen intacto :', source)
    print('Trabajo        :', TRABAJO)
    print('Evidencia ANTES:', PENDIENTE)
    print('Pendiente      :', KEY_INTERNA, '(sin condiciones)')
    print('Restantes      : tres relaciones con reglas completas')
    print('Siguiente: abra REG-02_00_trabajo.json desde Inicio y verifique Simular deshabilitado.')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
