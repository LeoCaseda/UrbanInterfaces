#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GEO-04: recálculo después de mover/restaurar una figura en DrawingFrame.

NO mueve figuras ni simula eventos Qt. Analiza TRES JSON guardados por el usuario
DESPUÉS de cada acción realizada en el editor y ejecuta el IntersectionService real.

Comando desde la raíz:
  python tests/validacion_geometrica/validar_geo_04.py

Este procedimiento valida los estados persistidos y el recálculo de geometrías.
Las capturas/video demuestran por separado el comportamiento dinámico de DrawingFrame.
Depende del helper validar_geo_01.py (versión con importaciones modulares corregidas).
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import inspect
import json
import math
from pathlib import Path
import sys
import traceback

from validar_geo_01 import _JsonShapeAdapter, _imports_from_current_project

EPS=1e-6
EXPECTED_STATES={
  '00_inicial':{(1,2):2500.0,(3,4):2500.0,(5,6):2500.0,(7,8):2500.0,(9,10):2500.0},
  '01_movido':{(3,4):2500.0,(5,6):2500.0,(7,8):2500.0,(9,10):2500.0},
  '02_restablecido':{(1,2):2500.0,(3,4):2500.0,(5,6):2500.0,(7,8):2500.0,(9,10):2500.0},
}

def sha(p:Path)->str:return hashlib.sha256(p.read_bytes()).hexdigest()

def bounds_of(item:dict):
    # El JSON de DrawingFrame representa puntos locales más item_pos de QGraphicsItem.
    pos=item.get('item_pos',[0,0]);dx,dy=float(pos[0]),float(pos[1])
    xs=[float(pt[0])+dx for pt in item['points']]
    ys=[float(pt[1])+dy for pt in item['points']]
    return (min(xs),min(ys),max(xs),max(ys))

def same(a,b):return all(math.isclose(float(x),float(y),abs_tol=EPS,rel_tol=0.0) for x,y in zip(a,b))

def load_state(path:Path):
    d=json.loads(path.read_text(encoding='utf-8'))
    items=d.get('items',[]); factors=d.get('factors',[])
    if len(items)!=10 or len(factors)!=10:raise ValueError(f'{path.name}: se requieren 10 figuras y 10 factores.')
    byid={int(i['id']):i for i in items}
    if len(byid)!=10 or sorted(byid)!=list(range(1,11)):raise ValueError(f'{path.name}: IDs de figuras incorrectos')
    if sorted(int(f['factor_id']) for f in factors)!=list(range(1,11)):raise ValueError(f'{path.name}: IDs de modelos incorrectos')
    return d,byid,{fid:bounds_of(i) for fid,i in byid.items()}

def calc(path:Path, Service, Registry, Factor, stage:str):
    data,byid,bounds=load_state(path)
    reg=Registry()
    for f in data['factors']:
        reg.add(Factor(factor_id=int(f['factor_id']),tipo_factor=f.get('tipo_factor','Fisicos'),
            componente=f.get('componente',''),nombre=f.get('nombre',''),tipo_rol=f.get('tipo_rol','Transmisor'),
            permeabilidad=f.get('permeabilidad','Abierto'),valoracion_social=f.get('valoracion_social','Media'),
            props=f.get('props'),prev_props=f.get('prev_props'),
            coef_crecimiento=float(f.get('coef_crecimiento',1.0)),
            coef_mantenimiento=float(f.get('coef_mantenimiento',1.0))))
    service=Service(max_order=9,min_area=1.0,min_component_area=1.0)
    computed=service.compute_exclusive_intersections([_JsonShapeAdapter(byid[fid]) for fid in sorted(byid)],reg)
    obtained=[]; dup=[]; seen=set(); expected=EXPECTED_STATES[stage]
    for result in computed:
        m=result.model
        ids=tuple(sorted(int(x) for x in m.parent_ids)); ident=m.intersection_id
        rec={'id':str(ident),'factor_ids':list(ids),'orden':int(result.order),'exclusiva':bool(m.exclusive),'area':float(m.area)}
        rec['coincide']=bool(ids in expected and ids not in seen and rec['id']=='I:'+'-'.join(map(str,ids))
            and rec['orden']==2 and rec['exclusiva'] and math.isclose(rec['area'],expected.get(ids,0),rel_tol=0,abs_tol=EPS))
        if ids in seen:dup.append(list(ids))
        seen.add(ids);obtained.append(rec)
    obtained.sort(key=lambda r:r['factor_ids'])
    passing=bool(len(obtained)==len(expected) and all(x['coincide'] for x in obtained)
        and set(expected)==seen and not dup)
    return ({'estado':stage,'archivo':str(path),'sha256_proyecto':sha(path),
        'cantidad_obtenida':len(obtained),'interfases':obtained,'area_total':sum(x['area']for x in obtained),
        'area_total_esperada':sum(expected.values()),'duplicados':dup,
        'resultado':'APROBADO' if passing else 'NO_APROBADO'}, bounds, passing)

