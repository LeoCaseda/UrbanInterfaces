#!/usr/bin/env python3
"""OPT-02: regresión diferencial contra el método original INALTERADO.

Ejecutar desde cualquier directorio:
  python tests/rendimiento/OPT-02/validar_opt_02.py
  python tests/rendimiento/OPT-02/validar_opt_02.py --gui
  python tests/rendimiento/OPT-02/validar_opt_02.py --gui --proyecto projects/INT-02_00_escenario_4_factores.json

--gui abre Main_Frame, usa geometrías Qt reales, verifica el resultado completo
(modelos, geometrías exclusivas y bordes) y guarda evidencia JSON.
En la comparación, la referencia se invoca en MEMORIA, sin reescribir la app.
"""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
import random
import sys
import time
import traceback
from types import MethodType

REPO = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(REPO))
sys.path.insert(0,str(HERE))
from referencia_opt_02 import construir_base_original

BASE_SHA = 'e9c1df2bfa8df94cbe57c6fad8aa077396d69d7474baf2338b67b97f557b0c56'
OPT_SHA = '728481e1dacdbe461090da01d4b0e03518e2d3ba13294adfa5c5f30bbf443632'


def digest(file): return sha256(Path(file).read_bytes()).hexdigest()

def ensure(condition, label):
    print(f'{label:48}: {"APROBADO" if condition else "NO_APROBADO"}',flush=True)
    if not condition:
        raise AssertionError(label)


def compare_base(service, geoms, factor_ids, tag, expect=None):
    bounds=[g.bounds if g is not None and not g.is_empty else None for g in geoms]
    opts=dict(geoms=geoms,factor_ids=factor_ids,bounds=bounds,n=len(geoms))
    t0=time.perf_counter()
    old, oldmeta=construir_base_original(service, **opts)
    t1=time.perf_counter()
    new, newmeta=service._build_base_intersections(**opts)
    t2=time.perf_counter()
    ensure(list(old)==list(new), f'{tag}: claves_y_orden_base')
    ensure(oldmeta==newmeta, f'{tag}: metadatos_y_participantes')
    ensure(all(old[key].wkb_hex==new[key].wkb_hex for key in old),f'{tag}: geometria_base_wkb')
    oldx=service._make_exclusive(old)
    newx=service._make_exclusive(new)
    ensure(list(oldx)==list(newx),f'{tag}: claves_exclusivas')
    ensure(all(oldx[key].wkb_hex==newx[key].wkb_hex for key in oldx), f'{tag}: geometria_exclusiva_wkb')
    if expect:
        cnt=Counter(map(len,oldx))
        ensure(all(cnt[k]==v for k,v in expect.items()),f'{tag}: oraculo_cantidades')
    result={"caso":tag,"factores":len(geoms),"base":len(old),"exclusivas":len(oldx),
            "tiempo_base_original_s":round(t1-t0,6),"tiempo_base_opt_s":round(t2-t1,6),
            "por_orden_exclusivo":dict(sorted(Counter(map(len,oldx)).items()))}
    print(f"{tag}: original {result['tiempo_base_original_s']:.4f}s, OPT-02 {result['tiempo_base_opt_s']:.4f}s, {len(oldx)} exclusivas",flush=True)
    return result


def project_shapes(path, service):
    # Convertimos polilíneas de un JSON como referencia diferencial en Shapely.
    # Para la prueba de la conversión REAL de Qt, ejecutar además --gui.
    from shapely.geometry import LineString
    from shapely.ops import unary_union, polygonize
    data=json.loads(path.read_text(encoding='utf-8'))
    geoms=[]; ids=[]
    for item in data.get('items',[]):
        pos=item.get('item_pos') or [0,0]
        coords=[(float(p[0])+float(pos[0]),float(p[1])+float(pos[1])) for p in item.get('points',[])]
        if len(coords)<3:
            geom=None
        else:
            if coords[0]!=coords[-1]:coords.append(coords[0])
            faces=[p for p in polygonize(unary_union(LineString(coords))) if p is not None and not p.is_empty and p.area>0]
            big=[p for p in faces if p.area>=service.min_component_area]
            if not big and faces:big=[max(faces,key=lambda p:p.area)]
            geom=unary_union(big) if big else None
        geoms.append(geom);ids.append(item.get('id'))
    return geoms,ids


