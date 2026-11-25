#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""REG-01: configuracion, guardado y recuperacion de reglas dirigidas.

Se validan datos persistidos realmente desde la aplicacion; no se generan
reglas de ejemplo ni se rellena ningun archivo de prueba en este script.
El flujo GUI se acredita por separado con capturas de ambas aperturas.

Ejecutar desde la raiz del repositorio:
    python tests/validacion_reglas/validar_reg_01.py
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys
from typing import Any

COMP_A = "1 - TRAZADO"
COMP_B = "2 - PARCELARIO"
EXPECTED_REQUIRED = {f"{COMP_A}|{COMP_A}", f"{COMP_B}|{COMP_B}",
                     f"{COMP_A}|{COMP_B}", f"{COMP_B}|{COMP_A}"}

# Las condiciones representan [signo_efecto, propiedad_de_condicion, comparador].
# > 1, < -1, = 0; propiedad: MC 1, OR 2, CA 3, EN 4, DI 5.
# La comprobacion es deliberadamente precisa: no se aprueba un archivo
# que solamente tenga condiciones vacias o metadatos de intensidad/probabilidad.
EXPECTED_CELLS = {
    f"{COMP_A}|{COMP_A}": {
        "row": 1, "col": 2, "data": [[1, 2, -1]], "int": 0.60, "prob": 0.75,
    },
    f"{COMP_B}|{COMP_B}": {
        "row": 3, "col": 5, "data": [[-1, 1, 0]], "int": 0.80, "prob": 0.50,
    },
    f"{COMP_A}|{COMP_B}": {
        "row": 2, "col": 3,
        "data": [[1, 1, -1], "AND", [1, 5, 0]], "int": 0.40, "prob": 0.75,
    },
    f"{COMP_B}|{COMP_A}": {
        "row": 5, "col": 4, "data": [[-1, 3, 1]], "int": 0.20, "prob": 0.25,
    },
}

