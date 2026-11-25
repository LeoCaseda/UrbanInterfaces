"""PF-01: medición integrada real en Main_Frame, sin cambiar el código del producto.

Ejecutar DESDE la raíz del repositorio, usando el entorno gráfico Windows:
    python tests/rendimiento/PF-01/ejecutar_pf_01_gui.py

La ejecución es automática; la ventana debe permanecer VISIBLE, no minimizada.
Mide tiempo desde iniciar Main_Frame hasta la notificación Qt posterior al
pintado de 'Ticks: 100'. Matplotlib.draw() se ejecuta sincrónicamente dentro
_de_tick_progress; el último draw ya terminó al llegar a ese punto.

NO certifica PF-02: el umbral de visualización se evalúa por tick con otra prueba.
Respeta el intervalo QTimer configurado por Main_Frame (OPT-04: 80 ms); forma parte del tiempo integrado.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import platform
from pathlib import Path
import subprocess
import sys
import time
import traceback

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from PyQt5.QtCore import QObject, QEvent, QTimer, Qt, QT_VERSION_STR, PYQT_VERSION_STR
from PyQt5.QtWidgets import QApplication

import urban_interfaces.ui.main_frame as main_module

# No mostrar recordatorio de recorrido guiado en las mediciones automatizadas.
# Se modifica SOLO el módulo de este proceso de prueba; los fuentes originales
# y la aplicación de producción no son alterados.
main_module.offer_tour_once = lambda *args, **kwargs: None


def commit_actual():
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True,
            stderr=subprocess.DEVNULL, timeout=5
        ).strip()
    except Exception:
        return None


def hash_file(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


class PF01Runner(QObject):
    def __init__(self, app: QApplication, project: Path, output_dir: Path,
                 target: int, repetitions: int, warmup: int, timeout_seconds: int):
        super().__init__()
        self.app = app
        self.project = project
        self.output_dir = output_dir
        self.target = target
        self.repetitions = repetitions
        self.warmup = warmup
        self.timeout_seconds = timeout_seconds
        self.phase = "initial"
        self.frame = None
        self.run_index = 0
        self.time_begin = None
        self.motor_seconds = 0.0
        self.motor_calls = 0
        self.results = []
        self.failed = None
        self.watchdog = QTimer(self)
        self.watchdog.setSingleShot(True)
        self.watchdog.timeout.connect(self.on_timeout)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def begin(self):
        try:
            project_data = json.loads(self.project.read_text(encoding="utf-8"))
            if len(project_data["factors"]) < 30:
                raise ValueError("PF-01 exige al menos 30 factores")
            self.frame = main_module.Main_Frame(rules=project_data["rules"])
            self.frame.showMaximized()
            self.frame.lbl_ticks.installEventFilter(self)
            # _tick_progress ya está conectado al timeout; esta segunda conexión
            # se ejecuta después de la actualización de motor / gráfico.
            self.frame.timer.timeout.connect(self.after_tick)
            QTimer.singleShot(250, self.load)
        except Exception as exc:
            self.fail(exc)

    def load(self):
        try:
            if not self.frame._load_project_from_path(str(self.project), show_success=False):
                raise RuntimeError("Main_Frame devolvió False al cargar el proyecto")
            n = len(self.frame.view.factor_registry.all())
            ni = len(self.frame.view.intersection_registry.all())
            if n < 30 or ni < 1:
                raise RuntimeError(f"Carga incompleta: factores={n}, interfases={ni}")
            self.loaded_intersections = ni
            # Mantener un factor seleccionado para ejercitar la actualización
            # real del panel NIA y su gráfica durante cada tick.
            model = self.frame.view.factor_registry.get(1)
            self.frame._update_properties_panel(self.frame._panel_data_from_factor_model(model))
            self.frame.simulation_engine.rng.seed(12345)
            self.frame.simulation_engine.seed = 12345
            self.phase = "warmup"
            print(f"Cargados {n} factores y {ni} interfases. Calentamiento {self.warmup} ticks (fuera de medición).")
            for _ in range(self.warmup):
                self.frame._tick_progress()
            self.frame._reset_demo()
            QTimer.singleShot(300, self.start_run)
        except Exception as exc:
            self.fail(exc)

    def wrap_engine(self):
        engine = self.frame.simulation_engine
        engine.rng.seed(12345)
        engine.seed = 12345
        original = engine.run_step_internal_only
        self.motor_seconds = 0.0
        self.motor_calls = 0

        def measured_step():
            ts = time.perf_counter()
            try:
                return original()
            finally:
                self.motor_seconds += time.perf_counter() - ts
                self.motor_calls += 1

        engine.run_step_internal_only = measured_step

    def start_run(self):
        try:
            self.run_index += 1
            if not self.frame.isVisible() or self.frame.current_tick != 0:
                raise RuntimeError("La ventana no está visible o no está en tick 0")
            self.wrap_engine()
            self.phase = "running"
            self.time_begin = time.perf_counter()
            self.frame._start_demo()
            self.watchdog.start(self.timeout_seconds * 1000)
            print(f"Corrida {self.run_index}/{self.repetitions}: iniciada. Intervalo QTimer={self.frame.timer.interval()} ms")
        except Exception as exc:
            self.fail(exc)

    def after_tick(self):
        if self.phase != "running":
            return
        tick = int(self.frame.current_tick)
        if tick == self.target:
            self.frame.timer.stop()
            self.phase = "waiting-paint"
            # Repaint explícito del contador: fuerza el observable final incluso
            # cuando el sistema operativo agrupa actualizaciones de 100 ms.
            self.frame.lbl_ticks.update()
        elif tick > self.target:
            self.fail(RuntimeError(f"Se superó tick objetivo: {tick}"))

    def eventFilter(self, obj, event):
        if (self.frame is not None and obj is self.frame.lbl_ticks
                and event.type() == QEvent.Paint and self.phase == "waiting-paint"
                and self.frame.lbl_ticks.text().strip() == f"Ticks: {self.target}"):
            self.phase = "paint-received"
            # El callback se coloca tras el procesamiento del evento Paint.
            QTimer.singleShot(0, self.finish)
        return False

    def finish(self):
        if self.phase != "paint-received" or self.time_begin is None:
            return
        elapsed = time.perf_counter() - self.time_begin
        self.watchdog.stop()
        self.phase = "between-runs"
        ticks = int(self.frame.simulation_engine.iteracion)
        result = {
            "corrida": self.run_index,
            "ticks": ticks,
            "intervalo_timer_ms": int(self.frame.timer.interval()),
            "tiempo_integrado_s": round(elapsed, 6),
            "tiempo_motor_s": round(self.motor_seconds, 6),
            "llamadas_motor": self.motor_calls,
            "pintado_tick_final_observado": True,
            "cumple_10_s": ticks == self.target and self.motor_calls == self.target and elapsed <= 10.0,
        }
        self.results.append(result)
        print("  Resultado:", result)
        # Captura FUERA de ventana de medición (no altera resultado temporal).
        try:
            self.frame.grab().save(str(self.output_dir / f"PF-01_corrida{self.run_index:02d}.png"), "PNG")
        except Exception as exc:
            print("  Aviso: no se pudo capturar la ventana:", exc)
        if self.run_index == self.repetitions:
            self.save_and_quit()
        else:
            try:
                self.frame._reset_demo()
                if self.frame.current_tick != 0:
                    raise RuntimeError("Reiniciar no dejó el escenario en 0")
                QTimer.singleShot(400, self.start_run)
            except Exception as exc:
                self.fail(exc)

    def on_timeout(self):
        self.fail(TimeoutError(
            f"La GUI no completó/pintó el tick {self.target} en {self.timeout_seconds} s "
            f"(actual={getattr(self.frame, 'current_tick', '?')}, fase={self.phase})"
        ))

    def fail(self, exc):
        if self.failed is not None:
            return
        self.failed = f"{type(exc).__name__}: {exc}"
        traceback.print_exc()
        print("ERROR PF-01:", self.failed)
        self.save_and_quit()

    def save_and_quit(self):
        self.phase = "done"
        self.watchdog.stop()
        times = [r["tiempo_integrado_s"] for r in self.results]
        passed = (self.failed is None and len(times) == self.repetitions
                  and all(r["cumple_10_s"] for r in self.results))
        log = {
            "prueba": "PF-01",
            "fecha_utc": datetime.now(timezone.utc).isoformat(),
            "estado": "APROBADO" if passed else "FALLIDO_O_INCOMPLETO",
            "criterio": f"{self.target} ticks con >=30 factores y resultado final pintado <=10.0s cada corrida",
            "metodo": "time.perf_counter desde _start_demo hasta callback de Qt posterior a Paint de lbl_ticks en tick objetivo; chart.draw sincrónico",
            "temporizador_original_no_modificado": all(r.get("intervalo_timer_ms") == 100 for r in self.results),
            "intervalo_timer_final_ms": int(self.frame.timer.interval()) if self.frame else None,
            "tipo_temporizador_Qt": "PreciseTimer" if self.frame and self.frame.timer.timerType() == Qt.PreciseTimer else "Otro",
            "escenario": str(self.project),
            "sha256_escenario": hash_file(self.project),
            "commit": commit_actual(),
            "sha256_main_frame": hash_file(Path(main_module.__file__).resolve()),
            "sha256_simulation_engine": hash_file(
                (REPO_ROOT / "urban_interfaces" / "simulation" / "simulation_engine.py")
            ) if (REPO_ROOT / "urban_interfaces" / "simulation" / "simulation_engine.py").is_file() else None,
            "factores": len(self.frame.view.factor_registry.all()) if self.frame else None,
            "interfases": getattr(self, "loaded_intersections", None),
            "hardware": {"cpu": platform.processor() or platform.machine(), "arquitectura": platform.machine()},
            "software": {"os": platform.platform(), "python": sys.version,
                         "pyqt": PYQT_VERSION_STR, "qt": QT_VERSION_STR},
            "semilla": 12345,
            "calentamiento_tics_fuera_medicion": self.warmup,
            "corridas": self.results,
            "promedio_integrado_s": round(sum(times) / len(times), 6) if times else None,
            "maximo_integrado_s": max(times) if times else None,
            "error": self.failed,
        }
        path = self.output_dir / "PF-01_resultado_gui.json"
        path.write_text(json.dumps(log, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"\nRESULTADO PF-01: {log['estado']}")
        print("Log:", path)
        if self.frame is not None:
            self.frame.close()
        QTimer.singleShot(100, self.app.quit)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--proyecto", type=Path, default=Path("projects/PF-01_00_escenario_30_factores.json"))
    p.add_argument("--salida", type=Path, default=Path("tests/rendimiento/PF-01/resultados"))
    p.add_argument("--repeticiones", type=int, default=3)
    p.add_argument("--ticks", type=int, default=100)
    p.add_argument("--calentamiento", type=int, default=5)
    p.add_argument("--timeout", type=int, default=90)
    args = p.parse_args()
    if args.repeticiones < 3 or args.ticks != 100:
        p.error("Para certificar PF-01 deben usarse exactamente 100 ticks y al menos 3 repeticiones")
    project = args.proyecto.resolve()
    if not project.is_file():
        p.error(f"No existe el JSON: {project}")
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    runner = PF01Runner(app, project, args.salida.resolve(),
                        args.ticks, args.repeticiones, args.calentamiento, args.timeout)
    QTimer.singleShot(0, runner.begin)
    app.exec_()
    return 0 if runner.failed is None and len(runner.results) == args.repeticiones and all(
        r["cumple_10_s"] for r in runner.results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
