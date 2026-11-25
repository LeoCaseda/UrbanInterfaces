"""SIM-01: Reejecucion de ambas baterias, con referencias inmutables y salida separada."""
from __future__ import annotations
import hashlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from comparar_sim_01 import compare_directory

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
ENGINE=ROOT/'urban_interfaces'/'simulation'/'simulation_engine.py'


def main():
    if not ENGINE.is_file():
        print('ERROR: no se encuentra',ENGINE)
        print('Extraiga el kit dentro de la raiz del repositorio, junto a urban_interfaces/.')
        return 2
    # Directorio nuevo, sin borrar ni reescribir evidencias anteriores.
    base=HERE/'resultados'
    stamp=datetime.now().strftime('%Y%m%d_%H%M%S')
    folder=base/stamp
    i=0
    while folder.exists():
        i+=1
        folder=base/f'{stamp}_{i}'
    folder.mkdir(parents=True)
    print('MOTOR SHA-256:',hashlib.sha256(ENGINE.read_bytes()).hexdigest(),flush=True)
    print('EVIDENCIA NUEVA:',folder,flush=True)
    jobs=[('2x_3x_sat','validar_motor_2x_3x_sat.py'),('4x','validar_motor_4x.py')]
    rc={}
    for name, script in jobs:
        cmd=[sys.executable,str(HERE/'scripts'/script),'--output',str(folder/name)]
        print('\n=== EJECUTANDO',name,'===',flush=True)
        proc=subprocess.run(cmd,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                            encoding='utf8',errors='replace',check=False)
        (folder/f'{name}_consola.txt').write_text(proc.stdout,encoding='utf8')
        print(proc.stdout,flush=True)
        print('Codigo:',proc.returncode,flush=True)
        rc[name]=proc.returncode
    data=compare_directory(folder,rc)
    data['comandos']={name:str(HERE/'scripts'/script) for name,script in jobs}
    data['codigos_salida']=rc
    data['motor_ubicacion']=str(ENGINE)
    data['motor_sha256']=hashlib.sha256(ENGINE.read_bytes()).hexdigest()
    path=folder/'SIM-01_resultado.json'
    path.write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf8')
    print('\n=== SIM-01 · REGRESION DEL MOTOR ===')
    for name,d in data['resumen'].items():
        print(f'{name}: {d["resultado"]}')
        if 'controladas' in d: print('  Corridas controladas coincidentes:',d['controladas']['coincidencias'],'/',d['controladas']['referencias'])
        if 'probabilisticas' in d: print('  Corridas probabilisticas coincidentes:',d['probabilisticas']['coincidencias'],'/',d['probabilisticas']['referencias'])
        if 'unitarias' in d: print('  Tests unitarios:',d['unitarias']['observadas'],'/',d['unitarias']['esperadas'])
    for err in data['errores']: print('FALLO:',err)
    for warn in data['advertencias']: print('AVISO:',warn)
    print('RESULTADO SIM-01 (motor):',data['resultado_motor'])
    print('Archivo de evidencia:',path)
    return 0 if data['resultado_motor']=='APROBADO' else 1

if __name__=='__main__':
    raise SystemExit(main())
