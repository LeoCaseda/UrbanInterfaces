#!/usr/bin/env python3
"""OPT-03: prueba independiente de equivalencia de BarChart y microbenchmark.

Por defecto utiliza backend Agg y no requiere crear la GUI. Con --gui prueba Qt
real con dos BarChart visualizados en paralelo. Ejecutar desde cualquier cwd.
"""
from __future__ import annotations
import argparse
import ast
import hashlib
import json
import os
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
MAIN = ROOT / 'urban_interfaces' / 'ui' / 'main_frame.py'
BASELINE = ROOT / 'opt03_assets' / 'main_frame_original_referencia.py'
REPORT_PATH = ROOT / 'tests' / 'rendimiento' / 'OPT-03' / 'resultados' / 'OPT-03_validacion.json'
EXPECTED_BEFORE = '263c5d0064a165741bc3779a15d86448a51c43e27eab58ae3c8c63c413195bab'
EXPECTED_AFTER = 'f06ed70fcc1e2bdbcaf582b7cd246a07955f981d8deceb0f8a8827975add3dd5'


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def check(name, condition, errors):
    ok = bool(condition)
    print(f'{name:47s}: {"APROBADO" if ok else "FALLIDO"}')
    if not ok:
        errors.append(name)
    return ok


def get_chart_ast(src):
    tree = ast.parse(src)
    node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'BarChart')
    return tree, node


def get_chart_class(src, path, canvas_base):
    from matplotlib.figure import Figure
    import matplotlib.pyplot as plt
    class Canvas(canvas_base):
        # Backend Agg no incluye el método QWidget.setParent.
        def setParent(self, parent):
            if hasattr(super(), 'setParent'):
                return super().setParent(parent)
            return None
    _, definition = get_chart_ast(src)
    namespace = {'FigureCanvas': Canvas, 'Figure': Figure, 'plt': plt}
    exec(compile(ast.Module(body=[definition], type_ignores=[]), str(path), 'exec'), namespace)
    return namespace['BarChart']


def cases():
    # Incluye umbral dinámico, límite Y variable y valores sin modificar.
    return [
        ([0, 0, 0, 0, 0], 4.0),
        ([1, 2, 3, 4, 5], 4.0),
        ([2.5, 6.2, 1.1, 3.4, 4.8], 4.75),
        ([7, 7, 7, 7, 7], 7.0),
        ([1, 1, 1, 1, 1], None),
        ([10, 2, 3, 4, 5], 10.0),
        ([6, 5, 4, 3, 2], 0.0),
        ([2.5, 6.2, 1.1, 3.4, 4.8], 4.75),
        ([0, 0, 0, 0, 0], 4.0),
        ([1, 2, 3, 4, 5], 4.0),
    ]


