#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SIM-03: dominio [1,7] y trazabilidad de clamps sobre motor de produccion.

Ejecutar desde la raiz del repositorio:
    python tests/sim_03_dominio/validar_sim_03.py

Solo lee codigo de produccion; escribe evidencias en tests/sim_03_dominio/resultados/.
Los oraculos son formulas numericas independientes de SimulationEngine.
"""
from __future__ import annotations

import hashlib
import json
import math
import platform
import sys
import traceback
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MOTOR = ROOT / 'urban_interfaces' / 'simulation' / 'simulation_engine.py'
FIXTURE = HERE / 'fixtures' / 'SIM-03_casos_controlados.json'
RESULTS_ROOT = HERE / 'resultados'
PROP_KEYS = ('masa_critica', 'orden', 'calidad', 'entropia', 'diversidad')
K_MIN, K_MAX = 1.0, 7.0
EXPECTED_SHA_SIM01 = 'ac64d21727b1b907972cd6d8199d2f58daa65073e2f050ae52ad5e3b40e341f7'
SEED = 12345
EPS = 1e-10

# Oraculos de roles del diseno del ensayo (no importados del motor).
ROLE_WEIGHTS = {'Gestor': 3.0, 'Productor': 2.0, 'Transmisor': 1.0}
PERMEABILITY_WEIGHTS = {'Abierto': 1.0, 'Cerrado': 0.5}

# Anclas independientes escritas a partir del diseno de ensayos, para que un
# error simultaneo de fixture/oraculo no pueda aprobar silenciosamente.
ANCHORS = {
    'SAT-REG-01_3x_superior': ('masa_critica', 22.0/6.0, 7.916666666666667, 7.0, 300),
    'CP-MOT-4X-05_superior': ('masa_critica', 4.0, 8.4, 7.0, 300),
    'CP-MOT-4X-05_promedio': ('masa_critica', 4.0, 4.0 + 4.4/3.0, 4.0 + 4.4/3.0, 0),
    '4X_inferior': ('masa_critica', 4.0, -0.4, 1.0, 300),
    '2X_superior': ('masa_critica', 3.4, 12.4, 7.0, 300),
    '2X_inferior': ('masa_critica', 3.4, -5.6, 1.0, 300),
    '4X_cinco_propiedades_superior': ('orden', 4.0, 8.4, 7.0, 1500),
    '4X_cinco_propiedades_inferior': ('orden', 4.0, -0.4, 1.0, 1500),
    '2X_borde_inferior_sin_clamp': ('masa_critica', 1.0, 1.0, 1.0, 0),
    '2X_borde_superior_sin_clamp': ('masa_critica', 7.0, 7.0, 7.0, 0),
    '1X_clamp_interno_positivo': ('masa_critica', 4.0, 8.0, 7.0, 1),
    '1X_clamp_interno_negativo': ('masa_critica', 4.0, 0.0, 1.0, 1),
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def near(a, b, message):
    if not math.isclose(float(a), float(b), abs_tol=EPS, rel_tol=0.0):
        raise AssertionError(f'{message}: esperado {b!r}; observado {a!r}')


def verify(condition, message):
    if not condition:
        raise AssertionError(message)


def clamp(x):
    return max(K_MIN, min(K_MAX, x))


def load_cases():
    obj = json.loads(FIXTURE.read_text(encoding='utf-8-sig'))
    verify(obj.get('format') == 'sim03_engine_cases_v1', 'Formato fixture incorrecto')
    cases = obj.get('cases', [])
    verify(len(cases) == len(ANCHORS), 'Se modifico la cantidad de escenarios')
    ids = [case.get('id') for case in cases]
    verify(len(set(ids)) == len(ids) and set(ids) == set(ANCHORS), 'IDs de escenarios inesperados')
    for case in cases:
        verify(1 <= int(case['ticks']) <= 300, f'Ticks fuera de alcance: {case["id"]}')
        factor_ids = [f['id'] for f in case['factors']]
        verify(len(set(factor_ids)) == len(factor_ids), 'ID factor duplicado')
        for f in case['factors']:
            verify(set(f['props']) == set(PROP_KEYS), 'Propiedades de factor incompletas')
            verify(f['role'] in ROLE_WEIGHTS, 'Rol no contemplado en oraculo')
            verify(f['permeability'] in PERMEABILITY_WEIGHTS, 'Permeabilidad no contemplada')
            verify(all(math.isfinite(float(x)) and 1 <= float(x) <= 7 for x in f['props'].values()), 'Factor inicial fuera del dominio')
        for r in case['rules']:
            verify(r['source_id'] in factor_ids and r['target_id'] in factor_ids, 'Regla con factor inexistente')
            verify(r['sign'] in (-1, 1) and 1 <= r['row'] <= 5 and 1 <= r['column'] <= 5, 'Regla fuera del alcance')
            verify(r['intensity'] >= 0 and r['intensity'] <= 1 and r['probability'] == 1, 'Regla no determinista')
    return cases


def create_engine(case, *, override=None):
    from urban_interfaces.simulation.simulation_engine import SimulationEngine
    from urban_interfaces.core.registries.factor_registry import FactorRegistry
    from urban_interfaces.core.registries.intersection_registry import IntersectionRegistry
    from urban_interfaces.core.models.factor_model import FactorModel
    from urban_interfaces.core.models.intersection_model import IntersectionModel

    fr = FactorRegistry()
    models = {}
    for f in case['factors']:
        props = {k:float(f['props'][k]) for k in PROP_KEYS}
        m = FactorModel(factor_id=int(f['id']), tipo_factor='Fisicos',
            componente=f['component'], nombre=f'SIM03_Factor_{f["id"]}',
            tipo_rol=f['role'], permeabilidad=f['permeability'],
            props=props, prev_props=dict(props), trends=[0]*5,
            coef_crecimiento=float(f['growth']), coef_mantenimiento=float(f['maintenance']))
        if override:
            override(m)
        fr.add(m)
        models[int(f['id'])] = m

    ir = IntersectionRegistry()
    if case['mode'] == 'intersection':
        spec = case['intersection']
        inter = IntersectionModel.build([models[p] for p in spec['parent_ids']],
                    exclusive=spec['exclusive'], order=len(spec['parent_ids']), area=spec['area'])
        ir.upsert(inter)
    else:
        inter = None

    rules = {}
    for r in case['rules']:
        key = f'{models[r["source_id"]].componente}|{models[r["target_id"]].componente}'
        matrix = rules.setdefault(key, {})
        cols = matrix.setdefault(str(r['row']), {})
        verify(str(r['column']) not in cols, 'Fixture contiene celdas de reglas duplicadas')
        cols[str(r['column'])] = {'type':'rules_v2', 'data':[[int(r['sign']), 1, 0]],
                    'int':float(r['intensity']), 'prob':float(r['probability'])}

    eng = SimulationEngine(fr, ir, rules, seed=SEED,
        average_external_by_emitters=bool(case.get('average_external_by_emitters', False)))
    return eng, fr, inter


def oracle_intersection(case):
    factors = {f['id']: f for f in case['factors']}
    parents = [factors[i] for i in case['intersection']['parent_ids']]
    denom = sum(ROLE_WEIGHTS[f['role']] for f in parents)
    base = {k:sum(float(f['props'][k])*ROLE_WEIGHTS[f['role']] for f in parents)/denom for k in PROP_KEYS}
    delta = {k:0.0 for k in PROP_KEYS}
    emitters = {k:set() for k in PROP_KEYS}
    for r in case['rules']:
        src, dst = factors[r['source_id']], factors[r['target_id']]
        prop = PROP_KEYS[r['column']-1]
        pressure = float(src['props'][PROP_KEYS[r['row']-1]]) * float(r['sign']) * r['intensity']
        pressure *= ROLE_WEIGHTS[src['role']] * PERMEABILITY_WEIGHTS[dst['permeability']]
        delta[prop] += pressure
        if abs(pressure) > 1e-15:
            emitters[prop].add(r['source_id'])
    if case['average_external_by_emitters']:
        for prop, sources in emitters.items():
            if sources:
                delta[prop] /= len(sources)
    raw = {k:base[k]+delta[k] for k in PROP_KEYS}
    final = {k:clamp(raw[k]) for k in PROP_KEYS}
    return base, delta, raw, final


def oracle_internal(case):
    f = case['factors'][0]
    base = {k:float(f['props'][k]) for k in PROP_KEYS}
    forces = {k:0.0 for k in PROP_KEYS}
    for r in case['rules']:
        verify(r['source_id'] == r['target_id'], 'Regla interna con origen/destino diferentes')
        verify(r['row'] != r['column'], 'Regla diagonal no permitida en ensayo')
        src = PROP_KEYS[r['row']-1]
        dst = PROP_KEYS[r['column']-1]
        forces[dst] += base[src] * r['sign'] * r['intensity']
    raw = dict(base)
    for prop, force in forces.items():
        if force:
            distance = (7.0-base[prop]) if force > 0 else (base[prop]-1.0)
            raw[prop] = base[prop] + force*distance/6.0
    final = {k:clamp(raw[k]) for k in PROP_KEYS}
    return base, forces, raw, final


def check_all_properties(fr, inter, tick, case_id):
    for model in fr.alive_models():
        for prop in PROP_KEYS:
            x = model.props[prop]
            verify(isinstance(x, (int, float)) and math.isfinite(x) and 1-1e-12 <= x <= 7+1e-12,
                f'{case_id}: factor {model.factor_id} propiedad {prop}={x} fuera de [1,7] tick {tick}')
    if inter is not None:
        for prop in PROP_KEYS:
            x = inter.props[prop]
            verify(isinstance(x, (int, float)) and math.isfinite(x) and 1-1e-12 <= x <= 7+1e-12,
                f'{case_id}: interfase propiedad {prop}={x} fuera de [1,7] tick {tick}')


def run_case(case):
    eng, fr, inter = create_engine(case)
    verify(not eng.validate_model_domain(), 'Escenario contiene valores iniciales invalidos')
    base, impacts, raw, final = (oracle_intersection(case) if inter else oracle_internal(case))
    prop_anchor, a_base, a_raw, a_final, a_count = ANCHORS[case['id']]
    near(base[prop_anchor], a_base, 'Ancla base')
    near(raw[prop_anchor], a_raw, 'Ancla bruto')
    near(final[prop_anchor], a_final, 'Ancla final')

    clamp_props = [prop for prop in PROP_KEYS if abs(raw[prop]-final[prop]) > 1e-12]
    expected_total = int(case['ticks'])*len(clamp_props)
    verify(expected_total == a_count, f'Ancla de eventos no coincide: {case["id"]}, {expected_total} vs {a_count}')
    kind = 'intersection' if inter is not None else 'factor'
    entity = str(inter.intersection_id if inter is not None else fr.all()[0].factor_id)
    expected_recent = []
    history = []
    for tick in range(1, int(case['ticks'])+1):
        done = eng.run_step_internal_only()
        verify(done is True, 'El motor rechazo un tick valido')
        verify(eng.iteracion == tick, f'Numero de tick inesperado: {eng.iteracion}')
        check_all_properties(fr, inter, tick, case['id'])
        entity_obj = inter if inter is not None else fr.get(case['factors'][0]['id'])
        for prop in PROP_KEYS:
            near(entity_obj.props[prop], final[prop], f'{case["id"]} tick {tick} {prop}')
        # El oraculo se mantiene constante en este fixture controlado: factores sin
        # fuerzas internas persistentes, o unica iteracion cuando las hay.
        d = eng.get_diagnostics()
        exp = tick*len(clamp_props)
        verify(d['clamp_events_total'] == exp, f'{case["id"]} tick {tick}: clamps {d["clamp_events_total"]} != {exp}')
        verify(d['clamp_events_intersections' if inter else 'clamp_events_factors'] == exp,
               f'{case["id"]}: origen de clamps incorrecto')
        verify(d['clamp_events_factors' if inter else 'clamp_events_intersections'] == 0,
               f'{case["id"]}: se registraron clamps en entidad incorrecta')
        for prop in PROP_KEYS:
            verify(d['clamp_by_property'].get(prop) == (tick if prop in clamp_props else 0),
                    f'{case["id"]}: contador por propiedad incorrecto: {prop}')
        for prop in clamp_props:
            expected_recent.append({'iteration':tick,'entity_kind':kind,'entity_id':entity,'property':prop,
                    'raw_value':raw[prop],'clamped_value':final[prop]})
        history.append({'tick':tick,'estado':{k:entity_obj.props[k] for k in PROP_KEYS},
                        'clamps_acumulados':d['clamp_events_total']})

    d = eng.get_diagnostics()
    recent = d['recent_clamp_events']
    wanted = expected_recent[-100:]
    verify(len(recent) == len(wanted), f'{case["id"]}: tamano del historial acotado incorrecto')
    for idx,(observed, reference) in enumerate(zip(recent, wanted)):
        for key in ('iteration','entity_kind','entity_id','property'):
            verify(observed[key] == reference[key], f'{case["id"]}: historial[{idx}] campo {key} incorrecto')
        for key in ('raw_value','clamped_value'):
            near(observed[key],reference[key],f'{case["id"]}: historial[{idx}] {key}')
    verify(d['iterations'] == case['ticks'], 'Diagnostico cuenta ticks incorrectamente')
    verify(d['value_range'] == [1.0,7.0], 'Rango reportado incorrecto')
    verify(d['seed'] == SEED and d['average_external_by_emitters'] == bool(case.get('average_external_by_emitters',False)),
           'Configuracion del diagnostico inconsistente')
    verify(d['clamp_events_total'] == sum(d['clamp_by_property'].values()), 'Contadores acumulados no cierran')
    return dict(caso=case['id'],estado='APROBADO',ticks=case['ticks'],tipo=kind,
                descripcion=case.get('objetivo',''),base=base,impacto=impacts,bruto=raw,final=final,
                clamps_esperados=expected_total,clamps_observados=d['clamp_events_total'],
                clamps_por_propiedad=d['clamp_by_property'],diagnostico=d,
                historial_acotado_cantidad=len(recent)),history


def test_invalid_domain(cases):
    template=next(c for c in cases if c['id'] == '2X_borde_inferior_sin_clamp')
    details=[]
    for prop,value in [('masa_critica',0.99),('calidad',7.01)]:
        def override(m):
            if m.factor_id==1:
                m.props[prop]=value
        eng,fr,inter=create_engine(template,override=override)
        issues=eng.validate_model_domain()
        verify(issues and any(prop in msg for msg in issues),f'No se detecto entrada fuera de [1,7] {prop}={value}')
        try:
            eng.run_step_internal_only()
        except ValueError as exc:
            verify('rango' in str(exc).lower(), 'Error de dominio sin mensaje explicativo')
        else:
            raise AssertionError(f'La entrada {prop}={value} se simulo sin ser rechazada')
        verify(eng.iteracion==0 and eng.get_diagnostics()['clamp_events_total']==0,
               'El motor avanzo pese a entrada invalida')
        details.append({'propiedad':prop,'valor_invalido':value,'rechazo':'APROBADO'})
    return details


def main():
    out=RESULTS_ROOT/datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')
    out.mkdir(parents=True,exist_ok=False)
    results=[]; paths={}; errors=[]; trace={}
    motor_sha=sha(MOTOR) if MOTOR.exists() else None
    print('=== SIM-03 · DOMINIO OPERATIVO Y CLAMPS ===',flush=True)
    print('Motor SHA-256:',motor_sha,flush=True)
    print('Evidencias:',out,flush=True)
    try:
        cases=load_cases()
        for case in cases:
            try:
                record,hist=run_case(case)
                print(f"  {case['id']:<39}: APROBADO | base={record['base']['masa_critica']:.4f} bruto={record['bruto']['masa_critica']:.4f} final={record['final']['masa_critica']:.4f} clamps={record['clamps_observados']}",flush=True)
                results.append(record)
                trace[case['id']]=hist
            except Exception as exc:
                msg=f"{case['id']}: {type(exc).__name__}: {exc}"
                print('  NO_APROBADO',msg,flush=True)
                errors.append(msg)
                results.append({'caso':case['id'],'estado':'NO_APROBADO','error':msg})
                trace[case['id']]={'error':traceback.format_exc()}
        try:
            invalid=test_invalid_domain(cases)
            print('  rechazo_entradas_fuera_de_rango              : APROBADO (2/2)',flush=True)
        except Exception as exc:
            invalid=[]
            msg=f'rechazo_entradas_fuera_de_rango: {exc}'
            errors.append(msg)
            print('  NO_APROBADO',msg,flush=True)
    except Exception as exc:
        invalid=[]
        msg=f'Error inicial del kit: {type(exc).__name__}: {exc}'
        errors.append(msg)
        print('  NO_APROBADO',msg,flush=True)
        trace['error_kit']=traceback.format_exc()

    expected_n=len(ANCHORS)
    passed=sum(x.get('estado')=='APROBADO' for x in results)
    result='APROBADO' if not errors and passed==expected_n and len(invalid)==2 else 'NO_APROBADO'
    report={
        'caso':'SIM-03','titulo':'Dominio operativo [1,7] y clamps',
        'referencia_plan':'Plan de Pruebas 6.1, SIM-03, actividad 6.2; SAT-01 y CP-MOT-4X-05 o regresion equivalente',
        'fecha_utc':datetime.now(timezone.utc).isoformat(),
        'entorno':{'sistema':platform.platform(),'python':platform.python_version(),'arquitectura':platform.machine()},
        'motor':{'ruta':str(MOTOR),'sha256':motor_sha,'sha256_sim01':EXPECTED_SHA_SIM01,
                 'misma_version_que_sim01':motor_sha==EXPECTED_SHA_SIM01},
        'fixture':{'ruta':str(FIXTURE),'sha256':sha(FIXTURE) if FIXTURE.exists() else None},
        'alcance':{'escenarios_totales':expected_n,'aprobados':passed,'checks_entrada_invalida':len(invalid),
                  'ticks_totales':sum(x['ticks'] for x in results if 'ticks' in x),
                  'propiedades':list(PROP_KEYS),'dominio_implementado':[1.,7.]},
        'ensayos':results, 'entradas_invalidas':invalid,'errores':errors,
        'advertencias':([] if motor_sha==EXPECTED_SHA_SIM01 else ['El SHA del motor cambio respecto de SIM-01; conservarlo como nueva linea base si se aprueba numericamente.']),
        'nota_historica':'SAT-REG-01 es equivalente sintetico: NO es reproduccion literal de SAT-01 historico. CP-MOT-4X-05 es escenario sintetico controlado del motor.',
        'evidencia_gui':'NO_APLICA al validador automatico. El plan pide captura; conservar captura del resumen de consola para el informe.',
        'resultado':result,
        'archivo_evidencia':str(out/'SIM-03_resultado.json')}
    (out/'SIM-03_resultado.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    (out/'SIM-03_trayectorias.json').write_text(json.dumps(trace,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    summary=['SIM-03 · RESUMEN DE EVIDENCIA',f'Motor SHA-256: {motor_sha}',
             f'Escenarios aprobados: {passed}/{expected_n}',f'Rechazos de entrada invalida: {len(invalid)}/2',
             f'Resultado motor: {result}','',
             f"{'Escenario':39} {'MC base':>9} {'MC bruto':>9} {'MC final':>9} {'Clamps':>8} {'Estado':>12}"]
    for r in results:
        if r.get('estado')!='APROBADO':
            summary.append(f"{r['caso'][:39]:39} {'':>9} {'':>9} {'':>9} {'':>8} NO_APROBADO")
        else:
            summary.append(f"{r['caso'][:39]:39} {r['base']['masa_critica']:9.4f} {r['bruto']['masa_critica']:9.4f} {r['final']['masa_critica']:9.4f} {r['clamps_observados']:8} APROBADO")
    (out/'SIM-03_resumen.txt').write_text('\n'.join(summary)+'\n',encoding='utf-8')
    print(f'\nRESULTADO SIM-03 (motor): {result}',flush=True)
    print('Archivo de evidencia:',out/'SIM-03_resultado.json',flush=True)
    return 0 if result=='APROBADO' else 1


if __name__=='__main__':
    raise SystemExit(main())