DEFAULT_FILES = {
    "base": "tests/fixtures/REG-01_base_2_factores.json",
    "configurado": "projects/REG-01_01_configurado_2_factores.json",
    "reabierto": "projects/REG-01_02_reabierto_2_factores.json",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    def reject_constant(x: str):
        raise ValueError(f"Constante JSON invalida: {x}")
    with path.open("r", encoding="utf-8-sig") as f:
        doc = json.load(f, parse_constant=reject_constant)
    if not isinstance(doc, dict):
        raise ValueError(f"{path.name} no contiene un objeto JSON")
    return doc


def equal(x: Any, y: Any) -> bool:
    if isinstance(x, bool) or isinstance(y, bool):
        return x is y
    if isinstance(x, (int, float)) and isinstance(y, (int, float)):
        return math.isfinite(x) and math.isfinite(y) and math.isclose(x, y, abs_tol=1e-9, rel_tol=0)
    if type(x) is not type(y):
        return False
    if isinstance(x, dict):
        return x.keys() == y.keys() and all(equal(x[k], y[k]) for k in x)
    if isinstance(x, list):
        return len(x) == len(y) and all(equal(a, b) for a, b in zip(x, y))
    return x == y


def check(name: str, ok: bool, detail: str, report: dict[str, Any]) -> None:
    report["comprobaciones"][name] = {"aprobado": bool(ok), "detalle": detail}
    print(f"  {name:<42}: {'APROBADO' if ok else 'NO_APROBADO'}")
    if not ok:
        print(f"    {detail}")


def scene_signature(data: dict[str, Any]) -> dict[str, Any]:
    return {k: data.get(k) for k in ("canvas_width", "canvas_height", "items", "factors")}


def matrix_cell(matrix: Any, row: int, col: int) -> Any:
    if not isinstance(matrix, dict):
        return None
    rows = matrix.get(str(row), matrix.get(row))
    if not isinstance(rows, dict):
        return None
    return rows.get(str(col), rows.get(col))


def cell_is_expected(cell: Any, expected: dict[str, Any]) -> tuple[bool, str]:
    if not isinstance(cell, dict):
        return False, f"Celda ausente o sin formato de reglas: {type(cell).__name__}"
    if cell.get("type") != "rules_v2":
        return False, f"Formato de celda inesperado: {cell.get('type')!r}, esperado 'rules_v2'"
    if not equal(cell.get("data"), expected["data"]):
        return False, f"Condiciones/conectores {cell.get('data')!r}; esperado {expected['data']!r}"
    for field in ("int", "prob"):
        if not equal(cell.get(field), expected[field]):
            return False, f"{field}={cell.get(field)!r}; esperado {expected[field]!r}"
    return True, "Operadores, condiciones, conectores, intensidad y probabilidad correctos"


def run_validation(paths: dict[str, Path], report: dict[str, Any]) -> None:
    documents = {label: load_json(path) for label, path in paths.items()}
    base, first, second = (documents[x] for x in ("base", "configurado", "reabierto"))
    report["metadatos"] = {
        "relaciones_esperadas": sorted(EXPECTED_REQUIRED),
        "conteo_figuras": {key: len(doc.get("items", [])) if isinstance(doc.get("items"), list) else None
                           for key, doc in documents.items()},
        "conteo_factores": {key: len(doc.get("factors", [])) if isinstance(doc.get("factors"), list) else None
                            for key, doc in documents.items()},
    }

    check("fixture_sin_reglas", base.get("rules") == {},
          "El fixture debe comenzar sin reglas (rules={}).", report)
    check("dos_factores_base", len(base.get("items", [])) == 2 and len(base.get("factors", [])) == 2,
          "El escenario usa dos figuras de componentes diferentes, sin pares del mismo componente.", report)
    components = [f.get("componente") for f in base.get("factors", []) if isinstance(f, dict)]
    check("componentes_distintos", len(components) == 2 and set(components) == {COMP_A, COMP_B},
          "Se espera un factor de Trazado y uno de Parcelario.", report)

    # REG-01 usa dos cuadrados sin rotacion. La interseccion entre sus
    # rectangulos debe tener superficie positiva, sin solapamientos internos.
    def rect_bounds(item):
        pts = item.get("points", []) if isinstance(item, dict) else []
        if len(pts) != 4 or any(not isinstance(p, list) or len(p) != 2 for p in pts):
            return None
        dx, dy = item.get("item_pos", [0.0, 0.0])
        xs = [float(p[0]) + float(dx) for p in pts]
        ys = [float(p[1]) + float(dy) for p in pts]
        if len({round(x, 9) for x in xs}) != 2 or len({round(y, 9) for y in ys}) != 2:
            return None
        return min(xs), min(ys), max(xs), max(ys)

    items = base.get("items", [])
    rectangles = [rect_bounds(it) for it in items] if isinstance(items, list) else []
    overlap = 0.0
    if len(rectangles) == 2 and all(r is not None for r in rectangles):
        a, b = rectangles
        overlap = max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(
            0.0, min(a[3], b[3]) - max(a[1], b[1]))
    check("una_interfase_entre_componentes", math.isclose(overlap, 12000.0, abs_tol=1e-9),
          f"Area de solapamiento geometrico esperada: 12000; observada: {overlap}", report)
    for label, doc in (("base", base), ("configurado", first), ("reabierto", second)):
        actual = doc.get("required_rules")
        correct = (isinstance(actual, list) and len(actual) == len(set(actual))
                   and set(actual) == EXPECTED_REQUIRED)
        check(f"alcance_requerido_{label}", correct,
              f"{label}: esperado {sorted(EXPECTED_REQUIRED)}; observado {actual!r}", report)

    check("geometria_conservada_1", equal(scene_signature(base), scene_signature(first)),
          "El primer guardado no debe alterar canvas, items ni factors.", report)
    check("geometria_conservada_2", equal(scene_signature(base), scene_signature(second)),
          "La reapertura no debe alterar canvas, items ni factors.", report)

    rules1 = first.get("rules")
    rules2 = second.get("rules")
    check("snapshot_reglas_presente", isinstance(rules1, dict) and isinstance(rules1.get("reglas"), dict),
          "Se espera rules={factores:[...], reglas:{...}, metadata_categorias:{...}}.", report)

    matrices = rules1.get("reglas", {}) if isinstance(rules1, dict) else {}
    if not isinstance(matrices, dict):
        matrices = {}
    report["reglas_configuradas"] = {}
    for key, expected in EXPECTED_CELLS.items():
        cell = matrix_cell(matrices.get(key), expected["row"], expected["col"])
        ok, reason = cell_is_expected(cell, expected)
        report["reglas_configuradas"][key] = {
            "fila": expected["row"], "columna": expected["col"],
            "observado": cell, "esperado": expected, "aprobado": ok,
        }
        label = ("interna_trazado" if key == f"{COMP_A}|{COMP_A}" else
                 "interna_parcelario" if key == f"{COMP_B}|{COMP_B}" else
                 "externa_trazado_a_parcelario" if key == f"{COMP_A}|{COMP_B}" else
                 "externa_parcelario_a_trazado")
        check(label, ok, f"{key}, fila {expected['row']}, columna {expected['col']}: {reason}", report)

    check("reglas_guardadas_recuperadas", isinstance(rules1, dict) and equal(rules1, rules2),
          "Comparacion integral de rules del primer guardado y del segundo guardado tras reabrir.", report)
    check("sin_alteracion_otros_campos", equal(
        {k: v for k, v in first.items() if k not in ("background_image", "rules")},
        {k: v for k, v in second.items() if k not in ("background_image", "rules")}),
          "Todos los campos distintos de rules y ruta de plano deben conservarse.", report)
    bg1 = first.get("background_image")
    bg2 = second.get("background_image")
    check("sin_plano_base", not bg1 and not bg2,
          "El fixture REG-01 no lleva plano base; no debe heredar uno de otro proyecto.", report)
    report["resultado_datos"] = "APROBADO" if all(v["aprobado"] for v in report["comprobaciones"].values()) else "NO_APROBADO"
    report["resultado_integral"] = (
        "APROBADO_DATOS_PENDIENTE_VERIFICACION_GUI" if report["resultado_datos"] == "APROBADO" else "NO_APROBADO"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="REG-01: crear, guardar y recuperar reglas del proyecto")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    for key in DEFAULT_FILES:
        parser.add_argument("--" + key, help=f"Ruta alternativa para {key}")
    parser.add_argument("--salida", default="tests/validacion_reglas/resultados/REG-01_resultado.json")
    args = parser.parse_args()
    root = args.repo_root.resolve()
    paths = {key: ((Path(getattr(args, key)) if getattr(args, key) else Path(name)))
             for key, name in DEFAULT_FILES.items()}
    paths = {key: (p if p.is_absolute() else root / p).resolve() for key, p in paths.items()}
    outfile = Path(args.salida)
    outfile = (outfile if outfile.is_absolute() else root / outfile).resolve()
    report = {
        "caso": "REG-01", "fecha_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "referencia": "Plan_Pruebas_y_Casos_Prueba_Sistema_Interfases_Urbanas_6_1_v1.docx",
        "alcance": "Reglas internas y externas dirigidas: estructura, condiciones, operadores, intensidad, probabilidad y recuperacion.",
        "limitacion": "La persistencia estructural no demuestra por si sola las interacciones con la interfaz. Registrar capturas de creacion y reapertura.",
        "rutas": {k: str(v) for k, v in paths.items()}, "archivos": {}, "comprobaciones": {},
        "evidencia_gui": "PENDIENTE_COTEJO_MANUAL", "resultado_datos": "NO_EJECUTADO",
        "resultado_integral": "NO_EJECUTADO", "errores": [],
    }
    print("\n=== REG-01 · CREAR, GUARDAR Y RECUPERAR REGLAS ===")
    missing = []
    for label, path in paths.items():
        exists = path.is_file()
        info = {"ruta": str(path), "existe": exists}
        if exists:
            info["sha256"] = sha256(path)
        else:
            missing.append(label)
        report["archivos"][label] = info
        print(f"  {label:<12}: {'OK' if exists else 'FALTA'} · {path}")
    if missing:
        print("\nArchivos pendientes:", ", ".join(missing))
        print("Crea los archivos mediante la interfaz antes de ejecutar la validacion final.")
    else:
        try:
            run_validation(paths, report)
        except (ValueError, TypeError, OSError, KeyError, json.JSONDecodeError) as exc:
            report["resultado_datos"] = "NO_APROBADO"
            report["resultado_integral"] = "NO_APROBADO"
            report["errores"].append(f"{type(exc).__name__}: {exc}")
            print("\nERROR de validacion:", exc)
    outfile.parent.mkdir(parents=True, exist_ok=True)
    with outfile.open("w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"\nRESULTADO REG-01 (datos): {report['resultado_datos']}")
    print(f"RESULTADO REG-01 (integral): {report['resultado_integral']}")
    print(f"Archivo de evidencia: {outfile}")
    return 0 if report["resultado_datos"] == "APROBADO" else (2 if report["resultado_datos"] == "NO_EJECUTADO" else 1)


if __name__ == "__main__":
    sys.exit(main())
