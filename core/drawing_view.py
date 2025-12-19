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
    # señal que emite el nuevo nivel de zoom
    zoomChanged = pyqtSignal(float)
    
    def __init__(self):
        super().__init__()

        self.scene = QGraphicsScene()
        self.setScene(self.scene)

        self.file_path = None
        self.load_background_image()  

        # Configuracion del viewport
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setRenderHint(QPainter.Antialiasing)
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        
        #Esto es lo que ayuda a que el zoom se sienta natural
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorUnderMouse)
                             
        self.setFocusPolicy(Qt.StrongFocus)  # para que funcione keyPressEvent

        self.scale_factor = 1.15

        self.draw_mode = "Polyline"
        self.pan_mode = True
        self.editable_item = None

        self.pen = QPen(Qt.black, 2)
        self.temp_pen = QPen(Qt.red, 2, Qt.DashLine)
        self.color = "Black" 

        #Variables de dibujo
        self.drawing_path = None
        self.path_item = None
        self.drawing_temp_path = None
        self.temp_path_item = None
        self.current_coord = None
        self.editable_mode = False
        self.shape_path = []
        self._last_mouse_viewport_pos = None
    
    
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

    def zoom_in_at_cursor(self):
            """Acerca la imagen un 15%."""
            self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
            self.scale(1.15, 1.15)
            # IMPORTANTE: Esto avisa a la UI que cambió el zoom
            self.zoomChanged.emit(self.get_zoom_percent())

    def zoom_out_at_cursor(self):
            """Aleja la imagen."""
            self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
            self.scale(1 / 1.15, 1 / 1.15)
            # Avisa a la UI
            self.zoomChanged.emit(self.get_zoom_percent())
        
    def zoom_to_percent_at(self, percent: float):
            """Fija el zoom a un porcentaje específico (ej: 100 para tamaño original)."""
            # Limitar para que no se rompa
            percent = max(10.0, min(400.0, float(percent)))
            
            # Calcular el factor necesario para llegar al porcentaje deseado
            current_zoom = self.transform().m11()
            target_zoom = percent / 100.0
            factor = target_zoom / current_zoom
            
            self.setTransformationAnchor(QGraphicsView.AnchorViewCenter)
            self.scale(factor, factor)
            
            self.zoomChanged.emit(self.get_zoom_percent())

    def wheelEvent(self, event):
            # Zoom con Ctrl + Rueda
            if event.modifiers() & Qt.ControlModifier:
                self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
                if event.angleDelta().y() > 0:
                    self.scale(1.15, 1.15)
                else:
                    self.scale(1 / 1.15, 1 / 1.15)
                
                event.accept()
                # Avisar a la UI
                self.zoomChanged.emit(self.get_zoom_percent())
            else:
                super().wheelEvent(event)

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
        
        # Ajustar vista inicial
        self.setSceneRect(item.boundingRect())
        self.fitInView(item, Qt.KeepAspectRatio)
        self.zoomChanged.emit(self.get_zoom_percent())
        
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
        # SIEMPRE: actualizar coords
        scene_pos = self.mapToScene(event.pos())
        self._last_mouse_viewport_pos = event.pos()
        try:
            self.cursorMoved.emit(scene_pos.x(), scene_pos.y())
        except Exception:
            pass

        # Si está activo el pan, delega
        if self.pan_mode:
            return super().mouseMoveEvent(event)

        # Si quisieras “preview” (segmento temporal al cursor), acá podrías actualizarlo.
        # Con la implementación de EditablePathItem no es obligatorio.
        return super().mouseMoveEvent(event)


    def mousePressEvent(self, event):
        if self.pan_mode:
            return super().mousePressEvent(event)
        
        scene_pos = self.mapToScene(event.pos())
        # Si clickeo sobre un HandleItem, dejo que el item maneje el drag.
        item = self.itemAt(event.pos())
        if isinstance(item, HandleItem):
            return super().mousePressEvent(event)

       

        if event.button() == Qt.LeftButton and self.draw_mode == "Polyline":
            if self.editable_item is None:
                self.editable_item = EditablePathItem(self.pen, scene_pos, "Polyline")
                self.scene.addItem(self.editable_item)  # o self.scene().addItem(...)
                self.setFocus()
            else:
                self.editable_item.add_point(scene_pos, self.pen)
            return

        return super().mousePressEvent(event)


    def mouseReleaseEvent(self, event):
        if self.pan_mode:
            return super().mouseReleaseEvent(event)
        return super().mouseReleaseEvent(event)


    def _current_selected_handle(self):
        if self.editable_item is None:
            return None
        for h in self.editable_item.handles():
            if h.isSelected():
                return h
        return None

    def keyPressEvent(self, event):
        if self.draw_mode == "Polyline" and self.editable_item is not None:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                self.editable_item.close(self.pen)
                dlg = FactorDialog(parent=self.window())
                dlg.exec_()
                # TIP: no pongas None acá si querés seguir editando la forma cerrada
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
    def mousePressEvent(self, event):
        scene_pos = self.mapToScene(event.pos())
        if event.button() == Qt.LeftButton and not self.editable_mode:
            if self.draw_mode == "Freehand":
                self.is_drawing = True
                self.drawing_path = QPainterPath(scene_pos)
                if self.path_item:
                    self.scene.removeItem(self.path_item)
                self.path_item = self.scene.addPath(self.drawing_path, self.pen)
            elif self.draw_mode == "Polyline":
                if self.path_item is None:
                    self.drawing_path = QPainterPath(scene_pos)
                    self.path_item = self.scene.addPath(self.drawing_path, self.pen)
                else:
                    if self.temp_path_item:
                        self.scene.removeItem(self.temp_path_item)
                    self.drawing_path.lineTo(scene_pos)
                    self.path_item.setPath(self.drawing_path)
                self.temp_path_item = None
                self.current_coord = scene_pos
            elif self.draw_mode == "Select":
                self.select_start = scene_pos
                if self.select_rect_item:
                    self.scene.removeItem(self.select_rect_item)
                    self.select_rect_item = None
        else:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self.draw_mode == "Freehand" and self.is_drawing:
                self.is_drawing = False
                self.drawing_path.closeSubpath()
                self.path_item.setPath(self.drawing_path)
                if EditablePathItem:
                    editable_item = EditablePathItem(self.path_item.path(), pen=self.pen)
                    self.scene.removeItem(self.path_item)
                    self.scene.addItem(editable_item)
                    self.shape_path.append(editable_item)
                self.path_item = None
            elif self.draw_mode == "Select" and self.select_start:
                scene_pos = self.mapToScene(event.pos())
                selection_rect = QRectF(self.select_start, scene_pos).normalized()
                for item in self.shape_path:
                    if selection_rect.contains(item.sceneBoundingRect()):
                        item.pen.setColor(QColor(self.color))
                        item.setPen(item.pen)
                if self.select_rect_item:
                    self.scene.removeItem(self.select_rect_item)
                    self.select_rect_item = None
                self.select_start = None
        else:
            super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event):
        if self.draw_mode == "Freehand" and self.is_drawing and self.drawing_path:
            scene_pos = self.mapToScene(event.pos())
            self.drawing_path.lineTo(scene_pos)
            self.path_item.setPath(self.drawing_path)
        elif self.draw_mode == "Polyline" and self.current_coord:
            scene_pos = self.mapToScene(event.pos())
            self.drawing_temp_path = QPainterPath(self.current_coord)
            self.drawing_temp_path.lineTo(scene_pos)
            if self.temp_path_item:
                self.scene.removeItem(self.temp_path_item)
            self.temp_path_item = self.scene.addPath(self.drawing_temp_path, self.temp_pen)
        elif self.draw_mode == "Select" and self.select_start:
            scene_pos = self.mapToScene(event.pos())
            rect = QRectF(self.select_start, scene_pos).normalized()
            if self.select_rect_item:
                self.scene.removeItem(self.select_rect_item)
            self.select_rect_item = self.scene.addRect(rect, self.temp_pen)
        else:
            super().mouseMoveEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Return and self.draw_mode == "Polyline" and self.path_item and self.path_item.path().elementCount() > 2:
            self.drawing_path.closeSubpath()
            self.path_item.setPath(self.drawing_path)
            if self.temp_path_item:
                self.scene.removeItem(self.temp_path_item)
            if EditablePathItem:
                editable_item = EditablePathItem(self.path_item.path(), pen=self.pen)
                self.scene.removeItem(self.path_item)
                self.scene.addItem(editable_item)
                self.shape_path.append(editable_item)
            self.path_item = None
            self.temp_path_item = None
            self.current_coord = None
        elif event.key() == Qt.Key_Return and self.draw_mode == "Freehand":
            self.path_item = None
        elif event.key() == Qt.Key_E:
            self.editable_mode = not self.editable_mode
            for path in self.shape_path:
                if hasattr(path, "setEditable"):
                    path.setEditable(self.editable_mode)
            self.setDragMode(QGraphicsView.NoDrag if self.editable_mode else QGraphicsView.ScrollHandDrag)
        else:
            super().keyPressEvent(event)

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