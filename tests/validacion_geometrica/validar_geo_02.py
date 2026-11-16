#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GEO-02: cuatro factores coincidentes. Comprueba exclusividad de orden 4.

Ejecutar desde la raíz del repositorio:
    python tests/validacion_geometrica/validar_geo_02.py

Usa la misma adaptación headless y el cargador de IntersectionService real
utilizados y aprobados en GEO-01. No crea ni modifica archivos de aplicación.
"""
from __future__ import annotations
from pathlib import Path
import argparse, json, math, inspect, hashlib, traceback
from datetime import datetime,timezone
from validar_geo_01 import _JsonShapeAdapter, _imports_from_current_project

EXPECTED_ID = "I:1-2-3-4"
EXPECTED_AREA = 10000.0
EPS = 1e-6

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def compute(root, path):
    data=json.loads(path.read_text(encoding="utf-8"))
    items=data.get("items",[]); factors=data.get("factors",[])
    if len(items)!=4 or len(factors)!=4:raise ValueError("GEO-02 requiere exactamente 4 items y 4 factores")
    if sorted(x["id"] for x in items)!=[1,2,3,4]:raise ValueError("IDs inválidos en items")
    if sorted(x["factor_id"] for x in factors)!=[1,2,3,4]:raise ValueError("IDs inválidos en factors")
    IntersectionService, FactorRegistry, FactorModel = _imports_from_current_project(root)
    registry=FactorRegistry()
    for fac in factors:
        reg=FactorModel(
            factor_id=int(fac["factor_id"]), tipo_factor=fac.get("tipo_factor","Fisicos"),
            componente=fac.get("componente",""),nombre=fac.get("nombre",""),
            tipo_rol=fac.get("tipo_rol","Transmisor"),permeabilidad=fac.get("permeabilidad","Abierto"),
            valoracion_social=fac.get("valoracion_social","Media"),
            props=fac.get("props"), prev_props=fac.get("prev_props"),
            coef_crecimiento=float(fac.get("coef_crecimiento",1.0)),
            coef_mantenimiento=float(fac.get("coef_mantenimiento",1.0)),
        )
        registry.add(reg)
    shapes=[_JsonShapeAdapter(x) for x in items]
    sv=IntersectionService(max_order=9,min_area=1.0,min_component_area=1.0)
    results=sv.compute_exclusive_intersections(shapes,registry)
    obtained=[]
    for r in results:
        m=r.model
        ids=sorted(int(x) for x in m.parent_ids)
        obtained.append({
            "id":str(m.intersection_id),"factor_ids":ids,"orden":int(r.order),
            "exclusiva":bool(m.exclusive),"area":float(m.area)})
    ok=len(obtained)==1 and obtained[0]["id"]==EXPECTED_ID and obtained[0]["factor_ids"]==[1,2,3,4] and obtained[0]["orden"]==4 and obtained[0]["exclusiva"] and math.isclose(obtained[0]["area"],EXPECTED_AREA,rel_tol=0,abs_tol=EPS)
    service_file=Path(inspect.getfile(IntersectionService)).resolve()
    return {
        "caso":"GEO-02", "resultado":"APROBADO" if ok else "NO_APROBADO", 
        "fecha_utc":datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "proyecto":str(path),"sha256_proyecto":sha(path),
        "servicio_real":str(service_file),"sha256_servicio":sha(service_file),
        "metodo":"IntersectionService.compute_exclusive_intersections",
        "alcance":"Validación headless del servicio, independiente de la representación Qt",
        "factores":4,"esperado":{"id":EXPECTED_ID,"orden":4,"exclusiva":True,"area":EXPECTED_AREA},
        "cantidad_obtenida":len(results),"obtenidas":obtained,
        "interfases_2x_3x":sum(r["orden"] in (2,3) for r in obtained),
        "area_total_obtenida":sum(r["area"] for r in obtained),"tolerancia_area":EPS,
    }

def main():
    ap=argparse.ArgumentParser(description="GEO-02: exclusividad de superposición cuádruple")
    ap.add_argument("--repo-root",type=Path,default=Path(__file__).resolve().parents[2])
    ap.add_argument("--proyecto",type=Path,default=Path("tests/fixtures/GEO-02_Fixture_4_factores_coincidentes.json"))
    ap.add_argument("--salida",type=Path,default=Path("tests/validacion_geometrica/resultados/GEO-02_resultado.json"))
    args=ap.parse_args();root=args.repo_root.resolve()
    project=args.proyecto if args.proyecto.is_absolute() else root/args.proyecto
    dest=args.salida if args.salida.is_absolute() else root/args.salida
    try:report=compute(root,project)
    except Exception as exc:
        report={"caso":"GEO-02","resultado":"ERROR_DE_EJECUCION", "fecha_utc":datetime.now(timezone.utc).isoformat(timespec="seconds"),"error":f"{type(exc).__name__}: {exc}","traceback":traceback.format_exc(limit=10)}
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print("\n=== GEO-02 · EXCLUSIVIDAD EN CUATRO FACTORES ===")
    if report["resultado"]=="ERROR_DE_EJECUCION":
        print("ERROR:",report["error"]);print("Registro:",dest);return 2
    print("Servicio:",report["servicio_real"])
    print("SHA-256 servicio:",report["sha256_servicio"])
    print("Factores:",report["factores"],"| Interfases:",report["cantidad_obtenida"])
    for r in report["obtenidas"]:print(r["id"],"| orden",r["orden"],"| area",f'{r["area"]:.6f}',"| exclusiva",r["exclusiva"])
    print("Interfases 2x/3x:",report["interfases_2x_3x"])
    print("RESULTADO GEO-02:",report["resultado"])
    print("Archivo de evidencia:",dest)
    return 0 if report["resultado"]=="APROBADO" else 1

if __name__=="__main__":raise SystemExit(main())
