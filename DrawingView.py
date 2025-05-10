from PyQt5.QtWidgets import (
    QApplication, QGraphicsView, QGraphicsScene, QGraphicsPixmapItem, QGraphicsPolygonItem, 
    QFileDialog, QGraphicsRectItem, QGraphicsLineItem, QGraphicsPathItem
)
from PyQt5.QtGui import QPixmap, QPolygonF, QPen, QPainter, QPainterPath, QColor
from PyQt5.QtCore import Qt, QRectF, QLineF, QPointF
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
        self.draw_mode = "Polyline"  # Valor por defecto
        self.current_polygon = []   # Coordenadas del poligono actual
        self.pen = QPen(Qt.black, 2)  # Configuro el lapiz para dibujar
        self.highlight_color = QColor("red")  # color por defecto para selección
        self.is_drawing = False 
        self.polygon_item = None
        self.temp_line = None
        self.drawing_path = None
        self.path_item = None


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
#///////////////////////////////////////////////////////   CÓDIGO DE DIBUJO   ///////////////////////////////////////////////////////////////////////
#////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
    
    # Seteo el modo de acuerdo al menu "Dibujar"
    def set_draw_mode(self, mode):
        self.draw_mode = mode
        print(f"Modo de dibujo cambiado a: {mode}")
    
    # Se dibuja cuando se detecta la click izquierdo y de acuerdo al modo se procede(se pueden agregar mas modos)
    def mousePressEvent(self, event):
        scene_pos = self.mapToScene(event.pos())
        if event.button() == Qt.LeftButton:
            if self.draw_mode == "Freehand":
                # Dibujo a mano alzada
                self.is_drawing = True
                self.current_polygon = []
                self.current_polygon.append(scene_pos)
                self.drawing_path = QPainterPath(scene_pos)
                if self.path_item:
                    self.scene.removeItem(self.path_item)
                self.path_item = self.scene.addPath(self.drawing_path, self.pen)
            elif self.draw_mode == "Polyline":
                # Dibujo polilínea
                self.current_polygon.append(scene_pos)
                if self.polygon_item:
                    self.scene.removeItem(self.polygon_item)
                self.polygon_item = QGraphicsPolygonItem(QPolygonF(self.current_polygon))
                self.polygon_item.setPen(self.pen)
                self.scene.addItem(self.polygon_item)
            elif self.draw_mode == "Select" and len(self.current_polygon) < 2:
                self.current_polygon.append(scene_pos)
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.draw_mode == "Freehand" and self.is_drawing and self.drawing_path:
            scene_pos = self.mapToScene(event.pos())
            self.current_polygon.append(scene_pos)
            self.drawing_path.lineTo(scene_pos)
            self.path_item.setPath(self.drawing_path)
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.is_drawing:
            self.is_drawing = False
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Return and len(self.current_polygon) >= 3:
            self.current_polygon.append(self.current_polygon[0])  # cerrar figura
            if self.polygon_item:
                self.scene.removeItem(self.polygon_item)
            final_polygon = QGraphicsPolygonItem(QPolygonF(self.current_polygon))
            final_polygon.setPen(self.pen)
            self.scene.addItem(final_polygon)
            self.polygon_item = None
            self.current_polygon = []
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