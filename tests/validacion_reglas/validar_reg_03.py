#!/usr/bin/env python3
"""REG-03: valida signos, tendencias y probabilidad con motor real y oráculo independiente.

No modifica archivos del proyecto ni simula clics de la UI.
Ejecutar desde la raiz del repositorio: python tests/validacion_reglas/validar_reg_03.py
"""
from __future__ import annotations
import hashlib
import json
import math
import random
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))
BASE=ROOT/'projects'/'REG-03_01_referencia.json'
DET=ROOT/'projects'/'REG-03_02_signos_tendencias.json'
PROB=ROOT/'projects'/'REG-03_03_probabilidad.json'
OUT=ROOT/'tests'/'validacion_reglas'/'resultados'/'REG-03_resultado.json'
KEY_POS='1 - TRAZADO|2 - PARCELARIO'
KEY_NEG='2 - PARCELARIO|1 - TRAZADO'
CELL_POS=('2','3')  # OR -> CA
CELL_NEG=('5','4')  # DI -> EN
CELL_POS_EXPECT={'type':'rules_v2','data':[[1,1,0]],'int':0.20,'prob':1.0}
CELL_NEG_EXPECT={'type':'rules_v2','data':[[-1,3,1]],'int':0.20,'prob':1.0}
# Valor admitido por el selector de probabilidad del editor (25/50/75/100 %).
PROB_TEST=0.50
EPS=1e-10


def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None

def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))

def approx(a,b):return isinstance(a,(int,float)) and math.isclose(float(a),float(b),abs_tol=EPS,rel_tol=EPS)

def same_cell(a,b):
    return isinstance(a,dict) and a.get('type')==b['type'] and a.get('data')==b['data'] and approx(a.get('int'),b['int']) and approx(a.get('prob'),b['prob'])

def cell(d,key,row,col):return d['rules']['reglas'][key][row][col]

def non_rule_equal(a,b):
    return all(a.get(k)==b.get(k) for k in (set(a)|set(b)) if k!='rules') and all(
        a.get('rules',{}).get(k)==b.get('rules',{}).get(k)
        for k in (set(a.get('rules',{}))|set(b.get('rules',{}))) if k!='reglas'
    )

def diff_cells(d0,d1):
    def collapse(d):
        out={}
        for rel,matrix in d['rules']['reglas'].items():
            for r,columns in matrix.items():
                if not isinstance(columns,dict):continue
                for c,obj in columns.items():out[(rel,str(r),str(c))]=obj
        return out
    o0,o1=collapse(d0),collapse(d1)
    return sorted(set(k for k in (set(o0)|set(o1)) if o0.get(k)!=o1.get(k)))

def build_engine(rules,seed):
    # Imports desde la instalación real del usuario, NO desde una copia del motor.
    from urban_interfaces.core.registries.factor_registry import FactorRegistry
    from urban_interfaces.core.registries.intersection_registry import IntersectionRegistry
    from urban_interfaces.core.models.factor_model import FactorModel,PROP_KEYS
    from urban_interfaces.simulation.simulation_engine import SimulationEngine
    reg=FactorRegistry(); ir=IntersectionRegistry()
    tr=FactorModel(factor_id=1,componente='1 - TRAZADO',nombre='REG03_Trazado',
                  tipo_rol='Transmisor',permeabilidad='Abierto',valoracion_social='Alta')
    pa=FactorModel(factor_id=2,componente='2 - PARCELARIO',nombre='REG03_Parcelario',
                  tipo_rol='Transmisor',permeabilidad='Abierto',valoracion_social='Alta')
    for m in (tr,pa):
        m.props={k:4.0 for k in PROP_KEYS}
        m.prev_props=dict(m.props)
        m.trends=[0]*5
        m.coef_crecimiento=1.0;m.coef_mantenimiento=1.0
        reg.add(m)
    engine=SimulationEngine(reg,ir,rules,seed=seed,average_external_by_emitters=False,border_factor=1.0)
    return engine,tr,pa,SimulationEngine

def measure(engine,src,tgt,trend):
    src.trends=list(trend)
    return engine.calcular_impacto_entre_factores(src,tgt)


