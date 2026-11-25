"""PF-02: latencia de actualización visual por tick en Main_Frame (sin parchear la app).

Ejecución: python tests/rendimiento/PF-02/ejecutar_pf_02_gui.py

El test se ejecuta con GUI Windows visible. Por defecto realiza 3 corridas de
100 ticks, una preparación de 5 ticks fuera de medida y registra por tick:
 * instante de finalización del motor;
 * finalización del draw sincrónico del gráfico y de actualización de colores;
 * QEvent.Paint REAL en gráfico, viewport y contador de ticks;
 * instante posterior al evento Paint (QTimer.singleShot(0,...)), evitando tomar
   el inicio de QEvent.Paint como una confirmación de pintado concluido.

NO fuerza nuevos paint/update/repaint de las vistas: únicamente observa los
solicitados por la aplicación. Cada muestra tiene que confirmar repaint de
viewport Y gráfico dentro de 1 s desde el final de cálculo. Los eventos Qt
se asocian al tick lógico actual, no a un hash de píxeles físicos (limitación
inherente a QWidget/QGraphicsView). Los eventos pendientes y coalescidos
quedan reflejados como muestras faltantes, nunca aprobadas artificialmente.

Requiere versión OPT-04 de Main_Frame y el escenario PF-01 sin modificar.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import platform
from pathlib import Path
import statistics
import subprocess
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from PyQt5.QtCore import QObject, QEvent, QTimer, Qt, QT_VERSION_STR, PYQT_VERSION_STR
from PyQt5.QtWidgets import QApplication
import urban_interfaces.ui.main_frame as main_module

# Deshabilitar únicamente el mensaje de recorrido guiado en este proceso de prueba.
main_module.offer_tour_once = lambda *args, **kwargs: None

SHA_ESCENARIO = "e0a09a0aaffce4472f526740cbdbb625bf756072232e01ecf6bce4c1245944cc"
SHA_MAIN_OPT04 = "5f80d7d7be8a110a0e4ee428bd4e91fca130f216cfd942ace4cccaf53e34ae40"
SHA_ENGINE = "ac64d21727b1b907972cd6d8199d2f58daa65073e2f050ae52ad5e3b40e341f7"


def sha(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def git_commit():
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                       text=True, timeout=4,
                                       stderr=subprocess.DEVNULL).strip()
    except Exception:
        return None


def percentile(values, pct):
    if not values:
        return None
    vals = sorted(values)
    pos = (len(vals) - 1) * pct / 100.0
    low = int(pos)
    high = min(low + 1, len(vals) - 1)
    return vals[low] + (vals[high] - vals[low]) * (pos - low)


def stats(values):
    if not values:
        return {"n": 0, "promedio_ms": None, "mediana_ms": None,
                "p95_ms": None, "maximo_ms": None}
    return {"n": len(values), "promedio_ms": round(statistics.mean(values), 3),
            "mediana_ms": round(statistics.median(values), 3),
            "p95_ms": round(percentile(values, 95), 3),
            "maximo_ms": round(max(values), 3)}


def ms(ns, base_ns):
    return round((ns - base_ns) / 1_000_000.0, 4) if ns is not None else None


class PF02Runner(QObject):
    def __init__(self, app, project, output, repetitions, warmup, timeout):
        super().__init__()
        self.app = app
        self.project = project
        self.output = output
        self.repetitions = repetitions
        self.warmup = warmup
        self.timeout = timeout
        self.frame = None
        self.viewport = None
        self.chart_widget = None
        self.counter_widget = None
        self._drawing_tick = None
        self.phase = "initial"
        self.run_index = 0
        self.t0 = 0
        self.samples = {}
        self.runs = []
        self.failed = None
        self.seen_pending = set()
        self.watchdog = QTimer(self)
        self.watchdog.setSingleShot(True)
        self.watchdog.timeout.connect(self.on_timeout)
        self.output.parent.mkdir(parents=True, exist_ok=True)

    def begin(self):
        try:
            if sha(self.project) != SHA_ESCENARIO:
                raise ValueError("El escenario PF-01 cambió: SHA256 distinto; no alterar la línea base")
            src_main = Path(main_module.__file__).resolve()
            if sha(src_main) != SHA_MAIN_OPT04:
                raise ValueError("Main_Frame no coincide con OPT-04 aprobado. Comparar versión antes de medir.")
            src_engine = ROOT / "urban_interfaces" / "simulation" / "simulation_engine.py"
            if not src_engine.is_file() or sha(src_engine) != SHA_ENGINE:
                raise ValueError("SimulationEngine no coincide con el motor validado de PF-01")
            project_data = json.loads(self.project.read_text(encoding="utf-8"))
            if len(project_data.get("factors", [])) != 30:
                raise ValueError("El escenario debe contener 30 factores")
            self.frame = main_module.Main_Frame(rules=project_data["rules"])
            self.frame.showMaximized()
            self.viewport = self.frame.view.viewport()
            self.chart_widget = self.frame.chart
            self.counter_widget = self.frame.lbl_ticks
            self.viewport.installEventFilter(self)
            self.chart_widget.installEventFilter(self)
            self.counter_widget.installEventFilter(self)
            self.frame.timer.timeout.connect(self.after_tick)
            QTimer.singleShot(250, self.load)
        except Exception as exc:
            self.fail(exc)

    def load(self):
        try:
            if not self.frame._load_project_from_path(str(self.project), show_success=False):
                raise RuntimeError("No se pudo cargar el proyecto PF-01")
            n = len(self.frame.view.factor_registry.all())
            ni = len(self.frame.view.intersection_registry.all())
            if n != 30 or ni != 40:
                raise RuntimeError(f"Escenario incompleto: factores={n}, interfases={ni}")
            fac = self.frame.view.factor_registry.get(1)
            self.frame._update_properties_panel(self.frame._panel_data_from_factor_model(fac))
            self.frame.simulation_engine.rng.seed(12345)
            self.frame.simulation_engine.seed = 12345
            self.phase = "warmup"
            for _ in range(self.warmup):
                self.frame._tick_progress()
            self.frame._reset_demo()
            if self.frame.current_tick != 0:
                raise RuntimeError("El calentamiento no restableció tick 0")
            # Instrumentar una única vez los métodos visuales; sin modificar su salida.
            original_draw = self.frame.chart.draw
            def timed_draw(*args, **kwargs):
                tick = int(self.frame.current_tick)
                rec = self.samples.get(tick) if self.phase == "running" else None
                if rec is not None:
                    self._drawing_tick = tick
                try:
                    return original_draw(*args, **kwargs)
                finally:
                    if rec is not None:
                        rec["fin_draw_ns"] = time.perf_counter_ns()
                    self._drawing_tick = None
            self.frame.chart.draw = timed_draw

            original_refresh = self.frame.view.refresh_intersection_colors
            def timed_refresh(*args, **kwargs):
                result = original_refresh(*args, **kwargs)
                if self.phase == "running":
                    tick = int(self.frame.current_tick)
                    rec = self.samples.get(tick)
                    if rec is not None:
                        rec["fin_colores_ns"] = time.perf_counter_ns()
                return result
            self.frame.view.refresh_intersection_colors = timed_refresh
            print(f"PF-02: escenario cargado: {n} factores, {ni} interfases; calentamiento={self.warmup} ticks.")
            QTimer.singleShot(300, self.start_run)
        except Exception as exc:
            self.fail(exc)

    def instrument_engine(self):
        eng = self.frame.simulation_engine
        eng.rng.seed(12345)
        eng.seed = 12345
        original_step = eng.run_step_internal_only
        def measured_step(*args, **kwargs):
            result = original_step(*args, **kwargs)
            if self.phase == "running":
                tick = int(eng.iteracion)
                if tick not in range(1, 101):
                    raise RuntimeError(f"Iteración inesperada: {tick}")
                if tick in self.samples:
                    raise RuntimeError(f"Tick duplicado en el motor: {tick}")
                self.samples[tick] = {
                    "tick": tick,
                    "fin_motor_ns": time.perf_counter_ns(),
                    "fin_draw_ns": None,
                    "fin_colores_ns": None,
                    "fin_tick_ui_ns": None,
                    "paint_grafico_ns": None,
                    "paint_lienzo_ns": None,
                    "paint_contador_ns": None,
                    "eventos_paint_inicio": {},
                }
            return result
        eng.run_step_internal_only = measured_step

    def start_run(self):
        try:
            self.run_index += 1
            self.samples = {}
            self.seen_pending = set()
            self._drawing_tick = None
            if not self.frame.isVisible() or self.frame.current_tick != 0:
                raise RuntimeError("La ventana no está visible o no está en tick 0")
            if not self.chart_widget.isVisible() or not self.viewport.isVisible():
                raise RuntimeError("El gráfico o lienzo están ocultos")
            self.instrument_engine()
            self.phase = "running"
            self.t0 = time.perf_counter_ns()
            self.frame._start_demo()
            if self.frame.timer.interval() != 80 or self.frame.timer.timerType() != Qt.PreciseTimer:
                raise RuntimeError("PF-02 exige OPT-04: QTimer=80 ms, Qt.PreciseTimer")
            self.watchdog.start(int(self.timeout * 1000))
            print(f"Corrida PF-02 {self.run_index}/{self.repetitions}: 100 ticks, QTimer={self.frame.timer.interval()} ms")
        except Exception as exc:
            self.fail(exc)

    def after_tick(self):
        if self.phase != "running":
            return
        try:
            tick = int(self.frame.current_tick)
            record = self.samples.get(tick)
            if record is None:
                raise RuntimeError(f"Sin fin de cálculo para tick {tick}")
            if record["fin_tick_ui_ns"] is not None:
                raise RuntimeError(f"Tick GUI repetido: {tick}")
            record["fin_tick_ui_ns"] = time.perf_counter_ns()
            if tick == 100:
                self.frame.timer.stop()
                self.phase = "collecting"
                QTimer.singleShot(350, self.finish_run)
            elif tick > 100:
                raise RuntimeError(f"Se ejecutaron más de 100 ticks: {tick}")
        except Exception as exc:
            self.fail(exc)

    def eventFilter(self, obj, event):
        if self.phase not in ("running", "collecting") or self.frame is None:
            return False
        if event.type() != QEvent.Paint:
            return False
        if obj is self.chart_widget:
            kind = "grafico"
        elif obj is self.viewport:
            kind = "lienzo"
        elif obj is self.counter_widget:
            kind = "contador"
        else:
            return False
        tick = int(self.frame.current_tick)
        rec = self.samples.get(tick)
        if rec is None or time.perf_counter_ns() < rec["fin_motor_ns"]:
            return False
        # Evitar adjudicar al tick nuevo Paint anteriores que hayan quedado pendientes
        # mientras la GUI todavía no actualizó la superficie correspondiente.
        if kind == "lienzo" and rec["fin_colores_ns"] is None:
            return False
        if kind == "grafico" and rec["fin_draw_ns"] is None and self._drawing_tick != tick:
            return False
        if (tick, kind) in self.seen_pending or rec[f"paint_{kind}_ns"] is not None:
            return False
        self.seen_pending.add((tick, kind))
        rec["eventos_paint_inicio"][kind] = time.perf_counter_ns()
        # La notificación se ejecuta después de que Qt despache este QEvent.Paint.
        QTimer.singleShot(0, lambda t=tick, k=kind: self.confirm_paint(t, k))
        return False

    def confirm_paint(self, tick, kind):
        if self.phase not in ("running", "collecting"):
            return
        rec = self.samples.get(tick)
        if rec is None:
            return
        # Validamos que el método que solicitó el repaint realmente finalizó.
        if kind == "grafico" and rec["fin_draw_ns"] is None:
            return
        if kind == "lienzo" and rec["fin_colores_ns"] is None:
            return
        rec[f"paint_{kind}_ns"] = time.perf_counter_ns()

    def finish_run(self):
        try:
            self.watchdog.stop()
            self.phase = "between"
            if int(self.frame.current_tick) != 100 or int(self.frame.simulation_engine.iteracion) != 100:
                raise RuntimeError("La corrida no terminó en tick 100")
            rows = []
            for tick in range(1, 101):
                rec = self.samples.get(tick)
                if rec is None:
                    rows.append({"tick": tick, "error": "No se registró fin de cálculo", "cumple_1_s": False})
                    continue
                done = rec["fin_motor_ns"]
                lat_chart = ms(rec["paint_grafico_ns"], done)
                lat_view = ms(rec["paint_lienzo_ns"], done)
                lat_label = ms(rec["paint_contador_ns"], done)
                lat_max = max(lat_chart, lat_view) if lat_chart is not None and lat_view is not None else None
                passes = (lat_max is not None and 0 <= lat_chart <= 1000 and 0 <= lat_view <= 1000
                          and rec["fin_draw_ns"] is not None and rec["fin_colores_ns"] is not None)
                rows.append({
                    "tick": tick,
                    "t_fin_motor_ms": ms(done, self.t0),
                    "t_fin_draw_ms": ms(rec["fin_draw_ns"], self.t0),
                    "t_fin_colores_ms": ms(rec["fin_colores_ns"], self.t0),
                    "t_fin_gui_tick_ms": ms(rec["fin_tick_ui_ns"], self.t0),
                    "t_paint_grafico_confirmado_ms": ms(rec["paint_grafico_ns"], self.t0),
                    "t_paint_lienzo_confirmado_ms": ms(rec["paint_lienzo_ns"], self.t0),
                    "t_paint_contador_confirmado_ms": ms(rec["paint_contador_ns"], self.t0),
                    "latencia_grafico_ms": lat_chart,
                    "latencia_lienzo_ms": lat_view,
                    "latencia_contador_ms": lat_label,
                    "latencia_visual_maxima_ms": lat_max,
                    "cumple_1_s": passes,
                })
            complete = [r["latencia_visual_maxima_ms"] for r in rows if r.get("latencia_visual_maxima_ms") is not None]
            chart = [r["latencia_grafico_ms"] for r in rows if r.get("latencia_grafico_ms") is not None]
            view = [r["latencia_lienzo_ms"] for r in rows if r.get("latencia_lienzo_ms") is not None]
            count = [r["latencia_contador_ms"] for r in rows if r.get("latencia_contador_ms") is not None]
            approved = len(rows) == 100 and all(r.get("cumple_1_s") for r in rows)
            summary = {
                "corrida": self.run_index,
                "ticks_simulados": int(self.frame.current_tick),
                "intervalo_timer_ms": int(self.frame.timer.interval()),
                "muestras": len(rows),
                "muestras_completas_ambas_vistas": len(complete),
                "pintados_grafico": len(chart),
                "pintados_lienzo": len(view),
                "pintados_contador": len(count),
                "muestras_fuera_de_umbral_o_sin_paint": sum(not r.get("cumple_1_s", False) for r in rows),
                "latencia_visual_maxima_por_tick": stats(complete),
                "latencia_grafico": stats(chart),
                "latencia_lienzo": stats(view),
                "latencia_contador": stats(count),
                "estado": "APROBADO" if approved else "FALLIDO_O_INCOMPLETO",
                "observaciones": rows,
            }
            self.runs.append(summary)
            print(f"  Muestras completas={len(complete)}/100, faltantes/afectadas={summary['muestras_fuera_de_umbral_o_sin_paint']}; "
                  f"mediana={summary['latencia_visual_maxima_por_tick']['mediana_ms']} ms, "
                  f"P95={summary['latencia_visual_maxima_por_tick']['p95_ms']} ms, "
                  f"máximo={summary['latencia_visual_maxima_por_tick']['maximo_ms']} ms; "
                  f"{summary['estado']}")
            if self.run_index >= self.repetitions:
                self.save_and_quit()
            else:
                self.frame._reset_demo()
                if self.frame.current_tick != 0:
                    raise RuntimeError("El reset no volvió a tick 0")
                QTimer.singleShot(500, self.start_run)
        except Exception as exc:
            self.fail(exc)

    def on_timeout(self):
        self.fail(TimeoutError(f"Tiempo máximo superado. Corrida={self.run_index}; tick={getattr(self.frame, 'current_tick', '?')}"))

    def fail(self, exc):
        if self.failed is None:
            self.failed = f"{type(exc).__name__}: {exc}"
            print("ERROR PF-02:", self.failed)
            traceback.print_exc()
        self.save_and_quit()

    def save_and_quit(self):
        if self.phase == "done":
            return
        self.phase = "done"
        self.watchdog.stop()
        approved = self.failed is None and len(self.runs) == self.repetitions and all(
            run["estado"] == "APROBADO" for run in self.runs)
        result = {
            "prueba": "PF-02",
            "fecha_utc": datetime.now(timezone.utc).isoformat(),
            "estado": "APROBADO" if approved else "FALLIDO_O_INCOMPLETO",
            "criterio": "100 muestras consecutivas; cada tick: final de cálculo -> Paint Qt confirmado de lienzo Y gráfico NIA <=1000 ms",
            "metodo": "perf_counter_ns: fin de SimulationEngine.run_step_internal_only -> callback QTimer.singleShot(0) posterior a QEvent.Paint de viewport y BarChart. Se requiere ambos. El contador se registra aparte.",
            "limitaciones": "QEvent.Paint prueba procesamiento del repintado por Qt, no visualización fotométrica en el monitor. Se asocia el Paint al tick lógico activo; eventos coalescidos quedan sin muestra y no cuentan como aprobados.",
            "sin_modificar_productos": True,
            "sin_forzar_repintados": True,
            "escenario": str(self.project),
            "sha256_escenario": sha(self.project),
            "sha256_main_frame": sha(Path(main_module.__file__).resolve()),
            "sha256_simulation_engine": sha(ROOT / "urban_interfaces/simulation/simulation_engine.py"),
            "commit": git_commit(),
            "entorno": {"os": platform.platform(), "python": sys.version.split()[0],
                        "pyqt": PYQT_VERSION_STR, "qt": QT_VERSION_STR,
                        "cpu": platform.processor() or platform.machine()},
            "configuracion": {"factores": 30, "interfases": 40, "semilla": 12345,
                              "ticks": 100, "calentamiento": self.warmup,
                              "corridas_solicitadas": self.repetitions,
                              "intervalo_timer_ms": int(self.frame.timer.interval()) if self.frame else None,
                              "tipo_timer": "PreciseTimer" if self.frame and self.frame.timer.timerType() == Qt.PreciseTimer else "Otro"},
            "corridas": self.runs,
            "error": self.failed,
        }
        self.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print("RESULTADO PF-02:", result["estado"])
        print("JSON:", self.output)
        if self.frame is not None:
            try:
                self.frame.close()
            except RuntimeError:
                pass
        QTimer.singleShot(100, self.app.quit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proyecto", type=Path, default=ROOT / "projects/PF-01_00_escenario_30_factores.json")
    parser.add_argument("--salida", type=Path, default=ROOT / "tests/rendimiento/PF-02/resultados/PF-02_resultado_gui.json")
    parser.add_argument("--corridas", type=int, default=3)
    parser.add_argument("--calentamiento", type=int, default=5)
    parser.add_argument("--timeout", type=int, default=30, help="Tiempo máximo de cada corrida, segundos")
    args = parser.parse_args()
    if args.corridas < 1 or args.calentamiento < 0 or args.timeout < 12:
        parser.error("Parámetros fuera de rango: corridas>=1, calentamiento>=0, timeout>=12")
    if not args.proyecto.is_file():
        parser.error(f"No se encontró escenario {args.proyecto}")
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    runner = PF02Runner(app, args.proyecto.resolve(), args.salida.resolve(),
                        args.corridas, args.calentamiento, args.timeout)
    QTimer.singleShot(0, runner.begin)
    app.exec_()
    return 0 if runner.failed is None and len(runner.runs) == runner.repetitions and all(
        r["estado"] == "APROBADO" for r in runner.runs) else 1


if __name__ == "__main__":
    raise SystemExit(main())
