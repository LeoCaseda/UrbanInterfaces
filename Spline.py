# PyQt5: pip install PyQt5
from PyQt5.QtWidgets import QApplication, QWidget
from PyQt5.QtGui import QPainter, QPen, QBrush, QColor, QPainterPath
from PyQt5.QtCore import Qt, QPointF

"""
Es una implementacion bastante simple para partir de esto una vez terminada la interfaz
si queremos agregar mas formas de dibujar, hayq ue ver el tema de los puntos y ver el poligono
para detectar intersecciones
"""

def _add(p, q):  return QPointF(p.x() + q.x(), p.y() + q.y())
def _sub(p, q):  return QPointF(p.x() - q.x(), p.y() - q.y())
def _mul(p, s):  return QPointF(p.x() * s, p.y() * s)

def catmull_rom_path(points, tension=1.0):
    """
    Convierte una polilínea en un QPainterPath suave usando Catmull–Rom → Bézier.
    - points: lista de QPointF (mínimo 2).
    - tension: 1.0 = estándar; <1 más tenso; >1 más laxo.
    """
    n = len(points)
    if n == 0:
        return QPainterPath()
    if n == 1:
        return QPainterPath(points[0])

    P = [points[0]] + points + [points[-1]]  # duplicar extremos

    path = QPainterPath(points[0])
    for i in range(1, n):
        p0, p1, p2, p3 = P[i-1], P[i], P[i+1], P[i+2]
        c1 = _add(p1, _mul(_sub(p2, p0), (tension/6.0)))
        c2 = _sub(p2, _mul(_sub(p3, p1), (tension/6.0)))
        path.cubicTo(c1, c2, p2)
    return path

class Lienzo(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Spline suave (PyQt5)")
        self.points = [
            QPointF(40, 180), QPointF(100, 60), QPointF(180, 120),
            QPointF(260, 40), QPointF(340, 160), QPointF(420, 90)
        ]
        self.tension = 1.0  # prueba 0.5, 1.0, 1.5…

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        # Curva
        path = catmull_rom_path(self.points, tension=self.tension)
        pen_curve = QPen(QColor("#2b6cb0"), 3)
        pen_curve.setCapStyle(Qt.RoundCap)
        pen_curve.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen_curve)
        painter.drawPath(path)

        # Puntos (opcional)
        painter.setPen(QPen(QColor("#718096"), 1))
        painter.setBrush(QBrush(QColor("#e53e3e")))
        r = 4
        for p in self.points:
            painter.drawEllipse(p, r, r)

if __name__ == "__main__":
    app = QApplication([])
    w = Lienzo()
    w.resize(480, 220)
    w.show()
    app.exec_()
