"""Pruebas reproducibles de SimulationEngine v1.1 (v46).

Ejecutar en la raiz del ZIP v46 descomprimido:
  python validar_motor_4x.py
  python validar_motor_4x.py --output resultados_motor_4x

No modifica el motor ni escribe en proyectos reales.
Copia adaptada únicamente para rutas de este kit (SIM-01).
"""
import argparse
import csv
import hashlib
import json
import math
import random
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from urban_interfaces.simulation.simulation_engine import SimulationEngine
    from urban_interfaces.core.registries.factor_registry import FactorRegistry
    from urban_interfaces.core.registries.intersection_registry import IntersectionRegistry
    from urban_interfaces.core.models.factor_model import FactorModel, PROP_KEYS
    from urban_interfaces.core.models.intersection_model import IntersectionModel
except ImportError as e:
    raise SystemExit('No se encuentran los archivos v46: coloque este script al lado de la carpeta urban_interfaces/ y reintente.') from e

SRC = ROOT / 'urban_interfaces/simulation/simulation_engine.py'
SEED = 12345
COMPONENTS = ('1 - TRAZADO', '2 - PARCELARIO', '3 - DENSIDAD EDILICIA', '4 - TIPOLOGÍA EDILICIA')
MCS = (3.0, 4.0, 5.0, 6.0)
ROLES = ('Gestor', 'Productor', 'Transmisor', 'Transmisor')


def build_scenario(*, edges=(), intensity=0.1, probability=1.0, average=False, permeability=None, order=(1,2,3,4), seed=SEED, coef=None):
    """edges: (emitter_id,target_id,sign) con fuente MC y destino MC."""
    permeability = permeability or {}
    coef = coef or {}
    fr = FactorRegistry()
    original = {}
    for i in range(1, 5):
        props = {k: 4.0 for k in PROP_KEYS}
        props['masa_critica'] = MCS[i-1]
        m = FactorModel(
            factor_id=i, tipo_factor='Fisicos', componente=COMPONENTS[i-1],
            nombre=f'Factor {i}', tipo_rol=ROLES[i-1],
            permeabilidad=permeability.get(i, 'Abierto'),
            props=dict(props), prev_props=dict(props), trends=[0]*5,
            coef_crecimiento=coef.get(i, 1.0), coef_mantenimiento=1.0,
        )
        original[i] = m
    for i in order:
        fr.add(original[i])
    ir = IntersectionRegistry()
    inter = IntersectionModel.build([original[i] for i in sorted(original)], exclusive=True, order=4, area=42.0)
    ir.upsert(inter)
    rules = {}
    for sid,tid,effect in edges:
        assert sid != tid and 1 <= sid <= 4 and 1 <= tid <= 4
        rules[f'{COMPONENTS[sid-1]}|{COMPONENTS[tid-1]}'] = {
            '1': {'1': {'type': 'rules_v2', 'data': [[int(effect),1,0]],
                         'int': intensity, 'prob': probability}}
        }
    engine = SimulationEngine(fr, ir, rules, seed=seed,
                              average_external_by_emitters=average)
    return engine, fr, inter


def reference_raw(edges, intensity, permeability=None, average=False):
    # Oráculo independiente: rol(3/2/1/1), MC(3/4/5/6), permeabilidad abierto=1, cerrado=0.5.
    permeability = permeability or {}
    weights = [3.0, 2.0, 1.0, 1.0]
    base = sum(v*w for v,w in zip(MCS, weights)) / sum(weights)
    delta = 0.0
    distinct_emitters = set()
    for sid,tid,sgn in edges:
        eff = 0.5 if permeability.get(tid, 'Abierto') == 'Cerrado' else 1.0
        effect = MCS[sid-1]*weights[sid-1]*intensity*sgn*eff
        delta += effect
        if abs(effect) > 1e-15: distinct_emitters.add(sid)
    if average and distinct_emitters:
        delta /= len(distinct_emitters)
    return base, delta, base + delta


