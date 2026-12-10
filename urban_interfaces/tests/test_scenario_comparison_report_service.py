import csv
import json

from urban_interfaces.application.services.scenario_comparison_report_service import (
    ScenarioComparisonReportService,
)
from urban_interfaces.application.services.scenario_comparison_service import ScenarioComparisonService
from urban_interfaces.simulation.simulation_run_result import SimulationRunResult


def _properties(value):
    return {
        "masa_critica": value,
        "orden": value + 0.1,
        "calidad": value + 0.2,
        "entropia": value + 0.3,
        "diversidad": value + 0.4,
    }


def _factor(tick, offset=0.0):
    props = _properties(2.0 + tick * 0.2 + offset)
    return {
        "factor_id": 1,
        "nombre": "Factor de prueba",
        "componente": "1 - TRAZADO",
        "tipo_factor": "Fisicos",
        "properties": props,
        "nia": sum(props.values()) / 5,
    }


def _run(name, scenario, rules, offset=0.0, ticks=3, seed=55):
    service = ScenarioComparisonService()
    history = []
    for tick in range(ticks + 1):
        history.append({"tick": tick, "factors": [_factor(tick, offset)], "intersections": []})
    return SimulationRunResult(
        history=history,
        metrics={"last_tick": ticks},
        metadata={
            "run_id": name,
            "run_name": name,
            "project_name": "Proyecto de prueba",
            "started_at": "2026-12-08T12:00:00+00:00",
            "model_version": "1.1",
            "seed": seed,
            "scenario_snapshot": scenario,
            "rules_snapshot": rules,
            "scenario_fingerprint": service.scenario_fingerprint(scenario),
            "rules_fingerprint": service.fingerprint(rules),
            "engine_config": {"seed": seed},
        },
    )


def test_export_creates_pdf_csv_and_json_from_existing_comparison(tmp_path):
    service = ScenarioComparisonService()
    run_a = _run("run-a", {"initial": 1}, {"rules": "same"}, offset=0.0, ticks=3)
    run_b = _run("run-b", {"initial": 2}, {"rules": "same"}, offset=0.4, ticks=5)
    comparison = service.compare(run_a, run_b)

    outputs = ScenarioComparisonReportService().export(
        comparison,
        tmp_path / "informe.pdf",
        selected_element=comparison["comparable_elements"][0],
    )

    assert all(path.is_file() and path.stat().st_size > 100 for path in outputs.values())
    assert outputs["pdf"].read_bytes().startswith(b"%PDF-")

    with outputs["csv"].open("r", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter=";"))
    # 1 elemento x (4 estados de A + 6 estados de B).
    assert len(rows) == 10
    assert rows[0]["tick"] == "0"
    assert rows[0]["dentro_horizonte_comun"] == "sí"
    assert rows[-1]["tick"] == "5"
    assert rows[-1]["dentro_horizonte_comun"] == "no"
    assert rows[0]["nia"] != ""

    payload = json.loads(outputs["json"].read_text(encoding="utf-8"))
    assert payload["methodology"]["common_horizon"] == {
        "first_tick": 0,
        "last_tick": 3,
        "iterations_after_initial_state": 3,
        "recorded_states_inclusive": 4,
    }
    assert payload["runs"]["A"]["metadata"]["scenario_snapshot"] == {"initial": 1}
    assert payload["counts"]["comparable"] == 1
    assert payload["selected_element"]["key"] == "F:1"


def test_output_paths_keep_multi_dot_basename(tmp_path):
    paths = ScenarioComparisonReportService.output_paths(tmp_path / "informe.v2.pdf")
    assert paths["pdf"].name == "informe.v2.pdf"
    assert paths["csv"].name == "informe.v2.csv"
    assert paths["json"].name == "informe.v2.json"


def test_csv_keeps_incomplete_and_exclusive_series_with_status(tmp_path):
    service = ScenarioComparisonService()
    run_a = _run("run-a", {"initial": 1}, {"rules": "same"}, ticks=3)
    run_b = _run("run-b", {"initial": 2}, {"rules": "same"}, ticks=3)

    # El factor 2 existe únicamente en A durante toda la corrida.
    for tick, state in enumerate(run_a.history):
        props = _properties(4.0 + tick * 0.1)
        state["factors"].append({
            "factor_id": 2,
            "nombre": "Factor exclusivo",
            "componente": "2 - PARCELARIO",
            "tipo_factor": "Fisicos",
            "properties": props,
            "nia": sum(props.values()) / 5,
        })

    # El factor 1 desaparece en B en el tick 1: no se completa con cero.
    run_b.history[1]["factors"] = []
    comparison = service.compare(run_a, run_b)
    assert len(comparison["incomplete_elements"]) == 1
    assert len(comparison["only_a"]) == 1

    outputs = ScenarioComparisonReportService().export(
        comparison, tmp_path / "incompletos.pdf"
    )
    with outputs["csv"].open("r", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter=";"))

    statuses = {row["estado_correspondencia"] for row in rows}
    assert statuses == {"incomplete", "exclusive_A"}
    missing_b_tick = next(
        row for row in rows
        if row["estado_correspondencia"] == "incomplete"
        and row["ejecucion"] == "B"
        and row["tick"] == "1"
    )
    assert missing_b_tick["nia"] == ""
