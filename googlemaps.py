from PyQt5.QtWidgets import (
    QApplication, QGraphicsView, QGraphicsScene, QGraphicsPathItem,
    QGraphicsEllipseItem, QMainWindow
)
from PyQt5.QtGui import QPainterPath, QPen
from PyQt5.QtCore import Qt, QPointF
import sys

class HandleItem(QGraphicsEllipseItem):
    def __init__(self, pos, parent=None):
        super().__init__(-4, -4, 8, 8)
        self.setBrush(Qt.red)
        self.setParentItem(parent)
        self.setPos(pos)
        self.setFlag(self.ItemIsMovable)
        self.setFlag(self.ItemSendsGeometryChanges)
        self.setAcceptedMouseButtons(Qt.LeftButton)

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

class MyView(QGraphicsView):
    def __init__(self):
        super().__init__()
        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)
        self.points = []
        self.temp_path_item = None
        self.final_path_item = None

    def mousePressEvent(self, event):
        if self.final_path_item and self.final_path_item.editable:
            print("hola")
            super().mousePressEvent(event)
            return
        if event.button() == Qt.LeftButton:
            scene_pos = self.mapToScene(event.pos())
            self.points.append(scene_pos)
            path = QPainterPath()
            path.moveTo(self.points[0])
            for pt in self.points[1:]:
                path.lineTo(pt)
            if self.temp_path_item:
                self.scene.removeItem(self.temp_path_item)
            self.temp_path_item = self.scene.addPath(path, QPen(Qt.blue, 2))
        else:
            super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Return and len(self.points) > 2:
            path = QPainterPath()
            path.moveTo(self.points[0])
            for pt in self.points[1:]:
                path.lineTo(pt)
            path.closeSubpath()
            if self.temp_path_item:
                self.scene.removeItem(self.temp_path_item)
                self.temp_path_item = None
            if self.final_path_item:
                self.scene.removeItem(self.final_path_item)
            self.final_path_item = EditablePathItem(path)
            self.scene.addItem(self.final_path_item)
            self.points.clear()
        elif event.key() == Qt.Key_E and self.final_path_item:
            self.final_path_item.setEditable(True)
        else:
            super().keyPressEvent(event)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Editor de forma editable")
        self.resize(800, 600)
        self.view = MyView()
        self.setCentralWidget(self.view)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())