def differential(CanvasOld, CanvasNew, errors, *, strict_pixels=True, preserve_png=False):
    old, new = CanvasOld(), CanvasNew()
    images_equal = True
    plot_equal = True
    bar_ids = tuple(id(bar) for bar in new.ax.patches)
    line_ids = tuple(id(line) for line in new.ax.lines)
    max_pixel_diff = 0
    differing_pixels = 0
    samples = []
    try:
        for index,(values, threshold) in enumerate(cases()):
            old.set_values(list(values), threshold=threshold)
            new.set_values(list(values), threshold=threshold)
            h_old = [float(x.get_height()) for x in old.ax.patches]
            h_new = [float(x.get_height()) for x in new.ax.patches]
            thr_old = tuple(map(float, old.ax.lines[0].get_ydata()))
            thr_new = tuple(map(float, new.ax.lines[0].get_ydata()))
            labels_old = tuple(x.get_text() for x in old.ax.get_xticklabels())
            labels_new = tuple(x.get_text() for x in new.ax.get_xticklabels())
            same_plot = (h_old == h_new == list(values) and thr_old == thr_new and
                labels_old == labels_new and len(new.ax.patches) == 5 and
                len(new.ax.lines) == 1 and old.ax.get_ylim() == new.ax.get_ylim() and
                tuple(id(bar) for bar in new.ax.patches) == bar_ids and
                tuple(id(line) for line in new.ax.lines) == line_ids)
            plot_equal &= same_plot
            a = np.asarray(old.buffer_rgba(), dtype=np.uint8)
            b = np.asarray(new.buffer_rgba(), dtype=np.uint8)
            if a.shape != b.shape:
                images_equal = False
                max_pixel_diff = 255
                different = -1
            else:
                diff = np.abs(a.astype(np.int16)-b.astype(np.int16))
                max_pixel_diff = max(max_pixel_diff,int(diff.max()))
                different = int(np.count_nonzero(diff))
                differing_pixels += different
                images_equal &= different == 0
            samples.append({'caso':index+1,'valores':values,'umbral':threshold,
                'igualdad_parametros':same_plot,'pixeles_diferentes':different})
            if preserve_png and index == 2:
                from PIL import Image
                dest = REPORT_PATH.parent
                dest.mkdir(parents=True, exist_ok=True)
                Image.fromarray(a).save(dest/'OPT-03_referencia.png')
                Image.fromarray(b).save(dest/'OPT-03_optimizado.png')
    finally:
        try:
            old.cleanup()
            new.cleanup()
        except Exception:
            pass
    check('valores_umbral_ejes_y_artistas_equivalentes',plot_equal,errors)
    if strict_pixels:
        check('render_píxel_por_píxel_idéntico',images_equal,errors)
    return {'equivalencia_atributos':plot_equal,'imagenes_iguales':images_equal,
        'pixeles_diferentes_total':differing_pixels,'maxima_diferencia_canal':max_pixel_diff,
        'casos':samples}


