"""Comparacion independiente de resultados nuevos vs. referencias 2026-11-07.
No importa codigo de produccion, no modifica los datos de referencia.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
REF = HERE / 'referencias'


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def equal_value(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, (int,float)) and isinstance(b,(int,float)):
        return math.isclose(float(a),float(b),abs_tol=1e-9,rel_tol=0.)
    if isinstance(a, dict) and isinstance(b,dict):
        return set(a)==set(b) and all(equal_value(a[k],b[k]) for k in a)
    if isinstance(a, list) and isinstance(b,list):
        return len(a)==len(b) and all(equal_value(x,y) for x,y in zip(a,b))
    return a == b


def index(rows, group):
    result={}
    for row in rows:
        key=(row.get('caso'),row.get('modo')) if group != 'estocasticos' else (row.get('caso'),row.get('modo'),row.get('seed'))
        if key in result:
            raise ValueError(f'Clave de ensayo duplicada en {group}: {key}')
        result[key]=row
    return result


def compare_rows(reference, current, group, issues):
    old=index(reference, group)
    new=index(current, group)
    if old.keys()!=new.keys():
        issues.append(f'{group}: ensayos diferentes: faltan={sorted(old.keys()-new.keys())}, sobran={sorted(new.keys()-old.keys())}')
    mismatches=[]
    for key in sorted(old.keys() & new.keys()):
        if not equal_value(old[key],new[key]):
            differing=[f'{fld}: historico={old[key].get(fld)!r}, actual={new[key].get(fld)!r}'
                       for fld in sorted(set(old[key]) | set(new[key]))
                       if not equal_value(old[key].get(fld),new[key].get(fld))]
            mismatches.append({'ensayo':str(key),'diferencias':differing})
    if mismatches:
        issues.append(f'{group}: {len(mismatches)} ensayo(s) con diferencias')
    return {'referencias':len(old),'actuales':len(new),'coincidencias':len(old.keys() & new.keys())-len(mismatches),
            'resultado':'APROBADO' if old.keys()==new.keys() and not mismatches else 'NO_APROBADO',
            'diferencias':mismatches}


def compare_directory(run_dir, exit_codes=None):
    """Lee SOLO los dos JSON producidos por las baterias y sus referencias."""
    run_dir=Path(run_dir)
    sources={
       '2x_3x_sat': (REF/'2x_3x_sat'/'resultados_completos.json',run_dir/'2x_3x_sat'/'resultados_completos.json'),
       '4x': (REF/'4x'/'resultado_completo.json',run_dir/'4x'/'resultado_completo.json'),
    }
    issues=[]
    details={}
    codes=exit_codes or {}
    for name,(ref_path,actual_path) in sources.items():
        if not ref_path.is_file() or not actual_path.is_file():
            issues.append(f'{name}: archivo de referencia o ejecucion ausente')
            details[name]={'resultado':'NO_APROBADO','referencia':str(ref_path),'actual':str(actual_path)}
            continue
        try:
            old=json.loads(ref_path.read_text(encoding='utf-8-sig'))
            new=json.loads(actual_path.read_text(encoding='utf-8-sig'))
            result={'referencia_sha256':sha256(ref_path),'actual_sha256':sha256(actual_path)}
            if name=='2x_3x_sat':
                result['unitarias']={'esperadas':old['unittests'],'observadas':new['unittests'],
                    'exitoso':new.get('unittests_ok') is True and new['unittests']==old['unittests']}
                result['controladas']=compare_rows(old['escenarios'],new['escenarios'],'2x_3x_sat',issues)
            else:
                result['unitarias']={'esperadas':old['unittests'],'observadas':new['unittests'],
                    'exitoso':new.get('unittests_success') is True and new['unittests']==old['unittests']}
                result['controladas']=compare_rows(old['casos'],new['casos'],'4x',issues)
                result['probabilisticas']=compare_rows(old['estocasticos'],new['estocasticos'],'estocasticos',issues)
            if not result['unitarias']['exitoso']:
                issues.append(f'{name}: pruebas unitarias no aprobadas')
            ref_sha=old.get('motor_sha256',old.get('engine_sha256'))
            new_sha=new.get('motor_sha256',new.get('engine_sha256'))
            result['motor_sha256_referencia']=ref_sha
            result['motor_sha256_ejecutado']=new_sha
            result['motor_mismo_hash_historico']=(ref_sha==new_sha)
            if not new_sha:
                issues.append(f'{name}: no se pudo registrar el SHA-256 del motor')
            if codes.get(name,0)!=0:
                issues.append(f'{name}: comando de pruebas retorno codigo {codes[name]}')
            result['resultado']='APROBADO' if result['unitarias']['exitoso'] and result['controladas']['resultado']=='APROBADO' and (name=='2x_3x_sat' or result['probabilisticas']['resultado']=='APROBADO') and codes.get(name,0)==0 and bool(new_sha) else 'NO_APROBADO'
            details[name]=result
        except Exception as exc:
            issues.append(f'{name}: comparador interrumpido: {type(exc).__name__}: {exc}')
            details[name]={'resultado':'NO_APROBADO','error':str(exc)}
    sha={name:details.get(name,{}).get('motor_sha256_ejecutado') for name in sources}
    if len(set(sha.values()))>1:
        issues.append('Las dos baterias informan distinto SHA-256 del motor')
    warnings=[]
    for name,data in details.items():
        if data.get('motor_mismo_hash_historico') is False:
            warnings.append(f'{name}: motor con version distinta al registrado el 2026-11-07; resultados numericos igualmente comparados')
    status='APROBADO' if not issues and all(x.get('resultado')=='APROBADO' for x in details.values()) else 'NO_APROBADO'
    return {
      'caso':'SIM-01', 'alcance':'Regresion numerica sintetica 2x, 3x, saturacion y 4x vs evidencias 2026-11-07',
      'resultado_motor':status, 'resultado_integral':status,
      'evidencia_gui':'NO_APLICA: estas baterias no inspeccionan GUI ni escenarios interactivos',
      'limitaciones':[
        'Son escenarios sinteticos controlados; no sustituyen ensayos empiricos de campo.',
        'SAT-REG-01 de esta bateria no reproduce literalmente SAT-01 historico sin sus parametros originales.',
        'Las pruebas de parametros probabilisticos del motor usan p=0.4 por API aunque el editor GUI exponga opciones discretas.',
      ],
      'salidas':{'2x_3x_sat':str(sources['2x_3x_sat'][1]),'4x':str(sources['4x'][1])},
      'resumen':details,'errores':issues,'advertencias':warnings
    }


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('directorio',help='Directorio de una ejecucion con las subcarpetas 2x_3x_sat y 4x')
    args=ap.parse_args()
    data=compare_directory(args.directorio)
    path=Path(args.directorio)/'SIM-01_resultado.json'
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
    for name,d in data['resumen'].items():
        print(f"{name:15} {d['resultado']}")
        print(f"  Unitarias: {d.get('unitarias')}")
        print(f"  Controladas: {d.get('controladas',{}).get('coincidencias')}/{d.get('controladas',{}).get('referencias')}")
        if 'probabilisticas' in d:
            print(f"  Probabilisticas: {d['probabilisticas']['coincidencias']}/{d['probabilisticas']['referencias']}")
    for err in data['errores']: print('FALLO:',err)
    for warn in data['advertencias']: print('AVISO:',warn)
    print('RESULTADO SIM-01 (motor):',data['resultado_motor'])
    print('Evidencia:',path)
    return 0 if data['resultado_motor']=='APROBADO' else 1

if __name__=='__main__':
    raise SystemExit(main())
