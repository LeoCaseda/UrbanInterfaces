"""Ejecuta las dos baterías y conserva la evidencia en tests/, sin editar el motor."""
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
SCRIPTS=('validar_motor_2x_3x_sat.py','validar_motor_4x.py')

def main():
    for script in SCRIPTS:
        print('\n'+'='*72,flush=True)
        print('EJECUTANDO',script,flush=True)
        rc=subprocess.call([sys.executable,str(HERE/script)])
        if rc:
            print('ERROR:',script,'código:',rc,flush=True)
            return rc
    print('\nTODAS LAS BATERÍAS FINALIZARON CORRECTAMENTE',flush=True)
    return 0

if __name__=='__main__':
    raise SystemExit(main())
