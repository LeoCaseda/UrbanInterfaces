#!/usr/bin/env python3
# INT-01 - Validador progresivo de datos del flujo extremo a extremo.
# Uso desde la raiz del repositorio:
#   python tests/validacion_integracion/validar_int_01.py --original tests/fixtures/INT-01_00_trabajo.json
#   python tests/validacion_integracion/validar_int_01.py --original tests/fixtures/INT-01_00_trabajo.json --configurado projects/INT-01_01_reglas_configuradas.json
#   python tests/validacion_integracion/validar_int_01.py --original tests/fixtures/INT-01_00_trabajo.json --configurado projects/INT-01_01_reglas_configuradas.json --reabierto projects/INT-01_03_reabierto.json
# Requiere shapely para el oraculo geometrico independiente.
# No presume que una captura, un resultado manual o la igualdad de JSON prueben el funcionamiento GUI del motor.

import argparse
from datetime import datetime, timezone
from hashlib import sha256
from itertools import combinations
import json
import math
from pathlib import Path
import sys

try:
    from shapely.geometry import Polygon
    from shapely.validation import explain_validity
except ImportError:
    Polygon = None
    explain_validity = None

EXPECTED = {
    1: ("1 - TRAZADO", "Gestor", 3.0),
    2: ("2 - PARCELARIO", "Productor", 4.0),
    3: ("3 - DENSIDAD EDILICIA", "Transmisor", 5.0),
}
PROPS = ("masa_critica", "diversidad", "orden", "entropia", "calidad")


def check(result, key, ok, detail):
    result["comprobaciones"][key] = {"aprobado": bool(ok), "detalle": detail}
    print(f"  {key:<46} : {'APROBADO' if ok else 'NO_APROBADO'}")
    return bool(ok)


def read_json(path):
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Archivo inexistente: {path}")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"El JSON no es un objeto: {path}")
    return path, data


def digest(path):
    with open(path, "rb") as file:
        h = sha256()
        for block in iter(lambda: file.read(1024 * 1024), b""):
            h.update(block)
        return h.hexdigest()


def resolve_image(project_path, data):
    rel = data.get("background_image")
    if not isinstance(rel, str) or not rel.strip():
        return {"declarado": False, "accesible": False, "ruta": None, "sha256": None}
    image = (project_path.parent / rel).resolve()
    # Defensa: registrar que el recurso intenta referenciar una ruta ajena al proyecto.
    try:
        image.relative_to(project_path.parent)
        relative = not Path(rel).is_absolute()
    except ValueError:
        relative = False
    return {
        "declarado": True,
        "relativo_y_contenido": relative,
        "accesible": image.is_file(),
        "ruta": str(image),
        "sha256": digest(image) if image.is_file() else None,
    }


