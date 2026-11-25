"""Prueba de humo de Qt para la mejora SIM de seleccion visual (etapa A).

Ejecutar desde la raiz del repositorio (con PyQt5 instalado):
    python tests/mejora_seleccion/validar_sel_a.py

No valida legibilidad sobre fotos: eso requiere inspeccion manual de la GUI.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QPainterPath, QPen
from PyQt5.QtWidgets import QApplication, QGraphicsPathItem

from urban_interfaces.core.graphics.drawing_view import DrawingView


def check(condition, label):
    if not condition:
        raise AssertionError(label)
    print(f"  {label}: APROBADO")


def main():
    app = QApplication.instance() or QApplication([])
    view = DrawingView(enable_drawing=False)
    path = QPainterPath()
    path.addRect(10, 20, 180, 100)
    original = QGraphicsPathItem(path)
    original.setPen(QPen(QColor("#dc2626"), 2.0))
    view.scene.addItem(original)

    original_pen = original.pen().color().name()
    selection = view._make_readonly_selection_overlay(path, intersection=False)
    check(selection is not None, "resaltado_factor_creado")
    check(selection.pen().isCosmetic(), "halo_factor_grosor_cosmetico")
    check(selection.acceptedMouseButtons() == Qt.NoButton, "factor_no_intercepta_clics")
    check(selection.brush().color().alpha() <= 26, "factor_relleno_muy_transparente")
    check(len(selection.childItems()) == 1, "factor_doble_contorno")
    accent = selection.childItems()[0]
    check(accent.pen().isCosmetic(), "trazo_factor_grosor_cosmetico")
    check(accent.pen().style() == Qt.SolidLine, "factor_contorno_continuo")
    check(original.pen().color().name() == original_pen, "color_borde_original_inalterado")

    view._selection_overlay = selection
    before_remove = len(view.scene.items())
    view._clear_selection_overlay()
    check(view._selection_overlay is None, "seleccion_factor_limpiada")
    check(len(view.scene.items()) == before_remove - 2, "capas_factor_eliminadas")

    intersection = view._make_readonly_selection_overlay(path, intersection=True)
    check(intersection is not None, "resaltado_interfase_creado")
    check(intersection.pen().isCosmetic(), "halo_interfase_grosor_cosmetico")
    check(intersection.acceptedMouseButtons() == Qt.NoButton, "interfase_no_intercepta_clics")
    check(intersection.brush().color().alpha() <= 26, "interfase_relleno_muy_transparente")
    check(len(intersection.childItems()) == 1, "interfase_doble_contorno")
    accent_inter = intersection.childItems()[0]
    check(accent_inter.pen().style() == Qt.DashLine, "interfase_contorno_discontinuo")
    check(original.pen().color().name() == original_pen, "borde_original_sigue_inalterado")
    view._intersection_overlay = intersection
    before_remove = len(view.scene.items())
    view._clear_intersection_overlay()
    check(view._intersection_overlay is None, "seleccion_interfase_limpiada")
    check(len(view.scene.items()) == before_remove - 2, "capas_interfase_eliminadas")

    view.close()
    print("RESULTADO SEL-A (Qt/estructura): APROBADO")
    return 0


if __name__ == "__main__":
    sys.exit(main())
