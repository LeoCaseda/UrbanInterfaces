#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EDI-03: validador del editor de propiedades de factores, sin abrir Qt.

Compara CUATRO proyectos guardados desde DrawingFrame:
  00_inicial, 01_valido, 02_reabierto y 03_rechazado.

Incluye comprobación aislada del validador real de nombre/números,
si se encuentra en la ruta que importa load_frame.py.

NO acredita por sí solo el rechazo visual del formulario, el rango
QDoubleSpinBox ni las interacciones Qt: conservar las capturas manuales.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys
from typing import Any

NUMERIC_KEYS = ("masa_critica", "diversidad", "orden", "entropia", "calidad")
TREND_KEYS = ("masa_critica", "diversidad", "orden", "entropia", "calidad")
EXPECTED = {
    "nombre": "Factor A EDI-03",
    "tipo_factor": "Fisicos",
    "componente": "1 - TRAZADO",
    "tipo_rol": "Transmisor",
    "permeabilidad": "Abierto",
    "valoracion_social": "Alta",
    "prev_props": {
        "masa_critica": 4.0,
        "diversidad": 5.0,
        "orden": 3.0,
        "entropia": 2.0,
        "calidad": 6.0,
    },
    "coef_crecimiento": 1.2,
    "coef_mantenimiento": 0.8,
    "init_mode": "manual",
    "init_trends": [1, 0, -1, 1, 0],
}
TOL = 1e-8
ASSET_NAME = "plano_base.jpg"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda: f.read(1048576), b""):
            h.update(part)
    return h.hexdigest()