CASES = [
    ('4X-00_neutro', [], 0.0, 300),
    ('4X-01_un_emisor', [(1,4,1)], 0.10, 300),
    ('4X-02_dos_emisores_moderado', [(1,4,1),(2,4,1)], 0.10, 300),
    ('4X-03_tres_emisores_moderado', [(1,4,1),(2,4,1),(3,4,1)], 0.10, 300),
    ('4X-04_dos_emisores_presion_alta', [(1,4,1),(2,4,1)], 0.20, 300),
    ('4X-05_tres_emisores_presion_alta', [(1,4,1),(2,4,1),(3,4,1)], 0.20, 300),
    ('4X-06_un_emisor_tres_receptores', [(1,2,1),(1,3,1),(1,4,1)], 0.15, 300),
    ('4X-07_impactos_contrarios', [(1,4,1),(2,4,-1)], 0.20, 300),
]


def run_case(case_name, edges, intensity, ticks=300, average=False, permeability=None):
    engine, fr, inter = build_scenario(edges=edges, intensity=intensity, average=average,
                                       permeability=permeability)
    base, delta, raw = reference_raw(edges, intensity, permeability, average)
    expected_clamped = min(7.0,max(1.0,raw))
    sampled = []
    for _ in range(ticks):
        engine.run_step_internal_only()
        result = inter.props['masa_critica']
        if not math.isclose(result, expected_clamped, rel_tol=0, abs_tol=1e-10):
            raise AssertionError(f'{case_name}: tick {engine.iteracion}, esperado {expected_clamped:.8f}, obtenido {result:.8f}')
        sampled.append(result)
    d = engine.get_diagnostics()
    expected_events = ticks if abs(expected_clamped-raw)>1e-12 else 0
    assert d['clamp_events_total']==expected_events, (case_name, d['clamp_events_total'],expected_events)
    assert d['clamp_events_factors']==0, (case_name,d)
    assert d['clamp_events_intersections']==expected_events, (case_name,d)
    assert d['clamp_by_property']['masa_critica']==expected_events, (case_name,d)
    assert d['iterations']==ticks
    for k in PROP_KEYS:
        if k!='masa_critica':
            assert inter.props[k] == 4.0, (case_name, k, inter.props[k])
    return {
        'caso':case_name,'modo':'promedio_emisores' if average else 'suma_bruta',
        'emisores':len(set(x[0] for x in edges)),
        'relaciones_dirigidas':len(edges),
        'intensidad':intensity, 'ticks':ticks,'base_mc':base,'impacto_mc':delta,
        'mc_bruta':raw, 'mc_final':sampled[-1],
        'clamps':d['clamp_events_total'], 'clamps_factores':d['clamp_events_factors'],
        'clamps_interfases':d['clamp_events_intersections'],
        'clamps_mc':d['clamp_by_property']['masa_critica'],
        'seed':SEED,'status':'OK'
    }


def run_stochastic(*, seed=SEED, average=False, probability=0.4, ticks=300):
    edges=[(1,4,1),(2,4,1),(3,4,1)]
    intensity=0.20
    engine,_,inter=build_scenario(edges=edges,intensity=intensity, probability=probability,
                                   average=average,seed=seed)
    oracle=random.Random(seed)
    values=[]
    expected_events=0
    active_histogram={i:0 for i in range(4)}
    for tick in range(ticks):
        active_edges=[]
        for edge in edges:
            if oracle.random()<probability:
                active_edges.append(edge)
        active_histogram[len(active_edges)]+=1
        _,_, raw=reference_raw(active_edges,intensity,average=average)
        expected=max(1.0,min(7.0,raw))
        if abs(raw-expected)>1e-12:
            expected_events+=1
        engine.run_step_internal_only()
        current=inter.props['masa_critica']
        if not math.isclose(current,expected,rel_tol=0,abs_tol=1e-10):
            raise AssertionError(f'MC tick {tick+1}: expected {expected}, result {current}')
        values.append(round(current,12))
    d=engine.get_diagnostics()
    if d['clamp_events_total']!=expected_events:
        raise AssertionError(f'Clamps Monte Carlo: {d["clamp_events_total"]}, esperado {expected_events}')
    return {
        'caso':'MC-4X_tres_emisores', 'modo':'promedio_emisores' if average else 'suma_bruta',
        'seed':seed,'probabilidad':probability,'intensidad':intensity,
        'ticks':ticks,'clamps':d['clamp_events_total'],
        'fraccion_clamp':round(d['clamp_events_total']/ticks,6),
        'ticks_por_emisores_activos':active_histogram,
        'mc_media':round(sum(values)/len(values),8),
        'mc_min':min(values),'mc_max':max(values),
        'firma_secuencia':hashlib.sha256(json.dumps(values).encode()).hexdigest(),
    }