def benchmark(CanvasOld,CanvasNew):
    seq=cases()
    res={'original':[],'opt03':[]}
    for _ in range(3):
        for label,Class in (('original',CanvasOld),('opt03',CanvasNew)):
            widget=Class()
            try:
                for values, thr in seq[:3]:
                    widget.set_values(values, threshold=thr)
                start=time.perf_counter()
                for j in range(20):
                    values,thr=seq[j%len(seq)]
                    widget.set_values(values, threshold=thr)
                res[label].append(round((time.perf_counter()-start)*1000,3))
            finally:
                widget.cleanup()
    return {'20_dibujos_original_ms':res['original'], '20_dibujos_opt03_ms':res['opt03'],
        'promedio_original_ms':round(statistics.mean(res['original']),3),
        'promedio_opt03_ms':round(statistics.mean(res['opt03']),3)}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--gui',action='store_true',help='Probar además el backend Qt real y generar imágenes PNG')
    args=parser.parse_args()
    errors=[]
    report={'prueba':'OPT-03','fecha_utc':datetime.now(timezone.utc).isoformat(),'gui':bool(args.gui),
        'fuente':str(MAIN),'errores':errors}
    if not MAIN.is_file() or not BASELINE.is_file():
        raise RuntimeError('Faltan main_frame.py u opt03_assets; descomprimí en la raíz del repo.')
    src=MAIN.read_text(encoding='utf-8')
    old=BASELINE.read_text(encoding='utf-8')
    report['sha256_instalado']=sha(MAIN.read_bytes())
    check('SHA256_main_frame_OPT03',report['sha256_instalado']==EXPECTED_AFTER,errors)
    check('SHA256_referencia_original',sha(BASELINE.read_bytes())==EXPECTED_BEFORE,errors)
    original_tree,original_class=get_chart_ast(old)
    new_tree,new_class=get_chart_ast(src)
    check('sintaxis_python',bool(ast.parse(src)),errors)
    # Comparar AST de todo el archivo excepto BarChart.
    original_tree.body=[n for n in original_tree.body if not (isinstance(n,ast.ClassDef) and n.name=='BarChart')]
    new_tree.body=[n for n in new_tree.body if not (isinstance(n,ast.ClassDef) and n.name=='BarChart')]
    check('resto_de_Main_Frame_sin_modificaciones',ast.dump(original_tree,include_attributes=False)==ast.dump(new_tree,include_attributes=False),errors)
    old_methods={x.name:x for x in original_class.body if isinstance(x,ast.FunctionDef)}
    new_methods={x.name:x for x in new_class.body if isinstance(x,ast.FunctionDef)}
    check('set_values_y_cleanup_originales',
        all(ast.dump(old_methods[name],include_attributes=False)==ast.dump(new_methods[name],include_attributes=False)
        for name in ('set_values','cleanup')),errors)

    from matplotlib.backends.backend_agg import FigureCanvasAgg
    Old=get_chart_class(old,BASELINE,FigureCanvasAgg)
    New=get_chart_class(src,MAIN,FigureCanvasAgg)
    report['agg']=differential(Old,New,errors)
    report['microbenchmark_agg']=benchmark(Old,New)
    print('Microbenchmark Agg (20 dibujos):',report['microbenchmark_agg']['promedio_original_ms'],'ms original; ',
          report['microbenchmark_agg']['promedio_opt03_ms'],'ms OPT-03')

    if args.gui:
        from PyQt5.QtWidgets import QApplication, QWidget, QHBoxLayout
        from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg
        app=QApplication.instance() or QApplication([])
        a=get_chart_class(old,BASELINE,FigureCanvasQTAgg)
        b=get_chart_class(src,MAIN,FigureCanvasQTAgg)
        host=QWidget()
        host.setWindowTitle('OPT-03: comparación visual del gráfico NIA')
        layout=QHBoxLayout(host)
        older=a(host); newer=b(host)
        older.setFixedSize(400,280); newer.setFixedSize(400,280)
        layout.addWidget(older); layout.addWidget(newer)
        host.show()
        app.processEvents()
        report['qt']=differential_on_widgets(older,newer,errors)
        host.close()
        older.cleanup(); newer.cleanup()
        app.processEvents()

    report['estado']='APROBADO_DIFERENCIAL_GUI' if args.gui and not errors else ('APROBADO_DIFERENCIAL_AGG' if not errors else 'FALLIDO')
    REPORT_PATH.parent.mkdir(parents=True,exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('RESULTADO:',report['estado'])
    print('JSON:',REPORT_PATH)
    return 0 if not errors else 1


def differential_on_widgets(old,new,errors):
    from PyQt5.QtWidgets import QApplication
    app=QApplication.instance()
    all_same=True
    plot_same=True
    ids=tuple(id(bar) for bar in new.ax.patches)
    counts=[]
    for index,(values, threshold) in enumerate(cases()):
        old.set_values(values,threshold=threshold)
        new.set_values(values,threshold=threshold)
        app.processEvents()
        a=np.asarray(old.buffer_rgba()).copy()
        b=np.asarray(new.buffer_rgba()).copy()
        diff=-1 if a.shape!=b.shape else int(np.count_nonzero(a!=b))
        all_same &= diff==0
        plot_same &= (len(new.ax.patches)==5 and tuple(id(x) for x in new.ax.patches)==ids and
            [x.get_height() for x in new.ax.patches]==list(values) and
            old.ax.get_ylim()==new.ax.get_ylim())
        counts.append(diff)
    check('GUI_Qt_barras_umbral_ejes_equivalentes',plot_same,errors)
    check('GUI_Qt_render_pixel_por_pixel_identico',all_same,errors)
    from PIL import Image
    REPORT_PATH.parent.mkdir(parents=True,exist_ok=True)
    Image.fromarray(np.asarray(old.buffer_rgba())).save(REPORT_PATH.parent/'OPT-03_GUI_referencia.png')
    Image.fromarray(np.asarray(new.buffer_rgba())).save(REPORT_PATH.parent/'OPT-03_GUI_optimizado.png')
    return {'igualdad_parametros':plot_same,'igualdad_imagen':all_same,'pixeles_diferentes_por_caso':counts}


if __name__=='__main__':
    try:
        sys.exit(main())
    except Exception as e:
        print('ERROR DE VALIDADOR:',e,file=sys.stderr)
        sys.exit(1)