def main():
    paths={'referencia':BASE,'signos_tendencias':DET,'probabilidad':PROB}
    report={'caso':'REG-03','fecha_utc':datetime.now(timezone.utc).isoformat(),
            'referencia_plan':'REG-03 · Signo, tendencia y probabilidad; Plan 6.1',
            'rutas':{k:str(v) for k,v in paths.items()},
            'sha256':{k:digest(v) for k,v in paths.items()},'comprobaciones':{},
            'errores':[],'detalles_numericos':{},'evidencia_gui':'PENDIENTE_COTEJO_MANUAL',
            'nota':'Las tendencias para el calculo aislado se fijan como condiciones controladas; no equivalen al tick 1 de la GUI, que recalcula tendencias.'}
    print('\n=== REG-03 · SIGNO, TENDENCIA Y PROBABILIDAD ===')
    checks=report['comprobaciones']
    def check(name,ok,detail):
        checks[name]={'aprobado':bool(ok),'detalle':detail}
        print(f'  {name:46s}: {"APROBADO" if ok else "NO_APROBADO"}')
        if not ok:print('    ',str(detail)[:420])
    docs={}
    for k,p in paths.items():
        try:
            docs[k]=load(p)
            print(f'  {k:20s}: OK · {p}')
        except (OSError,ValueError) as ex:
            report['errores'].append(f'{k}: {ex}')
            print(f'  {k:20s}: ERROR · {ex}')
    if len(docs)==3:
        before,det,prob=(docs[k] for k in ('referencia','signos_tendencias','probabilidad'))
        try:
            pos=cell(det,KEY_POS,*CELL_POS);neg=cell(det,KEY_NEG,*CELL_NEG)
            ppos=cell(prob,KEY_POS,*CELL_POS);pneg=cell(prob,KEY_NEG,*CELL_NEG)
            d0=diff_cells(before,det);d1=diff_cells(det,prob)
            key_pos=(KEY_POS,)+CELL_POS;key_neg=(KEY_NEG,)+CELL_NEG
            check('escenario_y_factores_intactos',non_rule_equal(before,det) and non_rule_equal(det,prob),
                  'Canvas, figuras, factores y metadata de reglas sin modificaciones en los tres archivos.')
            check('cuatro_relaciones_conservadas',all(set(d['required_rules'])=={
                '1 - TRAZADO|1 - TRAZADO',KEY_POS,KEY_NEG,'2 - PARCELARIO|2 - PARCELARIO'} for d in (before,det,prob)),
                'El alcance de cuatro matrices no debe cambiar.')
            check('solo_dos_celdas_modificadas_en_signos',set(d0)=={key_pos,key_neg},f'Diferencias de celdas: {d0}')
            check('impacto_positivo_estable_guardado',same_cell(pos,CELL_POS_EXPECT),f'Celda OR×CA observada: {pos}')
            check('impacto_negativo_ascendente_guardado',same_cell(neg,CELL_NEG_EXPECT),f'Celda DI×EN observada: {neg}')
            check('solo_probabilidad_modificada',d1==[key_pos] and same_cell(ppos,{**CELL_POS_EXPECT,'prob':PROB_TEST}) and same_cell(pneg,CELL_NEG_EXPECT),
                  f'Diferencias entre determinista y probabilistica: {d1}')
            # Ejecutar motor real solo si la configuracion entregada se corresponde con el experimento.
            ready=all(checks[k]['aprobado'] for k in ('escenario_y_factores_intactos','cuatro_relaciones_conservadas',
                              'solo_dos_celdas_modificadas_en_signos','impacto_positivo_estable_guardado',
                              'impacto_negativo_ascendente_guardado','solo_probabilidad_modificada'))
            if ready:
                try:
                    engine_file=ROOT/'urban_interfaces'/'simulation'/'simulation_engine.py'
                    report['motor_real']={'ruta':str(engine_file),'sha256':digest(engine_file)}
                    if not engine_file.is_file():raise RuntimeError('No se encontro el motor real de produccion en urban_interfaces/simulation/simulation_engine.py')
                    rules_det=det['rules']['reglas'];rules_prob=prob['rules']['reglas']
                    engine,tr,pa,Engine=build_engine(rules_det,12345)
                    stable=[0,0,0,0,0];up_ca=[0,0,1,0,0];up_mc=[1,0,0,0,0]
                    actual_positive=measure(engine,tr,pa,stable)
                    expected_positive=4.0*1.0*.2*1.0*1.0
                    check('calculo_independiente_impacto_positivo',approx(actual_positive.get('calidad'),expected_positive) and all(approx(v,0) for k,v in actual_positive.items() if k!='calidad'),
                          f'Esperado CA +{expected_positive}; observado {actual_positive}')
                    engine,tr,pa,_=build_engine(rules_det,12345)
                    actual_neg=measure(engine,pa,tr,up_ca)
                    expected_negative=-(4.0*1.0*.2*1.0*1.0)
                    check('calculo_independiente_impacto_negativo',approx(actual_neg.get('entropia'),expected_negative) and all(approx(v,0) for k,v in actual_neg.items() if k!='entropia'),
                          f'Esperado EN {expected_negative}; observado {actual_neg}')
                    engine,tr,pa,_=build_engine(rules_det,12345)
                    inactive_pos=measure(engine,tr,pa,up_mc)
                    engine,tr,pa,_=build_engine(rules_det,12345)
                    inactive_neg=measure(engine,pa,tr,stable)
                    check('tendencias_excluyentes',all(approx(v,0) for v in inactive_pos.values()) and all(approx(v,0) for v in inactive_neg.values()),
                          f'Positivo con ascendente={inactive_pos}; negativo con estable={inactive_neg}; ambos deben ser cero.')
                    report['detalles_numericos'].update({'positivo_esperado':expected_positive,
                        'positivo_observado':actual_positive,'negativo_esperado':expected_negative,
                        'negativo_observado':actual_neg,'positivo_no_activo':inactive_pos,'negativo_no_activo':inactive_neg})
                    # Probabilidad: serie de llamadas independientes, con una unica regla elegible.
                    samples=80
                    samples_result={};all_match=True;repeat_match=True
                    for seed in (12345,98765):
                        rng_ref=random.Random(seed)
                        expected_seq=[rng_ref.random()<PROB_TEST for _ in range(samples)]
                        sequences=[]
                        for repeat in range(2):
                            eg,s,t,_=build_engine(rules_prob,seed)
                            obs=[]
                            for k in range(samples):
                                impact=measure(eg,s,t,stable)
                                v=float(impact['calidad'])
                                if not (approx(v,0) or approx(v,expected_positive)):
                                    raise AssertionError(f'Impacto inesperado en semilla {seed}, ensayo {k}: {v}')
                                obs.append(approx(v,expected_positive))
                            sequences.append(obs)
                        seed_match=(sequences[0]==expected_seq)
                        seed_repeat=(sequences[0]==sequences[1])
                        all_match &= seed_match;repeat_match &= seed_repeat
                        samples_result[str(seed)]={'esperado_activaciones':sum(expected_seq),
                            'observado_activaciones':sum(sequences[0]),
                            'secuencia_esperada':' '.join('1' if x else '0' for x in expected_seq),
                            'secuencia_observada':' '.join('1' if x else '0' for x in sequences[0]),
                            'coincide_oraculo':seed_match,'repetible':seed_repeat}
                    check('probabilidad_semillas_fijas',all_match,
                          f'80 evaluaciones por semilla 12345 y 98765; secuencias de disparo deben coincidir exactamente con oráculo Random(seed)<{PROB_TEST:.2f}')
                    check('repetibilidad_probabilistica',repeat_match,
                          'Dos ejecuciones reiniciadas con la misma semilla producen secuencia idéntica.')
                    check('semillas_diferentes_distintas',samples_result['12345']['secuencia_observada']!=samples_result['98765']['secuencia_observada'],
                          'Dos semillas distintas deben producir secuencias distintas en este escenario controlado.')
                    report['detalles_numericos']['probabilidad']={'p':PROB_TEST,'muestras_por_semilla':samples,'semillas':samples_result}
                except Exception as exc:
                    report['errores'].append(f'Error al ejecutar motor real: {exc}')
                    report['traza_de_error_motor']=traceback.format_exc(limit=6)
                    print('  MOTOR: ERROR ·',exc)
                    print('  Si cambió la API de v46, no modifiques el motor: compartí salida y simulation_engine.py actual.')
            else:
                report['errores'].append('No se ejecutó prueba numérica: primero deben coincidir los escenarios guardados desde UI.')
        except (KeyError,TypeError,ValueError) as exc:
            report['errores'].append(f'Estructura de reglas inesperada: {exc}')
    report['resultado_datos']='APROBADO' if checks and all(v['aprobado'] for v in checks.values()) and not report['errores'] and len(checks)==12 else 'NO_APROBADO'
    report['resultado_integral']='APROBADO_DATOS_PENDIENTE_VERIFICACION_GUI' if report['resultado_datos']=='APROBADO' else 'NO_APROBADO'
    OUT.parent.mkdir(exist_ok=True,parents=True)
    OUT.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print('\nRESULTADO REG-03 (datos):',report['resultado_datos'])
    print('RESULTADO REG-03 (integral):',report['resultado_integral'])
    print('Archivo de evidencia:',OUT)
    return 0 if report['resultado_datos']=='APROBADO' else 1

if __name__=='__main__':raise SystemExit(main())
