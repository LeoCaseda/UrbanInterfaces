from PyQt5.QtWidgets import (
    QGraphicsView, QGraphicsScene, QGraphicsPixmapItem, QGraphicsPolygonItem,
    QFileDialog, QGraphicsLineItem, QGraphicsPathItem
)
from PyQt5.QtGui import QPixmap, QPen, QColor, QPainter
from PyQt5.QtCore import Qt, QLineF, QPointF, QRectF
import sys


class DrawingView(QGraphicsView):
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        
        # Crear la escena y establecerla
        self.scene = QGraphicsScene()
        self.setScene(self.scene)
        
        # Configurar renderizado y transformación
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        
        # Items temporales de la vista
        self.path_item = None
        self.temp_path_item = None
        self.select_rect_item = None
        
        # Cargar imagen de fondo
        self.load_background_image()
    
    def load_background_image(self):
        """Carga una imagen de fondo"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Seleccionar plano base", "", "Imágenes (*.png *.jpg *.jpeg *.bmp *.gif)"
        )
        if file_path:
            pixmap = QPixmap(file_path)
            if not pixmap.isNull():
                item = QGraphicsPixmapItem(pixmap)
                item.setZValue(-1)
                self.scene.addItem(item)
                self.controller.set_file_path(file_path)
            else:
                print(f"Error: No se pudo cargar la imagen '{file_path}'.")
    
    def wheelEvent(self, event):
        """Maneja el evento de scroll del mouse para zoom"""
        if self.controller:
            self.controller.handle_wheel_event(event)
        else:
            super().wheelEvent(event)
    
    def mousePressEvent(self, event):
        """Maneja el evento de presionar el mouse"""
        if self.controller:
            # Si está en modo editable, permitir que los items manejen el evento primero
            if self.controller.model.editable_mode:
                super().mousePressEvent(event)
                return
            
            scene_pos = self.mapToScene(event.pos())
            self.controller.handle_mouse_press(event, scene_pos)
        else:
            super().mousePressEvent(event)
    
    def mouseReleaseEvent(self, event):
        """Maneja el evento de liberar el mouse"""
        if self.controller:
            # Si está en modo editable, permitir que los items manejen el evento primero
            if self.controller.model.editable_mode:
                super().mouseReleaseEvent(event)
                return
                
            if event.button() == Qt.LeftButton:
                scene_pos = self.mapToScene(event.pos())
                self.controller.handle_mouse_release(event, scene_pos)
        else:
            super().mouseReleaseEvent(event)
    
    def mouseMoveEvent(self, event):
        """Maneja el evento de mover el mouse"""
        if self.controller:
            # Si está en modo editable, permitir que los items manejen el evento primero
            if self.controller.model.editable_mode:
                super().mouseMoveEvent(event)
                return
                
            scene_pos = self.mapToScene(event.pos())
            self.controller.handle_mouse_move(event, scene_pos)
        else:
            super().mouseMoveEvent(event)
    
    def keyPressEvent(self, event):
        """Maneja el evento de presionar una tecla"""
        if self.controller:
            handled = self.controller.handle_key_press(event)
            if not handled:
                super().keyPressEvent(event)
        else:
            super().keyPressEvent(event)
    
    def create_path_item(self, path, pen):
        """Crea un item de path en la escena"""
        self.path_item = self.scene.addPath(path, pen)
        return self.path_item
    
    def update_path_item(self, path):
        """Actualiza el path item actual"""
        if self.path_item:
            self.path_item.setPath(path)
    
    def create_temp_path_item(self, path, pen):
        """Crea un item de path temporal"""
        if self.temp_path_item:
            self.scene.removeItem(self.temp_path_item)
        self.temp_path_item = self.scene.addPath(path, pen)
        return self.temp_path_item
    
    def remove_temp_path_item(self):
        """Elimina el item de path temporal"""
        if self.temp_path_item:
            self.scene.removeItem(self.temp_path_item)
            self.temp_path_item = None
    
    def create_selection_rect(self, rect, pen):
        """Crea un rectángulo de selección"""
        if self.select_rect_item:
            self.scene.removeItem(self.select_rect_item)
        self.select_rect_item = self.scene.addRect(rect, pen)
        return self.select_rect_item
    
    def remove_selection_rect(self):
        """Elimina el rectángulo de selección"""
        if self.select_rect_item:
            self.scene.removeItem(self.select_rect_item)
            self.select_rect_item = None
    
    def remove_path_item(self):
        """Elimina el item de path actual"""
        if self.path_item:
            self.scene.removeItem(self.path_item)
            self.path_item = None
    
    def add_editable_item(self, editable_item):
        """Añade un item editable a la escena"""
        self.scene.addItem(editable_item)
    
    def apply_zoom(self, scale_factor):
        """Aplica zoom a la vista"""
        self.scale(scale_factor, scale_factor)
    
    def set_drag_mode(self, mode):
        """Establece el modo de arrastre"""
        self.setDragMode(mode)
    
    def highlight_lines_in_rect(self, rect, highlight_color):
        """Resalta las líneas dentro del rectángulo"""
        for item in self.scene.items():
            if isinstance(item, QGraphicsPolygonItem):
                polygon = item.polygon()
                for i in range(len(polygon) - 1):
                    p1, p2 = polygon[i], polygon[i + 1]
                    if rect.contains(p1) and rect.contains(p2):
                        line_item = QGraphicsLineItem(QLineF(p1, p2))
                        line_item.setPen(QPen(highlight_color, 2))
                        self.scene.addItem(line_item)

            elif isinstance(item, QGraphicsPathItem):
                path = item.path()
                for i in range(0, int(path.elementCount()) - 1):
                    e1 = path.elementAt(i)
                    e2 = path.elementAt(i + 1)
                    p1, p2 = QPointF(e1.x, e1.y), QPointF(e2.x, e2.y)
                    if rect.contains(p1) and rect.contains(p2):
                        line_item = QGraphicsLineItem(QLineF(p1, p2))
                        line_item.setPen(QPen(highlight_color, 2))
                        self.scene.addItem(line_item)

            elif isinstance(item, QGraphicsLineItem):
                line = item.line()
                if rect.contains(line.p1()) and rect.contains(line.p2()):
                    pen = QPen(highlight_color, 2)
                    item.setPen(pen)