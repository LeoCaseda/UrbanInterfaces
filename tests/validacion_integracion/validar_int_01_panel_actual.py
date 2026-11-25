#!/usr/bin/env python3
"""INT-01: regresion de lectura del panel (sin iniciar Qt).

Guarda intactos el motor, las reglas, los proyectos y las geometrías.
Comprueba que un clic con prev_props desactualizado consulte props actuales.

Desde la raíz del repositorio, tras colocar este archivo en
`tests/validacion_integracion/`:
    python tests/validacion_integracion/validar_int_01_panel_actual.py \
        --proyecto projects/INT-01_03_reabierto.json
"""
from __future__ import annotations

import argparse
import ast
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from ejecutar_int_01_ticks import construir_registros, filtrar_reglas_como_main_frame
from urban_interfaces.simulation.simulation_engine import SimulationEngine
import json

PROPS = ("masa_critica", "diversidad", "orden", "calidad", "entropia")


def resolver_ruta(ruta):
    p = Path(ruta)
    return p.resolve() if p.is_absolute() else (REPO / p).resolve()


def adaptador_panel_sin_qt(main_source):
    """Extrae los tres métodos reales de Main_Frame para probarlos sin PyQt5.

    No reimplementa la lógica: ejecuta el mismo AST que contiene la GUI.
    """
    code = main_source.read_text(encoding="utf-8")
    tree = ast.parse(code, filename=str(main_source))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Main_Frame")
    names = {"_safe_float", "_panel_data_from_factor_model", "_live_selection_panel_props"}
    selected = [n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names]
    if {n.name for n in selected} != names:
        raise AssertionError("Faltan métodos del adaptador de selección en main_frame.py")
    module = ast.Module(body=selected, type_ignores=[])
    ast.fix_missing_locations(module)
    namespace = {}
    exec(compile(module, str(main_source), "exec"), namespace)
    return type("MainFrameAdapterTest", (), {n: namespace[n] for n in names})


def main():
    parser = argparse.ArgumentParser(description="INT-01: sincronizacion panel de seleccion")
    parser.add_argument("--proyecto", default="projects/INT-01_03_reabierto.json")
    parser.add_argument("--main-frame", default="urban_interfaces/ui/main_frame.py")
    args = parser.parse_args()

    proyecto_path = resolver_ruta(args.proyecto)
    main_path = resolver_ruta(args.main_frame)
    if not proyecto_path.is_file():
        raise FileNotFoundError(f"Proyecto no encontrado: {proyecto_path}")
    if not main_path.is_file():
        raise FileNotFoundError(f"Main_Frame no encontrado: {main_path}")

    proyecto = json.loads(proyecto_path.read_text(encoding="utf-8-sig"))
    reglas = filtrar_reglas_como_main_frame(proyecto["rules"])
    factores, interfases = construir_registros(proyecto)
    motor = SimulationEngine(factores, interfases, reglas, seed=12345)

    Adaptador = adaptador_panel_sin_qt(main_path)
    adaptador = Adaptador()
    adaptador.view = type("Vista", (), {"factor_registry": factores})()

    total = 0
    for tick in range(12):
        if tick:
            motor.run_step_internal_only()
        if tick not in (0, 1, 10, 11):
            continue
        assert motor.iteracion == tick
        for factor in sorted(factores.all(), key=lambda f: f.factor_id):
            antiguo = {"id": factor.factor_id, "nombre_factor": "valor_desactualizado"}
            antiguo.update({k: float(factor.prev_props[k]) for k in PROPS})
            corregido = adaptador._live_selection_panel_props(antiguo)
            for key in PROPS:
                esperado = float(factor.props[key])
                actual = float(corregido[key])
                assert abs(actual - esperado) < 1e-9, (
                    f"T{tick} factor {factor.factor_id} {key}: "
                    f"panel={actual}, registro={esperado}"
                )
            assert corregido["nombre_factor"] == factor.nombre
            total += 1
            print(
                f"  T{tick:02d} F:{factor.factor_id} | "
                f"OR anterior={factor.prev_props['orden']:.3f} | "
                f"OR actual={factor.props['orden']:.3f} | "
                f"panel={corregido['orden']:.3f} APROBADO"
            )

    # No interferir con la ruta validada de selección de interfases.
    inter_signal = {"id": "I:1-2", "orden": 4.23}
    assert adaptador._live_selection_panel_props(inter_signal) == inter_signal
    assert adaptador._live_selection_panel_props({}) == {}
    assert adaptador._live_selection_panel_props({"id": 9999, "orden": 4.0}) == {"id": 9999, "orden": 4.0}
    print(f"\nRESULTADO INT-01 (panel sin Qt): APROBADO ({total} selecciones + 3 casos de seguridad)")
    print("NOTA: confirmar también en la GUI con una captura del tick 10.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)
