
from PyQt5.QtWidgets import (
    QGraphicsView, QGraphicsScene, QGraphicsPixmapItem, QGraphicsPolygonItem, 
    QFileDialog, QGraphicsLineItem, QGraphicsPathItem
)
from PyQt5.QtGui import QPixmap, QPen, QColor, QPainter, QPainterPath
from PyQt5.QtCore import Qt, QLineF, QPointF, QRectF, pyqtSignal, QPoint
from .editable_path_item_2 import EditablePathItem, HandleItem

from ui.load_frame import FactorDialog

class DrawingView(QGraphicsView):
    
    # señal que emite x,y en coordenadas de escena
    cursorMoved = pyqtSignal(float, float)
    
    def __init__(self):
        super().__init__()

        self.scene = QGraphicsScene()
        self.setScene(self.scene)

        self.file_path = None
        self.load_background_image()  

        # habilitar eventos de movimiento sin necesidad de presionar botón
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setRenderHint(QPainter.Antialiasing)
        self._last_mouse_viewport_pos = None  # recordamos el último pos del mouse en coords de viewport
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setFocusPolicy(Qt.StrongFocus)  # para que funcione keyPressEvent

        self.scale_factor = 1.15

        self.draw_mode = "Polyline"
        self.pan_mode = False
        self.editable_item = None
        self._freehand_drawing_active = False
        
        self.shapes = []

        self.pen = QPen(Qt.black, 2)
        self.temp_pen = QPen(Qt.red, 2, Qt.DashLine)
        self.color = "Black" 

        
        
        self.drawing_path = None
        self.path_item = None
        self.drawing_temp_path = None
        self.temp_path_item = None
        self.current_coord = None
        self.editable_mode = False
        self.shape_path = []
        
    
    
    # ---------------------------- Metodos de Visualizacion ----------------------------
    def get_zoom_percent(self) -> float:
        # Usa la escala de la transformacion para estimar el zoom actual
        return round(self.transform().m11() * 100.0, 1)
    
    def zoom_to_percent(self, percent: float):
        # Limites razonables de zoom
        if percent < 10:
            percent = 10
        elif percent > 400:
            percent = 400

        # Reset y aplicar escala
        self.resetTransform()
        scale = percent / 100.0
        self.scale(scale, scale)
        
    # --- helpers de zoom centrado en un punto ---
    def zoom_at_viewport_pos(self, vp_pos, factor: float):
        if vp_pos is None:
            vp_pos = self.viewport().rect().center()
        old_scene_pos = self.mapToScene(vp_pos)
        self.scale(factor, factor)
        new_scene_pos = self.mapToScene(vp_pos)
        delta = new_scene_pos - old_scene_pos
        self.translate(delta.x(), delta.y())

    def zoom_in_at_cursor(self, factor: float = 1.15):
        self.zoom_at_viewport_pos(self._last_mouse_viewport_pos or self.viewport().rect().center(), factor)

    def zoom_out_at_cursor(self, factor: float = 1/1.15):
        self.zoom_at_viewport_pos(self._last_mouse_viewport_pos or self.viewport().rect().center(), factor)
        
    def zoom_to_percent_at(self, percent: float, vp_pos=None):
        percent = max(10.0, min(400.0, float(percent)))
        current = self.transform().m11() * 100.0  # zoom actual aproximado
        if current <= 0:
            current = 100.0
        factor = percent / current
        self.zoom_at_viewport_pos(vp_pos or self._last_mouse_viewport_pos or self.viewport().rect().center(), factor)

    def wheelEvent(self, event):
        # Si se mantiene Ctrl, hacemos zoom centrado en el punto del cursor
        if event.modifiers() & Qt.ControlModifier:
            # delta > 0 -> acercar, delta < 0 -> alejar
            factor = self.scale_factor if event.angleDelta().y() > 0 else 1.0 / self.scale_factor
            # Usamos el punto del cursor en coords de viewport
            self.zoom_at_viewport_pos(event.pos(), factor)
            event.accept()
            return
        # Si NO hay Ctrl, dejamos el comportamiento normal (pan/scroll)
        return super().wheelEvent(event)

    def set_pan_mode(self, enabled: bool):
        self.pan_mode = bool(enabled)
        self.setDragMode(QGraphicsView.ScrollHandDrag if self.pan_mode else QGraphicsView.NoDrag)
    
    def load_background_image_from_path(self, path: str):
        if not path:
            return
        pixmap = QPixmap(path)
        if pixmap.isNull():
            return
        # Opcional: limpiar fondo anterior
        for it in self.scene.items():
            # z=-1 lo usamos para el fondo
            if hasattr(it, "zValue") and it.zValue() == -1:
                self.scene.removeItem(it)
        item = QGraphicsPixmapItem(pixmap)
        item.setZValue(-1)
        self.scene.addItem(item)
        self.file_path = path
        
    def load_background_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Seleccionar plano base", "", "Imágenes (*.png *.jpg *.jpeg *.bmp *.gif)"
        )
        if path:
            self.load_background_image_from_path(path)

    def set_pen_width(self, width: float):
        try:
            w = float(width)
            if w <= 0:
                w = 1.0
            self.pen.setWidthF(w)
        except Exception:
            pass
    
    def set_draw_mode(self, mode):
        self.draw_mode = mode

    def set_draw_color(self, color):
        self.pen.setColor(QColor(color))
        self.color = color

    def set_edge_value(self, edge):
        self.edge_value = edge
        self.pen.setColor(QColor("Black"))
        self.color = "Black"
        if (edge >= 0):
            self.pen.setColor(QColor("Red"))
            self.color = "Red"
            
          
    # ---------------------------- Metodos de Dibujo ----------------------------
    def mouseMoveEvent(self, event):
        scene_pos = self.mapToScene(event.pos())
        self._last_mouse_viewport_pos = event.pos()
        try:
            self.cursorMoved.emit(scene_pos.x(), scene_pos.y())
        except Exception:
            pass

        if self.pan_mode:
            return super().mouseMoveEvent(event)

        # ✅ Si un HandleItem tiene capturado el mouse, NO agregues puntos (dejá que se arrastre)
        grabber = self.scene.mouseGrabberItem()
        if isinstance(grabber, HandleItem):
            return super().mouseMoveEvent(event)

        # ✅ Solo dibujar freehand mientras estamos en “modo trazo” (no en edición)
        if self.draw_mode == "Freehand" and self._freehand_drawing_active and self.editable_item is not None and (event.buttons() & Qt.LeftButton):
            self.editable_item.add_point(scene_pos, self.pen)
            return

        return super().mouseMoveEvent(event)



    def mousePressEvent(self, event):
        if self.pan_mode:
            return super().mousePressEvent(event)
        
        scene_pos = self.mapToScene(event.pos())
        
        item = self.itemAt(event.pos())

        # --- MODO SELECT: click sobre figura guardada => volver editable ---
        if event.button() == Qt.LeftButton and self.draw_mode == "Select":
            editable = self._editable_from_clicked_item(item)
            if editable is not None and editable in self.shapes:
                self._set_active_editable(editable)
                event.accept()
                return
            else:
                # click en vacío u otro item: deselecciona / desactiva edición
                self._set_active_editable(None)
                return super().mousePressEvent(event)

        # Si NO estamos en Select, y clickeo un HandleItem, dejo que el item maneje el drag.
        if isinstance(item, HandleItem):
            return super().mousePressEvent(event)        
        elif event.button() == Qt.LeftButton and self.draw_mode == "Polyline":
            if self.editable_item is None:
                self.editable_item = EditablePathItem(self.pen, scene_pos, "Polyline")
                self.scene.addItem(self.editable_item)  # o self.scene().addItem(...)
                self.setFocus()
            else:
                self.editable_item.add_point(scene_pos, self.pen)
            return
        elif event.button() == Qt.LeftButton and self.draw_mode == "Freehand" and self.editable_item is None:
            self.editable_item = EditablePathItem(self.pen, scene_pos, "Freehand")
            self.scene.addItem(self.editable_item)
            self._freehand_drawing_active = True
            self.setFocus()
            return
        return super().mousePressEvent(event)


    def mouseReleaseEvent(self, event):
        if self.pan_mode:
            return
        elif event.button() == Qt.LeftButton and self.draw_mode == "Freehand" and self.editable_item is not None:
            if self._freehand_drawing_active:
                self.editable_item.close(self.pen)
                self._freehand_drawing_active = False
            return
        return super().mouseReleaseEvent(event)


    def _current_selected_handle(self):
        if self.editable_item is None:
            return None
        for h in self.editable_item.handles():
            if h.isSelected():
                return h
        return None
    
    
    def _editable_from_clicked_item(self, item):
        """
        Dado un item clickeado (puede ser HandleItem/SegmentItem u otro hijo),
        sube por la jerarquía hasta encontrar un EditablePathItem.
        """
        it = item
        while it is not None and not isinstance(it, EditablePathItem):
            it = it.parentItem()
        return it if isinstance(it, EditablePathItem) else None


    def _set_active_editable(self, editable: EditablePathItem | None):
        """
        Desactiva el editable actual (si existe) y activa el nuevo (si pertenece a self.shapes).
        """
        if self.editable_item is not None and self.editable_item is not editable:
            self.editable_item.setEditable(False)

        self.editable_item = editable

        if self.editable_item is not None:
            # Solo permitir edición si es una figura “guardada”
            if self.editable_item in self.shapes:
                self.editable_item.setEditable(True)
                self.setFocus()
            else:
                # Si por algún motivo no está en shapes, no la dejamos editable
                self.editable_item.setEditable(False)
                self.editable_item = None



    def keyPressEvent(self, event):
        if self.editable_item is not None:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter) and self.draw_mode == "Polyline":
                self.editable_item.close(self.pen)
                dlg = FactorDialog(parent=self.window())
                dlg.exec_()
                self.shapes.append(self.editable_item)
                self.editable_item = None
                # TIP: no pongas None acá si querés seguir editando la forma cerrada
                return
            elif event.key() in (Qt.Key_Return, Qt.Key_Enter) and self.draw_mode == "Freehand":
                dlg = FactorDialog(parent=self.window())
                dlg.exec_()
                self.shapes.append(self.editable_item)
                self.editable_item = None
                return
            elif event.key() == Qt.Key_E:
                # toggle edición
                visible = not self.editable_item.handles()[0].isVisible()
                self.editable_item.setEditable(visible)
                return
            elif event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
                h = self._current_selected_handle()
                if h is not None:
                    self.editable_item.remove_handle(h)
                return
        return super().keyPressEvent(event)



    
    """
    def highlight_lines_in_rect(self, rect):
        for item in self.scene.items():
            if isinstance(item, QGraphicsPolygonItem):
                polygon = item.polygon()
                for i in range(len(polygon) - 1):
                    p1, p2 = polygon[i], polygon[i + 1]
                    if rect.contains(p1) and rect.contains(p2):
                        line_item = QGraphicsLineItem(QLineF(p1, p2))
                        line_item.setPen(QPen(QColor("yellow"), 2))
                        self.scene.addItem(line_item)

            elif isinstance(item, QGraphicsPathItem):
                path = item.path()
                for i in range(0, int(path.elementCount()) - 1):
                    e1 = path.elementAt(i)
                    e2 = path.elementAt(i + 1)
                    p1, p2 = QPointF(e1.x, e1.y), QPointF(e2.x, e2.y)
                    if rect.contains(p1) and rect.contains(p2):
                        line_item = QGraphicsLineItem(QLineF(p1, p2))
                        line_item.setPen(QPen(QColor("yellow"), 2))
                        self.scene.addItem(line_item)

            elif isinstance(item, QGraphicsLineItem):
                line = item.line()
                if rect.contains(line.p1()) and rect.contains(line.p2()):
                    pen = QPen(QColor("yellow"), 2)
                    item.setPen(pen)
"""