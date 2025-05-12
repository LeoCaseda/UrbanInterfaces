from PyQt5.QtWidgets import QGraphicsPathItem, QGraphicsEllipseItem
from PyQt5.QtGui import QPainterPath, QPen
from PyQt5.QtCore import QPointF, Qt

class HandleItem(QGraphicsEllipseItem):
    def __init__(self, pos, parent=None):
        super().__init__(-4, -4, 8, 8)
        self.setBrush(Qt.red)
        self.setParentItem(parent)
        self.setPos(pos)
        self.setFlag(self.ItemIsMovable)
        self.setFlag(self.ItemSendsGeometryChanges)

    def itemChange(self, change, value):
        if change == self.ItemPositionChange and self.parentItem():
            self.parentItem().updatePathFromHandles()
        return super().itemChange(change, value)

class EditablePathItem(QGraphicsPathItem):
    def __init__(self, path, pen=None):
        super().__init__(path)
        self.pen = pen or QPen(Qt.black, 2)
        self.setPen(self.pen)
        self.handles = []
        self.editable = False
        self.createHandlesFromPath(path)

    def createHandlesFromPath(self, path):
        self.handles.clear()
        for i in range(path.elementCount()):
            pt = path.elementAt(i)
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
