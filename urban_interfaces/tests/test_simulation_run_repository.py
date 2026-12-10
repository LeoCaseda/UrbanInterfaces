import json
import hashlib

import pytest

from urban_interfaces.persistence.simulation_run_repository import (
    SimulationRunRepository,
    SimulationRunRepositoryError,
)
from urban_interfaces.simulation.simulation_run_result import SimulationRunResult


def _state(tick, value=2.0):
    props = {
        "masa_critica": value,
        "orden": value + 0.1,
        "calidad": value + 0.2,
        "entropia": value + 0.3,
        "diversidad": value + 0.4,
    }
    return {
        "tick": tick,
        "factors": [{
            "factor_id": 1,
            "nombre": "Factor de prueba",
            "componente": "1 - TRAZADO",
            "tipo_factor": "Fisicos",
            "properties": props,
            "nia": sum(props.values()) / 5,
        }],
        "intersections": [],
    }


def _result():
    return SimulationRunResult(
        history=[_state(0), _state(1, 2.5)],
        metrics={"recorded_ticks": 1, "last_tick": 1},
        metadata={
            "run_id": "run-test-001",
            "run_name": "Prueba de persistencia",
            "model_version": "1.1",
            "scenario_snapshot": {"canvas_width": 100, "factors": [{"factor_id": 1}]},
            "rules_snapshot": {"rules": {"A|A": {"growth": 1.0}}},
            "scenario_fingerprint": hashlib.sha256(b"scenario").hexdigest(),
            "rules_fingerprint": hashlib.sha256(b"rules").hexdigest(),
            "seed": 123,
        },
    )


def test_save_and_load_run_file_roundtrip(tmp_path):
    repo = SimulationRunRepository()
    path = repo.save(tmp_path / "prueba", _result())

    assert path.name == "prueba.uirun.json"
    loaded = repo.load(path)
    assert loaded.metadata["run_id"] == "run-test-001"
    assert [state["tick"] for state in loaded.history] == [0, 1]
    assert loaded.history[1]["factors"][0]["properties"]["masa_critica"] == 2.5


def test_repository_rejects_tick_gaps(tmp_path):
    repo = SimulationRunRepository()
    result = _result()
    result.history[1]["tick"] = 2

    with pytest.raises(SimulationRunRepositoryError, match="salto"):
        repo.save(tmp_path / "invalido.uirun.json", result)


def test_repository_rejects_inconsistent_nia(tmp_path):
    repo = SimulationRunRepository()
    result = _result()
    result.history[0]["factors"][0]["nia"] = 7.0

    with pytest.raises(SimulationRunRepositoryError, match="NIA"):
        repo.save(tmp_path / "nia_invalido.uirun.json", result)


def test_repository_rejects_unknown_format_version(tmp_path):
    path = tmp_path / "futuro.uirun.json"
    payload = {
        "format": SimulationRunRepository.FORMAT_NAME,
        "format_version": 999,
        "metadata": {},
        "metrics": {},
        "history": [],
    }
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(SimulationRunRepositoryError, match="versión"):
        SimulationRunRepository().load(path)