def equal(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (float, int)) and isinstance(b, (float, int)):
        return math.isfinite(a) and math.isfinite(b) and abs(a-b) <= TOL
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(equal(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(equal(x, y) for x,y in zip(a,b))
    return a == b


def absolute(root: Path, path: str) -> Path:
    p = Path(path)
    return p.resolve() if p.is_absolute() else (root / p).resolve()


def load(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path.name}: el JSON no es un objeto")
    if not isinstance(data.get("items"), list) or not isinstance(data.get("factors"), list):
        raise ValueError(f"{path.name}: faltan listas de items y factors")
    return data


def factors_by_id(data: dict) -> dict[str, dict]:
    result = {}
    for factor in data["factors"]:
        key = str(factor.get("factor_id"))
        if key in result:
            raise ValueError(f"ID de factor duplicado: {key}")
        result[key] = factor
    return result


def numeric_in_range(f: dict) -> bool:
    props = f.get("prev_props", {})
    current = f.get("props", {})
    vals = [props.get(k) for k in NUMERIC_KEYS] + [current.get(k) for k in NUMERIC_KEYS]
    vals.extend((f.get("coef_crecimiento"), f.get("coef_mantenimiento")))
    return all(
        isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and 0 <= v <= 7
        for v in vals
    )


def trends_ok(f: dict) -> bool:
    init = f.get("init_trends")
    current = f.get("trends")
    return (
        f.get("init_mode") in {"auto", "manual"}
        and isinstance(init, list) and len(init) == 5
        and isinstance(current, list) and len(current) == 5
        and all(type(x) is int and x in (-1, 0, 1) for x in init+current)
    )


def check_expected_edited(f: dict) -> dict[str, bool]:
    c = {}
    for key in ("nombre", "tipo_factor", "componente", "tipo_rol", "permeabilidad", "valoracion_social"):
        c[f"{key}_esperado"] = f.get(key) == EXPECTED[key]
    for key in ("coef_crecimiento", "coef_mantenimiento", "init_mode"):
        c[f"{key}_esperado"] = equal(f.get(key), EXPECTED[key])
    c["cinco_propiedades_previas_esperadas"] = equal(f.get("prev_props"), EXPECTED["prev_props"])
    c["cinco_propiedades_actuales_esperadas"] = equal(f.get("props"), EXPECTED["prev_props"])
    c["tendencias_iniciales_esperadas"] = equal(f.get("init_trends"), EXPECTED["init_trends"])
    c["tendencias_actuales_esperadas"] = equal(f.get("trends"), EXPECTED["init_trends"])
    c["valores_numericos_en_rango_0_a_7"] = numeric_in_range(f)
    c["tendencias_en_rango_menos1_a_1"] = trends_ok(f)
    return c


def check_background(path: Path, data: dict) -> dict:
    ref = data.get("background_image")
    expected = f"{path.stem}_assets/{ASSET_NAME}"
    relative_correct = (ref or "").replace("\\", "/") == expected
    target = path.parent / expected
    return {
        "ruta_declarada": ref,
        "ruta_esperada": expected,
        "ruta_relativa_correcta": relative_correct,
        "archivo_existe": target.is_file(),
        "sha256": sha256(target) if target.is_file() else None,
    }



def validate_module(repo: Path, explicit_file: Path | None = None) -> dict:
    """Prueba aislada de Validacion si se identifica inequívocamente.

    La ausencia del archivo NO es un error de los datos del proyecto: se
    informa como NO_VERIFICADO. Una clase identificada que falle las
    comprobaciones sí produce NO_APROBADO.
    """
    out = {"estado": "NO_VERIFICADO", "ruta_formulario": None,
           "ruta_validador": None, "comprobaciones": {}, "nota": ""}

    excluded = {"tests", ".venv", "venv", "__pycache__", "build", "dist", ".git"}
    def permitted(path):
        try:
            rel = path.resolve().relative_to(repo.resolve())
        except ValueError:
            return False
        return not any(part in excluded for part in rel.parts)

    if explicit_file is not None:
        validation = explicit_file.resolve()
        if not validation.is_file():
            out["nota"] = f"El archivo indicado con --validacion-file no existe: {validation}"
            return out
    else:
        # La clase puede estar en una carpeta distinta a la del formulario.
        found = sorted({p.resolve() for p in repo.rglob("validacion.py") if permitted(p)})
        if len(found) == 1:
            validation = found[0]
        elif not found:
            out["nota"] = (
                "No se encontró validacion.py dentro del repositorio. "
                "Se omite la comprobación aislada del módulo; la validación "
                "GUI se acredita con capturas y la persistencia con JSON. "
                "Si conocés el archivo real, ejecutá con --validacion-file RUTA."
            )
            return out
        else:
            out["nota"] = (
                "Se encontraron múltiples archivos validacion.py: "
                + "; ".join(str(p) for p in found)
                + ". Identificá el real con --validacion-file RUTA."
            )
            return out

    out["ruta_validador"] = str(validation)
    sibling_frame = validation.parent / "load_frame.py"
    if sibling_frame.is_file():
        out["ruta_formulario"] = str(sibling_frame)

    try:
        spec = importlib.util.spec_from_file_location("edi03_validacion_real", validation)
        if spec is None or spec.loader is None:
            raise RuntimeError("No se pudo preparar la importación de Validacion")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        validator = module.Validacion()
        defaults = ["5.0", "4.0", "3.0", "2.0", "6.0", "1.2", "0.8"]
        valid = validator.validar_campos("Factor A EDI-03", *defaults)
        empty = validator.validar_campos("   ", *defaults)
        invalid = validator.validar_campos("Factor A EDI-03", "valor-invalido", *defaults[1:])
        checks = {
            "acepta_nombre_y_valores_validos": valid is True,
            "rechaza_nombre_vacio": isinstance(empty, str) and bool(empty.strip()),
            "rechaza_numero_no_convertible": isinstance(invalid, str) and bool(invalid.strip()),
        }
        out["comprobaciones"] = checks
        out["estado"] = "APROBADO" if all(checks.values()) else "NO_APROBADO"
        out["nota"] = (
            "Validación aislada de la clase hallada. No acredita por sí "
            "sola el evento GUI ni el límite 0..7 del control numérico."
        )
    except Exception as exc:
        out["estado"] = "NO_VERIFICADO"
        out["nota"] = f"No se pudo ejecutar la comprobación aislada: {type(exc).__name__}: {exc}"
    return out


def main():
    parser = argparse.ArgumentParser(description="EDI-03: propiedades, persistencia y rechazo de entradas")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--inicial", default="tests/fixtures/EDI-03_00_inicial.json")
    parser.add_argument("--valido", default="tests/fixtures/EDI-03_01_valido.json")
    parser.add_argument("--reabierto", default="tests/fixtures/EDI-03_02_reabierto.json")
    parser.add_argument("--rechazado", default="tests/fixtures/EDI-03_03_rechazado.json")
    parser.add_argument("--output", default="tests/validacion_editor/resultados/EDI-03_resultado.json")
    parser.add_argument("--validacion-file", type=Path, default=None, help="Ruta al módulo validacion.py real para la prueba aislada (opcional).")
    args = parser.parse_args()
    root = args.repo_root.resolve()
    names = {k: absolute(root, getattr(args, k)) for k in ("inicial", "valido", "reabierto", "rechazado")}
    output = absolute(root, args.output)

    report = {"caso": "EDI-03", "fecha_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "criterio": "Editar solo el factor ID 2; conservar ID 3, geometrías y recursos; reabrir sin pérdida; descartar un intento inválido sin persistir cambios.",
              "metodo": "Comparación de cuatro estados JSON + prueba aislada de Validacion del repositorio.",
              "aviso": "El rechazo visual del formulario y el límite de QDoubleSpinBox deben acreditarse con capturas. El JSON no prueba eventos GUI.",
              "archivos": {k: str(v) for k,v in names.items()}, "checks": {},
              "evidencia_gui": "PENDIENTE_DE_COTEJO_MANUAL",
              "resultado": "NO_EJECUTADO"}

    print("\n=== EDI-03 · PROPIEDADES DE FACTORES Y VALIDACIÓN DE ENTRADAS ===")
    print("Repositorio:", root)
    missing = {k: str(v) for k,v in names.items() if not v.is_file()}
    if missing:
        print("Faltan archivos de prueba:")
        for k,v in missing.items(): print(f"  {k}: {v}")
        print("Guardá los cuatro estados desde DrawingFrame y volvé a ejecutar.")
        return 2

    try:
        states = {k: load(v) for k,v in names.items()}
        for k,v in states.items():
            report["archivos"][k] = {"ruta": str(names[k]), "sha256": sha256(names[k])}

        bgs = {k: check_background(names[k], state) for k,state in states.items()}
        report["planos_base"] = bgs
        report["checks"]["planos_base_accesibles_y_rutas_coherentes"] = all(
            bg["archivo_existe"] and bg["ruta_relativa_correcta"] for bg in bgs.values()
        )
        hashes = [bg["sha256"] for bg in bgs.values()]
        report["checks"]["planos_base_identicos"] = bool(all(hashes) and len(set(hashes)) == 1)

        b_items = states["inicial"].get("items")
        report["checks"]["figuras_y_valores_de_borde_sin_modificaciones"] = all(
            equal(b_items, d.get("items")) for d in states.values()
        )
        report["checks"]["metadatos_no_relacionados_con_factores_conservados"] = all(
            equal({k:v for k,v in states["inicial"].items() if k not in ("items", "factors", "background_image")},
                  {k:v for k,v in d.items() if k not in ("items", "factors", "background_image")})
            for d in states.values()
        )

        factors = {k: factors_by_id(s) for k,s in states.items()}
        report["checks"]["dos_factores_identificados_2_y_3"] = all(
            set(f.keys()) == {"2", "3"} for f in factors.values()
        )
        if report["checks"]["dos_factores_identificados_2_y_3"]:
            report["checks"]["factor_3_no_editado"] = all(
                equal(factors["inicial"]["3"], fs["3"]) for fs in factors.values()
            )
            report["checks"]["factor_2_cambio_real"] = not equal(
                factors["inicial"]["2"], factors["valido"]["2"]
            )
            expected_checks = check_expected_edited(factors["valido"]["2"])
            report["comprobaciones_factor_2"] = expected_checks
            report["checks"]["factor_2_valores_esperados"] = all(expected_checks.values())
            report["checks"]["factor_2_reabierto_identico"] = equal(
                factors["valido"]["2"], factors["reabierto"]["2"]
            )
            report["checks"]["intento_rechazado_sin_cambios_persistidos"] = equal(
                factors["reabierto"]["2"], factors["rechazado"]["2"]
            )
            report["checks"]["factor_3_valores_en_rango"] = numeric_in_range(factors["valido"]["3"]) and trends_ok(factors["valido"]["3"])

        requested_validation = absolute(root, args.validacion_file) if args.validacion_file else None
        validation = validate_module(root, requested_validation)
        report["validador_de_formulario"] = validation
        # True: prueba adicional aprobada; False: falla observada; None: no evaluada.
        # No transformar la ausencia del módulo en un defecto del sistema.
        report["checks"]["validacion_modulo_nombre_y_numeros"] = (
            True if validation["estado"] == "APROBADO" else
            False if validation["estado"] == "NO_APROBADO" else None
        )
        report["resultado_datos"] = (
            "APROBADO" if all(v is True for v in report["checks"].values() if v is not None)
            else "NO_APROBADO"
        )
        report["resultado"] = (
            "APROBADO_DATOS_PENDIENTE_VERIFICACION_GUI"
            if report["resultado_datos"] == "APROBADO" else "NO_APROBADO"
        )
    except Exception as exc:
        report["resultado_datos"] = "NO_APROBADO"
        report["resultado"] = "ERROR_DE_EJECUCION"
        report["error"] = f"{type(exc).__name__}: {exc}"

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("\nComprobaciones:")
    for name,ok in report.get("checks", {}).items():
        print(f"  {name:<57} : {'NO_VERIFICADO' if ok is None else ('APROBADO' if ok else 'NO_APROBADO')}")
    if "comprobaciones_factor_2" in report:
        for name,ok in report["comprobaciones_factor_2"].items():
            if not ok: print("  Factor 2 - diferencia:", name)
    vm = report.get("validador_de_formulario", {})
    print("Validación de formulario (módulo):", vm.get("estado", "NO_VERIFICADO"))
    if vm.get("nota"): print("  Nota:", vm["nota"])
    if report.get("error"): print("ERROR:", report["error"])
    print("RESULTADO EDI-03 (datos):", report.get("resultado_datos", "NO_APROBADO"))
    print("RESULTADO EDI-03 (integral):", report["resultado"])
    print("Archivo de evidencia:", output)
    return 0 if report["resultado"] == "APROBADO_DATOS_PENDIENTE_VERIFICACION_GUI" else 1


if __name__ == "__main__":
    sys.exit(main())
