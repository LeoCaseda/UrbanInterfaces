"""PF-03: carga, detección, simulación y observación de recursos con 50 factores.

Ejecutar desde raíz del repositorio, con Windows y escritorio visible:
  python tests/rendimiento/PF-03/ejecutar_pf_03_gui.py \
    --proyecto projects/PF-03_01_editado.json

Este ensayo NO edita automáticamente el proyecto ni modifica fuentes de producción.
Para concluir PF-03, editar y guardar factor 50 en GUI previamente y pasar el
resultado a validar_pf_03.py junto al JSON de este ejecutor.
"""
from __future__ import annotations

import argparse
import ctypes
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
import platform
from pathlib import Path
import subprocess
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt5.QtCore import QObject, QEvent, QTimer, QT_VERSION_STR, PYQT_VERSION_STR
from PyQt5.QtWidgets import QApplication

import urban_interfaces.ui.main_frame as main_module

# Sólo neutraliza un diálogo no relacionado con rendimiento, en este proceso.
main_module.offer_tour_once = lambda *args, **kwargs: None


def sha(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def commit():
    try:
        return subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True,
                                       stderr=subprocess.DEVNULL,timeout=5).strip()
    except Exception:
        return None


def rss_mb():
    """Memoria física residente (RSS/working set) del proceso; sin dependencia obligatoria de psutil."""
    try:
        import psutil
        return round(psutil.Process(os.getpid()).memory_info().rss/1024**2,3)
    except ImportError:
        pass
    except Exception:
        pass
    if sys.platform == 'win32':
        try:
            from ctypes import wintypes
            class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [('cb',wintypes.DWORD),('PageFaultCount',wintypes.DWORD),
                    ('PeakWorkingSetSize',ctypes.c_size_t),('WorkingSetSize',ctypes.c_size_t),
                    ('QuotaPeakPagedPoolUsage',ctypes.c_size_t),('QuotaPagedPoolUsage',ctypes.c_size_t),
                    ('QuotaPeakNonPagedPoolUsage',ctypes.c_size_t),('QuotaNonPagedPoolUsage',ctypes.c_size_t),
                    ('PagefileUsage',ctypes.c_size_t),('PeakPagefileUsage',ctypes.c_size_t)]
            cnt = PROCESS_MEMORY_COUNTERS()
            cnt.cb = ctypes.sizeof(cnt)
            psapi=ctypes.WinDLL('psapi')
            kernel=ctypes.WinDLL('kernel32')
            kernel.GetCurrentProcess.restype=ctypes.c_void_p
            psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p,ctypes.POINTER(PROCESS_MEMORY_COUNTERS),wintypes.DWORD]
            psapi.GetProcessMemoryInfo.restype=wintypes.BOOL
            if psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(),ctypes.byref(cnt),cnt.cb):
                return round(cnt.WorkingSetSize/1024**2,3)
        except Exception:
            pass
    if sys.platform.startswith('linux'):
        try:
            rss_pages = int(Path('/proc/self/statm').read_text().split()[1])
            return round(rss_pages * os.sysconf('SC_PAGE_SIZE')/1024**2,3)
        except Exception:
            pass
    return None


