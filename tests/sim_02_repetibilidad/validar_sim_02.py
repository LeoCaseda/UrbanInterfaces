#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SIM-02: reproducibilidad por semilla en SimulationEngine de produccion.
No modifica la aplicacion ni los proyectos. Requiere estructura:
<raiz>/urban_interfaces/ y <raiz>/tests/sim_02_repetibilidad/.
"""
from __future__ import annotations
import hashlib
import json
import os
import platform
import sys
import traceback
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))

MOTOR_PATH=ROOT/'urban_interfaces'/'simulation'/'simulation_engine.py'
RESULTADOS=HERE/'resultados'
PROPS=('masa_critica','orden','calidad','entropia','diversidad')
SIM01_ENGINE_HASH='ac64d21727b1b907972cd6d8199d2f58daa65073e2f050ae52ad5e3b40e341f7'


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def canonical(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)


def signature(x):
    return sha_bytes(canonical(x).encode('utf-8'))


def load_fixture(path):
    raw=path.read_bytes()
    d=json.loads(raw.decode('utf-8-sig'))
    if d.get('format')!='sim02_engine_fixture_v1' or d.get('ticks')!=300:
        raise ValueError(f'Fixture incompatible con el alcance SIM-02: {path}')
    if len(d['factors'])!=4 or len(d['intersections'])!=1 or len(d['rules'])!=3:
        raise ValueError(f'Fixture debe contener 4 factores, 1 interfase y 3 reglas: {path}')
    ids=[int(f['id']) for f in d['factors']]
    if len(set(ids))!=4:
        raise ValueError(f'IDs de factores duplicados: {path}')
    for f in d['factors']:
        if set(f['props'])!=set(PROPS) or len(f['trends'])!=5:
            raise ValueError('Propiedades o tendencias mal definidas')
    return d,sha_bytes(raw)


def build_engine(cfg,seed):
    # Importacion diferida para poder generar un informe de error aunque falte un modulo.
    from urban_interfaces.simulation.simulation_engine import SimulationEngine
    from urban_interfaces.core.registries.factor_registry import FactorRegistry
    from urban_interfaces.core.registries.intersection_registry import IntersectionRegistry
    from urban_interfaces.core.models.factor_model import FactorModel
    from urban_interfaces.core.models.intersection_model import IntersectionModel

    fr=FactorRegistry()
    models={}
    for f in cfg['factors']:
        props={k:float(f['props'][k]) for k in PROPS}
        m=FactorModel(
            factor_id=int(f['id']), tipo_factor='Fisicos',
            componente=f['component'], nombre=f['name'],
            tipo_rol=f['role'], permeabilidad=f['permeability'],
            props=props, prev_props=dict(props), trends=list(f['trends']),
            coef_crecimiento=float(f['growth']),
            coef_mantenimiento=float(f['maintenance']),
        )
        fr.add(m)
        models[int(f['id'])]=m

    ir=IntersectionRegistry()
    for item in cfg['intersections']:
        parents=[models[int(pid)] for pid in item['parent_ids']]
        inter=IntersectionModel.build(parents,exclusive=bool(item['exclusive']),
                                     order=len(parents),area=float(item['area']))
        ir.upsert(inter)

    rules={}
    for r in cfg['rules']:
        src=models[int(r['source_id'])]
        dst=models[int(r['target_id'])]
        k=f'{src.componente}|{dst.componente}'
        row=str(int(r['row']))
        col=str(int(r['column']))
        cols=rules.setdefault(k,{}).setdefault(row,{})
        if col in cols:
            raise ValueError('Dos reglas ocupan la misma celda')
        cols[col]={'type':'rules_v2',
                   'data':[[int(r['sign']),int(r['driver_property']),int(r['required_trend'])]],
                   'int':float(r['intensity']), 'prob':float(r['probability'])}
    opts=cfg.get('engine_options',{})
    eng=SimulationEngine(fr,ir,rules,seed=int(seed),
                         average_external_by_emitters=bool(opts.get('average_external_by_emitters',False)),
                         border_factor=float(opts.get('border_factor',1.0)))
    return eng,fr,ir


def snapshot(fr,ir):
    fs=[]
    for m in sorted(fr.all(),key=lambda m:int(m.factor_id)):
        fs.append({
            'id':int(m.factor_id),
            'component':str(m.componente),
            'props':{p:float(m.props[p]) for p in PROPS},
            'prev_props':{p:float(m.prev_props[p]) for p in PROPS},
            'trends':[int(t) for t in m.trends],
            'alive':bool(m.alive),
        })
    ints=[]
    for m in sorted(ir.all(),key=lambda m:tuple(m.key.parent_ids)):
        ints.append({
            'parents':list(m.key.parent_ids),
            'props':{p:float(m.props[p]) for p in PROPS},
            'prev_props':{p:float(m.prev_props[p]) for p in PROPS},
            'trends':[int(t) for t in m.trends],
            'iteration':int(m.iteration),
            'area':float(m.area),
        })
    return {'factors':fs,'interfaces':ints}


def run(cfg,seed,*,name,fixture_sha):
    eng,fr,ir=build_engine(cfg,seed)
    ticks=[]
    for tick in range(1,int(cfg['ticks'])+1):
        result=eng.run_step_internal_only()
        if result is not True:
            raise AssertionError(f'{name}: run_step_internal_only devolvio {result} en tick {tick}')
        state=snapshot(fr,ir)
        diag=eng.get_diagnostics()
        if diag.get('iterations')!=tick:
            raise AssertionError(f'{name}: diagnostico de iteraciones {diag.get("iterations")} != {tick}')
        ticks.append({'tick':tick,'state_sha256':signature(state),
                      'mc_interfase':state['interfaces'][0]['props']['masa_critica'],
                      'clamps_acumulados':diag.get('clamp_events_total',0)})
    final_state=snapshot(fr,ir)
    final_diag=eng.get_diagnostics()
    return {'nombre':name, 'semilla':int(seed),'ticks':len(ticks),
            'fixture_sha256':fixture_sha,
            'vector_final':final_state,
            'vector_final_sha256':signature(final_state),
            'diagnostico':final_diag,
            'diagnostico_sha256':signature(final_diag),
            'trayectoria_sha256':signature([x['state_sha256'] for x in ticks]),
            'ticks_detalle':ticks}


def without_seed(d):
    copy=deepcopy(d)
    copy.pop('seed',None)
    return copy


def check(result,name,ok,reason):
    result['comprobaciones'][name]={'aprobado':bool(ok),'detalle':reason}
    print(f'  {name:<51}: {"APROBADO" if ok else "NO_APROBADO"}')


def short_run(r):
    return {k:deepcopy(r[k]) for k in (
        'nombre','semilla','ticks','fixture_sha256',
        'vector_final','vector_final_sha256','diagnostico','diagnostico_sha256','trayectoria_sha256')}


def main():
    stamp=datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    out=RESULTADOS/stamp
    out.mkdir(parents=True,exist_ok=False)
    result={
        'caso':'SIM-02','referencia_plan':'Plan 6.1, pagina 6: 300 ticks; misma entrada/semilla; comparar vector final y diagnostico',
        'fecha_utc':datetime.now(timezone.utc).isoformat(),
        'ambiente':{'sistema':platform.platform(),'python':sys.version.split()[0],
                    'arquitectura':platform.machine(),'equipo':platform.node()},
        'motor':{'ruta':str(MOTOR_PATH),'sha256':sha_bytes(MOTOR_PATH.read_bytes()) if MOTOR_PATH.is_file() else None,
                 'sha256_sim01':SIM01_ENGINE_HASH},
        'configuracion':{'semilla_a':12345,'semilla_b':98765,'iteraciones':300,
                         'modo_suma_bruta':True,'escenario':'interfase exclusiva de orden 4'},
        'comprobaciones':{},'corridas':{},'errores':[],'advertencias':[],
        'evidencia_gui':'NO_APLICA: prueba del motor con configuraciones controladas',
        'resultado':'NO_APROBADO'
    }
    try:
        if not MOTOR_PATH.is_file():
            raise FileNotFoundError(f'No existe motor de produccion: {MOTOR_PATH}')
        if result['motor']['sha256']!=SIM01_ENGINE_HASH:
            result['advertencias'].append('Motor distinto del SHA-256 aprobado en SIM-01; registrar version nueva.')
        proba_path=HERE/'fixtures'/'SIM-02_4x_prob50.json'
        deter_path=HERE/'fixtures'/'SIM-02_4x_det100.json'
        prob,p_hash=load_fixture(proba_path)
        det,d_hash=load_fixture(deter_path)
        result['entradas']={
            'probabilistico':{'archivo':str(proba_path),'sha256':p_hash},
            'determinista':{'archivo':str(deter_path),'sha256':d_hash}}
        check(result,'fixture_probabilistico_50',
              all(float(r['probability'])==0.5 for r in prob['rules']),
              'Tres reglas dirigidas con p=0.50, mismo JSON en corridas A, B y C')
        check(result,'fixture_determinista_100',
              all(float(r['probability'])==1.0 for r in det['rules']),
              'Tres reglas dirigidas con p=1.00, mismo JSON para semillas distintas')
        print('  Ejecutando probabilistico 300 ticks seed=12345 (A)...')
        a=run(prob,12345,name='A_prob_12345',fixture_sha=p_hash)
        print('  Ejecutando probabilistico 300 ticks seed=12345 (B)...')
        b=run(prob,12345,name='B_prob_12345',fixture_sha=p_hash)
        print('  Ejecutando probabilistico 300 ticks seed=98765 (C)...')
        c=run(prob,98765,name='C_prob_98765',fixture_sha=p_hash)
        print('  Ejecutando determinista 300 ticks seed=12345 (D)...')
        d=run(det,12345,name='D_det_12345',fixture_sha=d_hash)
        print('  Ejecutando determinista 300 ticks seed=98765 (E)...')
        e=run(det,98765,name='E_det_98765',fixture_sha=d_hash)
        runs=[a,b,c,d,e]
        for r in runs:
            result['corridas'][r['nombre']]=short_run(r)
        (out/'SIM-02_corridas_300_ticks.json').write_text(
            json.dumps({'corridas':{r['nombre']:r['ticks_detalle'] for r in runs}},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        check(result,'misma_entrada_y_parametros_A_B',a['fixture_sha256']==b['fixture_sha256'] and a['semilla']==b['semilla']==12345 and a['ticks']==b['ticks']==300,'Mismo JSON, misma semilla, 300 ticks')
        check(result,'estado_final_igual_misma_semilla',a['vector_final']==b['vector_final'],'Comparacion exacta de factores e interfases, con tendencias y propiedades')
        check(result,'diagnostico_igual_misma_semilla',a['diagnostico']==b['diagnostico'],'Diagnostico completo identico incluyendo semilla, clamps y parametros')
        check(result,'trayectoria_igual_misma_semilla',a['trayectoria_sha256']==b['trayectoria_sha256'],'Huellas de las 300 iteraciones coincidentes, no solo estado final')
        different=sum(x['state_sha256']!=y['state_sha256'] for x,y in zip(a['ticks_detalle'],c['ticks_detalle']))
        result['diferencias_entre_semillas_probabilistico']={'ticks_distintos':different,
             'mismo_estado_final':a['vector_final']==c['vector_final'],
             'mismo_diagnostico_sin_seed':without_seed(a['diagnostico'])==without_seed(c['diagnostico'])}
        check(result,'cambio_semilla_con_reglas_aleatorias',different>0,
              f'Diferencia observada en {different}/300 ticks; el estado final puede coincidir por azar')
        check(result,'determinista_igual_con_semillas_distintas',
              d['vector_final']==e['vector_final'] and d['trayectoria_sha256']==e['trayectoria_sha256'],
              'p=1.00, cambio de semilla no altera estados ni trayectoria')
        check(result,'diagnostico_determinista_igual_sin_seed',
              without_seed(d['diagnostico'])==without_seed(e['diagnostico']),
              'Solo se excluye campo informativo seed; demas diagnostico debe coincidir')
        check(result,'todas_las_corridas_300_ticks',
              all(r['ticks']==300 and r['diagnostico'].get('iterations')==300 for r in runs),
              '5 corridas independientes, cada una con 300 ticks registrados')
        result['resultado']='APROBADO' if all(x['aprobado'] for x in result['comprobaciones'].values()) else 'NO_APROBADO'
    except Exception as exc:
        result['errores'].append(f'{type(exc).__name__}: {exc}')
        result['errores'].append(traceback.format_exc())
        print('ERROR:',type(exc).__name__,str(exc))
    dest=out/'SIM-02_resultado.json'
    result['archivo_evidencia']=str(dest)
    dest.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print('\n=== SIM-02 · SEMILLA Y REPETIBILIDAD ===')
    print('RESULTADO SIM-02 (motor):',result['resultado'])
    print('Archivo de evidencia:',dest)
    if result['errores']:
        print('Error:',result['errores'][0])
    return 0 if result['resultado']=='APROBADO' else 1

if __name__=='__main__':
    raise SystemExit(main())
