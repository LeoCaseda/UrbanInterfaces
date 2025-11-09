from PyQt5.QtCore import QRectF, pyqtSignal, QPointF, Qt
from PyQt5.QtGui import QPainterPath, QPen, QBrush, QColor
from PyQt5.QtWidgets import QGraphicsObject, QGraphicsPathItem, QColorDialog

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
        self.setFlag(self.GraphicsItemFlag.ItemIsMovable, True)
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

    def paint(self, painter, option, widget=None):
        painter.setBrush(self._brush)
        painter.setPen(self._pen)
        painter.drawEllipse(QRectF(-self._r, -self._r, 2 * self._r, 2 * self._r))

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


# ========================= SegmentItem (tramo independiente) ==================
class SegmentItem(QGraphicsPathItem):
    def __init__(self, h1: HandleItem, h2: HandleItem, parent=None):
        super().__init__(parent)
        self._h1 = h1
        self._h2 = h2
        self.setZValue(5)

        # Conexiones para actualizar cuando un handle se mueve
        self._h1.positionChanged.connect(self._update_path)
        self._h2.positionChanged.connect(self._update_path)
        self._h1.penToNextChanged.connect(self._update_pen)

        self.setAcceptHoverEvents(True)  # (opcional, útil si luego querés feedback visual)
        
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
        # Insertar punto en este tramo al hacer doble-click (si el padre lo permite)
        parent = self.parentItem()
        if hasattr(parent, "_on_segment_double_clicked") and self._h1.isVisible():
            scene_p = self.mapToScene(event.pos())
            parent._on_segment_double_clicked(self, scene_p)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)
    
    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton and self._h1.isVisible():
            col = QColorDialog.getColor(self.pen().color(), None, "Elegí el color de este tramo")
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
    
    segmentAdded = pyqtSignal(QGraphicsPathItem)  # por si te sirve capturar tramos nuevos

    def __init__(self, pen: QPen, first_point: QPointF, shape_type: str, parent=None):
        super().__init__(parent)
        self._shape_type = str(shape_type)
        self._handles = []   # type: list[HandleItem]
        self._segments = []  # type: list[SegmentItem]
        self._closed = False
        self._editing = False  # <-- estado interno
        
        self._default_pen = QPen(pen)  # pen por defecto para tramos nuevos
        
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
        """Mostrar/ocultar y (des)habilitar arrastre de los nodos."""
        for h in self._handles:
            h.setEditable(editable)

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
        return seg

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
        if len(self._handles) <= 2:
            return  # no tiene sentido polilínea de 1 segmento

        # 1) Quitar el handle de la lista
        idx = self._handles.index(handle)
        self._handles.remove(handle)
        handle.setParentItem(None)

        # 2) Si estaba cerrada y quedan < 3, se abre
        if self._closed and len(self._handles) < 3:
            self._closed = False

        # 3) Rebuild de todos los tramos usando los pen_to_next de cada handle origen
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

        # Cadena abierta
        for i in range(n - 1):
            self._segments.append(SegmentItem(self._handles[i], self._handles[i+1], parent=self))

        # Cierre si corresponde
        if self._closed and n >= 2:
            self._segments.append(SegmentItem(self._handles[-1], self._handles[0], parent=self))

        self.prepareGeometryChange()

    # ---- insertar punto en un tramo (usado por doble-click en SegmentItem) ----
    def _on_segment_double_clicked(self, segment: 'SegmentItem', scene_pos: QPointF):
        """
        Divide 'segment' insertando un nuevo Handle en la proyección del click.
        El nuevo tramo hereda el color del tramo original (el pen_to_next de h1).
        """
        if self._closed is True and len(self._handles) < 3:
            return

        h1, h2 = segment.handles
        p1, p2 = h1.pos(), h2.pos()
        new_pt = _project_point_on_segment(scene_pos, p1, p2)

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
    def isClosed(self) -> bool:
        return self._closed

    def handles(self):
        return list(self._handles)

    def segments(self):
        return list(self._segments)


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






