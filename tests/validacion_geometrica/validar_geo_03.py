#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GEO-03: ausencia de interfases con polígonos separados o tangentes.

Ejecutar desde la raíz del repositorio:
    python tests/validacion_geometrica/validar_geo_03.py

Reutiliza el adaptador ya verificado de GEO-01 y ejecuta el servicio real
IntersectionService.compute_exclusive_intersections. No toca producción.
"""
from __future__ import annotations
from pathlib import Path
import json, hashlib, argparse, inspect, traceback
from datetime import datetime, timezone
from validar_geo_01 import _JsonShapeAdapter, _imports_from_current_project

CASES={
 "A_disjuntos": "Separación de 50 unidades entre polígonos",
 "B_borde_compartido": "Contacto únicamente sobre un borde (área 0)",
 "C_vertice_compartido": "Contacto únicamente en un vértice (área 0, ampliación)"
}

def sha(path:Path)->str:
 return hashlib.sha256(path.read_bytes()).hexdigest()

def compute(root:Path, project:Path, Service, Registry, Factor):
 data=json.loads(project.read_text(encoding='utf-8'))
 items=data.get('items',[]); factors=data.get('factors',[])
 if len(items)!=2 or len(factors)!=2:
  raise ValueError(f'Se requieren exactamente dos items y dos factores; obtenidos {len(items)}/{len(factors)}')
 if sorted(int(x['id']) for x in items)!=[1,2] or sorted(int(f['factor_id']) for f in factors)!=[1,2]:
  raise ValueError('IDs esperados [1,2]')
 registry=Registry()
 for f in factors:
  registry.add(Factor(
   factor_id=int(f['factor_id']),
   tipo_factor=f.get('tipo_factor','Fisicos'),
   componente=f.get('componente',''),
   nombre=f.get('nombre',''),
   tipo_rol=f.get('tipo_rol','Transmisor'),
   permeabilidad=f.get('permeabilidad','Abierto'),
   valoracion_social=f.get('valoracion_social','Media'),
   props=f.get('props'),prev_props=f.get('prev_props'),
   coef_crecimiento=float(f.get('coef_crecimiento',1.0)),
   coef_mantenimiento=float(f.get('coef_mantenimiento',1.0)),
  ))
 shapes=[_JsonShapeAdapter(x) for x in items]
 service=Service(max_order=9,min_area=1.0,min_component_area=1.0)
 result=service.compute_exclusive_intersections(shapes,registry)
 interfaces=[{'id':str(x.model.intersection_id),
              'participantes':sorted(int(y) for y in x.model.parent_ids),
              'orden':int(x.order),'area':float(x.model.area)} for x in result]
 return {'proyecto':str(project),'sha256_proyecto':sha(project),
         'cantidad_obtenida':len(interfaces),'interfases_obtenidas':interfaces,
         'esperadas':0,'esperada_area_comun':0.0,
         'resultado':'APROBADO' if not interfaces else 'NO_APROBADO'}

def main():
 ap=argparse.ArgumentParser(description='GEO-03: separación, contacto de borde y de vértice')
 ap.add_argument('--repo-root',type=Path,default=Path(__file__).resolve().parents[2])
 ap.add_argument('--salida',type=Path,default=Path('tests/validacion_geometrica/resultados/GEO-03_resultado.json'))
 args=ap.parse_args();root=args.repo_root.resolve()
 dest=args.salida if args.salida.is_absolute() else root/args.salida
 report={'caso':'GEO-03','fecha_utc':datetime.now(timezone.utc).isoformat(timespec='seconds'),
         'metodo':'IntersectionService.compute_exclusive_intersections',
         'alcance':'Validación headless del servicio, independiente de Qt; verifica cero interfases con área positiva',
         'criterio':'No debe generarse ninguna interfase exclusiva para polígonos disjuntos ni tangentes',
         'variantes':[]}
 try:
  Service,Registry,Factor=_imports_from_current_project(root)
  path=Path(inspect.getfile(Service)).resolve()
  report['servicio_real']=str(path);report['sha256_servicio']=sha(path)
  for key,desc in CASES.items():
   project=root/'tests'/'fixtures'/f'GEO-03_{key}.json'
   row=compute(root,project,Service,Registry,Factor)
   row['variante']=key;row['descripcion']=desc
   report['variantes'].append(row)
  report['resultado']='APROBADO' if len(report['variantes'])==len(CASES) and all(r['resultado']=='APROBADO' for r in report['variantes']) else 'NO_APROBADO'
 except Exception as exc:
  report['resultado']='ERROR_DE_EJECUCION';report['error']=f'{type(exc).__name__}: {exc}'
  report['traceback']=traceback.format_exc(limit=10)
 dest.parent.mkdir(parents=True,exist_ok=True)
 dest.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 print('\n=== GEO-03 · INTERFASES SIN CONTACTO SUPERFICIAL ===')
 if 'error' in report:
  print('ERROR:',report['error']);print('Registro:',dest);return 2
 print('Servicio:',report['servicio_real']);print('SHA-256 servicio:',report['sha256_servicio'])
 for r in report['variantes']:
  print(f"{r['variante']:25s} | interfaces={r['cantidad_obtenida']} | {r['resultado']}")
 print('RESULTADO GEO-03:',report['resultado'])
 print('Archivo de evidencia:',dest)
 return 0 if report['resultado']=='APROBADO' else 1

if __name__=='__main__':raise SystemExit(main())
