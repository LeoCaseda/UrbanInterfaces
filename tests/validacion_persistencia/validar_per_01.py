#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PER-01: guardado, cierre, apertura y recuperacion de proyectos completos.

La validacion compara tres JSON producidos en el flujo real de la aplicacion:
  1) proyecto original con factores y plano base;
  2) proyecto guardado con otro nombre mediante la interfaz;
  3) proyecto abierto desde el estado 2 y guardado nuevamente.

Los recursos se resuelven desde la ubicacion real de cada JSON. No se crean ni
copian carpetas _assets: precisamente se comprueba que la aplicacion gestione
sus dependencias graficas. El uso real de la interfaz requiere capturas.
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

EPS = 1e-8
STATE_NAMES = ("original", "guardado", "reabierto")
DEFAULT_FILE_NAMES = {
    "original": "EDI-03_01_valido.json",
    "guardado": "PER-01_01_guardado.json",
    "reabierto": "PER-01_02_reabierto.json",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for piece in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(piece)
    return digest.hexdigest()


def parse_json(path: Path) -> dict[str, Any]:
    def reject_constant(value: str):
        raise ValueError(f"Constante numerica JSON no valida: {value}")
    with path.open("r", encoding="utf-8-sig") as stream:
        obj = json.load(stream, parse_constant=reject_constant)
    if not isinstance(obj, dict):
        raise ValueError(f"{path.name}: se esperaba un objeto JSON.")
    if not isinstance(obj.get("items"), list) or not isinstance(obj.get("factors"), list):
        raise ValueError(f"{path.name}: no contiene listas items y factors.")
    return obj


def eq(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isfinite(a) and math.isfinite(b) and math.isclose(a, b, rel_tol=0.0, abs_tol=EPS)
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(eq(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(eq(x, y) for x, y in zip(a, b))
    return a == b


def first_diffs(a: Any, b: Any, prefix: str = "", limit: int = 6) -> list[str]:
    result: list[str] = []

    def walk(x: Any, y: Any, address: str):
        if len(result) >= limit:
            return
        if eq(x, y):
            return
        if isinstance(x, dict) and isinstance(y, dict):
            for key in sorted(set(x) | set(y), key=str):
                if len(result) >= limit:
                    break
                path = f"{address}.{key}" if address else str(key)
                if key not in x:
                    result.append(f"{path}: clave agregada")
                elif key not in y:
                    result.append(f"{path}: clave perdida")
                else:
                    walk(x[key], y[key], path)
        elif isinstance(x, list) and isinstance(y, list):
            if len(x) != len(y):
                result.append(f"{address}: longitud {len(x)} -> {len(y)}")
            else:
                for index, (item_x, item_y) in enumerate(zip(x, y)):
                    walk(item_x, item_y, f"{address}[{index}]")
                    if len(result) >= limit:
                        break
        else:
            shown_x, shown_y = repr(x)[:95], repr(y)[:95]
            result.append(f"{address}: {shown_x} -> {shown_y}")

    walk(a, b, prefix)
    return result


def by_id(data: dict[str, Any], collection: str, key: str) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for position, obj in enumerate(data[collection]):
        if not isinstance(obj, dict) or key not in obj:
            raise ValueError(f"{collection}[{position}] carece de {key}.")
        identifier = str(obj[key])
        if identifier in result:
            raise ValueError(f"Identificador repetido: {collection} {identifier}.")
        result[identifier] = obj
    return result


def asset_info(project: Path, data: dict[str, Any]) -> dict[str, Any]:
    value = data.get("background_image")
    if not isinstance(value, str) or not value.strip():
        return {"declarado": False, "ruta_declarada": value, "ruta_resuelta": None,
                "existe": False, "sha256": None, "es_relativa": None}
    as_path = Path(value.strip())
    resolved = as_path if as_path.is_absolute() else project.parent / as_path
    resolved = resolved.resolve()
    exists = resolved.is_file()
    return {
        "declarado": True,
        "ruta_declarada": value,
        "ruta_resuelta": str(resolved),
        "existe": exists,
        "sha256": sha256(resolved) if exists else None,
        "es_relativa": not as_path.is_absolute(),
    }


def choose(root: Path, name: str, override: str | None) -> Path:
    if override:
        p = Path(override)
        return (p if p.is_absolute() else root / p).resolve()

    locations = (
        root / "tests" / "fixtures",
        root / "projects",
        root / "urban_interfaces" / "projects",
        root,
    )
    found = sorted(set((p / name).resolve() for p in locations if (p / name).is_file()))
    if len(found) == 1:
        return found[0]
    if len(found) > 1:
        raise ValueError(
            f"Varias copias de {name} en distintas carpetas. Indica su ruta con "
            f"--original, --guardado o --reabierto. Coincidencias: "
            + "; ".join(map(str, found))
        )
    return (locations[0] / name).resolve()


def compare_collections(a: dict[str, Any], b: dict[str, Any], field: str, key: str):
    left, right = by_id(a, field, key), by_id(b, field, key)
    identical_ids = set(left) == set(right)
    changes = []
    for identifier in sorted(set(left) & set(right), key=str):
        if not eq(left[identifier], right[identifier]):
            changes.extend(first_diffs(left[identifier], right[identifier], f"{field}[{identifier}]")[:3])
        if len(changes) >= 12:
            break
    return identical_ids, identical_ids and not changes, changes[:12], list(sorted(left)), list(sorted(right))


def auxiliary_meta(doc: dict[str, Any]) -> dict[str, Any]:
    excluded = {"version", "background_image", "items", "factors", "canvas_width",
                "canvas_height", "rules", "required_rules"}
    return {key: value for key, value in doc.items() if key not in excluded}


def main() -> int:
    parser = argparse.ArgumentParser(description="PER-01: validacion del guardado y recuperacion de proyectos.")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--original", help="Ruta real de EDI-03_01_valido.json")
    parser.add_argument("--guardado", help="Ruta real de PER-01_01_guardado.json")
    parser.add_argument("--reabierto", help="Ruta real de PER-01_02_reabierto.json")
    parser.add_argument("--salida", default="tests/validacion_persistencia/resultados/PER-01_resultado.json")
    args = parser.parse_args()
    root = args.repo_root.resolve()
    output = Path(args.salida)
    if not output.is_absolute():
        output = (root / output).resolve()

    report: dict[str, Any] = {
        "caso": "PER-01",
        "fecha_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "proposito": "Guardar mediante la aplicacion, cerrar y recuperar un proyecto con plano, factores y bordes personalizados.",
        "metodo": "Comparacion de los tres proyectos JSON y sus recursos reales con SHA-256.",
        "alcance": "Prueba estructural; la apertura real, el cierre y la respuesta grafica deben verificarse mediante capturas del usuario.",
        "tolerancia_numerica": EPS,
        "archivos": {},
        "recursos": {},
        "comprobaciones": {},
        "diferencias": [],
        "advertencias": [],
        "evidencia_gui": "PENDIENTE_DE_COTEJO_MANUAL",
        "resultado_datos": "NO_EJECUTADO",
        "resultado_integral": "NO_EJECUTADO",
    }

    print("\n=== PER-01 · GUARDADO, APERTURA Y RECUPERACION ===")
    print("Repositorio:", root)

    try:
        filenames = {
            label: choose(root, DEFAULT_FILE_NAMES[label], getattr(args, label))
            for label in STATE_NAMES
        }
        for label, path in filenames.items():
            report["archivos"][label] = {"ruta": str(path), "existe": path.is_file()}
            print(f"{label:<12}: {path}")

        missing = [f"{label}: {path}" for label, path in filenames.items() if not path.is_file()]
        if missing:
            report["advertencias"].extend("Archivo ausente: " + m for m in missing)
            report["resultado_datos"] = "NO_EJECUTADO"
            print("\nFALTAN ARCHIVOS. Ejecuta el flujo de guardado en la aplicacion antes del validador.")
            for entry in missing:
                print(" -", entry)
            return 2

        docs = {label: parse_json(path) for label, path in filenames.items()}
        for label, path in filenames.items():
            report["archivos"][label].update({
                "sha256": sha256(path), "version": docs[label].get("version"),
                "cantidad_figuras": len(docs[label]["items"]),
                "cantidad_factores": len(docs[label]["factors"]),
            })
            report["recursos"][label] = asset_info(path, docs[label])

        base = docs["original"]
        checks = report["comprobaciones"]
        checks["archivos_guardados_distintos"] = len(set(filenames.values())) == 3
        checks["dos_figuras_y_factores_originales"] = (
            len(base["items"]) == 2 and len(base["factors"]) == 2 and
            {str(x.get("id")) for x in base["items"]} == {"2", "3"} and
            {str(x.get("factor_id")) for x in base["factors"]} == {"2", "3"} and
            {x.get("shape_type") for x in base["items"]} == {"Polyline", "Freehand"}
        )
        checks["plano_declarado_y_accesible_en_todos"] = all(
            report["recursos"][name]["declarado"] and report["recursos"][name]["existe"]
            for name in STATE_NAMES
        )
        hashes = [report["recursos"][name]["sha256"] for name in STATE_NAMES]
        checks["plano_recuperado_identico_sha256"] = (
            all(hashes) and len(set(hashes)) == 1
        )
        checks["referencias_de_plano_relativas"] = all(
            report["recursos"][name]["es_relativa"] is True for name in STATE_NAMES
        )

        # La fuente verificada en EDI-03 posee valores de borde personalizados.
        try:
            baseline_items = by_id(base, "items", "id")
            checks["bordes_personalizados_en_fuente"] = all(
                len(baseline_items[fid].get("edge_values", [])) >= 3
                and len({float(x) for x in baseline_items[fid]["edge_values"]}) >= 3
                and isinstance(baseline_items[fid].get("handle_pens"), list)
                for fid in ("2", "3")
            )
        except (ValueError, KeyError, TypeError):
            checks["bordes_personalizados_en_fuente"] = False

        for state_name in ("guardado", "reabierto"):
            target = docs[state_name]
            stage = "guardado" if state_name == "guardado" else "reapertura"

            ids_items, ok_items, diffs_items, _, _ = compare_collections(base, target, "items", "id")
            ids_factors, ok_factors, diffs_factors, _, _ = compare_collections(base, target, "factors", "factor_id")
            checks[f"ids_figuras_conservados_{stage}"] = ids_items
            checks[f"figuras_geometria_bordes_conservados_{stage}"] = ok_items
            checks[f"ids_factores_conservados_{stage}"] = ids_factors
            checks[f"propiedades_tendencias_conservadas_{stage}"] = ok_factors
            checks[f"tamano_lienzo_conservado_{stage}"] = (
                eq(base.get("canvas_width"), target.get("canvas_width"))
                and eq(base.get("canvas_height"), target.get("canvas_height"))
            )
            # Las reglas se configuran en la sesion antes de guardar (la regla interna
            # es obligatoria), por lo que no se exige igualdad con el original:
            # el alcance requerido debe coincidir con el original y las reglas
            # reabiertas deben ser identicas a las guardadas.
            if state_name == "guardado":
                checks[f"reglas_y_relaciones_conservadas_{stage}"] = (
                    eq(base.get("required_rules", []), target.get("required_rules", []))
                    and all(k in target.get("rules", {}).get("reglas", {})
                            for k in target.get("required_rules", []))
                )
            else:
                checks[f"reglas_y_relaciones_conservadas_{stage}"] = (
                    eq(docs["guardado"].get("rules", {}), target.get("rules", {}))
                    and eq(docs["guardado"].get("required_rules", []), target.get("required_rules", []))
                )
            checks[f"metadatos_adicionales_conservados_{stage}"] = eq(
                auxiliary_meta(base), auxiliary_meta(target)
            )
            for diff in diffs_items + diffs_factors:
                report["diferencias"].append(f"{state_name}: {diff}")

            if base.get("version") != target.get("version"):
                report["advertencias"].append(
                    f"La version de formato cambio de {base.get('version')!r} "
                    f"a {target.get('version')!r} en {state_name}. Revisar si es una migracion esperada."
                )

        # Comparacion adicional de los estados guardado -> reabierto.
        saved = docs["guardado"]
        reopened = docs["reabierto"]
        checks["contenido_recuperado_igual_al_guardado"] = eq(
            {k: v for k, v in saved.items() if k not in ("background_image", "version")},
            {k: v for k, v in reopened.items() if k not in ("background_image", "version")},
        )

        if not checks["contenido_recuperado_igual_al_guardado"]:
            left = {k: v for k, v in saved.items() if k not in ("background_image", "version")}
            right = {k: v for k, v in reopened.items() if k not in ("background_image", "version")}
            report["diferencias"].extend(
                "reapertura_vs_guardado: " + d for d in first_diffs(left, right, limit=10)
            )

        # Analisis informativo: la gestion de recursos puede utilizar _assets,
        # ../imagenes o una carpeta central compartida. No se impone una forma.
        for state_name in STATE_NAMES:
            info = report["recursos"][state_name]
            if info["declarado"] and info["existe"]:
                path = Path(info["ruta_resuelta"])
                try:
                    path.relative_to(root)
                except ValueError:
                    report["advertencias"].append(
                        f"El plano del estado {state_name} se encuentra fuera del repositorio: {path}. "
                        "Esto puede limitar portabilidad; se evaluara en una prueba posterior."
                    )

        passed = all(checks.values())
        report["resultado_datos"] = "APROBADO" if passed else "NO_APROBADO"
        report["resultado_integral"] = (
            "APROBADO_DATOS_PENDIENTE_VERIFICACION_GUI" if passed else "NO_APROBADO"
        )
        print("\nComprobaciones:")
        for label, result in checks.items():
            print(f"  {label:<57} : {'APROBADO' if result else 'NO_APROBADO'}")
        if report["diferencias"]:
            print("\nDiferencias detectadas:")
            for item in report["diferencias"][:16]:
                print("  -", item)
        if report["advertencias"]:
            print("\nObservaciones:")
            for item in report["advertencias"]:
                print("  -", item)
        print("\nRESULTADO PER-01 (datos):", report["resultado_datos"])
        print("RESULTADO PER-01 (integral):", report["resultado_integral"])
        return 0 if passed else 1

    except Exception as exc:
        report["resultado_datos"] = "ERROR_DE_EJECUCION"
        report["resultado_integral"] = "ERROR_DE_EJECUCION"
        report["error"] = f"{type(exc).__name__}: {exc}"
        print("ERROR:", report["error"])
        return 2
    finally:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print("Archivo de evidencia:", output)


if __name__ == "__main__":
    sys.exit(main())