def main()->int:
    parser=argparse.ArgumentParser(description='GEO-04: resultados de 3 estados guardados desde DrawingFrame')
    parser.add_argument('--repo-root',type=Path,default=Path(__file__).resolve().parents[2])
    parser.add_argument('--inicio',type=Path,default=Path('tests/fixtures/GEO-04_00_inicial.json'))
    parser.add_argument('--movido',type=Path,default=Path('tests/fixtures/GEO-04_01_movido.json'))
    parser.add_argument('--restaurado',type=Path,default=Path('tests/fixtures/GEO-04_02_restablecido.json'))
    parser.add_argument('--salida',type=Path,default=Path('tests/validacion_geometrica/resultados/GEO-04_resultado.json'))
    args=parser.parse_args();root=args.repo_root.resolve()
    def absolute(p:Path)->Path:return p.resolve() if p.is_absolute() else (root/p).resolve()
    output=absolute(args.salida)
    states=[('00_inicial',absolute(args.inicio)),('01_movido',absolute(args.movido)),('02_restablecido',absolute(args.restaurado))]
    report={'caso':'GEO-04','fecha_utc':datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'metodo':'IntersectionService.compute_exclusive_intersections',
        'alcance':'Servicio real sobre 3 estados JSON guardados desde DrawingFrame; la prueba headless NO verifica eventos Undo/Redo ni refresco visual por sí sola',
        'criterio':'5→4→5 interfases, áreas exactas, ID esperado; solo se traslada el factor 2 y después se restituye',
        'estados':[],'tolerancia_area':EPS,
        'evidencia_gui':'Requiere capturas/video independientes de inicio, movimiento y deshacer; no evaluada automáticamente'}
    try:
        missing=[str(p)for _,p in states if not p.is_file()]
        if missing: raise FileNotFoundError('Faltan los JSON guardados desde DrawingFrame: '+', '.join(missing)+'. Consultá LEER_PRIMERO_GEO04.txt')
        Service,Registry,Factor=_imports_from_current_project(root)
        real=Path(inspect.getfile(Service)).resolve()
        report['servicio_real']=str(real);report['sha256_servicio']=sha(real)
        bnds={};validations=[]
        for stage,p in states:
            row,bounds,passed=calc(p,Service,Registry,Factor,stage)
            report['estados'].append(row);bnds[stage]=bounds;validations.append(passed)
        orig=bnds['00_inicial'];moved=bnds['01_movido'];restored=bnds['02_restablecido']
        unchanged=all(same(orig[f],moved[f]) and same(orig[f],restored[f])for f in range(1,11)if f!=2)
        movement=not same(orig[2],moved[2])
        restoration=same(orig[2],restored[2])
        size_constant=same((orig[2][2]-orig[2][0],orig[2][3]-orig[2][1]),
                           (moved[2][2]-moved[2][0],moved[2][3]-moved[2][1]))
        report['consistencia_movimiento']={'solo_factor_2_modificado':unchanged,
            'factor_2_cambio_de_posicion':movement,'factor_2_restaurado':restoration,
            'dimensiones_preservadas':size_constant,
            'bounds_factor2_inicial':orig[2],'bounds_factor2_movido':moved[2],
            'bounds_factor2_restablecido':restored[2]}
        ok=all(validations) and unchanged and movement and restoration and size_constant
        report['resultado_servicio']='APROBADO' if ok else 'NO_APROBADO'
        report['resultado']='APROBADO_SERVICIO_PENDIENTE_VERIFICACION_GUI' if ok else 'NO_APROBADO'
    except Exception as exc:
        report['resultado']='ERROR_DE_EJECUCION';report['error']=f'{type(exc).__name__}: {exc}'
        report['traceback']=traceback.format_exc(limit=10)
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('\n=== GEO-04 · RECÁLCULO TRAS MOVER Y RESTAURAR FIGURAS ===')
    if report.get('error'):
        print('ERROR:',report['error']);print('Registro:',output);return 2
    print('Servicio:',report['servicio_real']);print('SHA-256 servicio:',report['sha256_servicio'])
    for state in report['estados']:
        print(f"{state['estado']:17s} | interfases={state['cantidad_obtenida']} | área={state['area_total']:.3f} | {state['resultado']}")
    print('Movimiento y restauración:',report['consistencia_movimiento'])
    print('RESULTADO GEO-04 (servicio):',report['resultado'])
    print('Resultado GUI: pendiente de capturas/video del usuario')
    print('Archivo de evidencia:',output)
    return 0 if report['resultado_servicio']=='APROBADO' else 1

if __name__=='__main__':raise SystemExit(main())
