import pytest

from urban_interfaces.application.services.scenario_comparison_service import (
    ScenarioComparisonError,
    ScenarioComparisonService,
)
from urban_interfaces.simulation.simulation_run_result import SimulationRunResult


def _props(value):
    return {
        "masa_critica": value,
        "orden": value + 0.1,
        "calidad": value + 0.2,
        "entropia": value + 0.3,
        "diversidad": value + 0.4,
    }


def _factor(factor_id, value, component="1 - TRAZADO", kind="Fisicos", name=None):
    props = _props(value)
    return {
        "factor_id": factor_id,
        "nombre": name or f"Factor {factor_id}",
        "componente": component,
        "tipo_factor": kind,
        "properties": props,
        "nia": sum(props.values()) / 5,
    }


def _intersection(parent_ids, value):
    props = _props(value)
    return {
        "intersection_id": "I:" + "-".join(map(str, sorted(parent_ids))),
        "parent_ids": list(parent_ids),
        "properties": props,
        "nia": sum(props.values()) / 5,
    }


def _run(name, scenario, rules, ticks, value_offset=0.0, seed=77, include_extra=False):
    service = ScenarioComparisonService()
    history = []
    for tick in range(ticks + 1):
        factors = [_factor(1, 2.0 + tick * 0.1 + value_offset)]
        intersections = []
        if include_extra:
            factors.append(_factor(2, 3.0 + tick * 0.1, "2 - PARCELARIO"))
            intersections.append(_intersection([1, 2], 2.5 + tick * 0.1))
        history.append({"tick": tick, "factors": factors, "intersections": intersections})
    return SimulationRunResult(
        history=history,
        metrics={"last_tick": ticks},
        metadata={
            "run_id": name,
            "run_name": name,
            "project_name": "Proyecto de prueba",
            "model_version": "1.1",
            "seed": seed,
            "scenario_snapshot": scenario,
            "rules_snapshot": rules,
            "scenario_fingerprint": service.scenario_fingerprint(scenario),
            "rules_fingerprint": service.fingerprint(rules),
        },
    )


def test_same_rules_mode_aligns_different_tick_counts_and_preserves_full_series():
    service = ScenarioComparisonService()
    run_a = _run("A", {"initial": 1}, {"rules": "same"}, 2, value_offset=0.0, include_extra=True)
    run_b = _run("B", {"initial": 2}, {"rules": "same"}, 4, value_offset=0.5, include_extra=False)

    result = service.compare(run_a, run_b)

    assert result["mode"] == "same_rules"
    assert result["common_last_tick"] == 2
    assert result["common_iterations"] == 2
    assert result["common_state_count"] == 3
    assert result["run_a"]["iterations"] == 2
    assert result["run_a"]["state_count"] == 3
    assert result["run_a_metadata"]["scenario_snapshot"] == {"initial": 1}
    assert len(result["comparable_elements"]) == 1
    element = result["comparable_elements"][0]
    assert len(element["common_series_a"]["masa_critica"]) == 3
    assert len(element["common_series_b"]["masa_critica"]) == 3
    assert len(element["series_a"]["masa_critica"]) == 3
    assert len(element["series_b"]["masa_critica"]) == 5
    assert result["only_a"]
    assert len(result["only_a"][0]["series_a"]["nia"]) == 3
    assert not result["only_b"]


def test_same_scenario_mode_allows_different_rules():
    service = ScenarioComparisonService()
    scenario = {"geometry": [1, 2], "initial_values": [3, 4]}
    run_a = _run("A", scenario, {"rules": "one"}, 3, seed=123)
    run_b = _run("B", scenario, {"rules": "two"}, 3, value_offset=0.4, seed=123)

    result = service.compare(run_a, run_b)

    assert result["mode"] == "same_scenario"
    assert result["seed_equal"] is True
    summary = service.summary_for(result["comparable_elements"][0], "masa_critica", 3)
    assert summary["difference_final_b_minus_a"] == pytest.approx(0.4)


def test_rejects_both_scenario_and_rules_changed():
    service = ScenarioComparisonService()
    run_a = _run("A", {"scenario": "one"}, {"rules": "one"}, 2)
    run_b = _run("B", {"scenario": "two"}, {"rules": "two"}, 2)

    with pytest.raises(ScenarioComparisonError, match="cambiaron tanto"):
        service.compare(run_a, run_b)


def test_rejects_model_version_mismatch():
    service = ScenarioComparisonService()
    run_a = _run("A", {"scenario": 1}, {"rules": 1}, 2)
    run_b = _run("B", {"scenario": 2}, {"rules": 1}, 2)
    run_b.metadata["model_version"] = "2.0"

    with pytest.raises(ScenarioComparisonError, match="versiones incompatibles"):
        service.compare(run_a, run_b)


