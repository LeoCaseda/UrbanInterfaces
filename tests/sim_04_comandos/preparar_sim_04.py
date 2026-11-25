#!/usr/bin/env python3
"""Crea una COPIA segura del escenario REG-02 aprobado para SIM-04."""
from __future__ import annotations
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'projects' / 'REG-02_02_completo.json'
DST = ROOT / 'projects' / 'SIM-04_00_trabajo.json'
RESULTS = ROOT / 'tests' / 'sim_04_comandos' / 'resultados'
META = RESULTS / 'SIM-04_preparacion.json'

def digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

def main() -> int:
    if not SRC.is_file():
        print(f'ERROR: falta la referencia REG-02:\n  {SRC}\nComprobá que REG-02 se completó y se guardó.')
        return 2
    if DST.exists():
        print(f'NO SE SOBRESCRIBIÓ el escenario existente:\n  {DST}')
        print('Podés usarlo si ya habías preparado SIM-04; no se altera la evidencia.')
        return 3
    try:
        payload = json.loads(SRC.read_text(encoding='utf-8'))
        if not isinstance(payload, dict):
            raise ValueError('El archivo debe ser un objeto JSON')
        if not any(k in payload for k in ('shapes', 'figures', 'items', 'factores', 'scene')):
            # No asumir esquema fijo: advertir, pero no descartar un proyecto válido.
            print('AVISO: la estructura JSON utiliza campos distintos de los habituales; se conserva íntegra.')
        DST.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SRC, DST)
        assert digest(SRC) == digest(DST)
        RESULTS.mkdir(parents=True, exist_ok=True)
        record = {
            'caso': 'SIM-04',
            'fecha_utc': datetime.now(timezone.utc).isoformat(),
            'referencia_original': str(SRC),
            'proyecto_de_trabajo': str(DST),
            'sha256_referencia': digest(SRC),
            'sha256_trabajo': digest(DST),
            'nota': 'Copia byte a byte, no se modificó la referencia REG-02.'
        }
        META.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding='utf-8')
    except (OSError, ValueError, AssertionError) as exc:
        print(f'ERROR: {exc}')
        return 1
    print('=== SIM-04 · PREPARACIÓN ===')
    print('Escenario de trabajo:', DST)
    print('SHA-256:', record['sha256_trabajo'])
    print('Referencia REG-02: intacta')
    print('Evidencia:', META)
    return 0

if __name__ == '__main__':
    sys.exit(main())
