"""Regresión reproducible 2x, 3x y saturación sobre SimulationEngine v1.1.

Estructura obligatoria:
  <raiz_proyecto>/urban_interfaces/
  <raiz_proyecto>/tests/sim_01_regresion/scripts/validar_motor_2x_3x_sat.py

Ejecutar desde cualquier directorio:
  python tests/sim_01_regresion/scripts/validar_motor_2x_3x_sat.py

Resultados nuevos: tests/sim_01_regresion/resultados_individuales/2x_3x_sat/
Esta batería es una REEJECUCIÓN CONTROLADA sobre la versión actual, no una
reproducción automática de logs históricos 2x/3x/SAT-01 sin su configuración original.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[3]  # raiz: tests/validacion_motor/scripts/archivo.py
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from urban_interfaces.simulation.simulation_engine import SimulationEngine
    from urban_interfaces.core.registries.factor_registry import FactorRegistry
    from urban_interfaces.core.registries.intersection_registry import IntersectionRegistry
    from urban_interfaces.core.models.factor_model import FactorModel, PROP_KEYS
    from urban_interfaces.core.models.intersection_model import IntersectionModel
except ImportError as exc:
    raise SystemExit('No se encuentra urban_interfaces/. Conserve tests/ al mismo nivel que urban_interfaces/.') from exc

ENGINE_FILE = ROOT / 'urban_interfaces/simulation/simulation_engine.py'
DEFAULT_OUT = ROOT / 'tests/sim_01_regresion/resultados_individuales/2x_3x_sat'
SEED = 12345
VALUES = (3.0, 4.0, 5.0)
WEIGHTS = (3.0, 2.0, 1.0)
ROLES = ('Gestor', 'Productor', 'Transmisor')
COMPONENTS = ('1 - TRAZADO', '2 - PARCELARIO', '3 - DENSIDAD EDILICIA')


def build(n, *, edges=(), intensity=.1, probability=1., average=False,
          closed=(), order=None, seed=SEED, coef=None):
    """edges: (id_emisor,id_receptor, signo); propiedad MC -> MC."""
    assert n in (2,3)
    fr = FactorRegistry()
    mods = {}
    for i in range(1, n+1):
        props = {key: 4.0 for key in PROP_KEYS}
        props['masa_critica'] = VALUES[i-1]
        model = FactorModel(
            factor_id=i, tipo_factor='Fisicos', componente=COMPONENTS[i-1],
            nombre=f'Factor {i}', tipo_rol=ROLES[i-1],
            permeabilidad='Cerrado' if i in closed else 'Abierto',
            props=dict(props), prev_props=dict(props), trends=[0]*5,
            coef_crecimiento=(coef or {}).get(i, 1.), coef_mantenimiento=1.,
        )
        mods[i] = model
    for i in (order or tuple(range(1,n+1))):
        fr.add(mods[i])
    ir = IntersectionRegistry()
    inter = IntersectionModel.build([mods[i] for i in range(1,n+1)], exclusive=True, order=n, area=42.)
    ir.upsert(inter)
    rules = {}
    for source,target,sign in edges:
        assert source != target and 1 <= source <= n and 1 <= target <= n
        rules[f'{COMPONENTS[source-1]}|{COMPONENTS[target-1]}'] = {
            '1': {'1': {'type':'rules_v2','data':[[int(sign),1,0]],
                        'int':intensity,'prob':probability}}
        }
    engine = SimulationEngine(fr, ir, rules, seed=seed, average_external_by_emitters=average)
    return engine, fr, inter


def independent_oracle(n, edges, intensity, *, closed=(), average=False):
    """Oráculo independiente con constantes explícitas del diseño del ensayo.

    Base: sum(MC_i * peso_i) / sum(pesos).
    Impactos: MC_emisor * signo * intensidad * peso_emisor * permeabilidad_receptor.
    """
    base = sum(VALUES[i]*WEIGHTS[i] for i in range(n)) / sum(WEIGHTS[:n])
    impact = 0.
    emitters = set()
    for source,target,sign in edges:
        permeability = .5 if target in closed else 1.
        effect = VALUES[source-1] * WEIGHTS[source-1] * sign * intensity * permeability
        impact += effect
        if abs(effect)>1e-15:
            emitters.add(source)
    if average and emitters:
        impact /= len(emitters)
    raw = base + impact
    final = min(7.,max(1.,raw))
    return base, impact, raw, final


CASES = [
    ('2X-00_neutro',2,[],0.,[],False),
    ('2X-01_un_emisor_positivo',2,[(1,2,+1)],.10,[],False),
    ('2X-02_emisor_invertido',2,[(2,1,+1)],.10,[],False),
    ('2X-03_un_emisor_negativo',2,[(1,2,-1)],.10,[],False),
    ('2X-04_receptor_cerrado',2,[(1,2,+1)],.10,[2],False),
    ('3X-00_neutro',3,[],0.,[],False),
    ('3X-01_un_emisor',3,[(1,3,+1)],.10,[],False),
    ('3X-02_dos_emisores',3,[(1,3,+1),(2,3,+1)],.10,[],False),
    ('3X-03_receptor_cerrado',3,[(1,3,+1),(2,3,+1)],.10,[3],False),
    ('3X-04_impactos_opuestos',3,[(1,3,+1),(2,3,-1)],.10,[],False),
    ('SAT-REG-01_presion_alta',3,[(1,3,+1),(2,3,+1)],.25,[],False),
    ('SAT-REG-02_un_emisor_dos_receptores',3,[(1,2,+1),(1,3,+1)],.25,[],False),
]


def run_case(name,n,edges,intensity,closed=(),average=False,ticks=300):
    eng, fr, inter = build(n,edges=edges,intensity=intensity,average=average,closed=closed)
    base,impact,raw,expected=independent_oracle(n,edges,intensity,closed=closed,average=average)
    before = {i:dict(fr.get(i).props) for i in range(1,n+1)}
    for tick in range(ticks):
        eng.run_step_internal_only()
        actual=inter.props['masa_critica']
        if not math.isclose(actual,expected,rel_tol=0,abs_tol=1e-10):
            raise AssertionError(f'{name} tick {tick+1}: resultado {actual}, esperado {expected}')
    d=eng.get_diagnostics()
    expected_clamps=ticks if not math.isclose(raw,expected,abs_tol=1e-12) else 0
    assert d['clamp_events_total']==expected_clamps,(name,d['clamp_events_total'],expected_clamps)
    assert d['clamp_events_factors']==0
    assert d['clamp_events_intersections']==expected_clamps
    assert d['clamp_by_property']['masa_critica']==expected_clamps
    assert d['iterations']==ticks
    for i in range(1,n+1):
        assert fr.get(i).props == before[i],(name,i)
    for prop in PROP_KEYS:
        if prop!='masa_critica':
            assert math.isclose(inter.props[prop],4.,abs_tol=1e-10),(name,prop,inter.props[prop])
    return dict(caso=name,orden=n,modo='promedio' if average else 'suma_bruta',
        relaciones=len(edges),emisores=len(set(e[0] for e in edges)),
        intensidad=intensity,receptores_cerrados=','.join(map(str,closed)),
        base_mc=base,impacto_mc=impact,mc_bruta=raw,mc_esperada=expected,
        mc_obtenida=inter.props['masa_critica'],iteraciones=ticks,
        saturaciones=d['clamp_events_total'],seed=SEED,estado='OK')


class Motor2x3xTests(unittest.TestCase):
    def test_2x_base_y_rol(self):
        self.assertAlmostEqual(independent_oracle(2,[],0)[0],3.4)
        self.assertAlmostEqual(run_case('test2x',2,[(1,2,1)],.1,ticks=4)['mc_obtenida'],4.3)

    def test_2x_permeabilidad(self):
        self.assertAlmostEqual(run_case('cerrado',2,[(1,2,1)],.1,closed=[2],ticks=4)['mc_obtenida'],3.85)

    def test_2x_signo(self):
        self.assertAlmostEqual(run_case('negativo',2,[(1,2,-1)],.1,ticks=4)['mc_obtenida'],2.5)

    def test_3x_base_y_rol(self):
        self.assertAlmostEqual(independent_oracle(3,[],0)[0],22/6)
        self.assertAlmostEqual(run_case('base3x',3,[],0,ticks=4)['mc_obtenida'],22/6)

    def test_3x_dos_emisores(self):
        self.assertAlmostEqual(run_case('dos_emisores',3,[(1,3,1),(2,3,1)],.1,ticks=4)['mc_obtenida'],(22/6)+1.7)

    def test_3x_receptor_cerrado(self):
        self.assertAlmostEqual(run_case('cerrado3x',3,[(1,3,1),(2,3,1)],.1,closed=[3],ticks=4)['mc_obtenida'],(22/6)+.85)

    def test_3x_impactos_contrarios(self):
        self.assertAlmostEqual(run_case('opuestos',3,[(1,3,1),(2,3,-1)],.1,ticks=4)['mc_obtenida'],(22/6)+.1)

    def test_3x_promedio_versus_suma(self):
        edges=[(1,3,1),(2,3,1)]
        raw=run_case('suma',3,edges,.1,ticks=4)['mc_obtenida']
        avg=run_case('promedio',3,edges,.1,average=True,ticks=4)['mc_obtenida']
        self.assertAlmostEqual(raw,(22/6)+1.7)
        self.assertAlmostEqual(avg,(22/6)+.85)

    def test_saturacion_diagnosticada(self):
        result=run_case('sat',3,[(1,3,1),(2,3,1)],.25,ticks=15)
        self.assertGreater(result['mc_bruta'],7)
        self.assertEqual(result['saturaciones'],15)
        self.assertEqual(result['mc_obtenida'],7)

    def test_un_emisor_dos_receptores(self):
        edges=[(1,2,1),(1,3,1)]
        a=run_case('sin_normalizar',3,edges,.25,ticks=15)
        b=run_case('promedio',3,edges,.25,average=True,ticks=15)
        self.assertEqual(a['saturaciones'],15)
        self.assertEqual(b['saturaciones'],15)

    def test_independencia_orden_registro(self):
        edges=[(1,3,1),(2,3,-1)]
        vals=[]
        for order in ((1,2,3),(3,2,1)):
            eng,_,inter=build(3,edges=edges,intensity=.1,order=order)
            eng.run_step_internal_only()
            vals.append(inter.props['masa_critica'])
        self.assertAlmostEqual(vals[0],vals[1])

    def test_falla_de_dominio(self):
        eng,fr,_=build(2)
        fr.get(1).props['masa_critica']=8.
        with self.assertRaisesRegex(ValueError,'rango'):
            eng.run_step_internal_only()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',default=str(DEFAULT_OUT),help='Carpeta de evidencia (dentro de tests recomendado)')
    args=parser.parse_args()
    out=Path(args.output)
    out.mkdir(parents=True,exist_ok=True)
    with (out/'unittest.txt').open('w',encoding='utf-8') as stream:
        suite=unittest.defaultTestLoader.loadTestsFromTestCase(Motor2x3xTests)
        verdict=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    if not verdict.wasSuccessful():
        print('Fallaron pruebas; revisar',out/'unittest.txt')
        return 1
    results=[]
    for name,n,edges,intensity,closed,_ in CASES:
        results.append(run_case(name,n,edges,intensity,closed))
    # Pares que comparan normalización en 3x.
    for name,n,edges,intensity,closed,_ in CASES:
        if name in ('3X-02_dos_emisores','3X-03_receptor_cerrado','SAT-REG-01_presion_alta','SAT-REG-02_un_emisor_dos_receptores'):
            results.append(run_case(name,n,edges,intensity,closed,average=True))
    with (out/'resultados.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(results[0]))
        w.writeheader(); w.writerows(results)
    data={'alcance':'Reejecución sintética controlada 2x/3x/SAT-REG sobre motor v46',
          'no_equivalencia_historica':'SAT-REG-01 NO es reproducción literal del SAT-01 anterior (entrada histórica incompleta)',
          'motor_sha256':hashlib.sha256(ENGINE_FILE.read_bytes()).hexdigest(),
          'version_python':sys.version.split()[0], 'seed':SEED,
          'unittests':verdict.testsRun,'unittests_ok':verdict.wasSuccessful(),
          'escenarios':results}
    (out/'resultados_completos.json').write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf-8')
    print(f'OK: {verdict.testsRun} pruebas unitarias y {len(results)} corridas controladas (300 iteraciones cada una).')
    print('Motor SHA-256:',data['motor_sha256'])
    print('Evidencias:',out)
    for row in results:
        print(f"{row['caso']:36} {row['modo']:10} base={row['base_mc']:.4f} bruto={row['mc_bruta']:.4f} final={row['mc_obtenida']:.4f} clamps={row['saturaciones']}")
    return 0

if __name__=='__main__':
    raise SystemExit(main())