class Runner(QObject):
    def __init__(self, app, project, out, n_ticks, timeout_s):
        super().__init__()
        self.app,self.project,self.out,self.n_ticks,self.timeout_s = app,project,out,n_ticks,timeout_s
        self.frame=None
        self.phase='inicio'
        self.fail_text=None
        self.start_load_time=None
        self.load_seconds=None
        self.start_sim_time=None
        self.sim_seconds=None
        self.motor_seconds=0.0
        self.motor_calls=0
        self.factores=None
        self.interfases=None
        self.final_paint=False
        self.rss={}
        self.rss_ticks=[]
        self.watchdog=QTimer(self)
        self.watchdog.setSingleShot(True)
        self.watchdog.timeout.connect(self.on_timeout)
        out.mkdir(parents=True,exist_ok=True)

    def begin(self):
        try:
            d=json.loads(self.project.read_text(encoding='utf-8'))
            if len(d.get('factors',[])) != 50 or len(d.get('items',[])) != 50:
                raise ValueError('El archivo debe contener 50 factores y 50 figuras')
            fondo=d.get('background_image')
            if isinstance(fondo,str) and fondo and not (self.project.parent/fondo).is_file():
                raise FileNotFoundError(f'Falta el plano base: {(self.project.parent/fondo).resolve()}')
            self.rss['antes_de_crear_ventana']=rss_mb()
            self.frame=main_module.Main_Frame(rules=d['rules'])
            self.frame.showMaximized()
            self.frame.lbl_ticks.installEventFilter(self)
            self.frame.timer.timeout.connect(self.after_tick)
            self.watchdog.start(self.timeout_s*1000)
            QTimer.singleShot(300,self.load)
        except Exception as e:
            self.fail(e)

    def load(self):
        try:
            self.phase='cargando'
            self.rss['antes_de_cargar']=rss_mb()
            tic=time.perf_counter()
            ok=self.frame._load_project_from_path(str(self.project),show_success=False)
            self.load_seconds=time.perf_counter()-tic
            if not ok:
                raise RuntimeError('Main_Frame devolvió False al cargar el escenario')
            self.factores=len(self.frame.view.factor_registry.all())
            self.interfases=len(self.frame.view.intersection_registry.all())
            if self.factores != 50 or self.interfases != 50:
                raise RuntimeError(f'Carga incorrecta: {self.factores} factores, {self.interfases} interfases; se esperan 50 y 50')
            self.rss['al_cargar']=rss_mb()
            print(f'PF-03: carga {self.load_seconds:.3f} s; factores={self.factores}, interfases={self.interfases}; RSS={self.rss["al_cargar"]} MiB')
            self.frame.grab().save(str(self.out/'PF-03_carga_50.png'),'PNG')
            model=self.frame.view.factor_registry.get(50)
            if model is None:
                raise RuntimeError('No existe factor 50 en el registro de GUI')
            self.frame._update_properties_panel(self.frame._panel_data_from_factor_model(model))
            self.frame.simulation_engine.rng.seed(12345)
            self.frame.simulation_engine.seed=12345
            # Sin calentamiento: es una prueba funcional breve, no PF-01/02.
            if int(self.frame.current_tick) != 0:
                raise RuntimeError('La simulación no empezó en tick 0')
            QTimer.singleShot(250,self.start)
        except Exception as e:
            self.fail(e)

    def start(self):
        try:
            if not self.frame.isVisible():
                raise RuntimeError('La ventana fue minimizada/ocultada antes de simular')
            engine=self.frame.simulation_engine
            original=engine.run_step_internal_only
            def measured_step():
                tic=time.perf_counter()
                try:
                    return original()
                finally:
                    self.motor_calls+=1
                    self.motor_seconds+=time.perf_counter()-tic
            engine.run_step_internal_only=measured_step
            self.phase='simulando'
            self.start_sim_time=time.perf_counter()
            self.frame._start_demo()
            print(f'PF-03: simulación {self.n_ticks} ticks; temporizador={self.frame.timer.interval()} ms')
        except Exception as e:
            self.fail(e)

    def after_tick(self):
        if self.phase!='simulando':
            return
        try:
            tick=int(self.frame.current_tick)
            self.rss_ticks.append({'tick':tick,'rss_mb':rss_mb()})
            if tick >= self.n_ticks:
                self.frame.timer.stop()
                if tick != self.n_ticks:
                    raise RuntimeError(f'Se superó tick esperado: {tick}')
                self.phase='esperando_pintado'
        except Exception as e:
            self.fail(e)

    def eventFilter(self,obj,event):
        if (self.frame is not None and obj is self.frame.lbl_ticks and
            event.type()==QEvent.Paint and self.phase=='esperando_pintado' and
            self.frame.lbl_ticks.text().strip()==f'Ticks: {self.n_ticks}'):
            self.phase='pintado_observado'
            self.final_paint=True
            QTimer.singleShot(0,self.done)
        return False

    def done(self):
        if self.phase!='pintado_observado' or self.start_sim_time is None:
            return
        self.sim_seconds=time.perf_counter()-self.start_sim_time
        self.rss['al_finalizar']=rss_mb()
        self.watchdog.stop()
        print(f'PF-03: {self.motor_calls} llamadas; {self.sim_seconds:.3f} s simulación; RSS final={self.rss["al_finalizar"]} MiB')
        try:
            self.frame.grab().save(str(self.out/'PF-03_tick_final.png'),'PNG')
        except Exception as e:
            print('AVISO no se pudo generar captura final:',e)
        self.finish()

    def on_timeout(self):
        self.fail(TimeoutError(f'Tiempo de seguridad agotado ({self.timeout_s} s), fase {self.phase}; tick={getattr(self.frame,"current_tick","?")}'))

    def fail(self,e):
        if self.fail_text is not None:
            return
        self.fail_text=f'{type(e).__name__}: {e}'
        traceback.print_exc()
        print('ERROR PF-03:',self.fail_text)
        self.finish()

    def finish(self):
        if self.phase=='terminado':return
        self.phase='terminado'
        self.watchdog.stop()
        ticks=int(getattr(self.frame,'current_tick',0)) if self.frame is not None else 0
        valid=(self.fail_text is None and self.factores==50 and self.interfases==50 and
               ticks==self.n_ticks and self.motor_calls==self.n_ticks and self.final_paint and
               isinstance(self.rss.get('al_cargar'),(int,float)))
        total = self.rss_ticks + [{'rss_mb':n} for n in self.rss.values()]
        mems = [v['rss_mb'] for v in total if isinstance(v.get('rss_mb'),(int,float))]
        log={
            'prueba':'PF-03', 'fecha_utc':datetime.now(timezone.utc).isoformat(),
            'estado':'APROBADO_GUI_SIMULACION' if valid else 'FALLIDO_O_INCOMPLETO',
            'alcance':'Carga + reconstrucción de interfases + simulación. La edición se certifica por separado.',
            'escenario':str(self.project),'sha256_escenario':sha(self.project),
            'commit':commit(),
            'sha256_main_frame':sha(Path(main_module.__file__).resolve()),
            'sha256_simulation_engine':sha(ROOT/'urban_interfaces'/'simulation'/'simulation_engine.py'),
            'factores':self.factores,'interfases':self.interfases,
            'ticks_objetivo':self.n_ticks,'ticks_realizados':ticks,
            'temporizador_ms':self.frame.timer.interval() if self.frame else None,
            'tiempo_carga_s':round(self.load_seconds,6) if self.load_seconds is not None else None,
            'tiempo_simulacion_s':round(self.sim_seconds,6) if self.sim_seconds is not None else None,
            'tiempo_motor_s':round(self.motor_seconds,6),'llamadas_motor':self.motor_calls,
            'pintado_final_observado':self.final_paint,
            'memoria_fuente':'RSS/working set del proceso (psutil o API del sistema)',
            'memoria_mb':{**self.rss,'maxima_observada':max(mems) if mems else None},
            'memoria_por_tick':self.rss_ticks,
            'entorno':{'os':platform.platform(),'python':sys.version,'pyqt':PYQT_VERSION_STR,'qt':QT_VERSION_STR},
            'error':self.fail_text,
            'limitaciones':[
                'PF-03 no exige tiempo máximo ni memoria máxima: se registran con fines diagnósticos.',
                'El evento Paint de Qt no demuestra observación fotométrica del monitor.',
                'El escenario añade 10 interfases de parejas, no evalúa explosión combinatoria de 50 factores.',
                'La edición debe hacerse y guardarse en el editor antes de esta ejecución.'
            ],
        }
        dst=self.out/'PF-03_resultado_gui.json'
        dst.write_text(json.dumps(log,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print('\nRESULTADO PF-03 (GUI y simulación):',log['estado'])
        print('JSON:',dst)
        if self.frame is not None:
            self.frame.close()
        QTimer.singleShot(100,self.app.quit)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--proyecto',type=Path,default=Path('projects/PF-03_00_escenario_50_factores.json'))
    ap.add_argument('--salida',type=Path,default=Path('tests/rendimiento/PF-03/resultados'))
    ap.add_argument('--ticks',type=int,default=25)
    ap.add_argument('--timeout',type=int,default=90)
    args=ap.parse_args()
    if args.ticks != 25:
        ap.error('El protocolo PF-03 usa exactamente 25 ticks para la simulación breve')
    path=args.proyecto.resolve()
    if not path.is_file():
        ap.error('Proyecto inexistente: '+str(path))
    app=QApplication.instance() or QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    runner=Runner(app,path,args.salida.resolve(),args.ticks,args.timeout)
    QTimer.singleShot(0,runner.begin)
    app.exec_()
    return 0 if runner.fail_text is None and runner.final_paint else 1


if __name__=='__main__':
    raise SystemExit(main())
