#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EDI-02 · Asignación, modificación y persistencia de valores de borde por segmento.

Uso desde la raíz del repositorio:
    python tests/validacion_editor/validar_edi_02.py

Archivos predeterminados:
    tests/fixtures/EDI-02_00_inicial.json
    tests/fixtures/EDI-02_01_bordes_asignados.json
    tests/fixtures/EDI-02_02_reabierto.json

El validador es estructural: verifica los JSON exportados por DrawingFrame.
La respuesta visual de la GUI debe respaldarse con capturas.

Paleta verificada en los JSON de la version que se esta probando:
  positivo -> rojo #dc2626
  negativo -> azul #268aff
  cero -> cian #00cde8
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


EXPECTED_SHAPES = {
    "2": {"shape_type": "Freehand", "segments": 27},
    "3": {"shape_type": "Polyline", "segments": 6},
}

COLOR_POSITIVE = "#dc2626"
COLOR_NEGATIVE = "#268aff"
COLOR_ZERO = "#00cde8"
EPS = 1e-8


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_path(value: str, repo_root: Path) -> Path:
    p = Path(value)
    return p if p.is_absolute() else (repo_root / p).resolve()


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"El archivo no contiene un objeto JSON: {path}")
    if not isinstance(data.get("items"), list):
        raise ValueError(f"El JSON no contiene una lista 'items': {path}")
    return data


def id_key(item: dict[str, Any]) -> str:
    return str(item.get("id"))


