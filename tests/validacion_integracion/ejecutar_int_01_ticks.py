#!/usr/bin/env python3
"""INT-01: referencia reproducible del motor para ticks 0, 1 y 10.

Ejecutar desde la raiz del repositorio:
    python tests/validacion_integracion/ejecutar_int_01_ticks.py \
        --proyecto projects/INT-01_03_reabierto.json

No modifica el proyecto ni cambia el codigo del motor. El resultado es una
REFERENCIA NUMERICA DEL MOTOR, no una inspeccion automatica de la interfaz GUI.
"""

from __future__ import annotations

import argparse
from dataclasses import fields
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from urban_interfaces.core.models.factor_model import FactorModel, PROP_KEYS
from urban_interfaces.core.models.intersection_model import IntersectionModel
from urban_interfaces.core.registries.factor_registry import FactorRegistry
from urban_interfaces.core.registries.intersection_registry import IntersectionRegistry
from urban_interfaces.simulation.simulation_engine import SimulationEngine

# Las cuatro combinaciones fueron verificadas previamente por la etapa
# PREPARACION de INT-01. No hay dos interfases distintas para una misma pareja
# aunque la geometria exclusiva de la pareja tenga varias porciones.
COMBINACIONES_INT01 = ((1, 2), (1, 3), (2, 3), (1, 2, 3))
TICKS_REPORTE = (0, 1, 10)


def resolver_ruta(ruta):
    p = Path(ruta).expanduser()
    return p.resolve() if p.is_absolute() else (REPO / p).resolve()