def synthetic(service):
    from shapely.geometry import box,Polygon
    output=[]
    geo01=[]
    for k in range(5):
        x=(k%3)*300; y=(k//3)*300
        geo01.extend([box(x,y,x+100,y+100),box(x+50,y+50,x+150,y+150)])
    output.append(compare_base(service,geo01,list(range(1,11)),'GEO-01',expect={2:5}))
    output.append(compare_base(service,[box(0,0,100,100) for i in range(4)],list(range(1,5)),'GEO-02',expect={4:1,2:0,3:0}))
    output.append(compare_base(service,[box(0,0,10,10),box(10,0,20,10),box(0,10,10,20)],[1,2,3],'GEO-03_tangencias',expect={2:0,3:0}))
    concave=Polygon([(0,0),(100,0),(100,100),(60,100),(60,40),(40,40),(40,100),(0,100)])
    output.append(compare_base(service,[concave,box(10,10,90,70),box(30,0,70,30),box(200,10,220,90)],list(range(1,5)),'GEOM_concava'))
    output.append(compare_base(service,[box(0,0,100,100) for i in range(9)],list(range(1,10)),'orden_hasta_9',expect={9:1}))
    rnd=random.Random(20261117)
    for i in range(3):
        geoms=[]
        for j in range(18):
            x=rnd.randrange(0,500); y=rnd.randrange(0,500)
            w=rnd.randrange(15,115);h=rnd.randrange(15,115)
            geoms.append(box(x,y,x+w,y+h))
        output.append(compare_base(service,geoms,list(range(1,19)),f'aleatorio_{i+1}'))
    return output


def snapshot(models):
    out=[]
    for result in models:
        model=result.model
        out.append({
            'id':str(model.intersection_id),
            'padres':list(model.parent_ids),
            'orden':int(result.order),
            'exclusiva':bool(model.exclusive),
            'area':float(model.area),
            'geometria_wkb':result.geom.wkb_hex,
            'propiedades_iniciales':model.props,
            'bordes_derivados':getattr(model,'boundary_segments',[]),
        })
    return out


def verify_gui(project):
    from PyQt5.QtWidgets import QApplication
    import urban_interfaces.ui.main_frame as mm
    mm.offer_tour_once=lambda *a,**kw:None # en este proceso de prueba solamente
    app=QApplication.instance() or QApplication([])
    frame=None
    try:
        data=json.loads(project.read_text(encoding='utf-8'))
        frame=mm.Main_Frame(rules=data['rules'])
        frame.showMaximized()
        app.processEvents()
        t0=time.perf_counter()
        if not frame._load_project_from_path(str(project),show_success=False):
            raise RuntimeError('Main_Frame no pudo cargar el proyecto')
        elapsed_load=time.perf_counter()-t0
        app.processEvents()
        view=frame.view
        registry=view.factor_registry
        service=view.intersection_service
        items=list(view.shapes)
        before=[str(r.intersection_id) for r in view.intersection_registry.all()]
        print(f'GUI: {len(items)} factores, {len(before)} interfases, carga={elapsed_load:.4f}s',flush=True)

        # La referencia original solo se sustituye temporalmente EN MEMORIA.
        # No recalcula el registro de la vista ni cambia el proyecto en disco.
        original_in_instance=service.__dict__.get('_build_base_intersections')
        old_impl=service._build_base_intersections
        try:
            service._build_base_intersections=MethodType(construir_base_original,service)
            t0=time.perf_counter()
            legacy=service.compute_exclusive_intersections(items,registry,scene=view.scene)
            legacy_s=time.perf_counter()-t0
        finally:
            if original_in_instance is None:
                delattr(service,'_build_base_intersections')
            else:
                service._build_base_intersections=original_in_instance
        t0=time.perf_counter()
        updated=service.compute_exclusive_intersections(items,registry,scene=view.scene)
        optimized_s=time.perf_counter()-t0
        ref_data=snapshot(legacy)
        updated_data=snapshot(updated)
        ensure(ref_data==updated_data,'GUI: modelos_geometrias_y_bordes_identicos')
        ensure(sorted(e['id'] for e in ref_data)==sorted(before),'GUI: registro_cargado_coincide_con_original')
        ensure(len(ref_data)>0,'GUI: interfases_no_vacias')
        print(f'GUI: original={legacy_s:.4f}s, OPT-02={optimized_s:.4f}s; {len(ref_data)} interfases',flush=True)
        return {'proyecto':str(project),'sha256':digest(project),'factores':len(items),
                'interfases':len(ref_data),'tiempo_carga_s':round(elapsed_load,6),
                'tiempo_servicio_original_s':round(legacy_s,6),
                'tiempo_servicio_optimizado_s':round(optimized_s,6),
                'modelos_bordes_wkb_identicos':True,'ids_cargados_coinciden':True}
    finally:
        if frame is not None:
            try:frame.close();app.processEvents()
            except Exception:pass


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--gui',action='store_true',help='Abrir MainFrame y comparar todos los modelos y bordes reales')
    cli.add_argument('--proyecto',default='projects/PF-01_00_escenario_30_factores.json',help='Ruta relativa a la RAÍZ del repositorio o absoluta')
    args=cli.parse_args()
    project=Path(args.proyecto)
    if not project.is_absolute():project=REPO/project
    target=REPO/'urban_interfaces/application/services/intersection_service.py'
    source=HERE/'intersection_service_original.py'
    output=HERE/'resultados'
    output.mkdir(parents=True,exist_ok=True)
    result={'prueba':'OPT-02','fecha_utc':datetime.now(timezone.utc).isoformat(),
            'modo':'GUI' if args.gui else 'ALGEBRA_GEOMETRICA',
            'archivo_actual':str(target),'proyecto':str(project),
            'estado':'INCOMPLETO','synthetic':[],'json':[],'gui':None,'error':None}
    try:
        ensure(target.is_file() and digest(target)==OPT_SHA,'fuente_instalada_SHA256_OPT02')
        ensure(source.is_file() and digest(source)==BASE_SHA,'referencia_original_SHA256_intacta')
        compile(target.read_bytes(),str(target),'exec')
        print('Sintaxis de fuente OPT-02: APROBADA')
        from urban_interfaces.application.services.intersection_service import IntersectionService
        service=IntersectionService()
        result['synthetic']=synthetic(service)
        if project.is_file():
            geoms,ids=project_shapes(project,service)
            result['json'].append(compare_base(service,geoms,ids,project.name))
        elif args.gui:
            raise FileNotFoundError(f'Proyecto requerido para GUI no encontrado: {project}')
        else:
            print('AVISO: proyecto JSON no encontrado; comparaciones sintéticas ejecutadas.')
        if args.gui:
            result['gui']=verify_gui(project)
        result['estado']='APROBADO_'+('GUI' if args.gui else 'DIFERENCIAL_SIN_GUI')
    except Exception as ex:
        result['estado']='NO_APROBADO'
        result['error']=f'{type(ex).__name__}: {ex}'
        traceback.print_exc()
    name= ('OPT-02_regresion_GUI_' if args.gui else 'OPT-02_regresion_BASE_') + (project.stem if project.is_file() else 'SIN_PROYECTO')+'.json'
    path=output/name
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    print('RESULTADO:',result['estado'],'\nJSON:',path,flush=True)
    return 0 if result['estado'].startswith('APROBADO') else 1

if __name__=='__main__': raise SystemExit(main())
