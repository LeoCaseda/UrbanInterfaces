from PyQt5.QtWidgets import (
    QApplication, QGraphicsView, QGraphicsScene, QGraphicsPixmapItem, QGraphicsPolygonItem, 
    QFileDialog, QGraphicsLineItem, QGraphicsPathItem
)
from PyQt5.QtGui import QPixmap, QPen, QColor, QPainter, QPainterPath
from PyQt5.QtCore import Qt, QLineF, QPointF, QRectF
from Editable_path_Item import EditablePathItem
from Shape import Shape
import sys


class DrawingView(QGraphicsView):
    def __init__(self):
        super().__init__()

        # Crear la escena y establecerla
        self.scene = QGraphicsScene()
        self.setScene(self.scene)

        # Herramientas de vista
        self.file_path = None
        
        # Cargar imagen de fondo
        self.load_background_image()  
        
        # Configurar renderizado y transformación
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        
        # Escala de zoom
        self.scale_factor = 1.15

        # Herramientas de dibujo
        self_shape_id = 0
        self.draw_mode = "Freehand"  # Valor por defecto
        self.is_drawing = False 
        self.shape = None
        self.point_list = []
        
        
        
        self.pen = QPen(Qt.black, 2)  # Configuro el lapiz para dibujar
        self.temp_pen = QPen(Qt.red, 2, Qt.DashLine)
        
        
        
        
        self.drawing_path = None
        self.path_item = None
        self.drawing_temp_path = None
        self.temp_path_item = None
        self.current_coord = None
        self.editable_mode = False
        self.shape_path = []
        
        self.select_start = None
        self.select_rect_item = None 
        self.color = "Black"  


#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#////////////////////////////////////////////////////   CÓDIGO DE ZOOM Y PANEO   ////////////////////////////////////////////////////////////////////
#////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////


    def load_background_image(self):
        self.file_path, _ = QFileDialog.getOpenFileName(
            self, "Seleccionar plano base", "", "Imágenes (*.png *.jpg *.jpeg *.bmp *.gif)"
        )
        if self.file_path:
            pixmap = QPixmap(self.file_path)
            if not pixmap.isNull():
                item = QGraphicsPixmapItem(pixmap)
                item.setZValue(-1)
                self.scene.addItem(item)
            else:
                print(f"Error: No se pudo cargar la imagen '{self.file_path}'.")

    
    def wheelEvent(self, event):
        if event.angleDelta().y() > 0 and QApplication.keyboardModifiers() == Qt.ControlModifier:
            self.scale(self.scale_factor, self.scale_factor)
        elif (event.angleDelta().y() < 0 and QApplication.keyboardModifiers() == Qt.ControlModifier):
            self.scale(1 / self.scale_factor, 1 / self.scale_factor)


#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////   CÓDIGO DE MANEJO MENU   ////////////////////////////////////////////////////////////////////
#////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
    
    # Seteo el modo de acuerdo al menu "Dibujar"
    def set_draw_mode(self, mode):
        self.draw_mode = mode
    
    
    # Hasta nuevo aviso queda sin utilidad porque se deduce el color del valor de borde
    def set_draw_color(self, color):
        self.pen.setColor(QColor(color))   # Cambiar el color
        self.color = color

    def set_edge_value(self, edge):
        self.edge_value = edge
        self.pen.setColor(QColor("Black"))
        self.color = "Black"
        if (edge >= 0):
            self.pen.setColor(QColor("Red"))
            self.color = "Red"
            

#////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   CÓDIGO DE DIBUJO   ///////////////////////////////////////////////////////////////////////
#////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////


    def mousePressEvent(self, event):
        scene_pos = self.mapToScene(event.pos())
        if event.button() == Qt.LeftButton and not self.editable_mode:
            if self.draw_mode == "Freehand":
                self.is_drawing = True
                self.point_list.append(scene_pos, self.color, self.edge_value)
                # Continuar...
                
                self.drawing_path = QPainterPath(scene_pos)
                if self.path_item:
                    self.scene.removeItem(self.path_item)
                self.path_item = self.scene.addPath(self.drawing_path, self.pen)
            elif self.draw_mode == "Polyline":
                if self.path_item is None:
                    self.drawing_path = QPainterPath(scene_pos)
                    self.path_item = self.scene.addPath(self.drawing_path, self.pen)
                else:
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
                self.editable_item = EditablePathItem(self.path_item.path(), pen=self.pen)
                self.scene.removeItem(self.path_item)
                self.scene.addItem(self.editable_item)
                self.shape_path.append(self.editable_item)
                self.path_item = None  # actualizar referencia
            elif self.draw_mode == "Select" and self.select_start:
                scene_pos = self.mapToScene(event.pos())
                selection_rect = QRectF(self.select_start, scene_pos).normalized()

                # Buscar todos los path dentro del rectángulo
                for item in self.shape_path:
                    if selection_rect.contains(item.sceneBoundingRect()):
                        item.pen.setColor(QColor(self.color))
                        item.setPen(item.pen)
                                        
                # Limpiar rectángulo de selección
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
        if event.key() == Qt.Key_Return and self.draw_mode == "Polyline" and self.path_item.path().elementCount() > 2:
            self.drawing_path.closeSubpath()
            self.path_item.setPath(self.drawing_path)
            if self.temp_path_item:
                self.scene.removeItem(self.temp_path_item)
            self.editable_item = EditablePathItem(self.path_item.path(), pen=self.pen)
            self.scene.removeItem(self.path_item)
            self.scene.addItem(self.editable_item)
            self.path_item = None
            self.temp_path_item = None
            self.current_coord = None
            self.shape_path.append(self.editable_item)
        elif event.key() == Qt.Key_Return and self.draw_mode == "Freehand":
            self.path_item = None
        elif event.key() == Qt.Key_E:
            self.editable_mode = not self.editable_mode
            for path in self.shape_path:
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
                        line_item.setPen(QPen(self.highlight_color, 2))
                        self.scene.addItem(line_item)

            elif isinstance(item, QGraphicsPathItem):
                path = item.path()
                for i in range(0, int(path.elementCount()) - 1):
                    e1 = path.elementAt(i)
                    e2 = path.elementAt(i + 1)
                    p1, p2 = QPointF(e1.x, e1.y), QPointF(e2.x, e2.y)
                    if rect.contains(p1) and rect.contains(p2):
                        line_item = QGraphicsLineItem(QLineF(p1, p2))
                        line_item.setPen(QPen(self.highlight_color, 2))
                        self.scene.addItem(line_item)

            elif isinstance(item, QGraphicsLineItem):
                line = item.line()
                if rect.contains(line.p1()) and rect.contains(line.p2()):
                    pen = QPen(self.highlight_color, 2)
                    item.setPen(pen)


# Punto de entrada principal
if __name__ == "__main__":
    app = QApplication(sys.argv)
    view = DrawingView()
    view.setWindowTitle("Shape App")
    view.show()
    sys.exit(app.exec_())