def test_rejects_history_with_tick_gap():
    service = ScenarioComparisonService()
    run_a = _run("A", {"scenario": 1}, {"rules": 1}, 2)
    run_b = _run("B", {"scenario": 2}, {"rules": 1}, 2)
    run_b.history[1]["tick"] = 3

    with pytest.raises(ScenarioComparisonError, match="secuencia completa"):
        service.compare(run_a, run_b)


def test_different_seeds_are_reported_as_warning_but_do_not_block_comparison():
    service = ScenarioComparisonService()
    run_a = _run("A", {"scenario": 1}, {"rules": 1}, 1, seed=1)
    run_b = _run("B", {"scenario": 2}, {"rules": 1}, 1, seed=2)

    result = service.compare(run_a, run_b)

    assert result["seed_equal"] is False
    assert any("semillas aleatorias son diferentes" in warning for warning in result["warnings"])


def test_element_missing_during_common_horizon_is_reported_not_filled_with_zero():
    service = ScenarioComparisonService()
    run_a = _run("A", {"scenario": 1}, {"rules": 1}, 2, include_extra=True)
    run_b = _run("B", {"scenario": 2}, {"rules": 1}, 2, include_extra=True)
    # La interfase I:1-2 deja de estar presente en B durante el horizonte común.
    run_b.history[1]["intersections"] = []

    result = service.compare(run_a, run_b)

    assert not any(item["kind"] == "intersection" for item in result["comparable_elements"])
    assert any(item["key"] == "I:1-2" for item in result["incomplete_elements"])
    assert result["incomplete_elements"][0]["missing_ticks_b"] == [1]
    assert result["incomplete_elements"][0]["series_b"]["nia"][1] is None
    assert result["incomplete_elements"][0]["series_b"]["nia"][0] is not None


def test_element_missing_after_common_horizon_remains_visible_as_gap_in_full_history():
    service = ScenarioComparisonService()
    run_a = _run("A", {"scenario": 1}, {"rules": 1}, 2, include_extra=True)
    run_b = _run("B", {"scenario": 2}, {"rules": 1}, 4, include_extra=True)
    # El horizonte común termina en tick 2; la interfase desaparece en B en tick 4.
    run_b.history[4]["intersections"] = []

    result = service.compare(run_a, run_b)
    intersection = next(
        item for item in result["comparable_elements"] if item["kind"] == "intersection"
    )

    assert intersection["common_series_b"]["nia"][-1] is not None
    assert intersection["series_b"]["nia"][4] is None


def test_factor_name_change_does_not_invalidate_same_scenario_and_is_reported_descriptively():
    service = ScenarioComparisonService()
    scenario_a = {
        "geometry": [1, 2],
        "factors": [{"factor_id": 1, "nombre": "Nombre A", "componente": "1 - TRAZADO", "tipo_factor": "Fisicos"}],
    }
    scenario_b = {
        "geometry": [1, 2],
        "factors": [{"factor_id": 1, "nombre": "Nombre B", "componente": "1 - TRAZADO", "tipo_factor": "Fisicos"}],
    }
    run_a = _run("A", scenario_a, {"rules": "one"}, 1)
    run_b = _run("B", scenario_b, {"rules": "two"}, 1)
    # Mantener la misma identidad del factor y diferenciar solamente su nombre.
    run_a.history[0]["factors"][0]["nombre"] = "Nombre A"
    run_b.history[0]["factors"][0]["nombre"] = "Nombre B"

    result = service.compare(run_a, run_b)

    assert result["mode"] == "same_scenario"
    assert result["comparable_elements"][0]["label"] == "Factor 1 · Nombre A ↔ Nombre B"


def test_rejects_record_when_stored_fingerprint_does_not_match_configuration():
    service = ScenarioComparisonService()
    run_a = _run("A", {"scenario": 1}, {"rules": 1}, 1)
    run_b = _run("B", {"scenario": 2}, {"rules": 1}, 1)
    run_b.metadata["rules_fingerprint"] = "0" * 64

    with pytest.raises(ScenarioComparisonError, match="no coincide"):
        service.compare(run_a, run_b)


def test_scenario_fingerprint_ignores_visual_style_but_keeps_geometry_and_edge_values():
    service = ScenarioComparisonService()
    base = {
        "canvas_width": 100,
        "items": [{
            "id": 1,
            "shape_type": "Polyline",
            "closed": True,
            "points": [[0, 0], [10, 10]],
            "item_pos": [0, 0],
            "edge_values": [0.0, 2.0],
            "pen_color": "#00cde8",
            "pen_width": 3.0,
            "handle_pens": [{"color": "#00cde8", "width": 3.0}],
        }],
        "factors": [],
    }
    visual_variant = {**base, "items": [{**base["items"][0], "pen_color": "#dc2626", "pen_width": 8.0}]}
    edge_variant = {**base, "items": [{**base["items"][0], "edge_values": [0.0, 4.0]}]}

    assert service.scenario_fingerprint(base) == service.scenario_fingerprint(visual_variant)
    assert service.scenario_fingerprint(base) != service.scenario_fingerprint(edge_variant)
