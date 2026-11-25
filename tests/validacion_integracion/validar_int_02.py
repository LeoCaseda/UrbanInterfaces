"""INT-02 - Verificación de PREPARACIÓN del fixture (sin ejecutar la interfaz).

Ejemplo desde la raíz del proyecto:
python tests/validacion_integracion/validar_int_02.py \
  --original projects/INT-01_03_reabierto.json \
  --proyecto projects/INT-02_00_escenario_4_factores.json

Requiere Shapely. NO certifica filtros, NIA de GUI ni persistencia de selección.
"""
import argparse
import itertools
import json
import math
import sys
from functools import reduce
from pathlib import Path

try:
    from shapely.geometry import Polygon
except ImportError:
    print('ERROR: falta shapely (pip install shapely)')
    raise SystemExit(2)

COMPONENTES = [
    '1 - TRAZADO',
    '2 - PARCELARIO',
    '3 - DENSIDAD EDILICIA',
    '4 - TIPOLOGÍA EDILICIA',
]
RESULTADO_ESPERADO = {
    (1, 2): 804.307938,
    (1, 3): 1704.423185,
    (2, 3): 7413.297535,
    (2, 4): 1173.369783,
    (1, 2, 3): 345.884730,
    (1, 2, 4): 239.488213,
    (2, 3, 4): 1248.691906,
    (1, 2, 3, 4): 440.450098,
}


def cargar(ruta):
    with Path(ruta).open('r', encoding='utf-8') as f:
        return json.load(f)


def poligonos(fixture):
    polys = {}
    for item in fixture['items']:
        px, py = item.get('item_pos', (0, 0))
        coords = [(float(x) + float(px), float(y) + float(py)) for x, y in item['points']]
        polys[item['id']] = Polygon(coords)
    return polys


def exclusivas(ps):
    resultados = {}
    for orden in range(2, len(ps) + 1):
        for ids in itertools.combinations(sorted(ps), orden):
            inter = reduce(lambda a, b: a.intersection(b), (ps[i] for i in ids))
            for otro in ps:
                if otro not in ids:
                    inter = inter.difference(ps[otro])
            if inter.area > 1e-5:
                resultados[ids] = inter.area
    return resultados


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--original', default='projects/INT-01_03_reabierto.json')
    parser.add_argument('--proyecto', default='projects/INT-02_00_escenario_4_factores.json')
    args = parser.parse_args()

    try:
        src, target = cargar(args.original), cargar(args.proyecto)
    except (OSError, json.JSONDecodeError) as exc:
        print(f'ERROR: {exc}')
        return 2

    checks = {}
    def comprobar(nombre, condicion):
        checks[nombre] = bool(condicion)
        print(f"  {nombre:51}: {'APROBADO' if condicion else 'NO_APROBADO'}")

    comprobar('cuatro_items_y_factores', len(target.get('items', [])) == 4 and len(target.get('factors', [])) == 4)
    comprobar('ids_1_a_4_unicos',
              sorted(i['id'] for i in target['items']) == [1, 2, 3, 4]
              and sorted(i['factor_id'] for i in target['factors']) == [1, 2, 3, 4])
    comprobar('tres_geometrias_originales_intactas', target['items'][:3] == src['items'])
    comprobar('tres_factores_originales_intactos', target['factors'][:3] == src['factors'])
    comprobar('factor_4_componente_y_datos', any(
        f.get('factor_id') == 4
        and f.get('componente') == COMPONENTES[3]
        and all(f.get('props', {}).get(k) == 6.0 for k in ('masa_critica', 'diversidad', 'orden', 'calidad', 'entropia'))
        for f in target['factors']))
    comprobar('plano_base_referencia_conservada', target.get('background_image') == src.get('background_image'))
    comprobar('snapshot_con_16_matrices', len(target.get('rules', {}).get('reglas', {})) == 16)
    comprobar('relaciones_16_dirigidas',
              set(target.get('required_rules', [])) == {f'{a}|{b}' for a in COMPONENTES for b in COMPONENTES}
              and len(target.get('required_rules', [])) == 16)
    original_rules = src.get('rules', {}).get('reglas', {})
    modified_rules = target.get('rules', {}).get('reglas', {})
    comprobar('nueve_reglas_originales_intactas', all(modified_rules.get(k) == v for k, v in original_rules.items()))
    comprobar('catalogo_y_metadatos_conservados',
              target.get('rules', {}).get('factores') == src.get('rules', {}).get('factores')
              and target.get('rules', {}).get('metadata_categorias') == src.get('rules', {}).get('metadata_categorias'))
    ps = poligonos(target)
    comprobar('cuatro_geometrias_validas', len(ps) == 4 and all(p.is_valid and p.area > 0 for p in ps.values()))
    res = exclusivas(ps)
    comprobar('ocho_regiones_esperadas_2x_3x_4x',
              set(res) == set(RESULTADO_ESPERADO)
              and all(math.isclose(res[ids], a, abs_tol=0.005) for ids, a in RESULTADO_ESPERADO.items()))
    comprobar('region_4x_positiva', res.get((1, 2, 3, 4), 0) > 100)
    comprobar('region_3x_original_conserva_area', res.get((1, 2, 3), 0) > 100)
    print('\nÁREAS EXCLUSIVAS, u²:')
    for ids, area in res.items():
        print(f'  {len(ids)}x {ids}: {area:.3f}')
    print('\nRESULTADO INT-02 (datos, PREPARACIÓN):',
          'PREPARACION_APROBADA' if all(checks.values()) else 'NO_APROBADO')
    print('RESULTADO INT-02 (integral): PENDIENTE_EVIDENCIA_GUI_FILTROS')
    print('NOTA: verificar que exista físicamente el plano base en la ruta relativa indicada por el JSON.')
    return 0 if all(checks.values()) else 1


if __name__ == '__main__':
    sys.exit(main())
