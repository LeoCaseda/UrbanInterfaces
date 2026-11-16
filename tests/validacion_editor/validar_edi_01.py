#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EDI-01: desplazamiento selectivo y Pan a partir de proyectos guardados.

Ejecutar desde la raíz del repositorio:
    python tests/validacion_editor/validar_edi_01.py

Este validador compara archivos persistidos, NO simula clics ni puede verificar
la respuesta visual de Qt. La evidencia GUI se aporta mediante capturas reales.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys
import traceback

EPS = 1e-6
NAMES = {
    "inicial": "EDI-01_00_inicial.json",
    "polilinea_movida": "EDI-01_01_polilinea_movida.json",
    "freehand_movida": "EDI-01_02_freehand_movida.json",
    "pan": "EDI-01_03_pan.json",
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_state(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data.get("items", [])
    factors = data.get("factors", [])
    by_id = {}
    for item in items:
        if item.get("type") != "EditablePathItem" or not item.get("closed", False):
            raise ValueError(f"{path.name}: todas las figuras deben ser EditablePathItem cerradas")
        fid = int(item["id"])
        if fid in by_id:
            raise ValueError(f"{path.name}: ID de figura duplicado {fid}")
        by_id[fid] = item
    if len(items) != 2 or len(factors) != 2 or len(by_id) != 2:
        raise ValueError(f"{path.name}: se esperan exactamente 2 figuras y 2 factores")
    kinds = {i.get("shape_type"): fid for fid, i in by_id.items()}
    if set(kinds) != {"Freehand", "Polyline"}:
        raise ValueError(f"{path.name}: se requiere una Freehand y una Polyline")
    factor_ids = [int(f["factor_id"]) for f in factors]
    if len(set(factor_ids)) != 2 or set(factor_ids) != set(by_id):
        raise ValueError(f"{path.name}: IDs de figuras y factores no corresponden")
    for fid, item in by_id.items():
        pos = item.get("item_pos", [0, 0])
        if len(pos) != 2 or not all(math.isfinite(float(x)) for x in pos):
            raise ValueError(f"{path.name}: posición inválida de figura {fid}")
    return data, by_id, kinds


def remove_position(item):
    return {k: v for k, v in item.items() if k != "item_pos"}


def position(item):
    return tuple(float(x) for x in item.get("item_pos", (0, 0)))


def sorted_factors(d):
    return sorted(d["factors"], key=lambda x: int(x["factor_id"]))


def scene_fingerprint_without_background_path(d):
    return {k: v for k, v in d.items() if k not in ("items", "background_image")}


def background_hash(json_path: Path, data):
    rel = data.get("background_image")
    if not isinstance(rel, str) or not rel.strip():
        return {"ruta": rel, "existe": False, "sha256": None}
    p = (json_path.parent / rel).resolve()
    exists = p.is_file()
    return {"ruta": rel, "existe": exists, "sha256": sha256_file(p) if exists else None}


def compare_state(label, data, by_id, baseline, base_by_id, kinds):
    target_id = kinds.get("Polyline") if label == "polilinea_movida" else kinds.get("Freehand")
    checks = {}
    checks["factores_conservados"] = sorted_factors(data) == sorted_factors(baseline)
    checks["metadatos_del_proyecto_conservados"] = (
        scene_fingerprint_without_background_path(data)
        == scene_fingerprint_without_background_path(baseline)
    )
    checks["identificadores_de_figuras_conservados"] = set(by_id) == set(base_by_id)

    displacements = {}
    for fid in base_by_id:
        original = base_by_id[fid]
        updated = by_id.get(fid, {})
        if not updated:
            checks[f"figura_{fid}_presente"] = False
            continue
        old_pos = position(original)
        new_pos = position(updated)
        delta = (new_pos[0] - old_pos[0], new_pos[1] - old_pos[1])
        displacements[str(fid)] = {"dx": delta[0], "dy": delta[1]}
        checks[f"figura_{fid}_geometria_local_y_atributos_conservados"] = (
            remove_position(original) == remove_position(updated)
        )
        changed = math.hypot(*delta) > EPS
        expected_changed = (fid == target_id and label not in ("inicial", "pan"))
        checks[f"figura_{fid}_desplazamiento_correcto"] = (changed == expected_changed)

    if label == "pan":
        checks["posiciones_y_geometrias_iguales_al_inicio"] = all(
            by_id.get(fid) == base_by_id[fid] for fid in base_by_id
        )
    return checks, displacements


def main() -> int:
    parser = argparse.ArgumentParser(description="EDI-01: desplazamiento selectivo, Pan y persistencia.")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--fixtures-dir", type=Path, default=Path("tests/fixtures"))
    parser.add_argument("--salida", type=Path, default=Path("tests/validacion_editor/resultados/EDI-01_resultado.json"))
    args = parser.parse_args()
    root = args.repo_root.resolve()
    absolute = lambda p: p.resolve() if p.is_absolute() else (root / p).resolve()
    fixture_dir = absolute(args.fixtures_dir)
    output = absolute(args.salida)

    report = {
        "caso": "EDI-01",
        "fecha_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "metodo": "comparación estructural de cuatro proyectos JSON exportados por DrawingFrame",
        "alcance": "Valida persistencia de figuras y atributos tras movimientos selectivos y Pan. No automatiza eventos Qt ni confirma su respuesta visual; requiere capturas.",
        "estados": [],
        "criterio": "Solo se modifica item_pos de la figura seleccionada; se conservan datos, geometrías locales, plano base e IDs. Después de Pan no cambia ninguna posición persistida.",
        "evidencia_gui": "Pendiente de cotejar capturas de estado inicial, movimientos de ambas figuras y acción de Pan.",
    }
    try:
        paths = {key: fixture_dir / name for key, name in NAMES.items()}
        missing = [str(p) for p in paths.values() if not p.is_file()]
        if missing:
            raise FileNotFoundError("Faltan estados guardados desde DrawingFrame: " + ", ".join(missing))

        loaded = {}
        for label, p in paths.items():
            data, by_id, kinds = load_state(p)
            loaded[label] = (data, by_id, kinds)
        base, base_items, kinds = loaded["inicial"]

        all_pass = True
        bg_hash = None
        for label in NAMES:
            p = paths[label]
            data, by_id, current_kinds = loaded[label]
            checks, displacements = compare_state(label, data, by_id, base, base_items, kinds)
            checks["tipos_de_figuras_conservados"] = current_kinds == kinds
            bg = background_hash(p, data)
            checks["plano_base_accesible"] = bool(bg["existe"])
            if label == "inicial":
                bg_hash = bg["sha256"]
            checks["plano_base_mismo_contenido"] = bool(bg["sha256"] and bg["sha256"] == bg_hash)

            approved = all(checks.values())
            all_pass = all_pass and approved
            report["estados"].append({
                "estado": label,
                "archivo": str(p),
                "sha256_proyecto": sha256_file(p),
                "background": bg,
                "checks": checks,
                "desplazamientos": displacements,
                "resultado": "APROBADO" if approved else "NO_APROBADO",
            })

        report["resultado_datos"] = "APROBADO" if all_pass else "NO_APROBADO"
        report["resultado"] = (
            "APROBADO_DATOS_PENDIENTE_VERIFICACION_GUI" if all_pass else "NO_APROBADO"
        )
    except Exception as exc:
        report["resultado"] = "ERROR_DE_EJECUCION"
        report["error"] = f"{type(exc).__name__}: {exc}"
        report["traceback"] = traceback.format_exc(limit=8)

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n=== EDI-01 · DESPLAZAMIENTO SELECTIVO Y PAN ===")
    if report.get("error"):
        print("ERROR:", report["error"])
        print("Evidencia:", output)
        return 2
    for row in report["estados"]:
        failed = [k for k, v in row["checks"].items() if not v]
        print(f"{row['estado']:<22} | {row['resultado']}")
        if failed:
            print("   Comprobaciones no superadas:", ", ".join(failed))
        if row["estado"] in ("polilinea_movida", "freehand_movida"):
            print("   Desplazamientos (ID → delta):", row["desplazamientos"])
    print("RESULTADO EDI-01 (datos):", report["resultado_datos"])
    print("RESULTADO EDI-01 (integral):", report["resultado"])
    print("Archivo de evidencia:", output)
    return 0 if report["resultado_datos"] == "APROBADO" else 1


if __name__ == "__main__":
    sys.exit(main())