def index_items(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out = {}
    for item in data.get("items", []):
        if isinstance(item, dict) and item.get("id") is not None:
            out[id_key(item)] = item
    return out


def close_num(a: Any, b: float, eps: float = EPS) -> bool:
    try:
        return math.isclose(float(a), float(b), rel_tol=0.0, abs_tol=eps)
    except (TypeError, ValueError):
        return False


def deep_equal(a: Any, b: Any, eps: float = EPS) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return close_num(a, float(b), eps)
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(deep_equal(a[k], b[k], eps) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(deep_equal(x, y, eps) for x, y in zip(a, b))
    return a == b


def read_edge_values(item: dict[str, Any]) -> list[float] | None:
    values = item.get("edge_values")
    if not isinstance(values, list):
        return None
    try:
        return [float(v) for v in values]
    except (TypeError, ValueError):
        return None


def background_info(project_path: Path, data: dict[str, Any]) -> dict[str, Any]:
    raw = data.get("background_image")
    if not raw:
        return {"declared": False, "exists": None, "sha256": None, "path": None}

    candidate = Path(str(raw))
    if not candidate.is_absolute():
        candidate = (project_path.parent / candidate).resolve()

    exists = candidate.is_file()
    return {
        "declared": True,
        "exists": exists,
        "sha256": sha256_file(candidate) if exists else None,
        "path": str(candidate),
    }


def values_distribution(values: list[float], positive: float, negative: float, zero: float) -> dict[str, int]:
    return {
        "positive_expected": sum(close_num(v, positive) for v in values),
        "negative_expected": sum(close_num(v, negative) for v in values),
        "zero_expected": sum(close_num(v, zero) for v in values),
        "other_values": sum(
            not (close_num(v, positive) or close_num(v, negative) or close_num(v, zero))
            for v in values
        ),
    }


def check_shape(
    baseline_item: dict[str, Any],
    assigned_item: dict[str, Any],
    reopened_item: dict[str, Any],
    positive: float,
    negative: float,
    zero: float,
) -> dict[str, Any]:
    shape_id = id_key(baseline_item)
    expected = EXPECTED_SHAPES[shape_id]
    base_values = read_edge_values(baseline_item)
    assigned_values = read_edge_values(assigned_item)
    reopened_values = read_edge_values(reopened_item)

    checks: dict[str, bool] = {}
    checks["tipo_de_figura_conservado"] = (
        baseline_item.get("shape_type") == expected["shape_type"]
        and assigned_item.get("shape_type") == expected["shape_type"]
        and reopened_item.get("shape_type") == expected["shape_type"]
    )
    checks["figura_cerrada"] = (
        baseline_item.get("closed") is True
        and assigned_item.get("closed") is True
        and reopened_item.get("closed") is True
    )
    checks["cantidad_segmentos_esperada"] = (
        base_values is not None
        and len(base_values) == expected["segments"]
        and len(assigned_values or []) == expected["segments"]
        and len(reopened_values or []) == expected["segments"]
    )
    checks["valores_iniciales_en_cero"] = (
        base_values is not None and all(close_num(v, zero) for v in base_values)
    )

    # La prueba solo modifica valores de borde; no debe alterar geometría ni parámetros.
    geometry_keys = ("points", "item_pos", "closed", "shape_type", "freehand")
    checks["geometria_y_parametros_conservados"] = all(
        deep_equal(baseline_item.get(k), assigned_item.get(k))
        and deep_equal(baseline_item.get(k), reopened_item.get(k))
        for k in geometry_keys
    )

    distribution = values_distribution(assigned_values or [], positive, negative, zero)
    n = expected["segments"]
    checks["patron_numerico_asignado"] = (
        assigned_values is not None
        and len(assigned_values) == n
        and distribution["positive_expected"] == n - 2
        and distribution["negative_expected"] == 1
        and distribution["zero_expected"] == 1
        and distribution["other_values"] == 0
    )

    checks["persistencia_tras_reapertura"] = (
        assigned_values is not None
        and reopened_values is not None
        and deep_equal(assigned_values, reopened_values)
    )

    # Verifica que el color serializado corresponda al valor numérico.
    def pens_match(item: dict[str, Any], values: list[float] | None) -> bool:
        pens = item.get("handle_pens")
        if values is None or not isinstance(pens, list) or len(pens) != len(values):
            return False
        for value, pen in zip(values, pens):
            if not isinstance(pen, dict):
                return False
            expected_color = COLOR_POSITIVE if value > EPS else (COLOR_NEGATIVE if value < -EPS else COLOR_ZERO)
            if str(pen.get("color", "")).lower() != expected_color:
                return False
        return True

    checks["colores_coherentes_con_valores"] = (
        pens_match(assigned_item, assigned_values)
        and pens_match(reopened_item, reopened_values)
    )

    checks["roundtrip_de_grosor_y_pens"] = deep_equal(
        assigned_item.get("handle_pens"), reopened_item.get("handle_pens")
    )

    return {
        "id": shape_id,
        "tipo": expected["shape_type"],
        "segmentos_esperados": n,
        "distribucion_asignada": distribution,
        "valores_asignados": assigned_values,
        "valores_tras_reapertura": reopened_values,
        "checks": checks,
        "resultado": "APROBADO" if all(checks.values()) else "NO_APROBADO",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validador estructural EDI-02.")
    parser.add_argument("--repo-root", default=None, help="Raíz del repositorio.")
    parser.add_argument("--baseline", default="tests/fixtures/EDI-02_00_inicial.json")
    parser.add_argument("--asignado", default="tests/fixtures/EDI-02_01_bordes_asignados.json")
    parser.add_argument("--reabierto", default="tests/fixtures/EDI-02_02_reabierto.json")
    parser.add_argument("--output", default="tests/validacion_editor/resultados/EDI-02_resultado.json")
    parser.add_argument("--positive", type=float, default=1.5)
    parser.add_argument("--negative", type=float, default=-2.5)
    parser.add_argument("--zero", type=float, default=0.0)
    args = parser.parse_args()

    repo_root = Path(args.repo_root).resolve() if args.repo_root else Path(__file__).resolve().parents[2]
    baseline_path = resolve_path(args.baseline, repo_root)
    assigned_path = resolve_path(args.asignado, repo_root)
    reopened_path = resolve_path(args.reabierto, repo_root)
    output_path = resolve_path(args.output, repo_root)

    print("\n=== EDI-02 · VALORES DE BORDE POR SEGMENTO Y PERSISTENCIA ===")
    print(f"Repositorio: {repo_root}")

    missing = [p for p in (baseline_path, assigned_path, reopened_path) if not p.is_file()]
    if missing:
        for p in missing:
            print(f"ERROR: No se encontró el archivo: {p}")
        print("Prepare los tres JSON indicados en README_EDI-02.txt y vuelva a ejecutar.")
        return 2

    try:
        baseline = load_json(baseline_path)
        assigned = load_json(assigned_path)
        reopened = load_json(reopened_path)
    except Exception as exc:
        print(f"ERROR al leer los proyectos: {type(exc).__name__}: {exc}")
        return 2

    base_items = index_items(baseline)
    assigned_items = index_items(assigned)
    reopened_items = index_items(reopened)

    global_checks: dict[str, bool] = {}
    required_ids = set(EXPECTED_SHAPES)
    global_checks["mismos_identificadores_de_figuras"] = (
        set(base_items) == required_ids
        and set(assigned_items) == required_ids
        and set(reopened_items) == required_ids
    )

    metadata_keys = ("canvas_width", "canvas_height", "factors", "required_rules", "rules")
    global_checks["metadatos_del_proyecto_conservados"] = all(
        deep_equal(baseline.get(k), assigned.get(k))
        and deep_equal(baseline.get(k), reopened.get(k))
        for k in metadata_keys
    )

    background = {
        "inicial": background_info(baseline_path, baseline),
        "asignado": background_info(assigned_path, assigned),
        "reabierto": background_info(reopened_path, reopened),
    }
    bg_hashes = [v["sha256"] for v in background.values()]
    global_checks["recursos_de_fondo_accesibles"] = all(
        v["declared"] and v["exists"] for v in background.values()
    )
    global_checks["mismo_plano_base_en_los_tres_estados"] = (
        all(bg_hashes) and len(set(bg_hashes)) == 1
    )

    shape_results = []
    for shape_id in sorted(required_ids, key=lambda x: int(x)):
        if shape_id not in base_items or shape_id not in assigned_items or shape_id not in reopened_items:
            shape_results.append({
                "id": shape_id,
                "resultado": "NO_APROBADO",
                "error": "La figura no está presente en los tres proyectos.",
                "checks": {"figura_presente_en_los_tres_estados": False},
            })
            continue

        result = check_shape(
            base_items[shape_id],
            assigned_items[shape_id],
            reopened_items[shape_id],
            args.positive,
            args.negative,
            args.zero,
        )
        shape_results.append(result)

    all_shape_checks = all(s.get("resultado") == "APROBADO" for s in shape_results)
    global_checks["figuras_polyline_y_freehand_aprobadas"] = all_shape_checks

    data_ok = all(global_checks.values())
    result_label = "APROBADO_DATOS_PENDIENTE_VERIFICACION_GUI" if data_ok else "NO_APROBADO"

    result_doc = {
        "caso": "EDI-02",
        "fecha_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "metodo": "comparación estructural de proyectos JSON antes y después de asignar valores de borde y reabrir el proyecto",
        "alcance": "Verifica valores numéricos por segmento, coherencia de color, conservación geométrica y persistencia en Polyline y Freehand. La respuesta visual de la GUI requiere capturas.",
        "parametros_esperados": {
            "positivo": args.positive,
            "negativo": args.negative,
            "cero": args.zero,
            "color_positivo": COLOR_POSITIVE,
            "color_negativo": COLOR_NEGATIVE,
            "color_cero": COLOR_ZERO,
        },
        "archivos": {
            "inicial": {"ruta": str(baseline_path), "sha256": sha256_file(baseline_path)},
            "asignado": {"ruta": str(assigned_path), "sha256": sha256_file(assigned_path)},
            "reabierto": {"ruta": str(reopened_path), "sha256": sha256_file(reopened_path)},
        },
        "background": background,
        "checks_globales": global_checks,
        "figuras": shape_results,
        "criterio": "Cada figura conserva su geometría y parámetros; todos sus segmentos reciben +1.5 y exactamente uno se modifica a -2.5 y otro a 0.0; colores y valores se mantienen tras reabrir y volver a guardar.",
        "resultado_datos": "APROBADO" if data_ok else "NO_APROBADO",
        "evidencia_gui": "Pendiente de cotejar capturas de la asignación y de la reapertura.",
        "resultado": result_label,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result_doc, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Inicial:   {baseline_path}")
    print(f"Asignado:  {assigned_path}")
    print(f"Reabierto: {reopened_path}")
    print("")
    for shape in shape_results:
        if shape.get("resultado") != "APROBADO":
            print(f"ID {shape['id']} {shape.get('tipo', '')} | NO_APROBADO")
            for name, ok in shape.get("checks", {}).items():
                if not ok:
                    print(f"   Falla: {name}")
            continue
        d = shape["distribucion_asignada"]
        print(
            f"ID {shape['id']} {shape['tipo']:<8} | "
            f"segmentos={shape['segmentos_esperados']} | "
            f"+{args.positive:g}: {d['positive_expected']} | "
            f"{args.negative:g}: {d['negative_expected']} | "
            f"{args.zero:g}: {d['zero_expected']} | APROBADO"
        )

    print("\nComprobaciones globales:")
    for name, ok in global_checks.items():
        print(f"  {name:<45} | {'APROBADO' if ok else 'NO_APROBADO'}")

    print(f"\nRESULTADO EDI-02 (datos): {'APROBADO' if data_ok else 'NO_APROBADO'}")
    print(f"RESULTADO EDI-02 (integral): {result_label}")
    print(f"Archivo de evidencia: {output_path}")
    return 0 if data_ok else 1


if __name__ == "__main__":
    sys.exit(main())