class EngineTest(unittest.TestCase):
    def test_neutral_and_weighted_base(self):
        self.assertEqual(reference_raw([],0)[0],4.0)
        for avg in (False,True):
            engine, _, inter = build_scenario(average=avg)
            engine.run_step_internal_only()
            for k in PROP_KEYS:
                self.assertEqual(inter.props[k], 4.0)
            self.assertEqual(engine.get_diagnostics()['clamp_events_total'],0)

    def test_single_emitter_same_in_both_modes(self):
        edges=[(1,4,1)]
        for avg in (False,True):
            _,_, raw=reference_raw(edges, 0.1, average=avg)
            self.assertAlmostEqual(raw,4.9)
            engine,_,inter=build_scenario(edges=edges, intensity=0.1,average=avg)
            engine.run_step_internal_only()
            self.assertAlmostEqual(inter.props['masa_critica'],4.9)

    def test_multiple_emitter_clamping(self):
        edges=[(1,4,1),(2,4,1),(3,4,1)]
        self.assertAlmostEqual(reference_raw(edges,.2)[2],8.4)
        self.assertAlmostEqual(reference_raw(edges,.2,average=True)[2],4+4.4/3)
        r1=run_case('alta',edges,.2,300,False)
        r2=run_case('alta',edges,.2,300,True)
        self.assertEqual(r1['clamps'],300)
        self.assertEqual(r2['clamps'],0)

    def test_one_emitter_multiple_receivers_still_clamps(self):
        edges=[(1,2,1),(1,3,1),(1,4,1)]
        for avg in (False,True):
            self.assertAlmostEqual(reference_raw(edges,.15,average=avg)[2],8.05)
            r=run_case('multi_receptores',edges,.15,15,avg)
            self.assertEqual(r['clamps'],15)

    def test_role_and_permeability(self):
        edges=[(1,4,1)]
        closed={4:'Cerrado'}
        self.assertAlmostEqual(reference_raw(edges,.1,closed)[2],4.45)
        e,_,inter=build_scenario(edges=edges,intensity=.1,permeability=closed)
        e.run_step_internal_only()
        self.assertAlmostEqual(inter.props['masa_critica'],4.45)

    def test_opposite_impact_signs(self):
        edges=[(1,4,1),(2,4,-1)]
        e,_,inter=build_scenario(edges=edges,intensity=.2)
        e.run_step_internal_only()
        self.assertAlmostEqual(inter.props['masa_critica'],4.2)
        self.assertEqual(e.get_diagnostics()['clamp_events_total'],0)

    def test_registry_order_deterministic(self):
        edges=[(1,4,1),(2,4,1),(3,4,-1)]
        values=[]
        for order in [(1,2,3,4),(4,3,2,1)]:
            e,_,inter=build_scenario(edges=edges,intensity=.1,order=order)
            e.run_step_internal_only()
            values.append(inter.props['masa_critica'])
        self.assertAlmostEqual(*values)

    def test_probabilistic_reproducibility(self):
        # Orden estable, regla A->D; mismo estado y semilla = misma secuencia.
        edge=[(1,4,1)]
        histories=[]
        for seed in [12345,12345,98765]:
            e,_,inter=build_scenario(edges=edge,intensity=.2,probability=.4,seed=seed)
            h=[]
            for _ in range(100):
                e.run_step_internal_only()
                h.append(inter.props['masa_critica'])
            histories.append(h)
        self.assertEqual(histories[0],histories[1])
        self.assertNotEqual(histories[0],histories[2])
        self.assertTrue(all(any(math.isclose(x, v, abs_tol=1e-10) for v in (4.0, 5.8)) for x in histories[0]))

    def test_stochastic_reference_and_diagnostics(self):
        for average in (False,True):
            a=run_stochastic(seed=SEED,average=average, ticks=300)
            b=run_stochastic(seed=SEED,average=average, ticks=300)
            c=run_stochastic(seed=98765,average=average, ticks=300)
            self.assertEqual(a['firma_secuencia'],b['firma_secuencia'])
            self.assertNotEqual(a['firma_secuencia'],c['firma_secuencia'])
            self.assertGreater(a['mc_max'],a['mc_min'])

    def test_invalid_domain_rejected(self):
        e,fr,_ = build_scenario()
        fr.get(1).props['masa_critica']=8.0
        with self.assertRaisesRegex(ValueError,'rango'):
            e.run_step_internal_only()

    def test_no_memory_in_interface(self):
        e,_,inter=build_scenario(edges=[(1,4,1)],intensity=.1)
        e.run_step_internal_only()
        self.assertAlmostEqual(inter.props['masa_critica'],4.9)
        inter.props['masa_critica']=6.9  # interferencia deliberada de prueba
        e.run_step_internal_only()
        self.assertAlmostEqual(inter.props['masa_critica'],4.9)

    def test_factor_state_unchanged_with_neutral_coefficients(self):
        e,fr,_=build_scenario(edges=[(1,4,1)])
        before=[dict(fr.get(i).props) for i in range(1,5)]
        for _ in range(15): e.run_step_internal_only()
        after=[fr.get(i).props for i in range(1,5)]
        self.assertEqual(before,after)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',default=str(ROOT / 'tests/sim_01_regresion/resultados_individuales/4x'),help='Directorio para resultados')
    args=parser.parse_args()
    out=Path(args.output)
    out.mkdir(parents=True,exist_ok=True)
    stream=open(out/'unittest.txt','w',encoding='utf-8')
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(EngineTest)
    result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    stream.close()
    if not result.wasSuccessful():
        print('PRUEBAS NO SUPERADAS; consultar '+str(out/'unittest.txt'))
        return 1
    results=[]
    for name, edges, intensity, ticks in CASES:
        for average in (False,True):
            results.append(run_case(name,edges,intensity,ticks,average))
    results.append(run_case('4X-08_receptor_cerrado',[(1,4,1)],.1,300,False, {4:'Cerrado'}))
    results.append(run_case('4X-08_receptor_cerrado',[(1,4,1)],.1,300,True, {4:'Cerrado'}))
    stochastic=[run_stochastic(seed=seed,average=avg) for seed in (12345,98765) for avg in (False,True)]
    path=out/'resultados_4x.csv'
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    metadata={
       'descripcion':'Pruebas sintéticas controladas 4x; no son validación empírica ni reproducción literal de SAT-01',
       'script':'validar_motor_4x.py', 'engine_sha256':hashlib.sha256(SRC.read_bytes()).hexdigest() if SRC.exists() else None,
       'python':sys.version.split()[0], 'seed':SEED,
       'escala':[1,7], 'rol_por_id':list(ROLES),'MC_por_id':list(MCS),
       'reglas':'source MC -> target MC; tendencia=0; probabilidad=1; tipo rules_v2',
       'casos':results, 'estocasticos':stochastic, 'unittests':result.testsRun,
       'unittests_success':result.wasSuccessful(),
    }
    (out/'resultado_completo.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'OK: {result.testsRun} pruebas unitarias, {len(results)} corridas controladas, {len(stochastic)} corridas probabilísticas; 300 ticks cada corrida.')
    print(f'Motor SHA-256: {metadata["engine_sha256"]}')
    print('Archivos: '+str(out))
    for r in stochastic:
        print(f'MONTE CARLO seed={r["seed"]} modo={r["modo"]} MC media={r["mc_media"]:.3f}, clamps={r["clamps"]}/300')
    for r in results:
        print(f'{r["caso"]:36} {r["modo"]:18} base={r["base_mc"]:.3f} delta={r["impacto_mc"]:+.3f} bruto={r["mc_bruta"]:.3f} final={r["mc_final"]:.3f} clamps={r["clamps"]}')
    return 0

if __name__ == '__main__':
    sys.exit(main())
