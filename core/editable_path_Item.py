from PyQt5.QtWidgets import QGraphicsPathItem, QGraphicsEllipseItem, QGraphicsLineItem
from PyQt5.QtGui import QPainterPath, QPen
from PyQt5.QtCore import QPointF, Qt, QLineF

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
    def __init__(self, path, pen=None):
        super().__init__(path)
        self.pen = pen or QPen(Qt.red, 2)
        self.setPen(self.pen)
        self.handles = []
        self.editable = False
        self.createHandlesFromPath(path)

    def createHandlesFromPath(self, path):
        self.handles.clear()
        for i in range(path.elementCount()-1):  # Podria implementar un paso de 2,3,4,5,n... para no generar tantos handleItem, 
            pt = path.elementAt(i)              # como problema tenemos la generacion de polilinea
            pos = QPointF(pt.x, pt.y)
            handle = HandleItem(pos, parent=self)
            handle.setVisible(self.editable)
            self.handles.append(handle)

    def updatePathFromHandles(self):
        new_path = QPainterPath()
        if self.handles:
            new_path.moveTo(self.handles[0].pos())
            for h in self.handles[1:]:
                new_path.lineTo(h.pos())
            new_path.closeSubpath()
        self.setPath(new_path)

    def setEditable(self, editable):
        self.editable = editable
        for h in self.handles:
            h.setVisible(editable)
