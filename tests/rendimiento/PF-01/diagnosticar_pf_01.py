"""PF-01 · Diagnóstico no invasivo de carga y visualización de Main_Frame.

Ejecutar desde la RAÍZ de nuevaversion-proyecto, con Windows y el entorno del proyecto:
    python tests/rendimiento/PF-01/diagnosticar_pf_01.py

NO edita el proyecto, NO cambia QTimer.start(100), NO modifica las fuentes.
Instrumenta los métodos en memoria durante esta ejecución y produce un JSON.
El informe es diagnóstico, no certifica PF-01 ni PF-02.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
from functools import wraps
from hashlib import sha256
import json
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time
import traceback

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from PyQt5.QtCore import QObject, QEvent, QTimer, QT_VERSION_STR, PYQT_VERSION_STR
from PyQt5.QtWidgets import QApplication

import urban_interfaces.ui.main_frame as main_module

# Como en ejecutar_pf_01_gui.py, desactivar SOLO el ofrecimiento del recorrido.
main_module.offer_tour_once = lambda *args, **kwargs: None


def _sha(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def _commit():
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True,
            stderr=subprocess.DEVNULL, timeout=5,
        ).strip()
    except Exception:
        return None


def _percentil(vals, p):
    if not vals:
        return None
    ordered = sorted(vals)
    ix = min(len(ordered)-1, max(0, int((len(ordered)-1)*p + 0.5)))
    return round(ordered[ix], 3)


class Profiler:
    def __init__(self):
        self.phase = "preparacion"
        self.records = defaultdict(lambda: defaultdict(list))
        self.call_trace = []
        self.active = []
        self.originals = []

    def wrap(self, cls, name, label):
        original = getattr(cls, name, None)
        if not callable(original):
            print(f"ADVERTENCIA: No se encontró {cls.__name__}.{name}; se omite.")
            return

        @wraps(original)
        def wrapped(obj, *args, **kwargs):
            parent = self.active[-1] if self.active else None
            phase = self.phase
            start = time.perf_counter()
            self.active.append(label)
            try:
                return original(obj, *args, **kwargs)
            finally:
                ms = (time.perf_counter()-start)*1000
                self.active.pop()
                self.records[phase][label].append(ms)
                if phase in ("carga", "postcarga"):
                    detail = {"fase": phase, "metodo": label,
                              "duracion_ms": round(ms, 3), "dentro_de": parent}
                    if name == "refresh_intersections":
                        detail["immediate"] = kwargs.get("immediate", args[0] if args else False)
                        detail["reason"] = kwargs.get("reason", "")
                    self.call_trace.append(detail)

        setattr(cls, name, wrapped)
        self.originals.append((cls, name, original))

    def restore(self):
        for cls, name, original in reversed(self.originals):
            setattr(cls, name, original)
        self.originals.clear()

    def summarize(self):
        out = {}
        for phase, methods in self.records.items():
            out[phase] = {}
            for name, samples in sorted(methods.items()):
                out[phase][name] = {
                    "llamadas": len(samples),
                    "total_ms": round(sum(samples), 3),
                    "promedio_ms": round(statistics.mean(samples), 3),
                    "maximo_ms": round(max(samples), 3),
                    "p95_ms": _percentil(samples, .95),
                }
        return out


def patch_profiler(probe):
    drawing = main_module.DrawingView
    service = drawing.__init__.__globals__.get("IntersectionService")
    # Si __init__ está decorado por otra librería, usar la importación absoluta.
    if service is None:
        from urban_interfaces.application.services.intersection_service import IntersectionService
        service = IntersectionService
    repository = main_module.ProjectRepository
    motor = main_module.SimulationEngine
    chart = main_module.BarChart
    frame = main_module.Main_Frame

    for klass, name, label in (
        (repository, "load", "ProjectRepository.load"),
        (drawing, "load_scene_from_data", "DrawingView.load_scene_from_data"),
        (drawing, "load_background_image_from_path", "DrawingView.load_background_image_from_path"),
        (drawing, "refresh_intersections", "DrawingView.refresh_intersections"),
        (drawing, "_delayed_show_intersections", "DrawingView._delayed_show_intersections"),
        (service, "compute_exclusive_intersections", "IntersectionService.compute_exclusive_intersections"),
        (service, "_precompute_geoms", "IntersectionService._precompute_geoms"),
        (service, "_build_base_intersections", "IntersectionService._build_base_intersections"),
        (service, "_make_exclusive", "IntersectionService._make_exclusive"),
        (service, "_build_models", "IntersectionService._build_models"),
        (drawing, "_sync_factor_offset_masks_from_visible_intersections", "DrawingView._sync_factor_offset_masks_from_visible_intersections"),
        (drawing, "refresh_intersection_colors", "DrawingView.refresh_intersection_colors"),
        (motor, "run_step_internal_only", "SimulationEngine.run_step_internal_only"),
        (chart, "set_values", "BarChart.set_values"),
        (chart, "draw_bars", "BarChart.draw_bars"),
        (chart, "draw", "BarChart.draw"),
        (frame, "_fit_loaded_project_to_window", "Main_Frame._fit_loaded_project_to_window"),
        (frame, "_update_properties_panel", "Main_Frame._update_properties_panel"),
        (frame, "_tick_progress", "Main_Frame._tick_progress"),
    ):
        probe.wrap(klass, name, label)

    # Estas conexiones Qt deben haberse establecido DESPUÉS del parche.


class DiagnosticRunner(QObject):
    def __init__(self, app, args):
        super().__init__()
        self.app = app
        self.args = args
        self.frame = None
        self.probe = Profiler()
        self.timing = {}
        self.errors = []
        self.paint_count = defaultdict(int)
        self.tick_end_times = []
        self.tick_initial = None
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.on_timeout)
        self.project_hash_before = _sha(args.proyecto)
        self.finished = False

    def begin(self):
        try:
            project_data = json.loads(self.args.proyecto.read_text(encoding="utf-8"))
            if len(project_data.get("factors", [])) < 30:
                raise ValueError("El diagnóstico PF-01 requiere al menos 30 factores")
            patch_profiler(self.probe)
            self.probe.phase = "creacion"
            t0 = time.perf_counter()
            self.frame = main_module.Main_Frame(rules=project_data["rules"])
            self.timing["creacion_main_frame_ms"] = round((time.perf_counter()-t0)*1000, 3)
            self.frame.showMaximized()
            self.frame.lbl_ticks.installEventFilter(self)
            self.frame.view.viewport().installEventFilter(self)
            self.frame.timer.timeout.connect(self.after_tick)
            QTimer.singleShot(300, self.load)
        except Exception as exc:
            self.fail(exc)

    def load(self):
        try:
            print("\n=== DIAGNÓSTICO DE CARGA (mismo escenario PF-01) ===", flush=True)
            self.probe.phase = "carga"
            t0 = time.perf_counter()
            ok = self.frame._load_project_from_path(str(self.args.proyecto), show_success=False)
            self.timing["carga_sincrona_ms"] = round((time.perf_counter()-t0)*1000, 3)
            if not ok:
                raise RuntimeError("Main_Frame._load_project_from_path devolvió False")
            self.timing["factores_cargados"] = len(self.frame.view.factor_registry.all())
            self.timing["interfases_cargadas"] = len(self.frame.view.intersection_registry.all())
            if self.timing["factores_cargados"] < 30:
                raise RuntimeError("No se cargaron los 30 factores")
            print(f"Carga síncrona: {self.timing['carga_sincrona_ms']/1000:.3f} s; "
                  f"factores={self.timing['factores_cargados']}, "
                  f"interfases={self.timing['interfases_cargadas']}", flush=True)
            self.probe.phase = "postcarga"
            self.timing["postcarga_comienzo_perf"] = time.perf_counter()
            QTimer.singleShot(500, self.after_load)
        except Exception as exc:
            self.fail(exc)

    def after_load(self):
        try:
            self.timing["postcarga_ventana_observada_ms"] = round(
                (time.perf_counter()-self.timing.pop("postcarga_comienzo_perf"))*1000, 3
            )
            if self.args.ticks == 0:
                self.save_and_quit()
                return
            model = self.frame.view.factor_registry.get(1)
            if model is None:
                raise RuntimeError("No se encontró el factor 1 para medir el gráfico")
            self.probe.phase = "pre_ticks"
            self.frame._update_properties_panel(self.frame._panel_data_from_factor_model(model))
            # Igual que PF-01: selección real para activar chart.draw en ticks.
            self.frame.simulation_engine.rng.seed(12345)
            self.frame.simulation_engine.seed = 12345
            self.probe.phase = "ticks"
            self.tick_initial = time.perf_counter()
            self.timing["intervalo_timer_nominal_ms"] = 100  # registrado luego desde QTimer real
            self.frame._start_demo()
            self.timing["intervalo_timer_nominal_ms"] = int(self.frame.timer.interval())
            self.timeout.start(self.args.timeout * 1000)
            print(f"=== DIAGNÓSTICO VISUAL ({self.args.ticks} ticks; QTimer={self.frame.timer.interval()} ms) ===", flush=True)
        except Exception as exc:
            self.fail(exc)

    def after_tick(self):
        if self.finished or self.probe.phase != "ticks":
            return
        current = int(self.frame.current_tick)
        self.tick_end_times.append(time.perf_counter())
        if current >= self.args.ticks:
            self.frame.timer.stop()
            self.probe.phase = "esperando_pintado_final"
            self.frame.lbl_ticks.update()
            QTimer.singleShot(1500, self.finish_if_needed)

    def eventFilter(self, obj, event):
        if self.frame is None or event.type() != QEvent.Paint:
            return False
        if obj is self.frame.lbl_ticks:
            self.paint_count[f"{self.probe.phase}.contador"] += 1
            if (self.probe.phase == "esperando_pintado_final"
                    and self.frame.lbl_ticks.text().strip() == f"Ticks: {self.args.ticks}"):
                QTimer.singleShot(0, self.finish_if_needed)
        elif obj is self.frame.view.viewport():
            self.paint_count[f"{self.probe.phase}.viewport"] += 1
        return False

    def finish_if_needed(self):
        if self.finished or self.probe.phase != "esperando_pintado_final":
            return
        self.timeout.stop()
        self.timing["ticks_integrados_ms"] = round((time.perf_counter()-self.tick_initial)*1000, 3)
        self.timing["ticks_realizados"] = int(self.frame.current_tick)
        intervals = [(b-a)*1000 for a, b in zip(self.tick_end_times, self.tick_end_times[1:])]
        self.timing["intervalos_entre_ticks_ms"] = {
            "muestras": len(intervals),
            "promedio_ms": round(statistics.mean(intervals), 3) if intervals else None,
            "minimo_ms": round(min(intervals), 3) if intervals else None,
            "maximo_ms": round(max(intervals), 3) if intervals else None,
            "p95_ms": _percentil(intervals, .95),
        }
        self.save_and_quit()

    def on_timeout(self):
        self.fail(TimeoutError(f"No completó {self.args.ticks} ticks dentro de {self.args.timeout} s"))

    def fail(self, exc):
        message = f"{type(exc).__name__}: {exc}"
        self.errors.append(message)
        print("ERROR DIAGNÓSTICO:", message, flush=True)
        traceback.print_exc()
        self.save_and_quit()

    def save_and_quit(self):
        if self.finished:
            return
        self.finished = True
        self.timeout.stop()
        self.probe.phase = "finalizado"
        self.probe.restore()
        args = self.args
        output = args.salida
        output.parent.mkdir(parents=True, exist_ok=True)
        digest_after = _sha(args.proyecto)
        methods = self.probe.summarize()
        load_calls = [v for v in self.probe.call_trace
                      if v["fase"] == "carga" and v["metodo"] == "DrawingView.refresh_intersections"]
        total_ticks = self.timing.get("ticks_integrados_ms")
        result = {
            "prueba": "PF-01-DIAGNOSTICO",
            "fecha_utc": datetime.now(timezone.utc).isoformat(),
            "estado": "COMPLETO" if not self.errors and (
                args.ticks == 0 or self.timing.get("ticks_realizados") == args.ticks) else "INCOMPLETO",
            "nota": "DIAGNOSTICO, NO APRUEBA PF-01 NI PF-02. Los tiempos de métodos son inclusivos; NO sumarlos por anidamiento.",
            "proyecto": str(args.proyecto),
            "sha256_proyecto_antes": self.project_hash_before,
            "sha256_proyecto_despues": digest_after,
            "proyecto_intacto": digest_after == self.project_hash_before,
            "commit": _commit(),
            "sha256_main_frame": _sha(main_module.__file__),
            "sha256_simulation_engine": _sha(
                REPO_ROOT / "urban_interfaces" / "simulation" / "simulation_engine.py"
            ) if (REPO_ROOT / "urban_interfaces" / "simulation" / "simulation_engine.py").is_file() else None,
            "entorno": {"os": platform.platform(), "python": sys.version.split()[0],
                         "pyqt": PYQT_VERSION_STR, "qt": QT_VERSION_STR},
            "parametros": {"ticks_diagnostico": args.ticks, "sin_modificar_qtimer": True,
                           "semilla": 12345, "escenario": "PF-01 (30 factores)"},
            "tiempos_generales": self.timing,
            "estadisticas_metodos": methods,
            "refresh_intersections_durante_carga": load_calls,
            "dos_o_mas_refrescos_de_interfases_en_carga": len(load_calls) >= 2,
            "eventos_paint_qt": dict(self.paint_count),
            "traza_carga": self.probe.call_trace,
            "error": self.errors,
        }
        output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print("\n=== RESULTADOS DIAGNÓSTICO ===", flush=True)
        print("  Proyecto intacto:", "SI" if result["proyecto_intacto"] else "NO", flush=True)
        print("  Carga síncrona (s):", round(self.timing.get("carga_sincrona_ms", 0)/1000, 3), flush=True)
        print("  Refrescos de interfases durante carga:", len(load_calls), flush=True)
        for call in load_calls:
            print("   ", call["reason"], f"{call['duracion_ms']/1000:.3f} s", flush=True)
        if total_ticks is not None:
            print("  Tiempo de ticks (s):", round(total_ticks/1000, 3), flush=True)
            print("  Ticks realizados:", self.timing.get("ticks_realizados"), flush=True)
        for name in ("IntersectionService._build_base_intersections", "BarChart.draw", "BarChart.draw_bars",
                     "DrawingView.refresh_intersection_colors", "SimulationEngine.run_step_internal_only"):
            for phase in ("carga", "ticks"):
                metric = methods.get(phase, {}).get(name)
                if metric:
                    print(f"  {phase} | {name}: {metric['total_ms']:.2f} ms "
                          f"({metric['llamadas']} llamadas)", flush=True)
        print("  Estado:", result["estado"], flush=True)
        print("  JSON:", output, flush=True)
        if self.frame is not None:
            self.frame.close()
        QTimer.singleShot(100, self.app.quit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proyecto", type=Path, default=Path("projects/PF-01_00_escenario_30_factores.json"))
    parser.add_argument("--salida", type=Path, default=Path("tests/rendimiento/PF-01/resultados/PF-01_diagnostico.json"))
    parser.add_argument("--ticks", type=int, default=25, help="Ticks de diagnóstico (predeterminado: 25)")
    parser.add_argument("--timeout", type=int, default=60, help="Tiempo máximo esperado para los ticks en segundos")
    args = parser.parse_args()
    if args.ticks < 0 or args.ticks > 100:
        parser.error("--ticks debe estar entre 0 y 100")
    if not args.proyecto.is_file():
        parser.error(f"No se encontró {args.proyecto}")
    args.proyecto = args.proyecto.resolve()
    args.salida = args.salida.resolve()
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    runner = DiagnosticRunner(app, args)
    QTimer.singleShot(0, runner.begin)
    app.exec_()
    return 0 if not runner.errors and runner.finished and (
        args.ticks == 0 or runner.timing.get("ticks_realizados") == args.ticks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
