from PyQt5.QtCore import QRectF, pyqtSignal, QPointF, Qt
from PyQt5.QtGui import QPainterPath, QPen, QBrush, QColor
from PyQt5.QtWidgets import QGraphicsObject, QGraphicsPathItem, QColorDialog, QGraphicsItem
import math

# ========================= HandleItem (nodo editable) =========================
class HandleItem(QGraphicsObject):
    
    positionChanged = pyqtSignal(QPointF)
    penToNextChanged  = pyqtSignal(QPen)   # <-- nuevo: avisa cuando cambia el pen hacia el siguiente
    
    def __init__(self, center: QPointF, radius: float = 4.0,pen_to_next: QPen = None, parent=None):
        super().__init__(parent)
        self._r = float(radius)
        self._brush = QBrush(QColor("#4aa3ff"))
        self._pen = QPen(QColor("#1f6fb2"), 1.0)
        self._pen_to_next = QPen(pen_to_next) if pen_to_next is not None else QPen(Qt.black)
        self.setPos(center)
        self.setAcceptedMouseButtons(Qt.LeftButton)  # importante
        self.setFlag(self.GraphicsItemFlag.ItemIsMovable, False)
        self.setFlag(self.GraphicsItemFlag.ItemIsSelectable, True)
        self.setFlag(self.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self.setZValue(10)

    # --- QGraphicsObject requeridos ---
    def boundingRect(self) -> QRectF:
        r = self._r
        return QRectF(-r - 1, -r - 1, 2 * r + 2, 2 * r + 2)

    def shape(self):
        p = QPainterPath()
        p.addEllipse(QRectF(-self._r, -self._r, 2 * self._r, 2 * self._r))
        return p

    # --- Propaga cambios de geometría ---
    def paint(self, painter, option, widget=None):
        painter.setBrush(self._brush)
        painter.setPen(self._pen)
        painter.drawEllipse(QRectF(-self._r, -self._r, 2 * self._r, 2 * self._r))

    # --- Propaga cambios de geometría ---
    def itemChange(self, change, value):
        if change == self.GraphicsItemChange.ItemPositionHasChanged:
            self.positionChanged.emit(self.pos())
        return super().itemChange(change, value)

    def setEditable(self, editable: bool):
        self.setVisible(editable)
        self.setFlag(self.GraphicsItemFlag.ItemIsMovable, editable)

    # --- Nuevo: color/pen hacia el siguiente tramo ---
    def setPenToNext(self, pen: QPen):
        self._pen_to_next = QPen(pen)
        self.penToNextChanged.emit(self._pen_to_next)

    def penToNext(self) -> QPen:
        return QPen(self._pen_to_next)
    
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            # IMPORTANTE: seleccionar el nodo explícitamente
            self.setSelected(True)

            # (Opcional) si querés que sea selección "única" (sin Ctrl),
            # deselecciona otros items seleccionados
            sc = self.scene()
            if sc is not None and not (event.modifiers() & Qt.ControlModifier):
                for it in sc.selectedItems():
                    if it is not self:
                        it.setSelected(False)

            # Guardamos estado inicial para el drag custom
            self._drag_start_pos = QPointF(self.pos())          # coords del padre
            self._drag_start_scene = QPointF(event.scenePos())  # coords de escena

            event.accept()
            return
        super().mousePressEvent(event)


    def mouseMoveEvent(self, event):
        # Si estamos arrastrando con botón izquierdo
        if event.buttons() & Qt.LeftButton:
            parent = self.parentItem()
            if parent is not None:
                # Convertimos escena -> coords del padre (crítico)
                p0 = parent.mapFromScene(self._drag_start_scene)
                p1 = parent.mapFromScene(event.scenePos())
                delta = p1 - p0
                self.setPos(self._drag_start_pos + delta)
                event.accept()
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            event.accept()
            return
        super().mouseReleaseEvent(event)


# ========================= SegmentItem (tramo independiente) ==================
class SegmentItem(QGraphicsPathItem):
    def __init__(self, h1: HandleItem, h2: HandleItem, parent=None):
        super().__init__(parent)
        self._h1 = h1
        self._h2 = h2
        self.setZValue(5)

        # --- NUEVO: editable + drag state ---
        self._editable = False
        self._dragging_parent = False
        self._drag_start_scene = None
        self._parent_start_pos = None

        # Conexiones para actualizar cuando un handle se mueve
        self._h1.positionChanged.connect(self._update_path)
        self._h2.positionChanged.connect(self._update_path)
        self._h1.penToNextChanged.connect(self._update_pen)

        self.setAcceptHoverEvents(True)

        # --- NUEVO: por defecto no consumir mouse (hasta estar editable) ---
        self.setAcceptedMouseButtons(Qt.NoButton)

        self._update_path()
        self._update_pen()

    # --- NUEVO ---
    def setEditable(self, editable: bool):
        self._editable = bool(editable)
        # Permitimos drag (Left) y cambio color (Right) solo si editable
        self.setAcceptedMouseButtons(
            (Qt.LeftButton | Qt.RightButton) if self._editable else Qt.NoButton
        )

    def _update_path(self):
        p = QPainterPath(self._h1.pos())
        p.lineTo(self._h2.pos())
        self.setPath(p)

    def _update_pen(self):
        pen = self._h1.penToNext()
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        self.setPen(pen)

    # --- NUEVO: drag del padre (mover figura completa) ---
    def mousePressEvent(self, event):
        if not self._editable:
            return super().mousePressEvent(event)

        # Click izquierdo: iniciar drag del padre (EditablePathItem)
        if event.button() == Qt.LeftButton:
            parent = self.parentItem()  # debería ser el EditablePathItem
            if parent is not None:
                self._dragging_parent = True
                self._drag_start_scene = event.scenePos()
                self._parent_start_pos = parent.pos()
                event.accept()
                return
        if event.button() == Qt.RightButton and self._h1.isVisible():
            col = QColorDialog.getColor(self.pen().color(), None, "Elegí el color de este tramo")
            if col.isValid():
                p = self._h1.penToNext()
                p.setColor(col)
                p.setWidthF(max(1.0, p.widthF()))
                self._h1.setPenToNext(p)  # esto ya disparará _update_pen
            event.accept()
            return
        return super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging_parent and self._editable and (event.buttons() & Qt.LeftButton):
            parent = self.parentItem()
            if parent is None:
                self._dragging_parent = False
                return super().mouseMoveEvent(event)

            # Mover el parent usando delta consistente
            pp = parent.parentItem()
            if pp is not None:
                p0 = pp.mapFromScene(self._drag_start_scene)
                p1 = pp.mapFromScene(event.scenePos())
                delta = p1 - p0
                parent.setPos(self._parent_start_pos + delta)
            else:
                # parent sin padre => pos está en escena
                delta_scene = event.scenePos() - self._drag_start_scene
                parent.setPos(self._parent_start_pos + delta_scene)

            event.accept()
            return

        return super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._dragging_parent and event.button() == Qt.LeftButton:
            self._dragging_parent = False
            event.accept()
            return
        return super().mouseReleaseEvent(event)


    def mouseDoubleClickEvent(self, event):
        # Insertar punto en este tramo al hacer doble-click (si el padre lo permite)
        parent = self.parentItem()
        if hasattr(parent, "_on_segment_double_clicked") and self._h1.isVisible():
            scene_p = self.mapToScene(event.pos())
            parent._on_segment_double_clicked(self, scene_p)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    
    @property
    def handles(self):
        return self._h1, self._h2


# ========================= EditablePathItem (contenedor) ======================
class EditablePathItem(QGraphicsObject):
    
    segmentAdded = pyqtSignal(QGraphicsPathItem)  # por si te sirve capturar tramos nuevos

    def __init__(self, pen: QPen, first_point: QPointF, shape_type: str, parent=None):
        super().__init__(parent)
        self._shape_type = str(shape_type)
        self._handles = []   # type: list[HandleItem]
        self._segments = []  # type: list[SegmentItem]
        self._closed = False
        self._editing = False  # <-- estado interno
        self._base_z = self.zValue()
        
        self._default_pen = QPen(pen)  # pen por defecto para tramos nuevos

        self.min_step = 2.0
        self.rdp_eps = 3.0
        self.chaikin = 0
        
        # crear 1er handle (sin tramo aún). Su pen_to_next arranca con _default_pen.
        h0 = HandleItem(first_point, radius=4.0, parent=self, pen_to_next=self._default_pen)
        self._handles.append(h0)

        # este item no pinta contenido propio (solo hijos)
        self.setFlag(self.GraphicsItemFlag.ItemHasNoContents, True)


    # --- QGraphicsObject requeridos (no dibuja contenido propio) ---
    def boundingRect(self) -> QRectF:
        # Unión de los bounding rects de hijos
        if not self._handles and not self._segments:
            return QRectF(0, 0, 0, 0)
        rect = None
        for it in [*self._handles, *self._segments]:
            r = it.mapToParent(it.boundingRect()).boundingRect()
            rect = r if rect is None else rect.united(r)
        return rect if rect is not None else QRectF(0, 0, 0, 0)

    def paint(self, painter, option, widget=None):
        pass  # sin contenido propio


    # ------------------------ API pública ------------------------


    def setEditable(self, editable: bool):
        self._editing = editable

        # --- Bring to front cuando está editable ---
        if editable:
            self.setZValue(1000)
        else:
            self.setZValue(getattr(self, "_base_z", 0))

        for h in self._handles:
            h.setEditable(editable)
            # handles siempre arriba de todo dentro de la figura
            h.setZValue(2000 if editable else 10)

        for s in self._segments:
            s.setEditable(editable)
            # segmentos por debajo de handles pero arriba de otras cosas
            s.setZValue(1500 if editable else 5)

        self.update()


    def add_point(self, pt: QPointF, pen: QPen) -> QGraphicsPathItem:
        if self._closed:
            return None

        h_new = HandleItem(pt, radius=4.0, parent=self, pen_to_next=self._default_pen)
        
        
        # hereda estado de edición actual (por si está oculto)
        if self._handles:
            h_new.setEditable(self._handles[0].isVisible())
        if self._handles:
            h_last = self._handles[-1]
            # El color del tramo h_last -> h_new viene del handle origen:
            h_last.setPenToNext(pen)               # <-- guardamos el color en el handle
            seg = SegmentItem(h_last, h_new, parent=self)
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
        # El color del tramo de cierre (h_last -> h_first) lo determina h_last:
        h_last.setPenToNext(pen)
        seg = SegmentItem(h_last, h_first, parent=self)
        self._segments.append(seg)
        self._closed = True
        self.segmentAdded.emit(seg)
        self.prepareGeometryChange()
        self.setEditable(False)
        return seg
    
    def rebuild_from_points(self, points: list, pen: QPen):
        """
        Borra handles/segments actuales y reconstruye la geometría usando 'points'.
        Mantiene el estilo: usa 'pen' para todos los tramos (ideal para freehand).
        """
        if not points or len(points) < 2:
            return

        # 1) Limpiar hijos actuales
        for seg in list(self._segments):
            seg.setParentItem(None)
        self._segments.clear()

        for h in list(self._handles):
            h.setParentItem(None)
        self._handles.clear()

        self._closed = False

        # 2) Crear handles nuevos
        self._default_pen = QPen(pen)

        h0 = HandleItem(points[0], radius=4.0, parent=self, pen_to_next=self._default_pen)
        self._handles.append(h0)

        for pt in points[1:]:
            h_new = HandleItem(pt, radius=4.0, parent=self, pen_to_next=self._default_pen)
            h_last = self._handles[-1]

            # color del tramo h_last -> h_new
            h_last.setPenToNext(pen)
            seg = SegmentItem(h_last, h_new, parent=self)
            self._segments.append(seg)

            self._handles.append(h_new)

        self.prepareGeometryChange()
        self.update()

    def simplify_freehand(self, min_step: float | None = None, rdp_eps: float | None = None, keep_at_least: int = 6):
        pts = self.current_points()
        if len(pts) < 3:
            return

        ms = self.min_step if min_step is None else float(min_step)
        eps = self.rdp_eps if rdp_eps is None else float(rdp_eps)

        pts2 = filter_min_step(pts, ms)
        pts3 = simplify_rdp(pts2, eps)

        if len(pts3) < max(2, int(keep_at_least)):
            pts3 = pts2 if len(pts2) >= 2 else pts

        self.rebuild_from_points(pts3, self._default_pen)


    # ------------------------ Edición avanzada ------------------------
    def remove_handle(self, handle: 'HandleItem'):
        """
        Elimina un nodo y recompone los tramos conservando los colores,
        ya que cada color está guardado en el handle origen hacia su siguiente.
        Reglas:
          - Si quedan < 3 nodos en cerrada, se abre.
          - Evitamos dejar la cadena con menos de 2 segmentos útiles.
        """
        if handle not in self._handles:
            return
        if len(self._handles) <= 3:
            return  # no tiene sentido polilínea de 1 segmento

        # 1) Quitar el handle de la lista
        self._handles.remove(handle)
        handle.setParentItem(None)

        # 2) Rebuild de todos los tramos usando los pen_to_next de cada handle origen
        self._rebuild_segments()

    def _rebuild_segments(self):
        # Elimina visualmente los segmentos viejos
        for seg in list(self._segments):
            seg.setParentItem(None)
        self._segments.clear()

        n = len(self._handles)
        if n < 2:
            self.prepareGeometryChange()
            return

        # Crear segmentos (cadena abierta)
        for i in range(n - 1):
            self._segments.append(SegmentItem(self._handles[i], self._handles[i+1], parent=self))

        # Cierre si corresponde
        if self._closed and n >= 2:
            self._segments.append(SegmentItem(self._handles[-1], self._handles[0], parent=self))

        # ✅ IMPORTANTÍSIMO: aplicar estado actual de edición a los segmentos nuevos
        editable = bool(getattr(self, "_editing", False))
        for s in self._segments:
            s.setEditable(editable)
            s.setZValue(1500 if editable else 5)

        # (opcional, pero consistente) asegurar handles z/visibilidad si estás en edición
        for h in self._handles:
            h.setZValue(2000 if editable else 10)

        self.prepareGeometryChange()
        self.update()


    # ---- insertar punto en un tramo (usado por doble-click en SegmentItem) ----
    def _on_segment_double_clicked(self, segment: 'SegmentItem', scene_pos: QPointF):
        """
        Divide 'segment' insertando un nuevo Handle en la proyección del click.
        El nuevo tramo hereda el color del tramo original (el pen_to_next de h1).
        """
        if self._closed is True and len(self._handles) < 3:
            return

        h1, h2 = segment.handles
        new_pt = _project_point_on_segment(scene_pos, h1.pos(), h2.pos())

        # Pen del tramo original viene del handle h1
        old_pen = h1.penToNext()

        # 1) crear nuevo handle heredando el pen_to_next del tramo dividido
        h_new = HandleItem(new_pt, radius=4.0, parent=self, pen_to_next=old_pen)
        h_new.setEditable(h1.isVisible())

        # 2) Insertarlo entre h1 y h2
        i1 = self._handles.index(h1)
        i2 = self._handles.index(h2)
        if (i2 == i1 + 1) or (i1 == len(self._handles)-1 and i2 == 0):
            insert_at = i1 + 1
        else:
            insert_at = min(i1, i2) + 1
        self._handles.insert(insert_at, h_new)

        # 3) Rebuild total (más simple y coherente con los pens por handle)
        self._rebuild_segments()


    # ------------------------ Utilidades opcionales ------------------------
    def set_simplify_params(self, min_step=None, rdp_eps=None, chaikin=None):
        if min_step is not None:
            self.min_step = float(min_step)
        if rdp_eps is not None:
            self.rdp_eps = float(rdp_eps)
        if chaikin is not None:
            self.chaikin = int(chaikin)

    def set_min_step(self, value: float):
        self.min_step = float(value)

    def set_rdp_eps(self, value: float):
        self.rdp_eps = float(value)

    def set_chaikin(self, value: int):
        self.chaikin = int(value)

    def isClosed(self) -> bool:
        return self._closed

    def handles(self):
        return list(self._handles)

    def segments(self):
        return list(self._segments)
    
    # lectura de estado actual
    def current_points(self):
        return [h.pos() for h in self._handles]

    def current_segment_pen(self, i):
        """Pen del tramo i (del handle i hacia i+1; en cerrado el último hacia 0)."""
        return self._handles[i].penToNext()


# =============================== helper geométrico ===============================
def _project_point_on_segment(p: QPointF, a: QPointF, b: QPointF) -> QPointF:
    """
    Proyección del punto p sobre el segmento ab (acotada al tramo).
    """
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
def filter_min_step(points, min_step=1.5):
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

def simplify_rdp(points, epsilon=2.0):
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

def smooth_chaikin(points, iters=1, closed=True):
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


# =============================== ALGORITMOS MATEMÁTICOS ===============================
def resample_polyline(pts, closed, step=3.0):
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
    if closed: out.append(pts[0])
    return out

def map_samples_to_base_segments(samples, base_pts, closed):
    N = len(base_pts)
    if N < 2: return [0]*len(samples)
    seg_count = N if closed else (N-1)
    out = []
    
    def pt_seg_dist(p, a, b):
        return _perp_dist(p, a, b)

    for s in samples:
        best_i, best_d = 0, float('inf')
        for i in range(seg_count):
            a = base_pts[i]
            b = base_pts[(i+1) % N]
            d = pt_seg_dist(s, a, b)
            if d < best_d:
                best_d = d
                best_i = i
        out.append(best_i)
    return out



