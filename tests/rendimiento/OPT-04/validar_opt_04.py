#!/usr/bin/env python3
"""Verificación estructural OPT-04 y comprobación opcional de un nuevo resultado PF-01."""
from pathlib import Path
import argparse
import ast
import hashlib
import json
import sys

ROOT=Path(__file__).resolve().parents[3]
TARGET=ROOT/'urban_interfaces/ui/main_frame.py'
BEFORE=ROOT/'opt04_assets/main_frame_referencia_OPT03.py'
AFTER=ROOT/'opt04_assets/main_frame_OPT04.py'
EXPECT_BEFORE="f06ed70fcc1e2bdbcaf582b7cd246a07955f981d8deceb0f8a8827975add3dd5"
EXPECT_AFTER="5f80d7d7be8a110a0e4ee428bd4e91fca130f216cfd942ace4cccaf53e34ae40"

def sha(data):return hashlib.sha256(data).hexdigest()
def check(label,ok):
    print(f"{label:48s}: {'APROBADO' if ok else 'FALLIDO'}")
    return bool(ok)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--resultado',type=Path,help='JSON PF-01 generado por ejecutar_pf_01_gui_opt04.py')
    args=parser.parse_args()
    orig=BEFORE.read_bytes();new=AFTER.read_bytes();installed=TARGET.read_bytes()
    o=orig.decode('utf8');n=new.decode('utf8')
    assertions=[]
    assertions.append(check('referencia_OPT03_SHA256',sha(orig)==EXPECT_BEFORE))
    assertions.append(check('paquete_OPT04_SHA256',sha(new)==EXPECT_AFTER))
    assertions.append(check('instalacion_OPT04_SHA256',sha(installed)==EXPECT_AFTER))
    unchanged=n.replace('        # OPT-04: temporizador preciso para el avance de ticks lógicos.\n        self.timer.setTimerType(Qt.PreciseTimer)\n','').replace('self.timer.start(80)','self.timer.start(100)')==o
    assertions.append(check('unicamente_dos_cambios_autorizados',unchanged))
    assertions.append(check('un_timer_80_ms',n.count('self.timer.start(80)')==1 and 'self.timer.start(100)' not in n))
    assertions.append(check('Qt_PreciseTimer',n.count('self.timer.setTimerType(Qt.PreciseTimer)')==1))
    try:
        ast.parse(n)
        syntax=True
    except SyntaxError:
        syntax=False
    assertions.append(check('sintaxis_python_valida',syntax))
    if args.resultado:
        p=args.resultado if args.resultado.is_absolute() else ROOT/args.resultado
        report=json.loads(p.read_text(encoding='utf8'))
        runs=report.get('corridas') or []
        checks=[
            ('reporte_sha256_OPT04',report.get('sha256_main_frame')==EXPECT_AFTER),
            ('tres_corridas',len(runs)==3),
            ('100_ticks_en_todas',len(runs)==3 and all(r.get('ticks')==100 and r.get('llamadas_motor')==100 for r in runs)),
            ('intervalo_80_ms_en_todas',len(runs)==3 and all(r.get('intervalo_timer_ms')==80 for r in runs)),
            ('pintado_final_observado',len(runs)==3 and all(r.get('pintado_tick_final_observado') is True for r in runs)),
            ('PF01_3_corridas_menores_10_s',len(runs)==3 and all(r.get('tiempo_integrado_s',float('inf'))<=10 for r in runs)),
            ('resultado_PF01_APROBADO',report.get('estado')=='APROBADO'),
            ('flag_temporizador_refleja_cambio',report.get('temporizador_original_no_modificado') is False),
        ]
        for label,ok in checks:assertions.append(check(label,ok))
        print('PROMEDIO (s):',report.get('promedio_integrado_s'),' MÁXIMO (s):',report.get('maximo_integrado_s'))
    print('RESULTADO OPT-04:', 'APROBADO' if all(assertions) else 'NO_APROBADO_O_INCOMPLETO')
    return 0 if all(assertions) else 1

if __name__=='__main__':
    try:sys.exit(main())
    except Exception as exc:
        print('ERROR:',exc,file=sys.stderr);sys.exit(1)