def huella(path):
    h = sha256()
    with path.open("rb") as f:
        for part in iter(lambda: f.read(1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


def filtrar_reglas_como_main_frame(snapshot):
    """Mismo criterio funcional que Main_Frame.generar_reglas_para_calculo."""
    reglas_crudas = snapshot.get("reglas", {})
    if not isinstance(reglas_crudas, dict):
        raise ValueError("El snapshot de reglas carece del bloque 'reglas'.")
    reglas_filtradas = {}
    for combinacion, filas in reglas_crudas.items():
        if not isinstance(filas, dict):
            continue
        validas = {}
        for fila, columnas in filas.items():
            if not isinstance(columnas, dict):
                continue
            cols = {}
            for col, celda in columnas.items():
                if (isinstance(celda, dict)
                        and celda.get("type") in ("rules_v2", "rules")
                        and isinstance(celda.get("data"), list)
                        and celda["data"]):
                    cols[col] = celda
            if cols:
                validas[fila] = cols
        if validas:
            reglas_filtradas[combinacion] = validas
    return reglas_filtradas


def construir_registros(proyecto):
    raw = proyecto.get("factors")
    if not isinstance(raw, list) or len(raw) != 3:
        raise ValueError("INT-01 requiere exactamente tres factores.")
    reg = FactorRegistry()
    campos = {campo.name for campo in fields(FactorModel) if campo.init}
    for origen in raw:
        if not isinstance(origen, dict):
            raise ValueError("Factor con formato invalido.")
        kwargs = {k: v for k, v in origen.items() if k in campos}
        modelo = FactorModel(**kwargs)
        reg.add(modelo)
    if {int(f.factor_id) for f in reg.all()} != {1, 2, 3}:
        raise ValueError("Los IDs de INT-01 deben ser 1, 2 y 3, sin duplicados.")

    inters = IntersectionRegistry()
    for ids in COMBINACIONES_INT01:
        padres = [reg.get(fid) for fid in ids]
        inter = IntersectionModel.build(
            padres,
            exclusive=True,
            order=len(ids),
            area=0.0,
            iteration=0,
        )
        inters.upsert(inter)
    return reg, inters


def estado(tick, reg, inters):
    def datos(modelo):
        propiedades = {k: float(modelo.props[k]) for k in PROP_KEYS}
        return {
            "propiedades": propiedades,
            "nia": sum(propiedades.values()) / len(PROP_KEYS),
            "tendencias": list(getattr(modelo, "trends", []) or []),
        }
    return {
        "tick": tick,
        "factores": {
            str(m.factor_id): {
                "nombre": m.nombre,
                "componente": m.componente,
                **datos(m),
            }
            for m in sorted(reg.all(), key=lambda m: int(m.factor_id))
        },
        "interfases": {
            m.intersection_id: {
                "padres": list(m.parent_ids),
                "orden_superposicion": m.order,
                **datos(m),
            }
            for m in sorted(inters.all(), key=lambda m: m.parent_ids)
        },
    }


def imprimir(estado_tick):
    print(f"\n=== TICK {estado_tick['tick']} ===")
    print(f"{'Entidad':10s}  {'MC':>6} {'DI':>6} {'OR':>6} {'CA':>6} {'EN':>6} {'NIA':>6}")
    for fid, f in estado_tick["factores"].items():
        p = f["propiedades"]
        print(f"F:{fid:<8s}  {p['masa_critica']:6.3f} {p['diversidad']:6.3f} {p['orden']:6.3f} {p['calidad']:6.3f} {p['entropia']:6.3f} {f['nia']:6.3f}")
    for iid, f in estado_tick["interfases"].items():
        p = f["propiedades"]
        print(f"{iid:10s}  {p['masa_critica']:6.3f} {p['diversidad']:6.3f} {p['orden']:6.3f} {p['calidad']:6.3f} {p['entropia']:6.3f} {f['nia']:6.3f}")


def main():
    parser = argparse.ArgumentParser(description="INT-01: motor, ticks 0/1/10")
    parser.add_argument("--proyecto", default="projects/INT-01_03_reabierto.json")
    parser.add_argument("--salida", default="tests/validacion_integracion/resultados/INT-01_ticks_motor.json")
    args = parser.parse_args()

    origen = resolver_ruta(args.proyecto)
    if not origen.is_file():
        raise FileNotFoundError(f"No existe el proyecto: {origen}")
    proyecto = json.loads(origen.read_text(encoding="utf-8-sig"))
    if not isinstance(proyecto, dict):
        raise ValueError("El proyecto no es un objeto JSON.")
    reglas = filtrar_reglas_como_main_frame(proyecto.get("rules", {}))
    if len(reglas) != 4:
        # Hay 4 reglas con impacto: tres internas y la externa 1->2.
        raise ValueError(f"Se esperaban 4 matrices activas, halladas {list(reglas)}")
    reg, inters = construir_registros(proyecto)
    motor = SimulationEngine(reg, inters, reglas, seed=12345)

    huella_antes = huella(origen)
    etapas = [estado(0, reg, inters)]
    imprimir(etapas[-1])
    for tick in range(1, 11):
        motor.run_step_internal_only()
        if tick in TICKS_REPORTE:
            etapas.append(estado(tick, reg, inters))
            imprimir(etapas[-1])
    huella_despues = huella(origen)
    if huella_antes != huella_despues:
        raise AssertionError("El JSON del proyecto se modifico durante el ensayo.")

    motor_file = REPO / 'urban_interfaces' / 'simulation' / 'simulation_engine.py'
    salida = resolver_ruta(args.salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    evidencia = {
        "caso": "INT-01",
        "tipo": "referencia_numerica_motor_sin_GUI",
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "proyecto": str(origen),
        "sha256_proyecto": huella_despues,
        "sha256_motor": huella(motor_file) if motor_file.exists() else None,
        "configuracion": {
            "seed": 12345,
            "average_external_by_emitters": False,
            "border_factor": 1.0,
            "relaciones_activas": sorted(reglas),
            "interfases_evaluadas": [list(i) for i in COMBINACIONES_INT01],
            "ticks": list(TICKS_REPORTE),
        },
        "etapas": etapas,
        "diagnostico": motor.get_diagnostics(),
        "origen_intacto": True,
        "advertencia": "Esta evidencia no valida la GUI, el estado del panel ni las operaciones de zoom.",
    }
    salida.write_text(json.dumps(evidencia, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nRESULTADO INT-01 (motor 0/1/10): REFERENCIA_GENERADA")
    print(f"Motor SHA-256: {evidencia['sha256_motor']}")
    print(f"Proyecto intacto: SI")
    print(f"Archivo de evidencia: {salida}")
    print("NOTA: cotejar contra GUI antes de aprobar la integracion.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"ERROR: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(1)
