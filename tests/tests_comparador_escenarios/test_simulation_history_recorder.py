"""Pruebas del registro de estados de una ejecución de UrbanInterfaces."""
import unittest

from urban_interfaces.simulation.simulation_history_recorder import (
    SimulationHistoryRecorder,
)


class FakeRegistry:
    def __init__(self, models):
        self._models = list(models)

    def all(self):
        return list(self._models)


class FakeFactor:
    def __init__(self, factor_id, props, **kwargs):
        self.factor_id = factor_id
        self.props = dict(props)
        self.prev_props = dict(props)
        self.nombre = kwargs.get("nombre", f"Factor {factor_id}")
        self.tipo_factor = kwargs.get("tipo_factor", "Fisico")
        self.componente = kwargs.get("componente", "1 - TRAZADO")
        self.tipo_rol = kwargs.get("tipo_rol", "Gestor")
        self.permeabilidad = kwargs.get("permeabilidad", "Abierto")
        self.valoracion_social = kwargs.get("valoracion_social", "Media")
        self.coef_valoracion = 0.5
        self.coef_crecimiento = 1.0
        self.coef_mantenimiento = 1.0
        self.alive = True
        self.death_iter = None
        self.trends = [0, 0, 0, 0, 0]
        self.init_trends = [0, 0, 0, 0, 0]


class FakeIntersection:
    def __init__(self, intersection_id, parent_ids, props):
        self.intersection_id = intersection_id
        self.parent_ids = tuple(parent_ids)
        self.props = dict(props)
        self.prev_props = dict(props)
        self.order = len(parent_ids)
        self.exclusive = False
        self.area = 12.5
        self.coef_valoracion = 0.5
        self.iteration = 0
        self.trends = [0, 0, 0, 0, 0]

    def display_name(self, factor_registry):
        return "Interfase de prueba"


class SimulationHistoryRecorderTests(unittest.TestCase):
    def setUp(self):
        self.factor_a = FakeFactor(
            2,
            {
                "masa_critica": 2,
                "orden": 4,
                "calidad": 6,
                "entropia": 4,
                "diversidad": 4,
            },
        )
        self.factor_b = FakeFactor(
            1,
            {
                "masa_critica": 4,
                "orden": 4,
                "calidad": 4,
                "entropia": 4,
                "diversidad": 4,
            },
        )
        self.intersection = FakeIntersection(
            "I:1-2",
            [1, 2],
            {
                "masa_critica": 3,
                "orden": 5,
                "calidad": 4,
                "entropia": 2,
                "diversidad": 6,
            },
        )
        self.factors = FakeRegistry([self.factor_a, self.factor_b])
        self.intersections = FakeRegistry([self.intersection])

    def test_start_captures_tick_zero_and_all_models(self):
        recorder = SimulationHistoryRecorder()
        initial = recorder.start(self.factors, self.intersections)

        self.assertEqual(initial["tick"], 0)
        self.assertEqual([f["factor_id"] for f in initial["factors"]], [1, 2])
        self.assertEqual(len(initial["intersections"]), 1)
        self.assertEqual(initial["factors"][0]["nia"], 4.0)
        self.assertEqual(initial["intersections"][0]["nia"], 4.0)
        self.assertEqual(recorder.result.metrics["recorded_ticks"], 0)

    def test_tick_capture_is_a_deep_snapshot_and_uses_contiguous_ticks(self):
        recorder = SimulationHistoryRecorder()
        recorder.start(self.factors, self.intersections)

        self.factor_b.props["masa_critica"] = 6.0
        self.factor_b.props["orden"] = 5.0
        recorded = recorder.record_tick(1, self.factors, self.intersections)

        self.assertEqual(recorded["tick"], 1)
        self.assertEqual(recorder.history[0]["factors"][0]["properties"]["masa_critica"], 4.0)
        self.assertEqual(recorder.history[1]["factors"][0]["properties"]["masa_critica"], 6.0)
        self.assertEqual(recorder.result.metrics["recorded_ticks"], 1)

    def test_tick_cannot_be_recorded_before_initial_state(self):
        recorder = SimulationHistoryRecorder()
        with self.assertRaisesRegex(RuntimeError, "tick 0"):
            recorder.record_tick(1, self.factors, self.intersections)

    def test_duplicate_or_skipped_ticks_are_rejected(self):
        recorder = SimulationHistoryRecorder()
        recorder.start(self.factors, self.intersections)
        recorder.record_tick(1, self.factors, self.intersections)

        with self.assertRaisesRegex(ValueError, "se esperaba 2"):
            recorder.record_tick(1, self.factors, self.intersections)
        with self.assertRaisesRegex(ValueError, "se esperaba 2"):
            recorder.record_tick(3, self.factors, self.intersections)

    def test_invalid_property_is_not_replaced_with_zero(self):
        recorder = SimulationHistoryRecorder()
        self.factor_b.props.pop("entropia")
        with self.assertRaisesRegex(ValueError, "falta la propiedad 'entropia'"):
            recorder.start(self.factors, self.intersections)
        self.assertEqual(recorder.history, [])

    def test_finish_prevents_more_ticks_and_keeps_run_result(self):
        recorder = SimulationHistoryRecorder(metadata={"project_name": "prueba"})
        recorder.start(self.factors, self.intersections)
        recorder.record_tick(1, self.factors, self.intersections)
        result = recorder.finish("reset")

        self.assertEqual(result.metadata["status"], "reset")
        self.assertEqual(result.metrics["last_tick"], 1)
        self.assertEqual(len(result.history), 2)
        with self.assertRaisesRegex(RuntimeError, "finalizada"):
            recorder.record_tick(2, self.factors, self.intersections)


if __name__ == "__main__":
    unittest.main()
