from PyQt5.QtWidgets import QGraphicsPathItem, QGraphicsEllipseItem, QGraphicsLineItem
from PyQt5.QtGui import QPainterPath, QPen, QColor
from PyQt5.QtCore import QPointF, Qt

class HandleItem(QGraphicsEllipseItem):
    def __init__(self, pos, parent=None):
        super().__init__(-4, -4, 8, 8)
        self.setBrush(Qt.red)
        self.setParentItem(parent)
        self.setPos(pos)
        self.setFlag(self.ItemIsMovable, False)  # Desactivar el movimiento automático sino toma cualquier coordenada
        self.setAcceptedMouseButtons(Qt.LeftButton)
        self._dragging = False
        self._last_mouse_pos = None

    def mousePressEvent(self, event):
        self._dragging = True
        self._last_mouse_pos = event.scenePos()
        event.accept()

    def mouseMoveEvent(self, event):
        if self._dragging:
            new_pos = event.scenePos()
            delta = new_pos - self._last_mouse_pos
            self.setPos(self.pos() + delta)
            self._last_mouse_pos = new_pos
            if self.parentItem():
                self.parentItem().updatePathFromHandles()
        event.accept()

    def mouseReleaseEvent(self, event):
        self._dragging = False
        self._last_mouse_pos = None
        event.accept()


class EditablePathItem(QGraphicsPathItem):
    def __init__(self, points, parent = None):
        super().__init__(parent)
        self.pen =QPen(Qt.black, 2)
        self.pen.setColor(QColor(color))
        self.setPen(self.pen)
        self.handles = []
        self.editable = False
        self.createHandlesFromPath(points)

    def createHandlesFromPath(self, path):
        self.handles.clear()
        for i in range(path.elementCount()-1):  # Podria implementar un paso de 2,3,4,5,n... para no generar tantos handleItem, 
            pt = path.elementAt(i)              # como problema tenemos la generacion de polilinea
            pos = QPointF(pt.x, pt.y)
            handle = HandleItem(pos, parent=self)
            handle.setVisible(self.editable)
            self.handles.append(handle)

    def updatePathFromHandles(self):
        # Eliminar líneas viejas si existen
        if hasattr(self, "line_items"):
            for line in self.line_items:
                self.scene().removeItem(line)
        self.line_items = []

        # Crear nuevas líneas entre los manejadores (handles)
        if self.handles and len(self.handles) > 1:
            pen = QPen(QColor("black"), 2)
            n = len(self.handles)
            for i in range(n):
                p1 = self.handles[i].pos()
                p2 = self.handles[(i + 1) % n].pos()  # cerrar la figura
                line = QGraphicsLineItem(p1.x(), p1.y(), p2.x(), p2.y())
                line.setPen(pen)
                line.setZValue(-1)  # poner debajo de los nodos
                self.scene().addItem(line)
                self.line_items.append(line)
                
    def setEditable(self, editable):
        self.editable = editable
        for h in self.handles:
            h.setVisible(editable)
