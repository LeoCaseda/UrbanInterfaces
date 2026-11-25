#!/usr/bin/env python3
"""Crea una copia no destructiva de REG-01 para REG-03."""
from __future__ import annotations
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BASE = ROOT / 'projects' / 'REG-01_01_configurado_2_factores.json'
WORK = ROOT / 'projects' / 'REG-03_00_trabajo.json'
REFERENCE = ROOT / 'projects' / 'REG-03_01_referencia.json'
REQUIRED = {
    '1 - TRAZADO|1 - TRAZADO', '1 - TRAZADO|2 - PARCELARIO',
    '2 - PARCELARIO|1 - TRAZADO', '2 - PARCELARIO|2 - PARCELARIO',
}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--origen', type=Path, default=DEFAULT_BASE)
    args = p.parse_args()
    src = args.origen.expanduser().resolve()
    if WORK.exists() or REFERENCE.exists():
        print('SEGURIDAD: Ya existen archivos REG-03: no se sobrescribio ninguno.')
        print('  ', WORK, 'existe:', WORK.exists())
        print('  ', REFERENCE, 'existe:', REFERENCE.exists())
        return 2
    if not src.is_file():
        print('ERROR: falta REG-01 aprobado:',src)
        return 2
    try:
        obj = json.loads(src.read_text(encoding='utf-8-sig'))
        factors = obj['factors']
        rules = obj['rules']['reglas']
        if len(factors)!=2 or len(obj['items'])!=2:
            raise ValueError('Se esperan exactamente dos factores/figuras')
        if {f.get('componente') for f in factors} != {'1 - TRAZADO','2 - PARCELARIO'}:
            raise ValueError('Se esperan Trazado y Parcelario')
        if set(obj['required_rules'])!=REQUIRED or set(rules)<REQUIRED:
            raise ValueError('Las cuatro relaciones requeridas no coinciden con REG-01')
        if rules['1 - TRAZADO|2 - PARCELARIO']['2']['3']['data'] != [[1,1,-1],'AND',[1,5,0]]:
            raise ValueError('La regla externa Trazado->Parcelario difiere de REG-01; revisar origen')
        if rules['2 - PARCELARIO|1 - TRAZADO']['5']['4']['data'] != [[-1,3,1]]:
            raise ValueError('La regla externa Parcelario->Trazado difiere de REG-01; revisar origen')
        payload=json.dumps(obj,indent=4,ensure_ascii=False)+'\n'
        WORK.parent.mkdir(exist_ok=True,parents=True)
        with WORK.open('x',encoding='utf8') as fh:fh.write(payload)
        with REFERENCE.open('x',encoding='utf8') as fh:fh.write(payload)
    except Exception as exc:
        print('ERROR:',exc)
        if WORK.exists() and not REFERENCE.exists():WORK.unlink()
        return 1
    print('=== REG-03 · PREPARACION ===')
    print('Origen intacto :',src)
    print('Trabajo       :',WORK)
    print('Referencia    :',REFERENCE)
    print('Siguiente: abrir TRABAJO desde Inicio y configurar las dos reglas externas segun instructivo.')
    return 0

if __name__=='__main__':raise SystemExit(main())
