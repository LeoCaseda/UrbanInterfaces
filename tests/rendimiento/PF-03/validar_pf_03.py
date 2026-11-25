#!/usr/bin/env python3
"""PF-03: verifica escenario, edición guardada y evidencia del ejecutor GUI.

Desde la raíz del repositorio:
  python tests/rendimiento/PF-03/validar_pf_03.py
  python tests/rendimiento/PF-03/validar_pf_03.py --editado projects/PF-03_01_editado.json
  python tests/rendimiento/PF-03/validar_pf_03.py --editado projects/PF-03_01_editado.json --gui tests/rendimiento/PF-03/resultados/PF-03_resultado_gui.json

Una aprobación integral requiere: datos + edición real desde la aplicación + GUI.
Requiere Shapely, ya utilizado por el módulo de interfases del proyecto.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys

from shapely.geometry import Polygon

ROOT = Path(__file__).resolve().parents[3]
ORIGINAL = ROOT / 'projects' / 'PF-01_00_escenario_30_factores.json'
GENERADO = ROOT / 'projects' / 'PF-03_00_escenario_50_factores.json'
RESULTADOS = ROOT / 'tests' / 'rendimiento' / 'PF-03' / 'resultados'
SHA_ORIGINAL = 'e0a09a0aaffce4472f526740cbdbb625bf756072232e01ecf6bce4c1245944cc'
SHA_GENERADO = '6c68d2bb953ba3b3f9b86808272ab9c0202b2da5ec8fd7c58295a22f189b4297'


def hash_file(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def check(output: dict, name: str, condition: bool) -> None:
    output[name] = bool(condition)
    print(f'{name:49s}: {"APROBADO" if condition else "FALLIDO"}')


def shape(item: dict) -> Polygon:
    pos = item.get('item_pos', [0, 0])
    poly = Polygon([(p[0] + pos[0], p[1] + pos[1]) for p in item['points']])
    return poly


def fondo_resuelto(proyecto_path: Path, datos: dict) -> Path | None:
    valor = datos.get('background_image')
    return (proyecto_path.parent / valor).resolve() if isinstance(valor, str) and valor else None


def comprobar_escenario(b: dict, g: dict, res: dict) -> None:
    original_f = {int(f['factor_id']): f for f in b['factors']}
    nuevos_f = {int(f['factor_id']): f for f in g['factors']}
    original_i = {int(it['id']): it for it in b['items']}
    nuevos_i = {int(it['id']): it for it in g['items']}
    check(res, 'estructura_50_items_y_factores', len(g['items']) == len(g['factors']) == 50)
    check(res, 'identificadores_1_a_50_unicos',
          len(nuevos_f) == len(nuevos_i) == 50 and set(nuevos_f) == set(nuevos_i) == set(range(1, 51)))
    check(res, 'treinta_figuras_intactas', all(original_i[x] == nuevos_i.get(x) for x in range(1,31)))
    check(res, 'treinta_factores_intactos', all(original_f[x] == nuevos_f.get(x) for x in range(1,31)))
    check(res, 'reglas_catalogo_metadatos_intactos',
          g.get('rules') == b.get('rules') and g.get('required_rules') == b.get('required_rules'))
    check(res, 'metadatos_y_referencia_plano_intactos',
          all(g.get(k) == v for k,v in b.items()
              if k not in ('items','factors','rules','required_rules')))
    check(res, 'veinte_factores_nuevos_validos',
          len([x for x in range(31,51) if x in nuevos_f]) == 20 and all(
          nuevos_f[x].get('componente') in {f['componente'] for f in b['factors']}
          and len(nuevos_f[x].get('props', {})) == 5 for x in range(31,51)))
    geoms = {fid: shape(it) for fid, it in nuevos_i.items()}
    check(res, 'cincuenta_geometrias_validas', all(
          gg.is_valid and gg.area > 1 for gg in geoms.values()))

    # Invariantes de la extensión: 10 nuevas parejas con intersección positiva,
    # cada nueva figura alejada de las 30 originales y de otras parejas.
    grupos = [(31+2*i, 32+2*i) for i in range(10)]
    check(res, 'diez_parejas_nuevas_2x_positivas', all(
          geoms[a].intersection(geoms[c]).area > 1 for a,c in grupos))
    check(res, 'nuevas_figuras_no_alteran_las_originales', all(
          geoms[a].intersection(geoms[b]).area == 0 for a in range(31,51) for b in range(1,31)))
    check(res, 'parejas_nuevas_independientes', all(
          geoms[a].intersection(geoms[b]).area == 0
          for i,grupo in enumerate(grupos) for a in grupo
          for j,otra in enumerate(grupos) if i < j for b in otra))
    check(res, 'cinco_decenas_de_factores_3_componentes',
          len({f['componente'] for f in g['factors']}) == 3 and
          sum(Counter(f['componente'] for f in g['factors']).values()) == 50)


def comprobar_edicion(g: dict, e: dict, res: dict, valor: float) -> None:
    expected = deepcopy(g)
    editado = deepcopy(e)
    gfs = {f['factor_id']: f for f in expected['factors']}
    efs = {f['factor_id']: f for f in editado.get('factors', [])}
    if set(gfs) != set(efs):
        check(res, 'edicion_conserva_50_factores', False)
        return
    check(res, 'edicion_conserva_50_factores', True)
    check(res, 'edicion_conserva_geometrias', editado.get('items') == expected.get('items'))
    check(res, 'edicion_conserva_reglas',
          editado.get('rules') == expected.get('rules') and
          editado.get('required_rules') == expected.get('required_rules'))
    check(res, 'edicion_solo_factor_50', all(efs[k] == gfs[k] for k in gfs if k != 50))
    target = efs[50]
    original = gfs[50]
    check(res, 'edicion_MC_50_al_valor_esperado',
          abs(float(target.get('props', {}).get('masa_critica', -100)) - valor) < 1e-8 and
          abs(float(original['props']['masa_critica']) - valor) > 1e-8)
    ok = True
    for campo in set(target) | set(original):
        if campo not in ('props','prev_props') and target.get(campo) != original.get(campo):
            ok = False
    for campo in ('props','prev_props'):
        antes, despues = original.get(campo, {}), target.get(campo, {})
        if set(antes) != set(despues):
            ok = False
        for prop in antes:
            if prop == 'masa_critica' and campo == 'props':
                continue
            if prop == 'masa_critica' and campo == 'prev_props':
                # Algunas versiones actualizan también prev_props al editar el formulario.
                if not any(abs(float(despues[prop]) - v) < 1e-8 for v in
                           (float(antes[prop]), valor)):
                    ok = False
                continue
            if antes[prop] != despues[prop]:
                ok = False
    check(res, 'edicion_aislada_sin_cambios_colaterales', ok)


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--original', type=Path, default=ORIGINAL)
    parser.add_argument('--proyecto', type=Path, default=GENERADO)
    parser.add_argument('--editado', type=Path, help='Copia guardada desde la GUI tras editar MC del factor 50')
    parser.add_argument('--gui', type=Path, help='JSON resultado del ejecutor GUI PF-03')
    parser.add_argument('--valor-editado', type=float, default=4.5)
    parser.add_argument('--captura-edicion',type=Path, help='Captura realizada manualmente al editar el factor 50')
    parser.add_argument('--permitir-plano-ausente',action='store_true',
                        help='Sólo para examen offline: NO certifica la disponibilidad del plano')
    parser.add_argument('--salida',type=Path, default=RESULTADOS / 'PF-03_validacion.json')
    args=parser.parse_args()
    origen, generado = args.original.resolve(), args.proyecto.resolve()
    if not origen.is_file() or not generado.is_file():
        parser.error('Faltan el original PF-01 o el escenario generado PF-03')
    cks={}
    check(cks, 'original_sha256_linea_base', hash_file(origen) == SHA_ORIGINAL)
    check(cks, 'escenario_50_sha256_congelado', hash_file(generado) == SHA_GENERADO)
    o = json.loads(origen.read_text(encoding='utf-8'))
    g = json.loads(generado.read_text(encoding='utf-8'))
    comprobar_escenario(o,g,cks)
    plano = fondo_resuelto(generado,g)
    plano_ok = bool(plano is not None and plano.is_file())
    if args.permitir_plano_ausente and not plano_ok:
        print('plano_base_disponible'.ljust(50) + ': NO VERIFICADO (sólo revisión offline)')
    else:
        check(cks, 'plano_base_disponible', plano_ok)
    if not plano_ok:
        print('AVISO: el plano base NO se incluyó en el paquete; debe existir en el repositorio de trabajo')
    details={'sha256_original': hash_file(origen), 'sha256_50': hash_file(generado),
             'plano': str(plano) if plano else None, 'plano_disponible': plano_ok}
    edit_checks={}
    if args.editado is not None:
        ruta = args.editado.resolve()
        if not ruta.is_file(): parser.error(f'No se encontró edición: {ruta}')
        ed = json.loads(ruta.read_text(encoding='utf-8'))
        comprobar_edicion(g,ed,edit_checks,args.valor_editado)
        p_ed = fondo_resuelto(ruta,ed)
        same_bg = (not plano_ok or (p_ed is not None and p_ed.is_file() and
                   hash_file(plano) == hash_file(p_ed)))
        check(edit_checks,'edicion_conserva_contenido_plano',same_bg)
        details['sha256_editado']=hash_file(ruta)
        details['plano_editado']=str(p_ed) if p_ed else None
    if args.captura_edicion is not None:
        captura = args.captura_edicion.resolve()
        details['captura_edicion'] = str(captura)
        details['captura_edicion_archivo_presente'] = captura.is_file() and captura.stat().st_size > 0
        print('captura_de_edicion_adjunta'.ljust(50) + ': ' + ('PRESENTE (revisar visualmente)' if details['captura_edicion_archivo_presente'] else 'AUSENTE'))
    gui_checks={}
    if args.gui is not None:
        ruta = args.gui.resolve()
        if not ruta.is_file(): parser.error(f'No se encontró resultado GUI: {ruta}')
        v=json.loads(ruta.read_text(encoding='utf-8'))
        check(gui_checks,'GUI_50_factores_y_50_interfases',
              v.get('factores') == 50 and v.get('interfases') == 50)
        check(gui_checks,'GUI_25_ticks_y_pintado_final',
              v.get('ticks_realizados') == 25 and v.get('pintado_final_observado') is True)
        check(gui_checks,'GUI_sin_errores_criticos',
              v.get('error') is None and v.get('estado') == 'APROBADO_GUI_SIMULACION')
        check(gui_checks,'GUI_memoria_y_tiempos_registrados',
              isinstance(v.get('tiempo_carga_s'), (int,float)) and
              isinstance(v.get('tiempo_simulacion_s'), (int,float)) and
              isinstance(v.get('memoria_mb'),dict) and
              isinstance(v['memoria_mb'].get('al_cargar'),(int,float)))
        check(gui_checks,'GUI_escenario_evaluado_coincidente',
              v.get('sha256_escenario') == details.get('sha256_editado',details['sha256_50']))
        details['ruta_gui'] = str(ruta)
    passes_base=all(cks.values())
    passes_edit=bool(edit_checks) and all(edit_checks.values())
    passes_gui=bool(gui_checks) and all(gui_checks.values())
    estado = ('EVIDENCIA_AUTOMATICA_COMPLETA_PENDIENTE_REVISION_MANUAL' if passes_base and passes_edit and passes_gui
              else 'FALLIDO' if not passes_base or (edit_checks and not passes_edit) or
              (gui_checks and not passes_gui)
              else 'GUI_APROBADA_EDICION_PENDIENTE' if passes_gui
              else 'EDICION_APROBADA_GUI_PENDIENTE' if passes_edit
              else 'PREPARACION_APROBADA')
    informe={'prueba':'PF-03','fecha_utc':datetime.now(timezone.utc).isoformat(),
             'estado':estado,'checks_preparacion':cks,
             'checks_edicion':edit_checks,'checks_gui':gui_checks,
             'informacion':details,
             'alcance':'Sin umbral temporal numérico; editar desde GUI y guardar antes de la simulación',
             'limitacion':'Este fixture agrega 10 parejas 2x independientes; no es estrés combinatorio extremo. La edición y las capturas requieren revisión humana.'}
    args.salida.parent.mkdir(parents=True,exist_ok=True)
    args.salida.write_text(json.dumps(informe,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('\nRESULTADO PF-03:',estado)
    print('Informe:',args.salida.resolve())
    return 1 if estado == 'FALLIDO' else 0


if __name__=='__main__':
    raise SystemExit(main())