def main():
    parser = argparse.ArgumentParser(description="INT-01: comprobaciones independientes y progresivas de datos")
    parser.add_argument("--original", default="tests/fixtures/INT-01_00_trabajo.json")
    parser.add_argument("--configurado", help="JSON guardado despues de configurar reglas")
    parser.add_argument("--reabierto", help="JSON guardado tras cerrar y reabrir el proyecto")
    parser.add_argument("--salida", default="tests/validacion_integracion/resultados/INT-01_resultado.json")
    args = parser.parse_args()
    result = {
        "caso": "INT-01",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "alcance": "Geometria, factores, recursos y persistencia funcional de reglas",
        "limitacion": "No verifica automáticamente la GUI, los ticks ni los valores NIA tras cada tick. No certifica la prueba integral.",
        "archivos": {},
        "comprobaciones": {},
        "oraculo_geometrico": {},
        "resultado_datos": None,
        "resultado_integral": "PENDIENTE_EVIDENCIA_GUI_Y_TICKS",
    }
    error = False
    stage = "PREPARACION"
    try:
        original_path, a = read_json(args.original)
        result["archivos"]["original"] = {"ruta": str(original_path), "sha256": digest(original_path)}
        items = a.get("items", [])
        factors = a.get("factors", [])
        ids = [v.get("id") for v in items if isinstance(v, dict)]
        check(result, "exactamente_tres_poligonos", len(items) == 3 and sorted(ids) == [1, 2, 3] and all(v.get("closed") and v.get("shape_type") == "Polyline" for v in items), f"ids={ids}")
        f_by_id = {f.get("factor_id"): f for f in factors if isinstance(f, dict)}
        check(result, "tres_factores_identificados", len(factors) == 3 and set(f_by_id) == set(EXPECTED), f"ids={list(f_by_id)}")
        for fid, (comp, role, target) in EXPECTED.items():
            f = f_by_id.get(fid, {})
            actual_props = f.get("props") or {}
            prev = f.get("prev_props") or {}
            values_ok = all(isinstance(actual_props.get(k), (int, float)) and math.isclose(actual_props[k], target, abs_tol=1e-9) and math.isclose(prev.get(k, float('nan')), target, abs_tol=1e-9) for k in PROPS)
            check(result, f"factor_{fid}_datos_y_valores", f.get("componente") == comp and f.get("tipo_rol") == role and values_ok, f"{comp} / {role} / {target} en las 5 propiedades")
        check(result, "nueve_relaciones_requeridas", len(a.get("required_rules", [])) == 9 and len(set(a.get("required_rules", []))) == 9, str(a.get("required_rules")))
        check(result, "proyecto_original_sin_reglas", a.get("rules") == {}, "Es la evidencia previa a la configuracion")
        check(result, "bordes_originales_neutros", all(len(i.get("edge_values", [])) == len(i.get("points", [])) and all(isinstance(v,(int,float)) and abs(v)<1e-9 for v in i["edge_values"]) for i in items), "Bordes de cada tramo = 0")

        if Polygon is None:
            check(result, "shapely_disponible", False, "Instalar shapely: python -m pip install shapely")
        elif sorted(ids) == [1, 2, 3]:
            geoms = {i["id"]: Polygon(i["points"]) for i in items}
            valid = all(g.is_valid and not g.is_empty and g.area > 0 for g in geoms.values())
            check(result, "geometrias_validas", valid, "; ".join(f"ID {fid}: {explain_validity(g)}" for fid, g in geoms.items()))
            if valid:
                triple = geoms[1].intersection(geoms[2]).intersection(geoms[3])
                areas_2x = {}
                for x, y in combinations((1, 2, 3), 2):
                    other = next(v for v in (1,2,3) if v not in (x,y))
                    exclusive = geoms[x].intersection(geoms[y]).difference(geoms[other])
                    n_parts = len(exclusive.geoms) if hasattr(exclusive, "geoms") else (0 if exclusive.is_empty else 1)
                    areas_2x[f"{x}-{y}"] = {"area": exclusive.area, "partes": n_parts}
                result["oraculo_geometrico"] = {
                    "areas_factores": {str(k): g.area for k, g in geoms.items()},
                    "areas_exclusivas_2x": areas_2x,
                    "area_exclusiva_3x": triple.area,
                    "nota": "Oraculo geometrico Shapely. Comparar con el servicio real: puede desagregar porciones desconectadas.",
                }
                check(result, "interfase_exclusiva_3x_presente", triple.area > 0, f"area={triple.area:.6f}")
                check(result, "tres_pares_2x_presentes", all(q["area"]>0 for q in areas_2x.values()), str(areas_2x))
                print(f"  Area exclusiva 3x: {triple.area:.6f} u2")
                for k,v in areas_2x.items():
                    print(f"  Area exclusiva 2x {k}: {v['area']:.6f} u2 ({v['partes']} porcion/es)")
        image_a = resolve_image(original_path, a)
        result["archivos"]["original"]["plano_base"] = image_a
        check(result, "ruta_de_plano_relativa", image_a["declarado"] and image_a.get("relativo_y_contenido", False), str(image_a["ruta"]))
        # La ausencia del JPEG en la copia recibida se deja como pendiente, pero
        # debe comprobarse localmente antes de aprobar la prueba integral.
        result["plano_base_pendiente_verificacion_local"] = not image_a["accesible"]
        print(f"  plano_base_accesible: {'SI' if image_a['accesible'] else 'PENDIENTE: copiar carpeta _assets junto al JSON'}")

        if args.configurado:
            stage = "CONFIGURACION"
            c_path, c = read_json(args.configurado)
            result["archivos"]["configurado"] = {"ruta": str(c_path), "sha256": digest(c_path)}
            check(result, "geometrias_conservadas_tras_reglas", c.get("items") == a.get("items"), "Las reglas no deben modificar el dibujo ni los bordes")
            check(result, "factores_conservados_tras_reglas", c.get("factors") == a.get("factors"), "Las reglas no deben modificar las propiedades iniciales")
            check(result, "relaciones_requeridas_conservadas", c.get("required_rules") == a.get("required_rules"), "El alcance de 9 relaciones debe persistir")
            check(result, "snapshot_reglas_presente", isinstance(c.get("rules"),dict) and bool(c.get("rules")), "No asegura cobertura correcta por celda; contrastar habilitacion GUI")
            image_c = resolve_image(c_path, c)
            result["archivos"]["configurado"]["plano_base"] = image_c
            if image_a["sha256"] and image_c["sha256"]:
                check(result, "plano_base_conservado_reglas", image_a["sha256"] == image_c["sha256"], "Comparacion SHA-256 del recurso")
            if args.reabierto:
                stage = "REAPERTURA"
                r_path, r = read_json(args.reabierto)
                result["archivos"]["reabierto"] = {"ruta": str(r_path), "sha256": digest(r_path)}
                for key in ("items", "factors", "required_rules", "rules", "canvas_width", "canvas_height"):
                    check(result, f"reapertura_{key}_conservado", r.get(key) == c.get(key), f"Comparacion funcional entre configurado y reabierto: {key}")
                image_r = resolve_image(r_path, r)
                result["archivos"]["reabierto"]["plano_base"] = image_r
                if image_c["sha256"] and image_r["sha256"]:
                    check(result, "plano_base_conservado_reapertura", image_c["sha256"] == image_r["sha256"], "Comparacion SHA-256 del recurso")
        elif args.reabierto:
            raise ValueError("--reabierto requiere pasar tambien --configurado")
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
        error = True
        print("ERROR:", result["error"])

    all_ok = not error and bool(result["comprobaciones"]) and all(v["aprobado"] for v in result["comprobaciones"].values())
    result["etapa"] = stage
    if not all_ok:
        result["resultado_datos"] = "NO_APROBADO"
    else:
        result["resultado_datos"] = f"{stage}_APROBADA"
    print(f"\nRESULTADO INT-01 (datos, etapa {stage}): {result['resultado_datos']}")
    print("RESULTADO INT-01 (integral): PENDIENTE_EVIDENCIA_GUI_Y_TICKS")
    output = Path(args.salida)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Archivo de evidencia:", output.resolve())
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
