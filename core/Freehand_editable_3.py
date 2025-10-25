# -*- coding: utf-8 -*-
# freehand_overlay_colored.py
# PyQt5: pip install PyQt5

from PyQt5.QtCore import QRectF, pyqtSignal, QPointF, Qt
from PyQt5.QtGui import QPainterPath, QPen, QBrush, QColor, QTransform, QPainter
from PyQt5.QtWidgets import (
    QApplication, QGraphicsObject, QGraphicsPathItem, QGraphicsView,
    QGraphicsScene, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QPushButton,
    QLabel, QDoubleSpinBox, QSpinBox, QCheckBox, QColorDialog, QMessageBox
)
import math


# ========================= HandleItem (nodo editable) =========================
class HandleItem(QGraphicsObject):
    positionChanged = pyqtSignal(QPointF)
    penToNextChanged  = pyqtSignal(QPen)

    def __init__(self, center: QPointF, radius: float = 4.0, pen_to_next: QPen = None, parent=None):
        super().__init__(parent)
        self._r = float(radius)
        self._brush = QBrush(QColor("#4aa3ff"))
        self._pen = QPen(QColor("#1f6fb2"), 1.0)
        self._pen_to_next = QPen(pen_to_next) if pen_to_next is not None else QPen(Qt.black)
        self.setPos(center)
        self.setAcceptedMouseButtons(Qt.LeftButton)
        self.setFlag(self.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(self.GraphicsItemFlag.ItemIsSelectable, True)
        self.setFlag(self.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self.setZValue(10)

    def boundingRect(self) -> QRectF:
        r = self._r
        return QRectF(-r - 1, -r - 1, 2 * r + 2, 2 * r + 2)

    def shape(self):
        p = QPainterPath()
        p.addEllipse(QRectF(-self._r, -self._r, 2 * self._r, 2 * self._r))
        return p

    def paint(self, painter, option, widget=None):
        painter.setBrush(self._brush)
        painter.setPen(self._pen)
        painter.drawEllipse(QRectF(-self._r, -self._r, 2 * self._r, 2 * self._r))

    def itemChange(self, change, value):
        if change == self.GraphicsItemChange.ItemPositionHasChanged:
            self.positionChanged.emit(self.pos())
        return super().itemChange(change, value)

    def setEditable(self, editable: bool):
        self.setVisible(editable)
        self.setFlag(self.GraphicsItemFlag.ItemIsMovable, editable)

    def setPenToNext(self, pen: QPen):
        self._pen_to_next = QPen(pen)
        self.penToNextChanged.emit(self._pen_to_next)

    def penToNext(self) -> QPen:
        return QPen(self._pen_to_next)


# ========================= SegmentItem (tramo independiente) ==================
class SegmentItem(QGraphicsPathItem):
    def __init__(self, h1: HandleItem, h2: HandleItem, parent=None):
        super().__init__(parent)
        self._h1 = h1
        self._h2 = h2
        self.setZValue(5)
        self.setAcceptHoverEvents(True)
        self.setAcceptedMouseButtons(Qt.LeftButton | Qt.RightButton)

        self._h1.positionChanged.connect(self._update_path)
        self._h2.positionChanged.connect(self._update_path)
        self._h1.penToNextChanged.connect(self._update_pen)

        self._update_path()
        self._update_pen()

    def _update_path(self):
        p = QPainterPath(self._h1.pos())
        p.lineTo(self._h2.pos())
        self.setPath(p)

    def _update_pen(self):
        pen = self._h1.penToNext()
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        self.setPen(pen)

    def mouseDoubleClickEvent(self, event):
        parent = self.parentItem()
        if hasattr(parent, "_on_segment_double_clicked"):
            scene_p = self.mapToScene(event.pos())
            parent._on_segment_double_clicked(self, scene_p)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            col = QColorDialog.getColor(self.pen().color(), None, "Elegí color de este tramo")
            if col.isValid():
                p = self._h1.penToNext()
                p.setColor(col)
                p.setWidthF(max(1.0, p.widthF()))
                self._h1.setPenToNext(p)  # esto ya disparará _update_pen
            event.accept()
            return
        super().mousePressEvent(event)

    @property
    def handles(self):
        return self._h1, self._h2


# ========================= EditablePathItem (contenedor) ======================
class EditablePathItem(QGraphicsObject):
    segmentAdded = pyqtSignal(QGraphicsPathItem)

    def __init__(self, pen: QPen, first_point: QPointF, shape_type: str, parent=None):
        super().__init__(parent)
        self._shape_type = str(shape_type)
        self._handles = []   # list[HandleItem]
        self._segments = []  # list[SegmentItem]
        self._closed = False
        self._editing = True  # <-- estado interno
        self._default_pen = QPen(pen)
        h0 = HandleItem(first_point, radius=4.0, parent=self, pen_to_next=self._default_pen)
        self._handles.append(h0)
        self.setFlag(self.GraphicsItemFlag.ItemHasNoContents, True)

    # lectura de estado actual
    def current_points(self):
        return [h.pos() for h in self._handles]

    def current_closed(self):
        return self._closed

    def current_segment_pen(self, i):
        """Pen del tramo i (del handle i hacia i+1; en cerrado el último hacia 0)."""
        return self._handles[i].penToNext()

    # QGraphicsObject
    def boundingRect(self) -> QRectF:
        if not self._handles and not self._segments:
            return QRectF(0, 0, 0, 0)
        rect = None
        for it in [*self._handles, *self._segments]:
            r = it.mapToParent(it.boundingRect()).boundingRect()
            rect = r if rect is None else rect.united(r)
        return rect if rect is not None else QRectF(0, 0, 0, 0)

    def paint(self, painter, option, widget=None):
        pass

    def setEditable(self, editable: bool):
        self._editing = bool(editable)
        # handles ON/OFF
        for h in self._handles:
            h.setEditable(self._editing)
        # eventos de mouse en segmentos
        buttons = (Qt.LeftButton | Qt.RightButton) if self._editing else Qt.NoButton
        for s in self._segments:
            s.setAcceptedMouseButtons(buttons)
            s.setVisible(self._editing)  # <<< al apagar edición, oculto línea base

    def add_point(self, pt: QPointF, pen: QPen) -> QGraphicsPathItem:
        if self._closed:
            return None
        h_new = HandleItem(pt, radius=4.0, parent=self, pen_to_next=self._default_pen)
        if self._handles:
            h_new.setEditable(self._handles[0].isVisible())
        if self._handles:
            h_last = self._handles[-1]
            h_last.setPenToNext(pen)
            seg = SegmentItem(h_last, h_new, parent=self)
            # respetar estado de edición/visibilidad actual:
            buttons = (Qt.LeftButton | Qt.RightButton) if self._editing else Qt.NoButton
            seg.setAcceptedMouseButtons(buttons)
            seg.setVisible(self._editing)  # <<< si edición OFF, no se ve el segmento base
            self._segments.append(seg)
            self.segmentAdded.emit(seg)
        self._handles.append(h_new)
        self.prepareGeometryChange()
        return self._segments[-1] if self._segments else None

    def close(self, pen: QPen) -> QGraphicsPathItem:
        if self._closed or len(self._handles) < 2:
            return None
        h_first = self._handles[0]
        h_last  = self._handles[-1]
        h_last.setPenToNext(pen)
        seg = SegmentItem(h_last, h_first, parent=self)
        # respetar estado de edición/visibilidad actual:
        buttons = (Qt.LeftButton | Qt.RightButton) if self._editing else Qt.NoButton
        seg.setAcceptedMouseButtons(buttons)
        seg.setVisible(self._editing)  # <<< idem
        self._segments.append(seg)
        self._closed = True
        self.segmentAdded.emit(seg)
        self.prepareGeometryChange()
        return seg

    def remove_handle(self, handle: 'HandleItem'):
        if handle not in self._handles:
            return
        if len(self._handles) <= 2:
            return
        self._handles.remove(handle)
        handle.setParentItem(None)
        if self._closed and len(self._handles) < 3:
            self._closed = False
        self._rebuild_segments()

    def _rebuild_segments(self):
        for seg in list(self._segments):
            seg.setParentItem(None)
        self._segments.clear()
        n = len(self._handles)
        if n < 2:
            self.prepareGeometryChange()
            return
        for i in range(n - 1):
            s = SegmentItem(self._handles[i], self._handles[i+1], parent=self)
            # respetar estado de edición/visibilidad actual:
            buttons = (Qt.LeftButton | Qt.RightButton) if self._editing else Qt.NoButton
            s.setAcceptedMouseButtons(buttons)
            s.setVisible(self._editing)  # <<< idem
            self._segments.append(s)
        if self._closed and n >= 2:
            s = SegmentItem(self._handles[-1], self._handles[0], parent=self)
            buttons = (Qt.LeftButton | Qt.RightButton) if self._editing else Qt.NoButton
            s.setAcceptedMouseButtons(buttons)
            s.setVisible(self._editing)  # <<< idem
            self._segments.append(s)
        self.prepareGeometryChange()

    def _on_segment_double_clicked(self, segment: 'SegmentItem', scene_pos: QPointF):
        if self._closed is True and len(self._handles) < 3:
            return
        h1, h2 = segment.handles
        new_pt = _project_point_on_segment(scene_pos, h1.pos(), h2.pos())
        old_pen = h1.penToNext()
        h_new = HandleItem(new_pt, radius=4.0, parent=self, pen_to_next=old_pen)
        h_new.setEditable(h1.isVisible())
        i1 = self._handles.index(h1)
        i2 = self._handles.index(h2)
        insert_at = i1 + 1 if ((i2 == i1 + 1) or (i1 == len(self._handles)-1 and i2 == 0)) else min(i1, i2) + 1
        self._handles.insert(insert_at, h_new)
        self._rebuild_segments()

    def isClosed(self) -> bool:
        return self._closed

    def handles(self):
        return list(self._handles)

    def segments(self):
        return list(self._segments)


# =============================== helpers geométricos ===============================
def _project_point_on_segment(p: QPointF, a: QPointF, b: QPointF) -> QPointF:
    ax, ay = a.x(), a.y()
    bx, by = b.x(), b.y()
    px, py = p.x(), p.y()
    abx, aby = (bx-ax), (by-ay)
    ab2 = abx*abx + aby*aby
    if ab2 <= 1e-12:
        return QPointF(ax, ay)
    apx, apy = (px-ax), (py-ay)
    t = (apx*abx + apy*aby) / ab2
    t = max(0.0, min(1.0, t))
    return QPointF(ax + t*abx, ay + t*aby)

def _dist2(a: QPointF, b: QPointF) -> float:
    dx, dy = a.x()-b.x(), a.y()-b.y()
    return dx*dx + dy*dy


# =============================== Simplificación / Suavizado ========================
def filter_min_step(points, min_step=2.0):
    if not points: return []
    out = [points[0]]
    ms2 = min_step*min_step
    for p in points[1:]:
        if _dist2(p, out[-1]) >= ms2:
            out.append(p)
    return out

def _perp_dist(p, a, b):
    ax, ay, bx, by, px, py = a.x(), a.y(), b.x(), b.y(), p.x(), p.y()
    vx, vy = bx-ax, by-ay
    if vx*vx + vy*vy == 0:
        return math.hypot(px-ax, py-ay)
    t = ((px-ax)*vx + (py-ay)*vy)/(vx*vx + vy*vy)
    t = max(0.0, min(1.0, t))
    qx, qy = ax + t*vx, ay + t*vy
    return math.hypot(px-qx, py-qy)

def simplify_rdp(points, epsilon=2.5):
    if len(points) < 3:
        return list(points)
    a, b = points[0], points[-1]
    dmax, idx = 0.0, 0
    for i in range(1, len(points)-1):
        d = _perp_dist(points[i], a, b)
        if d > dmax:
            idx, dmax = i, d
    if dmax > epsilon:
        left = simplify_rdp(points[:idx+1], epsilon)
        right = simplify_rdp(points[idx:], epsilon)
        return left[:-1] + right
    else:
        return [a, b]

def smooth_chaikin(points, iters=1, closed=False):
    if len(points) < 3:
        return list(points)
    pts = list(points)
    for _ in range(iters):
        out = []
        N = len(pts)
        rng = range(N) if closed else range(N-1)
        for i in rng:
            p = pts[i]
            q = pts[(i+1) % N]
            Q = QPointF(0.75*p.x()+0.25*q.x(), 0.75*p.y()+0.25*q.y())
            R = QPointF(0.25*p.x()+0.75*q.x(), 0.25*p.y()+0.75*q.y())
            out += [Q, R]
        if not closed:
            out.insert(0, pts[0])
            out.append(pts[-1])
        pts = out
    return pts


# =============================== Overlay coloreado (opción B) ======================
class ColoredOverlay:
    """
    Dibuja la curva suavizada como *muchos* sub-tramos de un QPainterPath,
    agrupados por *segmento base dominante* para respetar colores por tramo.
    No interfiere con la edición (no destructivo).
    """
    def __init__(self, scene, editable_item: EditablePathItem, chaikin_iters=0,
                 sample_step_px=3.0, z_overlay=4):
        self.scene = scene
        self.editable = editable_item
        self.chaikin_iters = int(chaikin_iters)
        self.sample_step = float(sample_step_px)
        self._items = []  # QGraphicsPathItem para los subtramos coloreados

        # hook a cambios de geometría/color
        self.editable.segmentAdded.connect(lambda _: self._hook_all_handles_and_segments())
        self._hook_all_handles_and_segments()

        # primer dibujo
        self.update_overlay()

    def _hook_all_handles_and_segments(self):
        # Re-enganchar todos los handles
        for h in self.editable.handles():
            try:
                h.positionChanged.disconnect(self.update_overlay)
            except Exception:
                pass
            h.positionChanged.connect(self.update_overlay)

            # enterarse cuando cambia el pen/color hacia el siguiente
            try:
                h.penToNextChanged.disconnect(self.update_overlay)
            except Exception:
                pass
            h.penToNextChanged.connect(self.update_overlay)

    def set_chaikin_iters(self, iters: int):
        self.chaikin_iters = int(iters)
        self.update_overlay()

    def clear(self):
        for it in self._items:
            if it.scene(): self.scene.removeItem(it)
        self._items.clear()

    def update_overlay(self):
        pts = self.editable.current_points()
        closed = self.editable.current_closed()
        if not pts or len(pts) < 2:
            self.clear()
            return

        # 1) curva suavizada (no destructivo)
        curve = smooth_chaikin(pts, iters=self.chaikin_iters, closed=closed) if self.chaikin_iters > 0 else pts

        # 2) muestrear la curva en puntos espaciados ~sample_step
        curve_samples = resample_polyline(curve, closed, step=self.sample_step)

        # 3) para cada sample, índice de segmento base más cercano
        seg_indices = map_samples_to_base_segments(curve_samples, pts, closed)

        # 4) agrupar por runs consecutivos de mismo segmento → pintar con su color
        self.clear()
        if len(curve_samples) < 2:
            return
        i0 = 0
        for i in range(1, len(curve_samples)):
            if seg_indices[i] != seg_indices[i-1]:
                self._add_path(curve_samples[i0:i+1], self.editable.current_segment_pen(seg_indices[i-1]))
                i0 = i
        # último run
        self._add_path(curve_samples[i0:], self.editable.current_segment_pen(seg_indices[-1]))

    def _add_path(self, pts, pen):
        if len(pts) < 2:
            return
        p = QPainterPath(pts[0])
        for q in pts[1:]:
            p.lineTo(q)
        item = QGraphicsPathItem(p)
        use_pen = QPen(pen)
        use_pen.setCapStyle(Qt.RoundCap)
        use_pen.setJoinStyle(Qt.RoundJoin)
        item.setPen(use_pen)
        item.setZValue(4)
        item.setAcceptedMouseButtons(Qt.NoButton)
        self.scene.addItem(item)
        self._items.append(item)


# ------------------------------ utilidades overlay ------------------------------
def polyline_length(pts, closed=False):
    if len(pts) < 2: return 0.0
    L = 0.0
    rng = range(len(pts)) if closed else range(len(pts)-1)
    for i in rng:
        a = pts[i]
        b = pts[(i+1) % len(pts)]
        L += math.hypot(b.x()-a.x(), b.y()-a.y())
    return L

def resample_polyline(pts, closed, step=3.0):
    """Devuelve una lista de puntos re-muestreados cada 'step' px aprox."""
    if len(pts) < 2: return list(pts)
    out = [pts[0]]
    acc = 0.0
    for i in range(1, len(pts)):
        a, b = pts[i-1], pts[i]
        seg_len = math.hypot(b.x()-a.x(), b.y()-a.y())
        if seg_len == 0: continue
        t = 0.0
        while acc + seg_len >= step:
            t = (step - acc) / seg_len
            nx = a.x() + t*(b.x()-a.x())
            ny = a.y() + t*(b.y()-a.y())
            out.append(QPointF(nx, ny))
            acc = 0.0
            a = QPointF(nx, ny)
            seg_len = math.hypot(b.x()-a.x(), b.y()-a.y())
            if seg_len == 0: break
        acc += seg_len
    if closed:
        out.append(pts[0])
    return out

def map_samples_to_base_segments(samples, base_pts, closed):
    """
    Para cada punto muestreado de la curva suavizada, encuentra el índice
    del segmento base más cercano (0..N-2 en abierto, 0..N-1 en cerrado).
    """
    N = len(base_pts)
    if N < 2:
        return [0]*len(samples)
    seg_count = N if closed else (N-1)
    out = []
    for s in samples:
        best_i, best_d = 0, float('inf')
        for i in range(seg_count):
            a = base_pts[i]
            b = base_pts[(i+1) % N]
            d = point_to_segment_distance(s, a, b)
            if d < best_d:
                best_d = d
                best_i = i
        out.append(best_i)
    return out

def point_to_segment_distance(p, a, b):
    ax, ay, bx, by, px, py = a.x(), a.y(), b.x(), b.y(), p.x(), p.y()
    vx, vy = bx-ax, by-ay
    if vx*vx + vy*vy == 0:
        return math.hypot(px-ax, py-ay)
    t = ((px-ax)*vx + (py-ay)*vy)/(vx*vx + vy*vy)
    t = max(0.0, min(1.0, t))
    qx, qy = ax + t*vx, ay + t*vy
    return math.hypot(px-qx, py-qy)


# =============================== Herramienta Freehand =============================
class FreehandTool:
    def __init__(self, scene, default_pen=None,
                 min_step=2.0, rdp_eps=3.0, chaikin_iters=0,
                 max_nodes=60, auto_close=True, snap_px=12.0, force_close=False):
        self.scene = scene
        self.pen = QPen(default_pen or QPen(QColor("#1e88e5"), 2, cap=Qt.RoundCap, join=Qt.RoundJoin))
        self.min_step = float(min_step)
        self.rdp_eps = float(rdp_eps)
        self.chaikin_iters = int(chaikin_iters)  # valor inicial del overlay
        self.max_nodes = int(max_nodes)
        self.auto_close = bool(auto_close)
        self.snap_px = float(snap_px)
        self.force_close = bool(force_close)

        self._active = False
        self._raw_points = []
        this = self  # (no usado, solo para mantener similitud)
        self._rubber = None

        # Lista de (editable_item, overlay) para actualizaciones en vivo
        self.shapes = []

    def start(self, scene_pos: QPointF):
        self._active = True
        self._raw_points = [scene_pos]
        self._rubber = QGraphicsPathItem()
        self._rubber.setZValue(3)
        self._rubber.setPen(self.pen)
        self.scene.addItem(self._rubber)

    def update(self, scene_pos: QPointF):
        if not self._active:
            return
        if _dist2(scene_pos, self._raw_points[-1]) < self.min_step*self.min_step:
            return
        self._raw_points.append(scene_pos)
        p = QPainterPath(self._raw_points[0])
        for pt in self._raw_points[1:]:
            p.lineTo(pt)
        self._rubber.setPath(p)

    def finish(self, factory_editable_item, shape_type="freehand"):
        if not self._active:
            return None

        if self._rubber is not None:
            self.scene.removeItem(self._rubber)
            self._rubber = None

        pts = filter_min_step(self._raw_points, self.min_step)
        self._active = False
        self._raw_points = []

        if len(pts) < 2:
            return None

        # cierre
        pts, closed = ensure_closed(
            pts, auto_close=self.auto_close, snap_px=self.snap_px, force_close=self.force_close
        )

        # simplificación (base editable)
        base_pts = simplify_rdp(pts, epsilon=self.rdp_eps)

        # limitar nodos (seguridad)
        if self.max_nodes and len(base_pts) > self.max_nodes:
            step = max(1, len(base_pts)//self.max_nodes)
            base_pts = base_pts[::step]
            if closed and base_pts[-1] != base_pts[0]:
                base_pts.append(base_pts[0])

        if closed and len(base_pts) < 3:
            return None

        # construir item editable
        item = factory_editable_item(base_pts[0], self.pen, shape_type)
        for p in base_pts[1:]:
            item.add_point(p, self.pen)
        if closed:
            item.close(self.pen)
        self.scene.addItem(item)

        # overlay coloreado (no destructivo)
        overlay = ColoredOverlay(self.scene, item, chaikin_iters=self.chaikin_iters, sample_step_px=3.0)
        self.shapes.append((item, overlay))
        return item

    def set_chaikin_for_all(self, iters: int):
        self.chaikin_iters = int(iters)
        for _, overlay in self.shapes:
            overlay.set_chaikin_iters(iters)
            
    def set_editable(self, enabled: bool):
        """Activa/desactiva edición en TODAS las figuras creadas."""
        for item, _overlay in self.shapes:
            item.setEditable(bool(enabled))


def ensure_closed(points, auto_close=True, snap_px=12.0, force_close=False):
    if not points:
        return [], False
    if force_close:
        pts = list(points)
        if pts[-1] != pts[0]:
            pts.append(pts[0])
        return pts, True
    if not auto_close:
        return points, False
    if _dist2(points[0], points[-1]) <= snap_px*snap_px:
        pts = list(points)
        pts[-1] = points[0]
        return pts, True
    return points, False


# =============================== Vista / UI de prueba ============================
class View(QGraphicsView):
    def __init__(self, scene, freehand_tool: FreehandTool, *args, **kwargs):
        super().__init__(scene, *args, **kwargs)
        self.setRenderHint(QPainter.Antialiasing, True)  # PyQt5 enum
        self.setMouseTracking(True)
        self.setDragMode(QGraphicsView.NoDrag)
        self.freehand = freehand_tool
        self.mode_freehand = False

    def setFreehandMode(self, enabled: bool):
        self.mode_freehand = enabled
        self.setCursor(Qt.CrossCursor if enabled else Qt.ArrowCursor)
        
    def setEditableMode(self, enabled: bool):
        self.freehand.set_editable(enabled)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.mode_freehand:
            self.freehand.start(self.mapToScene(e.pos()))
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.mode_freehand and (e.buttons() & Qt.LeftButton):
            self.freehand.update(self.mapToScene(e.pos()))
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.mode_freehand:
            factory = lambda first, pen, shape: EditablePathItem(pen, first, shape)
            self.freehand.finish(factory, shape_type="freehand")
            e.accept()
            return
        super().mouseReleaseEvent(e)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Freehand (overlay coloreado + Chaikin en vivo) - PyQt5")
        self.scene = QGraphicsScene(self)
        self.scene.setSceneRect(0, 0, 1200, 800)

        self.freehand = FreehandTool(
            self.scene,
            default_pen=QPen(QColor("#2b6cb0"), 2),
            min_step=2.0,
            rdp_eps=3.0,
            chaikin_iters=0,   # overlay inicial sin suavizado
            max_nodes=120,
            auto_close=True,
            snap_px=12.0,
            force_close=False
        )

        self.view = View(self.scene, self.freehand)
        self.view.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)

        controls = self._build_controls()

        root = QWidget()
        lay = QHBoxLayout(root)
        lay.addWidget(self.view, 1)
        lay.addWidget(controls)
        self.setCentralWidget(root)
        self.resize(1200, 750)

    def _build_controls(self):
        panel = QWidget()
        v = QVBoxLayout(panel)

        btn_toggle = QPushButton("Modo Mano Alzada: OFF")
        btn_toggle.setCheckable(True)
        btn_toggle.toggled.connect(lambda on: (
            self.view.setFreehandMode(on),
            btn_toggle.setText(f"Modo Mano Alzada: {'ON' if on else 'OFF'}")
        ))
        
        
        btn_toggle_2 = QPushButton("Modo editable: ON")
        btn_toggle_2.setCheckable(True)
        btn_toggle_2.setChecked(True)
        btn_toggle_2.toggled.connect(lambda on: (
            self.view.setEditableMode(on),
            btn_toggle_2.setText(f"Modo editable: {'ON' if on else 'OFF'}")
        ))

        spin_min_step = QDoubleSpinBox()
        spin_min_step.setRange(0.1, 50.0);  spin_min_step.setSingleStep(0.5)
        spin_min_step.setValue(self.freehand.min_step)
        spin_min_step.valueChanged.connect(lambda v_: setattr(self.freehand, 'min_step', float(v_)))

        spin_rdp = QDoubleSpinBox()
        spin_rdp.setRange(0.1, 50.0);  spin_rdp.setSingleStep(0.5)
        spin_rdp.setValue(self.freehand.rdp_eps)
        spin_rdp.valueChanged.connect(lambda v_: setattr(self.freehand, 'rdp_eps', float(v_)))

        spin_chaikin = QSpinBox()
        spin_chaikin.setRange(0, 3)
        spin_chaikin.setValue(self.freehand.chaikin_iters)
        spin_chaikin.valueChanged.connect(lambda val: self.freehand.set_chaikin_for_all(int(val)))

        spin_snap = QDoubleSpinBox()
        spin_snap.setRange(0.0, 100.0); spin_snap.setSingleStep(1.0)
        spin_snap.setValue(self.freehand.snap_px)
        spin_snap.valueChanged.connect(lambda v_: setattr(self.freehand, 'snap_px', float(v_)))

        chk_auto_close = QCheckBox("Autocerrar si punta ≈ inicio (snap)")
        chk_auto_close.setChecked(self.freehand.auto_close)
        chk_auto_close.toggled.connect(lambda on: setattr(self.freehand, 'auto_close', bool(on)))

        chk_force_close = QCheckBox("Cerrar siempre al soltar")
        chk_force_close.setChecked(self.freehand.force_close)
        chk_force_close.toggled.connect(lambda on: setattr(self.freehand, 'force_close', bool(on)))

        v.addWidget(btn_toggle)
        v.addWidget(btn_toggle_2)
        v.addSpacing(10)
        v.addWidget(QLabel("Distancia mínima entre puntos (px):")); v.addWidget(spin_min_step)
        v.addWidget(QLabel("Simplificación RDP (epsilon, px):"));   v.addWidget(spin_rdp)
        v.addWidget(QLabel("Suavizado Chaikin (iteraciones 0..3):")); v.addWidget(spin_chaikin)
        v.addWidget(QLabel("Snap cierre (px):"));                   v.addWidget(spin_snap)
        v.addWidget(chk_auto_close); v.addWidget(chk_force_close)
        v.addStretch(1)
        return panel


# ==================================== main ======================================
if __name__ == "__main__":
    app = QApplication([])
    w = MainWindow()
    w.show()
    app.exec_()
