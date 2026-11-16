from PyQt5.QtCore import QRectF, pyqtSignal, QPointF, Qt
from PyQt5.QtGui import QPainterPath, QPen, QBrush, QColor
from PyQt5.QtWidgets import QGraphicsObject, QGraphicsPathItem, QInputDialog
import math


# Paleta de contornos de factores. Solo afecta al render, NO al valor numérico
# del borde ni a los cálculos de interfases/offsets.
EDGE_POSITIVE_COLOR = "#dc2626"   # rojo: valor positivo (regla anterior)
EDGE_ZERO_COLOR = "#00cde8"       # cian saturado: valor exactamente cero
EDGE_NEGATIVE_COLOR = "#268aff"   # azul vivo: valor negativo
FACTOR_OUTLINE_MIN_WIDTH_PX = 3.0
FACTOR_OUTLINE_HALO_PX = 2.2
FACTOR_HANDLE_RADIUS = 5.5


def edge_color_from_value(value: float) -> QColor:
    """Color de visualización de cada tramo, derivado SOLO del valor de borde.

    > 0: rojo; == 0: cian; < 0: azul. No modifica la semántica del borde.
    """
    try:
        v = float(value)
    except (TypeError, ValueError):
        v = 0.0

    if v > 0.0:
        return QColor(EDGE_POSITIVE_COLOR)
    if v < 0.0:
        return QColor(EDGE_NEGATIVE_COLOR)
    return QColor(EDGE_ZERO_COLOR)


def make_pen_from_edge_value(value: float, width: float = 3.0) -> QPen:
    """
    Crea un QPen coherente con el valor de borde.
    """
    pen = QPen(edge_color_from_value(value), float(width))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen


def infer_edge_value_from_pen(pen: QPen) -> float:
    """
    Compatibilidad con proyectos viejos o código existente:
    si el pen era rojo, asumimos valor positivo.
    si no, asumimos 0.
    """
    if pen is None:
        return 0.0

    try:
        c = QPen(pen).color()
        if c.red() > 150 and c.green() < 120 and c.blue() < 120:
            return 1.0
    except Exception:
        pass

    return 0.0


# ============================================================================
# Contornos legibles sobre planos base de alto detalle
# ============================================================================
class ReadableOutlinePathItem(QGraphicsPathItem):
    """Dibuja SOLO el segmento visible, con un halo oscuro fino de contraste.

    El QPen almacenado NO se modifica: los proyectos y valores de grosor
    previos mantienen sus datos. El mínimo visual se aplica solo al pintar,
    por lo que los proyectos antiguos (contornos 2 px) también mejoran.
    Ambas pasadas de pintura usan el mismo item, sin crear objetos extras por
    segmento. El color se deriva de su QPen, que a su vez viene del valor.
    """

    def boundingRect(self):
        # El halo necesita un poco de margen adicional al del pen lógico.
        return super().boundingRect().adjusted(-4.0, -4.0, 4.0, 4.0)

    def paint(self, painter, option, widget=None):
        pen = self.pen()
        if pen.style() == Qt.NoPen or self.path().isEmpty():
            return super().paint(painter, option, widget)

        visible_pen = QPen(pen)
        visible_pen.setWidthF(max(FACTOR_OUTLINE_MIN_WIDTH_PX, pen.widthF()))
        visible_pen.setCosmetic(True)  # ancho constante en pantalla al usar zoom
        visible_pen.setCapStyle(Qt.RoundCap)
        visible_pen.setJoinStyle(Qt.RoundJoin)

        halo_pen = QPen(visible_pen)
        halo_pen.setWidthF(visible_pen.widthF() + FACTOR_OUTLINE_HALO_PX)
        halo_pen.setColor(QColor(8, 25, 43, 205))

        painter.save()
        painter.setBrush(Qt.NoBrush)
        painter.setPen(halo_pen)
        painter.drawPath(self.path())
        painter.setPen(visible_pen)
        painter.drawPath(self.path())
        painter.restore()


# ============================================================================
# HandleItem: nodo editable de una figura
# ============================================================================
class HandleItem(QGraphicsObject):

    positionChanged = pyqtSignal(QPointF)
    penToNextChanged  = pyqtSignal(QPen)
    edgeValueToNextChanged = pyqtSignal(float)

    def __init__(
        self,
        center: QPointF,
        radius: float = FACTOR_HANDLE_RADIUS,
        pen_to_next: QPen = None,
        parent=None,
        edge_value_to_next=None,
    ):
        super().__init__(parent)
        self._r = float(radius)
        self._brush = QBrush(QColor("#278fff"))
        self._pen = QPen(QColor("#ffffff"), 1.5)

        # Valor semántico del borde que sale desde este handle hacia el siguiente.
        # El color siempre se deriva de este valor.
        if edge_value_to_next is None:
            self._edge_value_to_next = infer_edge_value_from_pen(pen_to_next)
        else:
            try:
                self._edge_value_to_next = float(edge_value_to_next)
            except Exception:
                self._edge_value_to_next = 0.0

        # Respetar el grosor del pen existente si viene dado.
        try:
            width = QPen(pen_to_next).widthF() if pen_to_next is not None else 2.0
        except Exception:
            width = 2.0

        self._pen_to_next = make_pen_from_edge_value(self._edge_value_to_next, width)

        self.setPos(center)
        self.setAcceptedMouseButtons(Qt.LeftButton)
        self.setFlag(self.GraphicsItemFlag.ItemIsMovable, False)
        self.setFlag(self.GraphicsItemFlag.ItemIsSelectable, True)
        self.setFlag(self.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self.setZValue(10)

    def boundingRect(self) -> QRectF:
        r = self._r
        return QRectF(-r - 2, -r - 2, 2 * r + 4, 2 * r + 4)

    def shape(self):
        p = QPainterPath()
        p.addEllipse(QRectF(-self._r, -self._r, 2 * self._r, 2 * self._r))
        return p

    def paint(self, painter, option, widget=None):
        # Anillo exterior oscuro + borde blanco para distinguir el nodo
        # tanto sobre calles oscuras como sobre techos claros.
        painter.setBrush(self._brush)
        painter.setPen(QPen(QColor("#0a2038"), 2.6))
        painter.drawEllipse(QRectF(-self._r, -self._r, 2 * self._r, 2 * self._r))
        painter.setBrush(Qt.NoBrush)
        painter.setPen(self._pen)
        r = max(0.0, self._r - 1.5)
        painter.drawEllipse(QRectF(-r, -r, 2 * r, 2 * r))

    def itemChange(self, change, value):
        if change == self.GraphicsItemChange.ItemPositionHasChanged:
            self.positionChanged.emit(self.pos())
        return super().itemChange(change, value)

    def setEditable(self, editable: bool):
        self.setVisible(editable)
        self.setFlag(self.GraphicsItemFlag.ItemIsMovable, editable)

    def setPenToNext(self, pen: QPen):
        """
        Método de compatibilidad.

        Si algún código viejo intenta setear color directamente,
        inferimos el valor de borde desde el color.
        En adelante, lo ideal es usar setEdgeValueToNext().
        """
        inferred_value = infer_edge_value_from_pen(pen)

        try:
            width = QPen(pen).widthF()
        except Exception:
            width = self._pen_to_next.widthF() if self._pen_to_next else 2.0

        self._edge_value_to_next = float(inferred_value)
        self._pen_to_next = make_pen_from_edge_value(self._edge_value_to_next, width)

        self.edgeValueToNextChanged.emit(self._edge_value_to_next)
        self.penToNextChanged.emit(self._pen_to_next)

    def setEdgeValueToNext(self, value: float, width: float | None = None):
        """
        Cambia el valor de borde del segmento que sale desde este handle.

        El color se deriva automáticamente:
        - valor > 0 -> rojo
        - valor = 0 -> cian
        - valor < 0 -> azul

        Si se pasa width, también actualiza el grosor del tramo.
        Si no se pasa, conserva el grosor actual.
        """
        try:
            v = float(value)
        except Exception:
            v = 0.0

        if width is None:
            try:
                w = self._pen_to_next.widthF()
            except Exception:
                w = 2.0
        else:
            try:
                w = float(width)
                if w <= 0:
                    w = 1.0
            except Exception:
                w = 2.0

        self._edge_value_to_next = v
        self._pen_to_next = make_pen_from_edge_value(v, w)

        self.edgeValueToNextChanged.emit(v)
        self.penToNextChanged.emit(self._pen_to_next)


    def edgeValueToNext(self) -> float:
        return float(getattr(self, "_edge_value_to_next", 0.0))

    def penToNext(self) -> QPen:
        return QPen(self._pen_to_next)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setSelected(True)
            sc = self.scene()
            if sc is not None and not (event.modifiers() & Qt.ControlModifier):
                for it in sc.selectedItems():
                    if it is not self:
                        it.setSelected(False)
            self._drag_start_pos = QPointF(self.pos())
            self._drag_start_scene = QPointF(event.scenePos())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            parent = self.parentItem()
            if parent is not None:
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


# ============================================================================
# SegmentItem: tramo editable entre dos handles
# ============================================================================
class SegmentItem(ReadableOutlinePathItem):
    def __init__(self, h1: HandleItem, h2: HandleItem, parent=None):
        super().__init__(parent)
        self._h1 = h1
        self._h2 = h2
        self.setZValue(5)

        self._editable = False
        self._dragging_parent = False
        self._drag_start_scene = None
        self._parent_start_pos = None
        self._drag_view = None
        self._drag_previous_cursor = None

        self._h1.positionChanged.connect(self._update_path)
        self._h2.positionChanged.connect(self._update_path)
        self._h1.penToNextChanged.connect(self._update_pen)

        self.setAcceptHoverEvents(True)
        self.setAcceptedMouseButtons(Qt.NoButton)

        self._update_path()
        self._update_pen()

    def setEditable(self, editable: bool):
        self._editable = bool(editable)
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

    def apply_edge_value(self, value: float, width: float | None = None):
        """
        Aplica valor de borde y, opcionalmente, grosor a este segmento.

        El valor se guarda en el handle inicial del tramo:
            h1 -> h2

        El color se actualiza automáticamente según el valor.
        """
        try:
            v = float(value)
        except Exception:
            v = 0.0

        try:
            self._h1.setEdgeValueToNext(v, width=width)
        except Exception:
            return

        parent = self.parentItem()

        if parent is not None and hasattr(parent, "_after_geometry_changed"):
            try:
                parent._after_geometry_changed()
            except Exception:
                pass

    def mousePressEvent(self, event):
        if not self._editable:
            return super().mousePressEvent(event)

        if event.button() == Qt.LeftButton:
            parent = self.parentItem()
            if parent is not None:
                self._dragging_parent = True
                self._drag_start_scene = event.scenePos()
                self._parent_start_pos = parent.pos()

                # Cursor UCS mientras se traslada la figura desde un segmento.
                try:
                    views = parent.scene().views() if parent.scene() is not None else []
                    self._drag_view = views[0] if views else None
                    if self._drag_view is not None:
                        self._drag_previous_cursor = self._drag_view.cursor()
                        cursor_factory = getattr(self._drag_view, "_ucs_move_cursor", None)
                        self._drag_view.setCursor(
                            cursor_factory() if callable(cursor_factory) else Qt.SizeAllCursor
                        )
                except Exception:
                    self._drag_view = None
                    self._drag_previous_cursor = None

                event.accept()
                return
        if event.button() == Qt.RightButton and self._h1.isVisible():
            current_value = 0.0

            try:
                current_value = self._h1.edgeValueToNext()
            except Exception:
                current_value = 0.0

            value, ok = QInputDialog.getDouble(
                None,
                "Valor de borde del tramo",
                "Ingrese el valor de borde para este tramo:\n"
                "Valor > 0: rojo\n"
                "Valor = 0: cian\n"
                "Valor < 0: azul",
                current_value,
                -999999.0,
                999999.0,
                2
            )

            if ok:
                self._h1.setEdgeValueToNext(value)

                parent = self.parentItem()
                if parent is not None and hasattr(parent, "_after_geometry_changed"):
                    parent._after_geometry_changed()

            event.accept()
            return
        return super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging_parent and self._editable and (event.buttons() & Qt.LeftButton):
            parent = self.parentItem()
            if parent is None:
                self._dragging_parent = False
                return super().mouseMoveEvent(event)

            pp = parent.parentItem()
            if pp is not None:
                p0 = pp.mapFromScene(self._drag_start_scene)
                p1 = pp.mapFromScene(event.scenePos())
                delta = p1 - p0
                parent.setPos(self._parent_start_pos + delta)
            else:
                delta_scene = event.scenePos() - self._drag_start_scene
                parent.setPos(self._parent_start_pos + delta_scene)

            event.accept()
            return

        return super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._dragging_parent and event.button() == Qt.LeftButton:
            self._dragging_parent = False
            try:
                if self._drag_view is not None:
                    self._drag_view.setCursor(Qt.ArrowCursor)
            except Exception:
                pass
            self._drag_view = None
            self._drag_previous_cursor = None
            event.accept()
            return
        return super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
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


# ============================================================================
# EditablePathItem: contenedor gráfico de una figura
# ============================================================================
class EditablePathItem(QGraphicsObject):

    segmentAdded = pyqtSignal(QGraphicsPathItem)

    def __init__(
        self,
        pen: QPen,
        first_point: QPointF,
        shape_type: str,
        parent=None,
        shape_id: int | None = None,
        edge_value_to_next=None,
    ):
        super().__init__(parent)
        self._id = int(shape_id) if shape_id is not None else None
        self._shape_type = str(shape_type)
        self._handles = []
        self._segments = []
        self._closed = False
        self._editing = False
        self._base_z = self.zValue()

        self._default_pen = QPen(pen)

        try:
            self._initial_edge_value = float(edge_value_to_next)
        except Exception:
            self._initial_edge_value = 0.0

        self.min_step = 2.0
        self.rdp_eps = 3.0
        self.chaikin = 0

        # ------------------------------------------------------------
        # Freehand avanzado:
        # - raw_original_points: trazo original capturado, no se modifica.
        # - raw_working_points: trazo crudo de trabajo, luego podrá deformarse
        #   cuando el usuario edite handles.
        # - base_source_indices: indica de qué punto crudo viene cada handle base.
        # ------------------------------------------------------------
        self._raw_original_points = [QPointF(first_point)]
        self._raw_working_points = [QPointF(first_point)]
        self._base_source_indices = [0]


        # Indica si el usuario ya modificó manualmente algún handle.
        # Sirve para saber que raw_working_points ya no es exactamente el trazo original,
        # sino una versión deformada por edición manual.
        self._manual_edit_applied = False

        # Evita que actualizaciones internas disparen deformaciones accidentales.
        self._updating_from_internal_operation = False


        # Item visual para dibujar la curva suavizada por Chaikin.
        # Los handles siguen siendo los puntos base limpios.
        self._visual_item = QGraphicsPathItem(parent=self)
        self._visual_item.setAcceptedMouseButtons(Qt.NoButton)
        self._visual_item.setFlag(QGraphicsPathItem.GraphicsItemFlag.ItemIsSelectable, False)
        self._visual_item.setFlag(QGraphicsPathItem.GraphicsItemFlag.ItemIsFocusable, False)
        self._visual_item.setZValue(4)
        self._visual_item.setBrush(QBrush(Qt.NoBrush))
        self._visual_item.setVisible(False)

        # Offset interno visual
        self._internal_offset_items = []
        self._internal_offset_enabled = True

        # Regiones de escena donde el offset del factor es sustituido visualmente
        # por el offset derivado de una interfase. Son solo máscaras de render:
        # no modifican valores de borde ni geometría del factor.
        self._internal_offset_exclusion_scene_paths = []

        # Segmentos visuales usados para dibujar la curva suavizada con colores por tramo.
        # Cada item representa un pequeño tramo de la curva Chaikin.
        self._visual_segment_items = []

        h0 = HandleItem(
            first_point,
            radius=FACTOR_HANDLE_RADIUS,
            parent=self,
            pen_to_next=self._default_pen,
            edge_value_to_next=self._initial_edge_value,
        )
        self._connect_handle(h0)
        self._handles.append(h0)

        self.setFlag(self.GraphicsItemFlag.ItemHasNoContents, True)

    # ------------------------------------------------------------------------
    # Geometría usada por dibujo e intersecciones
    # ------------------------------------------------------------------------
    def path(self) -> QPainterPath:
        """
        Devuelve la geometría real de la figura.
            Para Freehand:
            - Chaikin 0: usa los handles base.
            - Chaikin 1..3: usa una curva visual suavizada,
            pero los handles editables siguen siendo los base.
        """
        pts = self._get_visual_points()

        path = QPainterPath()
        if not pts or len(pts) < 2:
            return path

        path.moveTo(pts[0])

        for p in pts[1:]:
            path.lineTo(p)

        if self._closed:
            path.closeSubpath()

        return path

    # ------------------------------------------------------------------------
    # Área de colisión/selección
    # ------------------------------------------------------------------------
    def shape(self) -> QPainterPath:
        """
        Define la forma para detección de colisiones y selección.
        Útil si quieres que el área clickeable sea más grande que el path visual.
        """
        path = self.path()

        # Opcional: hacer el área de selección más ancha
        stroker = QPainterPath()
        pen_width = self._default_pen.widthF() if self._default_pen else 2.0
        stroker.addPath(path)

        return stroker

    # ------------------------------------------------------------------------
    # Métodos requeridos por QGraphicsObject
    # ------------------------------------------------------------------------
    def boundingRect(self) -> QRectF:
        if not self._handles and not self._segments:
            return QRectF(0, 0, 0, 0)

        # Unión de bounding rects de hijos
        rect = None
        for it in [*self._handles, *self._segments]:
            r = it.mapToParent(it.boundingRect()).boundingRect()
            rect = r if rect is None else rect.united(r)

        if rect is not None:
            return rect

        # Fallback: calcular desde los handles directamente
        if self._handles:
            xs = [h.pos().x() for h in self._handles]
            ys = [h.pos().y() for h in self._handles]
            x_min, x_max = min(xs), max(xs)
            y_min, y_max = min(ys), max(ys)

            # Agregar margen para el grosor del pen
            margin = self._default_pen.widthF() if self._default_pen else 5.0
            return QRectF(
                x_min - margin,
                y_min - margin,
                (x_max - x_min) + 2*margin,
                (y_max - y_min) + 2*margin
            )

        return QRectF(0, 0, 0, 0)

    def paint(self, painter, option, widget=None):
        pass  # Sin contenido propio (los hijos SegmentItem se dibujan solos)

    # ------------------------------------------------------------------------
    # API pública de edición
    # ------------------------------------------------------------------------
    def setEditable(self, editable: bool):
        self._editing = editable

        if editable:
            self.setZValue(1000)
        else:
            self.setZValue(getattr(self, "_base_z", 2))

        for h in self._handles:
            h.setEditable(editable)
            h.setZValue(2000 if editable else 10)

        for s in self._segments:
            s.setEditable(editable)
            s.setZValue(1500 if editable else 5)

        self.update()
        self._sync_visual_path()

    def add_point(self, pt: QPointF, pen: QPen, edge_value_to_next=None) -> QGraphicsPathItem:
        if self._closed:
            return None

        # En Freehand guardamos también el punto crudo,
        # pero NO frenamos la creación visual del handle.
        if self._shape_type == "Freehand":
            p = QPointF(pt)
            self._raw_original_points.append(QPointF(p))
            self._raw_working_points.append(QPointF(p))

        if edge_value_to_next is None:
            if self._shape_type == "Freehand":
                edge_value_to_next = getattr(self, "_initial_edge_value", 0.0)
            else:
                edge_value_to_next = 0.0

        h_new = HandleItem(pt, radius=FACTOR_HANDLE_RADIUS, parent=self, pen_to_next=pen, edge_value_to_next=edge_value_to_next)
        self._connect_handle(h_new)

        if self._handles:
            h_new.setEditable(self._handles[0].isVisible())

        if self._handles:
            h_last = self._handles[-1]

            # No pisamos el valor/color del handle anterior.
            # El segmento h_last -> h_new debe usar el valor que tenía h_last
            # cuando fue creado.
            seg = SegmentItem(h_last, h_new, parent=self)

            self._segments.append(seg)
            self.segmentAdded.emit(seg)

        self._handles.append(h_new)
        self.prepareGeometryChange()
        self._sync_visual_path()

        return self._segments[-1] if self._segments else None

    def close(self, pen: QPen) -> QGraphicsPathItem:
        if self._closed or len(self._handles) < 2:
            return None
        h_first = self._handles[0]
        h_last  = self._handles[-1]

        seg = SegmentItem(h_last, h_first, parent=self)
        self._segments.append(seg)
        self._closed = True
        self.segmentAdded.emit(seg)
        self.prepareGeometryChange()
        self.setEditable(False)
        self._sync_visual_path()

        return seg


    def rebuild_from_points(
        self,
        points: list,
        pen: QPen,
        update_raw: bool = True,
        source_indices: list | None = None,
        edge_values: list | None = None,
    ):
        """
        Reconstruye la geometría base.

        ``edge_values`` es opcional y, cuando se informa, contiene el valor
        semántico de borde que sale desde cada punto hacia el siguiente.
        Esto evita inferir nuevamente el valor a partir del color del ``QPen``
        (que solo permite distinguir positivo/no positivo y pierde el número
        exacto, además de convertir valores negativos en 0).
        """

        if not points or len(points) < 2:
            return

        normalized_edge_values = None
        if edge_values is not None:
            try:
                normalized_edge_values = [float(v) for v in edge_values]
            except Exception:
                normalized_edge_values = None

            if normalized_edge_values is not None and len(normalized_edge_values) != len(points):
                normalized_edge_values = None

        def edge_value_at(index):
            if normalized_edge_values is None:
                return None
            try:
                return normalized_edge_values[index]
            except Exception:
                return None

        was_closed = bool(getattr(self, "_closed", False))
        was_editing = bool(getattr(self, "_editing", False))

        self._updating_from_internal_operation = True

        try:
            self.prepareGeometryChange()

                # Eliminar realmente handles y segmentos anteriores
            self._clear_handles_and_segments()

            self._closed = False
            self._default_pen = QPen(pen)

            h0 = HandleItem(
                points[0],
                radius=FACTOR_HANDLE_RADIUS,
                parent=self,
                pen_to_next=self._default_pen,
                edge_value_to_next=edge_value_at(0),
            )
            self._connect_handle(h0)
            self._handles.append(h0)

            for point_index, pt in enumerate(points[1:], start=1):
                h_new = HandleItem(
                    pt,
                    radius=FACTOR_HANDLE_RADIUS,
                    parent=self,
                    pen_to_next=self._default_pen,
                    edge_value_to_next=edge_value_at(point_index),
                )
                self._connect_handle(h_new)

                h_last = self._handles[-1]

                # Compatibilidad con llamadas antiguas que solo informaban QPen.
                # Si tenemos valores semánticos explícitos, no debemos pisarlos
                # volviendo a inferirlos desde el color.
                if normalized_edge_values is None:
                    h_last.setPenToNext(pen)

                seg = SegmentItem(h_last, h_new, parent=self)
                self._segments.append(seg)
                self._handles.append(h_new)

            # Si la figura ya estaba cerrada, reconstruimos también el segmento de cierre
            self._closed = was_closed
            self._rebuild_segments()

            # Mantener estado de edición:
            # - durante dibujo inicial, luego close() lo ocultará
            # - si el usuario estaba editando, los nuevos handles siguen visibles
            self.setEditable(was_editing)

            if update_raw:
                self._raw_original_points = [QPointF(p) for p in points]
                self._raw_working_points = [QPointF(p) for p in points]
                self._base_source_indices = list(range(len(points)))
            else:
                if source_indices is not None:
                    self._base_source_indices = list(source_indices)
                else:
                    self._base_source_indices = list(range(len(points)))

            self._sync_visual_path()
            self.update()

        finally:
            self._updating_from_internal_operation = False

    def apply_edge_value_to_all_segments(self, value: float, width: float | None = None):
        """
        Aplica un mismo valor de borde a todos los segmentos de la figura.

        Regla visual:
        - valor > 0 -> rojo
        - valor = 0 -> cian
        - valor < 0 -> azul

        En figuras abiertas:
            se aplica desde handle[i] hacia handle[i+1].

        En figuras cerradas:
            también se aplica desde el último handle hacia el primero.
        """
        try:
            v = float(value)
        except Exception:
            v = 0.0

        n = len(getattr(self, "_handles", []))

        if n < 2:
            return

        # Si está cerrada, todos los handles tienen segmento hacia el siguiente.
        # Si está abierta, el último handle no tiene segmento hacia adelante.
        if self._closed:
            segment_count = n
        else:
            segment_count = n - 1

        for i in range(segment_count):
            h = self._handles[i]

            try:
                h.setEdgeValueToNext(v, width=width)
            except Exception:
                pass

        try:
            self._after_geometry_changed()
        except Exception:
            pass

    def segment_edge_values(self) -> list:
        """
        Devuelve los valores de borde de los segmentos reales de la figura.

        En figura abierta:
            handle[i] -> handle[i+1]

        En figura cerrada:
            también incluye último handle -> primer handle.
        """
        values = []

        n = len(getattr(self, "_handles", []))

        if n < 2:
            return values

        segment_count = n if self._closed else n - 1

        for i in range(segment_count):
            try:
                values.append(float(self._handles[i].edgeValueToNext()))
            except Exception:
                values.append(0.0)

        return values


    def boundary_segments_scene(self) -> list:
        """
        Devuelve los tramos del borde REAL/VISUAL de la figura en coordenadas
        de escena, junto con el valor de borde y su segmento base de origen.

        Esta API se usa para derivar los bordes de las interfases. No persiste
        información nueva: los valores siguen viviendo únicamente en los
        segmentos del factor.

        En Freehand con Chaikin, cada pequeño tramo visual se asocia al
        segmento base más cercano, exactamente con el mismo criterio usado
        para colorear el borde y calcular el offset interno.
        """
        visual_pts = list(self._get_visual_points() or [])
        base_pts = list(self._get_base_points() or [])

        if len(visual_pts) < 2 or len(base_pts) < 2:
            return []

        closed = bool(getattr(self, "_closed", False))
        seg_count = len(visual_pts) if closed else len(visual_pts) - 1

        if seg_count <= 0:
            return []

        out = []

        for i in range(seg_count):
            a = visual_pts[i]
            b = visual_pts[(i + 1) % len(visual_pts)]

            # Identificar el segmento base del que proviene este tramo visual.
            if len(visual_pts) == len(base_pts):
                base_idx = int(i)
            else:
                mid = QPointF(
                    (a.x() + b.x()) / 2.0,
                    (a.y() + b.y()) / 2.0,
                )
                base_idx = int(self._nearest_base_segment_index(mid, base_pts))

            try:
                edge_value = float(self._edge_value_for_base_segment(base_idx))
            except Exception:
                edge_value = 0.0

            try:
                sa = self.mapToScene(a)
                sb = self.mapToScene(b)
            except Exception:
                sa = QPointF(a)
                sb = QPointF(b)

            # Evitar tramos degenerados.
            dx = float(sb.x()) - float(sa.x())
            dy = float(sb.y()) - float(sa.y())
            if (dx * dx + dy * dy) <= 1e-16:
                continue

            out.append({
                "visual_segment_index": int(i),
                "base_segment_index": int(base_idx),
                "edge_value": float(edge_value),
                "a": (float(sa.x()), float(sa.y())),
                "b": (float(sb.x()), float(sb.y())),
            })

        return out


    def has_custom_edge_values(self, eps: float = 1e-9) -> bool:
        """
        Indica si la figura tiene valores de borde personalizados respecto
        del valor inicial con el que fue dibujada.

        Esto sirve para advertir al usuario antes de cambiar RDP/distancia mínima,
        porque esos cambios pueden reconstruir los segmentos base.
        """
        values = self.segment_edge_values()

        if not values:
            return False

        try:
            initial = float(getattr(self, "_initial_edge_value", 0.0))
        except Exception:
            initial = 0.0

        for v in values:
            if abs(float(v) - initial) > eps:
                return True

        return False

    def _get_base_points(self):
        """
        Puntos base actuales. Estos son los handles editables.
        Equivalen a Chaikin 0.
        """
        return [QPointF(h.pos()) for h in self._handles]


    def _get_visual_points(self):
        """
        Puntos usados para dibujar/calcular la geometría visible.

        Importante:
        Chaikin NO modifica handles.
        Solo genera puntos visuales derivados de los handles base.
        """
        base = self._get_base_points()

        if len(base) < 2:
            return base

        if self._shape_type != "Freehand":
            return base

        ch = max(0, min(3, int(getattr(self, "chaikin", 0))))

        if ch <= 0:
            return base

        return smooth_chaikin(base, iters=ch, closed=bool(self._closed))


    def _clear_visual_segment_items(self):
        """
        Elimina los pequeños segmentos visuales usados para pintar Chaikin por tramos.
        """
        for it in list(getattr(self, "_visual_segment_items", [])):
            try:
                it.setVisible(False)
            except Exception:
                pass

            try:
                sc = it.scene()
                if sc is not None:
                    sc.removeItem(it)
            except Exception:
                pass

            try:
                it.setParentItem(None)
            except Exception:
                pass

        self._visual_segment_items = []


    def _point_segment_dist2(self, p: QPointF, a: QPointF, b: QPointF) -> float:
        """
        Distancia al cuadrado entre un punto p y el segmento a-b.
        Sirve para saber qué segmento base está más cerca de una parte de la curva suavizada.
        """
        ax, ay = a.x(), a.y()
        bx, by = b.x(), b.y()
        px, py = p.x(), p.y()

        dx = bx - ax
        dy = by - ay

        denom = dx * dx + dy * dy

        if denom <= 1e-12:
            ex = px - ax
            ey = py - ay
            return ex * ex + ey * ey

        t = ((px - ax) * dx + (py - ay) * dy) / denom
        t = max(0.0, min(1.0, t))

        qx = ax + t * dx
        qy = ay + t * dy

        ex = px - qx
        ey = py - qy

        return ex * ex + ey * ey


    def _nearest_base_segment_index(self, p: QPointF, base_points: list[QPointF]) -> int:
        """
        Devuelve el índice del segmento base más cercano a un punto de la curva suavizada.

        Segmento i:
            handle[i] -> handle[i + 1]

        Si la figura está cerrada:
            el último segmento es handle[-1] -> handle[0]
        """
        n = len(base_points)

        if n < 2:
            return 0

        seg_count = n if self._closed else n - 1

        best_i = 0
        best_d = None

        for i in range(seg_count):
            a = base_points[i]
            b = base_points[(i + 1) % n]

            d = self._point_segment_dist2(p, a, b)

            if best_d is None or d < best_d:
                best_d = d
                best_i = i

        return best_i


    def _pen_for_base_segment(self, segment_index: int) -> QPen:
        """
        Obtiene el pen/color del segmento base.

        El color ya viene derivado del valor de borde guardado en el handle correspondiente.
        """
        if not self._handles:
            return QPen(self._default_pen)

        idx = int(segment_index) % len(self._handles)

        try:
            pen = self._handles[idx].penToNext()
        except Exception:
            pen = QPen(self._default_pen)

        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)

        return pen


    def _build_colored_visual_segments(self, visual_points: list[QPointF], base_points: list[QPointF]):
        """
        Dibuja la curva suavizada como muchos segmentos pequeños.

        Cada pequeño tramo toma el color del segmento base más cercano.
        Esto permite que Chaikin se vea suavizado, pero respete los valores de borde
        definidos entre handle y handle.
        """
        self._clear_visual_segment_items()

        if len(visual_points) < 2 or len(base_points) < 2:
            return

        pairs = []

        for i in range(len(visual_points) - 1):
            pairs.append((visual_points[i], visual_points[i + 1]))

        if self._closed and len(visual_points) > 2:
            pairs.append((visual_points[-1], visual_points[0]))

        for a, b in pairs:
            mid = QPointF(
                (a.x() + b.x()) / 2.0,
                (a.y() + b.y()) / 2.0
            )

            base_idx = self._nearest_base_segment_index(mid, base_points)
            pen = self._pen_for_base_segment(base_idx)

            path = QPainterPath()
            path.moveTo(a)
            path.lineTo(b)

            item = ReadableOutlinePathItem(parent=self)
            item.setPath(path)
            item.setPen(pen)
            item.setBrush(QBrush(Qt.NoBrush))
            item.setZValue(3)
            item.setAcceptedMouseButtons(Qt.NoButton)
            item.setFlag(QGraphicsPathItem.GraphicsItemFlag.ItemIsSelectable, False)
            item.setFlag(QGraphicsPathItem.GraphicsItemFlag.ItemIsFocusable, False)
            item.setVisible(True)

            self._visual_segment_items.append(item)


    def _sync_visual_path(self):
        """
        Sincroniza la representación visual de la figura.

        Para Freehand con Chaikin:
        - los handles y segmentos base siguen siendo la capa editable;
        - la curva suavizada se dibuja por pequeños tramos coloreados;
        - cada tramo suavizado toma el color del segmento base más cercano.

        Para Chaikin 0:
        - no se usan segmentos visuales extra;
        - se muestran los segmentos base normales.
        """
        if not hasattr(self, "_visual_segment_items"):
            self._visual_segment_items = []

        # Ocultamos el visual único anterior, si existe.
        if hasattr(self, "_visual_item") and self._visual_item is not None:
            try:
                self._visual_item.setVisible(False)
                self._visual_item.setAcceptedMouseButtons(Qt.NoButton)
            except Exception:
                pass

        base_points = self._get_base_points()
        visual_points = self._get_visual_points()

        ch = max(0, min(3, int(getattr(self, "chaikin", 0))))

        show_visual = (
            self._shape_type == "Freehand"
            and ch > 0
            and len(visual_points) >= 2
        )

        self.prepareGeometryChange()

        if show_visual:
            self._build_colored_visual_segments(visual_points, base_points)
        else:
            self._clear_visual_segment_items()

        # Si hay suavizado y NO se está editando, ocultamos los segmentos base.
        # Si está en edición, los mostramos porque son la capa lógica editable.
        for seg in self._segments:
            try:
                seg.setVisible((not show_visual) or bool(self._editing))
            except Exception:
                pass

        # El offset interno es una capa visual derivada.
        # No modifica el path real ni las intersecciones.
        self._sync_internal_offset()

        self.update()

        sc = self.scene()
        if sc is not None:
            sc.update(self.sceneBoundingRect())


    def simplify_freehand(self, min_step: float | None = None, rdp_eps: float | None = None, keep_at_least: int = 6):
        """
        Limpia el trazo freehand usando:
        1) distancia mínima
        2) RDP

        El resultado se convierte en handles base editables.
        Chaikin NO genera handles: solo se aplica visualmente desde esos puntos base.
        """

        # TODO MEJORA FUTURA:
        # Actualmente, al recalcular los handles base mediante distancia mínima/RDP,
        # los valores de borde por segmento pueden reiniciarse o redistribuirse de forma simple.
        #
        # Caso complejo:
        # pasar de una configuración más fiel a una más simplificada puede fusionar varios
        # segmentos antiguos con distintos valores de borde en un único segmento nuevo.
        #
        # Mejora pendiente:
        # implementar una transferencia ponderada de valores de borde, por ejemplo:
        # - por longitud acumulada,
        # - por cercanía al segmento anterior,
        # - o por proporción de correspondencia entre segmentos viejos y nuevos.
        #
        # Por ahora se recomienda ajustar primero la geometría y luego editar los valores de borde.

        if self._shape_type != "Freehand":
            return

        raw = getattr(self, "_raw_working_points", None)

        if not raw or len(raw) < 3:
            raw = self.current_points()

        if len(raw) < 3:
            return

        ms = self.min_step if min_step is None else float(min_step)
        eps = self.rdp_eps if rdp_eps is None else float(rdp_eps)

        pts2, idx2 = filter_min_step_with_indices(raw, ms)
        pts3, idx3 = simplify_rdp_with_indices(pts2, idx2, eps)

        if len(pts3) < max(2, int(keep_at_least)):
            pts3 = pts2 if len(pts2) >= 2 else raw
            idx3 = idx2 if len(pts2) >= 2 else list(range(len(raw)))

        # Durante el dibujo inicial de una figura Freehand todos sus tramos
        # nacen con el mismo valor numérico. La simplificación no debe degradar
        # ese valor a 1/0 por inferencia de color.
        initial_edge_value = float(getattr(self, "_initial_edge_value", 0.0))

        self.rebuild_from_points(
            pts3,
            self._default_pen,
            update_raw=False,
            source_indices=idx3,
            edge_values=[initial_edge_value] * len(pts3),
        )

        self._sync_visual_path()
        self.update()

    def remove_handle(self, handle: 'HandleItem'):
        """
        Elimina un handle de la figura y reconstruye sus segmentos.

        Importante:
        no alcanza con quitar el handle de self._handles ni con hacer
        setParentItem(None), porque en ese caso el handle puede quedar
        como item huérfano visible en la escena.

        Por eso se usa _discard_graphics_item(), que lo oculta, lo remueve
        de la escena, lo desparenta y, si corresponde, lo agenda para borrado.
        """
        if handle not in self._handles:
            return

        # Evitar que una figura cerrada quede con menos de 3 puntos.
        # Para el modelo de factores/interfases necesitamos al menos un polígono válido.
        if len(self._handles) <= 3:
            return

        try:
            self.prepareGeometryChange()
        except Exception:
            pass

        idx = self._handles.index(handle)
        old_count = len(self._handles)

        # Desconectar señales para que no siga notificando cambios después de eliminado.
        try:
            handle.positionChanged.disconnect()
        except Exception:
            pass

        try:
            handle.penToNextChanged.disconnect()
        except Exception:
            pass

        try:
            handle.edgeValueToNextChanged.disconnect()
        except Exception:
            pass

        # Sacarlo de la lista lógica.
        self._handles.remove(handle)

        # Si es una freehand simplificada, mantener consistente la correspondencia
        # entre handles base y puntos crudos.
        try:
            if (
                hasattr(self, "_base_source_indices")
                and isinstance(self._base_source_indices, list)
                and len(self._base_source_indices) == old_count
                and 0 <= idx < len(self._base_source_indices)
            ):
                del self._base_source_indices[idx]
        except Exception:
            pass

        # Eliminarlo realmente de la escena.
        self._discard_graphics_item(handle)

        # Marcar que la geometría fue modificada manualmente.
        try:
            self._manual_edit_applied = True
        except Exception:
            pass

        # Reconstruir segmentos base y curva visual.
        self._rebuild_segments()

        try:
            self.update()
        except Exception:
            pass

        try:
            sc = self.scene()
            if sc is not None:
                sc.clearSelection()
                sc.update()
        except Exception:
            pass

    def _rebuild_segments(self):
        for seg in list(self._segments):
            self._discard_graphics_item(seg)
        self._segments.clear()

        n = len(self._handles)
        if n < 2:
            self._after_geometry_changed()
            return

        for i in range(n - 1):
            self._segments.append(SegmentItem(self._handles[i], self._handles[i+1], parent=self))

        if self._closed and n >= 2:
            self._segments.append(SegmentItem(self._handles[-1], self._handles[0], parent=self))

        editable = bool(getattr(self, "_editing", False))
        for s in self._segments:
            s.setEditable(editable)
            s.setZValue(1500 if editable else 5)

        for h in self._handles:
            h.setZValue(2000 if editable else 10)

        self._after_geometry_changed()


    def _on_handle_position_changed(self, handle=None, pos=None):
        """
        Se ejecuta cada vez que un handle cambia de posición.

        Actualiza:
        - raw_working_points mediante una deformación local
        - el path visual suavizado por Chaikin
        - el repintado de la escena
        """
        try:
            if self._updating_from_internal_operation:
                self._sync_visual_path()
                self.update()
                return

            if handle is not None:
                self._deform_raw_working_points_from_handle(handle)

            self.prepareGeometryChange()
            self._sync_visual_path()
            self.update()

            sc = self.scene()
            if sc is not None:
                sc.update(self.sceneBoundingRect())

        except RuntimeError:
            pass
        except Exception as e:
            print(f"Error actualizando curva visual por movimiento de handle: {e}")

    def _connect_handle(self, handle):
        """
        Conecta un handle con la actualización visual y geométrica del EditablePathItem.

        Además guarda la última posición conocida del handle para poder calcular
        desplazamientos cuando el usuario lo mueve manualmente.
        """
        if handle is None:
            return

        try:
            handle._last_raw_sync_pos = QPointF(handle.pos())
        except Exception:
            pass

        try:
            handle.positionChanged.disconnect()
        except Exception:
            pass

        try:
            handle.positionChanged.connect(
                lambda pos, h=handle: self._on_handle_position_changed(h, pos)
            )
        except Exception:
            pass

        # Si cambia el valor/color del borde, también debe actualizarse
        # el offset interno visual.
        try:
            handle.penToNextChanged.connect(
                lambda *args, h=handle: self._on_edge_visual_changed()
            )
        except Exception:
            pass

        # Compatibilidad con la versión donde el borde tiene valor numérico.
        try:
            if hasattr(handle, "edgeValueToNextChanged"):
                handle.edgeValueToNextChanged.connect(
                    lambda *args, h=handle: self._on_edge_visual_changed()
                )
        except Exception:
            pass

    def _after_geometry_changed(self):
        """
        Se llama cuando cambia la geometría base:
        - se agregó un handle
        - se eliminó un handle
        - se reconstruyeron segmentos
        - cambió la forma base

        Fuerza la actualización inmediata de la curva visual Chaikin.
        """
        try:
            self.prepareGeometryChange()
            self._sync_visual_path()
            self.update()

            sc = self.scene()
            if sc is not None:
                sc.update(self.sceneBoundingRect())

        except RuntimeError:
            pass
        except Exception as e:
            print(f"Error en _after_geometry_changed: {e}")

    # ========================================================================
    # OFFSET INTERNO VISUAL
    # ========================================================================

    def _path_from_points(self, pts, closed=True):
        """
        Construye un QPainterPath a partir de una lista de puntos.

        Se usa para calcular el offset sobre la geometría base,
        evitando depender del path visual suavizado por Chaikin.
        """
        path = QPainterPath()

        if not pts or len(pts) < 2:
            return path

        path.moveTo(pts[0])

        for p in pts[1:]:
            path.lineTo(p)

        if closed:
            path.closeSubpath()

        return path

    def _merge_internal_offset_path(self, target_path, band_path):
        """
        Une una banda de offset con un path acumulado.

        Esto evita que cada banda translúcida se dibuje por separado.
        Al renderizarse como un único path, no se acumula opacidad
        en las zonas donde las bandas se superponen.
        """
        if band_path is None or band_path.isEmpty():
            return target_path

        if target_path is None:
            merged = QPainterPath()
            merged.setFillRule(Qt.WindingFill)
            merged.addPath(band_path)
            return merged

        try:
            merged = target_path.united(band_path)
            merged.setFillRule(Qt.WindingFill)
            return merged
        except Exception:
            # Fallback: al menos queda en un solo QGraphicsPathItem.
            target_path.addPath(band_path)
            target_path.setFillRule(Qt.WindingFill)
            return target_path


    def set_internal_offset_exclusion_paths(self, scene_paths):
        """
        Define regiones (en coordenadas de escena) que deben recortarse del
        offset interno del factor.

        Se usa cuando una interfase visible hereda un tramo de borde: el dato
        original del factor se conserva, pero su banda de offset deja de
        dibujarse dentro de la interfase para evitar superposición visual.
        """
        clean = []
        for path in list(scene_paths or []):
            try:
                if path is not None and not path.isEmpty():
                    clean.append(QPainterPath(path))
            except Exception:
                continue

        self._internal_offset_exclusion_scene_paths = clean
        self._sync_internal_offset()

    def clear_internal_offset_exclusion_paths(self):
        self.set_internal_offset_exclusion_paths([])

    def _apply_internal_offset_exclusions(self, path):
        """Recorta del path local las máscaras de interfase dadas en escena."""
        if path is None or path.isEmpty():
            return path

        masks = list(getattr(self, "_internal_offset_exclusion_scene_paths", []) or [])
        if not masks:
            return path

        try:
            inv, ok = self.sceneTransform().inverted()
        except Exception:
            return path

        if not ok:
            return path

        result = QPainterPath(path)
        result.setFillRule(Qt.WindingFill)

        for scene_path in masks:
            try:
                local_mask = inv.map(scene_path)
                if local_mask is not None and not local_mask.isEmpty():
                    result = result.subtracted(local_mask)
                    result.setFillRule(Qt.WindingFill)
            except Exception:
                continue

        return result


    def _create_internal_offset_item(self, path, edge_value):
        """
        Crea el item gráfico final del offset interno.

        Se usa una sola capa por signo:
        - positivo: rojo translúcido;
        - negativo: oscuro translúcido.
        """
        if path is None or path.isEmpty():
            return None

        item = QGraphicsPathItem(parent=self)
        item.setPath(path)
        item.setBrush(self._brush_for_internal_offset(edge_value))
        item.setPen(QPen(Qt.NoPen))
        item.setAcceptedMouseButtons(Qt.NoButton)

        # Por debajo de los segmentos, por encima del fondo.
        item.setZValue(3.25)

        return item

    def _on_edge_visual_changed(self, *args):
        """
        Se ejecuta cuando cambia el valor/color de algún borde.

        Actualiza solamente la capa visual de offset interno.
        No modifica geometría real ni intersecciones.
        """
        try:
            self._sync_internal_offset()
            self.update()

            sc = self.scene()
            if sc is not None:
                sc.update(self.sceneBoundingRect())

        except RuntimeError:
            pass
        except Exception as e:
            print(f"Error actualizando offset interno visual: {e}")


    def _clear_internal_offset_items(self):
        """
        Elimina las bandas visuales internas anteriores.
        """
        for it in list(getattr(self, "_internal_offset_items", [])):
            try:
                self._discard_graphics_item(it)
            except Exception:
                pass

        self._internal_offset_items = []


    def _sync_internal_offset(self):
        """
        Construye el offset interno visual.

        Nueva lógica:
        - El offset geométrico se calcula desde nodos base.
        - Si la figura tiene Chaikin, se aplica el mismo Chaikin al borde
        externo y al borde interno.
        - No modifica self.path().
        - No altera intersecciones.
        - Une las bandas por signo para evitar acumulación de transparencia.
        """
        self._clear_internal_offset_items()

        if not bool(getattr(self, "_internal_offset_enabled", True)):
            return

        if not bool(getattr(self, "_closed", False)):
            return

        if len(getattr(self, "_handles", [])) < 3:
            return

        # ------------------------------------------------------------
        # 1. Usar nodos base, no puntos visuales Chaikin.
        # ------------------------------------------------------------
        base_pts = self._get_base_points()

        if not base_pts or len(base_pts) < 3:
            return

        # Evitar último punto duplicado si existiera.
        if _dist2(base_pts[0], base_pts[-1]) < 1e-9:
            base_pts = base_pts[:-1]

        if len(base_pts) < 3:
            return

        n_base = len(base_pts)

        # ------------------------------------------------------------
        # 2. Calcular ancho base proporcional al tamaño del factor.
        # ------------------------------------------------------------
        base_width = self._compute_internal_offset_base_width(base_pts)

        if base_width <= 0.5:
            return

        # ------------------------------------------------------------
        # 3. Calcular valores y anchos por lado base.
        # ------------------------------------------------------------
        edge_values_base = []
        edge_widths_base = []

        for i in range(n_base):
            edge_value = self._edge_value_for_base_segment(i)
            edge_values_base.append(edge_value)

            edge_width = self._compute_internal_offset_width_for_edge(
                base_pts,
                base_width,
                edge_value
            )

            edge_widths_base.append(edge_width)

        # Si ningún lado tiene borde activo, no se dibuja offset.
        if not any(float(w) > 0.5 for w in edge_widths_base):
            return

        # ------------------------------------------------------------
        # 4. Calcular nodos internos desde geometría base.
        # ------------------------------------------------------------
        inner_base_pts = self._compute_inner_offset_points(
            base_pts,
            edge_widths_base
        )

        if not inner_base_pts or len(inner_base_pts) != len(base_pts):
            return

        # ------------------------------------------------------------
        # 5. Aplicar el mismo Chaikin a borde externo e interno.
        # ------------------------------------------------------------
        ch = 0

        try:
            if self._shape_type == "Freehand":
                ch = max(0, min(3, int(getattr(self, "chaikin", 0))))
        except Exception:
            ch = 0

        if ch > 0:
            outer_pts = smooth_chaikin(
                base_pts,
                iters=ch,
                closed=True
            )

            inner_pts = smooth_chaikin(
                inner_base_pts,
                iters=ch,
                closed=True
            )
        else:
            outer_pts = list(base_pts)
            inner_pts = list(inner_base_pts)

        if not outer_pts or not inner_pts:
            return

        if len(outer_pts) != len(inner_pts):
            return

        n_visual = len(outer_pts)

        if n_visual < 3:
            return

        # ------------------------------------------------------------
        # 6. Construir bandas visuales y unirlas por signo.
        # ------------------------------------------------------------
        positive_path = None
        negative_path = None

        for i in range(n_visual):
            edge_value = self._edge_value_for_visual_segment(
                i,
                outer_pts
            )

            try:
                edge_value_float = float(edge_value)
            except Exception:
                edge_value_float = 0.0

            if abs(edge_value_float) <= 1e-9:
                continue

            p1 = outer_pts[i]
            p2 = outer_pts[(i + 1) % n_visual]

            q2 = inner_pts[(i + 1) % n_visual]
            q1 = inner_pts[i]

            if _dist2(p1, p2) < 1e-9:
                continue

            band_path = self._make_internal_offset_band_path(
                p1,
                p2,
                q2,
                q1
            )

            if band_path.isEmpty():
                continue

            if edge_value_float > 0:
                positive_path = self._merge_internal_offset_path(
                    positive_path,
                    band_path
                )
            else:
                negative_path = self._merge_internal_offset_path(
                    negative_path,
                    band_path
                )

        # ------------------------------------------------------------
        # 7. Recortar las zonas absorbidas visualmente por interfases.
        #    Los valores originales de borde permanecen intactos.
        # ------------------------------------------------------------
        positive_path = self._apply_internal_offset_exclusions(positive_path)
        negative_path = self._apply_internal_offset_exclusions(negative_path)

        # ------------------------------------------------------------
        # 8. Crear como máximo dos capas visuales.
        # ------------------------------------------------------------
        positive_item = self._create_internal_offset_item(
            positive_path,
            1.0
        )

        negative_item = self._create_internal_offset_item(
            negative_path,
            -1.0
        )

        if positive_item is not None:
            self._internal_offset_items.append(positive_item)

        if negative_item is not None:
            self._internal_offset_items.append(negative_item)


    def _compute_internal_offset_base_width(self, pts):
        """
        Calcula el ancho base proporcional al tamaño del factor.

        Este ancho todavía no considera el valor de borde.
        Luego cada lado lo ajusta según abs(valor_borde).
        """
        area = abs(self._polygon_area(pts))

        if area <= 1e-6:
            return 0.0

        xs = [p.x() for p in pts]
        ys = [p.y() for p in pts]

        min_dim = min(max(xs) - min(xs), max(ys) - min(ys))

        if min_dim <= 4:
            return 0.0

        raw_width = 0.03 * math.sqrt(area)

        # Límite máximo absoluto y límite relativo al tamaño menor.
        upper = min(18.0, max(2.0, min_dim * 0.20))

        # El mínimo también se adapta a figuras pequeñas.
        lower = min(5.0, upper)

        return max(lower, min(raw_width, upper))


    def _compute_internal_offset_width(self, pts):
        """
        Método de compatibilidad.

        Mantiene disponible el cálculo anterior de ancho base, por si alguna
        parte del código todavía lo llama.
        """
        return self._compute_internal_offset_base_width(pts)


    def _compute_internal_offset_width_for_edge(self, pts, base_width, edge_value):
        """
        Calcula el ancho visual del offset para un lado específico.

        Reglas:
        - valor_borde == 0:
            no hay offset.

        - valor_borde != 0:
            el ancho depende del tamaño del factor y de abs(valor_borde).

        El signo no modifica el ancho:
            +3 y -3 generan el mismo espesor.
        """
        try:
            v = float(edge_value)
        except Exception:
            v = 0.0

        if abs(v) <= 1e-9:
            return 0.0

        magnitude = min(abs(v), 7.0)

        # Escala progresiva:
        # valor 1 => ancho base
        # valor 7 => ancho máximo
        # valores intermedios crecen de manera gradual
        if magnitude <= 1.0:
            multiplier = 0.80 + 0.20 * magnitude
        else:
            multiplier = 1.00 + ((magnitude - 1.0) / 6.0) * 0.80

        multiplier = max(0.80, min(multiplier, 1.80))

        width = float(base_width) * multiplier

        xs = [p.x() for p in pts]
        ys = [p.y() for p in pts]

        min_dim = min(max(xs) - min(xs), max(ys) - min(ys))

        # Límite final para evitar que un borde grande tape toda la figura.
        upper = min(26.0, max(2.0, min_dim * 0.30))

        return max(2.0, min(width, upper))


    def _polygon_area(self, pts):
        """
        Área firmada aproximada del polígono.
        """
        if not pts or len(pts) < 3:
            return 0.0

        acc = 0.0
        n = len(pts)

        for i in range(n):
            p = pts[i]
            q = pts[(i + 1) % n]
            acc += p.x() * q.y() - q.x() * p.y()

        return acc / 2.0


    def _edge_value_for_base_segment(self, idx):
        """
        Devuelve el valor de borde del segmento base idx.

        Prioridad:
        1. edgeValueToNext(), si existe.
        2. _edge_value_to_next, si existe.
        3. Inferencia por color rojo como fallback.
        """
        handles = getattr(self, "_handles", [])

        if not handles:
            return 0.0

        h = handles[int(idx) % len(handles)]

        try:
            if hasattr(h, "edgeValueToNext"):
                return float(h.edgeValueToNext())
        except Exception:
            pass

        try:
            if hasattr(h, "_edge_value_to_next"):
                return float(getattr(h, "_edge_value_to_next", 0.0))
        except Exception:
            pass

        # Fallback para versiones que solo guardan color:
        # rojo => borde positivo;
        # otros colores => sin offset.
        try:
            pen = h.penToNext()
            c = pen.color()

            if c.red() > 150 and c.green() < 140 and c.blue() < 140:
                return 1.0

        except Exception:
            pass

        return 0.0


    def _edge_value_for_visual_segment(self, visual_idx, visual_pts):
        """
        Devuelve el valor de borde correspondiente a un segmento visual.

        Si no hay Chaikin, visual_idx coincide con el segmento base.

        Si hay Chaikin, el segmento visual se asocia al segmento base
        más cercano. Esto permite que el offset acompañe la curva visual,
        sin convertir los puntos Chaikin en geometría real.
        """
        base_pts = self._get_base_points()
        base_n = len(base_pts)

        if base_n < 2:
            return 0.0

        # Caso simple: visual = base.
        if len(visual_pts) == base_n:
            return self._edge_value_for_base_segment(visual_idx)

        # Caso Chaikin: asociar por cercanía.
        p1 = visual_pts[int(visual_idx) % len(visual_pts)]
        p2 = visual_pts[(int(visual_idx) + 1) % len(visual_pts)]

        mid = QPointF(
            (p1.x() + p2.x()) / 2.0,
            (p1.y() + p2.y()) / 2.0
        )

        best_idx = 0
        best_d = None

        total_base_segments = base_n if bool(getattr(self, "_closed", False)) else base_n - 1

        for i in range(total_base_segments):
            a = base_pts[i]
            b = base_pts[(i + 1) % base_n]

            d = self._dist_point_to_segment2(mid, a, b)

            if best_d is None or d < best_d:
                best_d = d
                best_idx = i

        return self._edge_value_for_base_segment(best_idx)


    def _dist_point_to_segment2(self, p, a, b):
        """
        Distancia cuadrática de un punto a un segmento.
        """
        ax, ay = a.x(), a.y()
        bx, by = b.x(), b.y()
        px, py = p.x(), p.y()

        vx = bx - ax
        vy = by - ay

        den = vx * vx + vy * vy

        if den <= 1e-12:
            return _dist2(p, a)

        t = ((px - ax) * vx + (py - ay) * vy) / den
        t = max(0.0, min(1.0, t))

        q = QPointF(ax + t * vx, ay + t * vy)

        return _dist2(p, q)


    def _compute_inner_offset_points(self, pts, edge_widths):
        """
        Calcula nodos internos del polígono visual.

        Ahora el offset puede tener distinto ancho por lado.

        Para cada lado:
        - calcula normal interna;
        - desplaza la recta del lado hacia adentro según su ancho propio.

        Para cada nodo:
        - intersecta las dos rectas offset vecinas;
        - si falla, usa un fallback por promedio de normales.
        """
        n = len(pts)

        if n < 3:
            return []

        if not edge_widths or len(edge_widths) != n:
            return []

        max_width = max([float(w) for w in edge_widths] + [0.0])

        if max_width <= 0.5:
            return []

        normals = self._compute_inward_normals(pts, max_width)

        if len(normals) != n:
            return []

        offset_lines = []

        for i in range(n):
            a = pts[i]
            b = pts[(i + 1) % n]
            nx, ny = normals[i]

            w = float(edge_widths[i])

            a2 = QPointF(
                a.x() + nx * w,
                a.y() + ny * w
            )

            b2 = QPointF(
                b.x() + nx * w,
                b.y() + ny * w
            )

            offset_lines.append((a2, b2))

        inner = []

        # Se usa el path construido desde los puntos recibidos.
        # No usamos self.path(), porque self.path() puede estar suavizado
        # por Chaikin y volver inestable el cálculo del offset.
        poly_path = self._path_from_points(pts, closed=True)

        for i in range(n):
            prev_i = (i - 1) % n
            curr_i = i

            l1a, l1b = offset_lines[prev_i]
            l2a, l2b = offset_lines[curr_i]

            candidate = self._line_intersection(l1a, l1b, l2a, l2b)

            local_width = max(
                float(edge_widths[prev_i]),
                float(edge_widths[curr_i]),
                1.0
            )

            fallback_width = (
                float(edge_widths[prev_i]) + float(edge_widths[curr_i])
            ) / 2.0

            if fallback_width <= 0.5:
                fallback_width = local_width

            if candidate is None:
                candidate = self._fallback_inner_point(
                    pts[i],
                    normals[prev_i],
                    normals[curr_i],
                    fallback_width
                )

            # Evitar picos exagerados en esquinas muy agudas.
            max_reasonable = max(local_width * 5.0, 8.0)

            if _dist2(candidate, pts[i]) > max_reasonable * max_reasonable:
                candidate = self._fallback_inner_point(
                    pts[i],
                    normals[prev_i],
                    normals[curr_i],
                    fallback_width
                )

            # En polígonos cóncavos puede aparecer un punto afuera.
            # Si pasa, intentamos candidatos más conservadores.
            try:
                if not poly_path.contains(candidate):
                    conservative_candidates = [
                        self._fallback_inner_point(
                            pts[i],
                            normals[prev_i],
                            normals[curr_i],
                            fallback_width * 0.75
                        ),
                        QPointF(
                            pts[i].x() + normals[curr_i][0] * float(edge_widths[curr_i]),
                            pts[i].y() + normals[curr_i][1] * float(edge_widths[curr_i])
                        ),
                        QPointF(
                            pts[i].x() + normals[prev_i][0] * float(edge_widths[prev_i]),
                            pts[i].y() + normals[prev_i][1] * float(edge_widths[prev_i])
                        ),
                        self._fallback_inner_point(
                            pts[i],
                            normals[prev_i],
                            normals[curr_i],
                            fallback_width * 0.50
                        ),
                    ]

                    found = False

                    for cand in conservative_candidates:
                        if poly_path.contains(cand):
                            candidate = cand
                            found = True
                            break

                    if not found:
                        candidate = pts[i]

            except Exception:
                pass

            inner.append(candidate)

        return inner


    def _compute_inward_normals(self, pts, max_offset_width):
        """
        Calcula la normal interna de cada lado.

        La dirección hacia dentro se detecta probando qué normal cae dentro
        del path cerrado.
        """
        normals = []
        poly_path = self._path_from_points(pts, closed=True)
        n = len(pts)

        cx = sum(p.x() for p in pts) / float(n)
        cy = sum(p.y() for p in pts) / float(n)

        probe = max(1.5, min(5.0, float(max_offset_width) * 0.50))

        for i in range(n):
            a = pts[i]
            b = pts[(i + 1) % n]

            dx = b.x() - a.x()
            dy = b.y() - a.y()

            length = math.hypot(dx, dy)

            if length <= 1e-9:
                normals.append((0.0, 0.0))
                continue

            n1 = (-dy / length, dx / length)
            n2 = (dy / length, -dx / length)

            mid = QPointF(
                (a.x() + b.x()) / 2.0,
                (a.y() + b.y()) / 2.0
            )

            p1 = QPointF(
                mid.x() + n1[0] * probe,
                mid.y() + n1[1] * probe
            )

            p2 = QPointF(
                mid.x() + n2[0] * probe,
                mid.y() + n2[1] * probe
            )

            try:
                if poly_path.contains(p1):
                    normals.append(n1)
                    continue

                if poly_path.contains(p2):
                    normals.append(n2)
                    continue

            except Exception:
                pass

            # Fallback: elegir la normal que apunta más hacia el centro promedio.
            to_center_x = cx - mid.x()
            to_center_y = cy - mid.y()

            dot1 = to_center_x * n1[0] + to_center_y * n1[1]
            dot2 = to_center_x * n2[0] + to_center_y * n2[1]

            normals.append(n1 if dot1 >= dot2 else n2)

        return normals


    def _line_intersection(self, a1, a2, b1, b2):
        """
        Intersección entre dos rectas infinitas.
        Devuelve QPointF o None si son casi paralelas.
        """
        x1, y1 = a1.x(), a1.y()
        x2, y2 = a2.x(), a2.y()
        x3, y3 = b1.x(), b1.y()
        x4, y4 = b2.x(), b2.y()

        den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)

        if abs(den) <= 1e-9:
            return None

        px = (
            (x1 * y2 - y1 * x2) * (x3 - x4)
            - (x1 - x2) * (x3 * y4 - y3 * x4)
        ) / den

        py = (
            (x1 * y2 - y1 * x2) * (y3 - y4)
            - (y1 - y2) * (x3 * y4 - y3 * x4)
        ) / den

        return QPointF(px, py)


    def _fallback_inner_point(self, p, normal_prev, normal_curr, offset_width):
        """
        Fallback para esquinas complejas.

        Usa el promedio de las normales vecinas.
        """
        nx = float(normal_prev[0]) + float(normal_curr[0])
        ny = float(normal_prev[1]) + float(normal_curr[1])

        length = math.hypot(nx, ny)

        if length <= 1e-9:
            nx, ny = normal_curr
            length = math.hypot(nx, ny)

        if length <= 1e-9:
            return QPointF(p)

        nx /= length
        ny /= length

        return QPointF(
            p.x() + nx * offset_width,
            p.y() + ny * offset_width
        )


    def _make_internal_offset_band_path(self, p1, p2, q2, q1):
        """
        Crea la banda visual entre el lado original y el lado interno.
        """
        path = QPainterPath()
        path.setFillRule(Qt.WindingFill)
        path.moveTo(p1)
        path.lineTo(p2)
        path.lineTo(q2)
        path.lineTo(q1)
        path.closeSubpath()
        return path

    def _brush_for_internal_offset(self, edge_value):
        """
        Color visual del offset interno.

        Positivo:
            rojo translúcido.

        Negativo:
            cian translúcido para mayor contraste visual.

        Cero:
            no debería llegar acá porque no se dibuja offset.
        """
        try:
            v = float(edge_value)
        except Exception:
            v = 0.0

        if v > 0:
            c = QColor("#dc2626")
        else:
            c = QColor("#00e5ff")

        c.setAlpha(70)
        return QBrush(c)

    def _deform_raw_working_points_from_handle(self, handle):
        """
        Propaga el movimiento de un handle base a raw_working_points.

        No modifica raw_original_points.
        Solo modifica raw_working_points, que representa la versión cruda editable
        de la figura.

        La deformación es local:
        - el punto raw que originó el handle se mueve completo.
        - los puntos raw cercanos se mueven parcialmente.
        - los puntos raw próximos a los handles vecinos se mueven poco o nada.
        """
        if self._shape_type != "Freehand":
            return

        raw = getattr(self, "_raw_working_points", None)
        source_indices = getattr(self, "_base_source_indices", None)

        if not raw or not source_indices:
            return

        try:
            handle_idx = self._handles.index(handle)
        except ValueError:
            return

        if handle_idx < 0 or handle_idx >= len(source_indices):
            return

        raw_idx = int(source_indices[handle_idx])

        if raw_idx < 0 or raw_idx >= len(raw):
            return

        try:
            old_pos = QPointF(getattr(handle, "_last_raw_sync_pos", handle.pos()))
            new_pos = QPointF(handle.pos())
        except Exception:
            return

        delta = new_pos - old_pos

        if abs(delta.x()) < 1e-9 and abs(delta.y()) < 1e-9:
            return

        # Actualizar la referencia para el próximo movimiento.
        handle._last_raw_sync_pos = QPointF(new_pos)

        # Definir vecindad en raw a partir de los handles vecinos.
        if handle_idx > 0:
            left_idx = int(source_indices[handle_idx - 1])
        else:
            left_idx = 0

        if handle_idx + 1 < len(source_indices):
            right_idx = int(source_indices[handle_idx + 1])
        else:
            right_idx = len(raw) - 1

        left_idx = max(0, min(left_idx, len(raw) - 1))
        right_idx = max(0, min(right_idx, len(raw) - 1))

        # Asegurar orden.
        if left_idx > right_idx:
            left_idx, right_idx = right_idx, left_idx

        # Evitar tramos degenerados.
        if left_idx == right_idx:
            raw[raw_idx] = QPointF(raw[raw_idx] + delta)
            self._manual_edit_applied = True
            return

        left_span = max(1, raw_idx - left_idx)
        right_span = max(1, right_idx - raw_idx)

        new_raw = list(raw)

        for j in range(left_idx, right_idx + 1):
            if j <= raw_idx:
                # Peso 0 cerca del handle anterior, 1 en el handle movido.
                weight = 1.0 - ((raw_idx - j) / left_span)
            else:
                # Peso 1 en el handle movido, 0 cerca del handle siguiente.
                weight = 1.0 - ((j - raw_idx) / right_span)

            weight = max(0.0, min(1.0, float(weight)))

            if weight <= 0.0:
                continue

            new_raw[j] = QPointF(
                raw[j].x() + delta.x() * weight,
                raw[j].y() + delta.y() * weight
            )

        self._raw_working_points = new_raw
        self._manual_edit_applied = True

    def _discard_graphics_item(self, item):
        """
        Elimina de verdad un QGraphicsItem hijo:
        - lo oculta
        - lo saca de la escena
        - lo desparenta
        - si es QObject, intenta deleteLater()
        """
        if item is None:
            return

        try:
            item.setVisible(False)
        except Exception:
            pass

        try:
            sc = item.scene()
        except Exception:
            sc = None

        try:
            if sc is not None:
                sc.removeItem(item)
        except Exception:
            pass

        try:
            item.setParentItem(None)
        except Exception:
            pass

        try:
            if hasattr(item, "deleteLater"):
                item.deleteLater()
        except Exception:
            pass


    def _clear_handles_and_segments(self):
        """
        Limpia completamente los handles y segmentos actuales.
        Evita que queden nodos viejos huérfanos en la escena.
        """
        self._clear_internal_offset_items()
        
        for seg in list(getattr(self, "_segments", [])):
            self._discard_graphics_item(seg)
        self._segments.clear()

        for h in list(getattr(self, "_handles", [])):
            try:
                h.positionChanged.disconnect()
            except Exception:
                pass
            self._discard_graphics_item(h)
        self._handles.clear()

    def _on_segment_double_clicked(self, segment: 'SegmentItem', scene_pos: QPointF):
        if self._closed is True and len(self._handles) < 3:
            return

        h1, h2 = segment.handles


        if self._shape_type == "Freehand" and int(getattr(self, "chaikin", 0)) > 0:
            # En figuras suavizadas, respetamos más el punto visual donde el usuario hizo doble click.
            new_pt = self.mapFromScene(scene_pos)
        else:
            # En figuras sin suavizado, proyectar al segmento recto tiene sentido.
            new_pt = _project_point_on_segment(scene_pos, h1.pos(), h2.pos())

        old_pen = h1.penToNext()

        h_new = HandleItem(new_pt, radius=FACTOR_HANDLE_RADIUS, parent=self, pen_to_next=old_pen)
        self._connect_handle(h_new)
        h_new.setEditable(h1.isVisible())

        i1 = self._handles.index(h1)
        i2 = self._handles.index(h2)
        if (i2 == i1 + 1) or (i1 == len(self._handles)-1 and i2 == 0):
            insert_at = i1 + 1
        else:
            insert_at = min(i1, i2) + 1

        self._handles.insert(insert_at, h_new)
        self._rebuild_segments()
        self._after_geometry_changed()

    def set_simplify_params(self, min_step=None, rdp_eps=None, chaikin=None):
        if min_step is not None:
            self.min_step = float(min_step)
        if rdp_eps is not None:
            self.rdp_eps = float(rdp_eps)
        if chaikin is not None:
            self.chaikin = int(chaikin)

    def set_min_step(self, value: float):
        """
        Cambia la distancia mínima y recalcula los handles base
        desde raw_working_points.
        """
        self.min_step = max(0.1, float(value))

        if self._shape_type == "Freehand":
            self.simplify_freehand(
                min_step=self.min_step,
                rdp_eps=self.rdp_eps
            )
            self._after_geometry_changed()


    def set_rdp_eps(self, value: float):
        """
        Cambia el epsilon de RDP y recalcula los handles base
        desde raw_working_points.
        """
        self.rdp_eps = max(0.0, float(value))

        if self._shape_type == "Freehand":
            self.simplify_freehand(
                min_step=self.min_step,
                rdp_eps=self.rdp_eps
            )
            self._after_geometry_changed()

    def set_chaikin(self, value: int):
        self.chaikin = max(0, min(3, int(value)))
        self._sync_visual_path()
        self.update()

    def isClosed(self) -> bool:
        return self._closed

    def get_id(self) -> int | None:
        return getattr(self, "_id", None)

    def set_id(self, new_id: int):
        self._id = int(new_id)

    def handles(self):
        return list(self._handles)

    def segments(self):
        return list(self._segments)

    def current_points(self):
        return [h.pos() for h in self._handles]

    def current_segment_pen(self, i):
        return self._handles[i].penToNext()

    # ========================================================================
    # GESTIÓN DE DATOS Y SERIALIZACIÓN
    # ========================================================================

    def to_dict(self):
        points_data = [[p.x(), p.y()] for p in self.current_points()]

        data = {
            "type": "EditablePathItem",
            "id": self.get_id(),
            "shape_type": self._shape_type,
            "closed": self._closed,
            "points": points_data,

            "pen_color": self._default_pen.color().name(),
            "pen_width": self._default_pen.widthF(),
            "z_value": self.zValue()
        }

        # ------------------------------------------------------------
        # Datos específicos de Freehand
        # ------------------------------------------------------------
        if self._shape_type == "Freehand":
            raw_original = getattr(self, "_raw_original_points", [])
            raw_working = getattr(self, "_raw_working_points", [])
            source_indices = getattr(self, "_base_source_indices", [])

            data["freehand"] = {
                "min_step": float(getattr(self, "min_step", 2.0)),
                "rdp_eps": float(getattr(self, "rdp_eps", 3.0)),
                "chaikin": int(getattr(self, "chaikin", 0)),

                # Trazo original capturado.
                "raw_original_points": [
                    [float(p.x()), float(p.y())] for p in raw_original
                ],

                # Trazo crudo de trabajo, posiblemente deformado por edición manual.
                "raw_working_points": [
                    [float(p.x()), float(p.y())] for p in raw_working
                ],

                # Relación entre handles base y puntos crudos.
                "base_source_indices": [
                    int(i) for i in source_indices
                ],

                "manual_edit_applied": bool(
                    getattr(self, "_manual_edit_applied", False)
                )
            }

        return data

# =============================== helper geométrico ===============================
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

def filter_min_step_with_indices(points, min_step=1.5):
    if not points:
        return [], []

    out = [points[0]]
    idxs = [0]
    ms2 = min_step * min_step

    for i, p in enumerate(points[1:], start=1):
        if _dist2(p, out[-1]) >= ms2:
            out.append(p)
            idxs.append(i)

    return out, idxs


def simplify_rdp_with_indices(points, indices, epsilon=2.0):
    if len(points) < 3:
        return list(points), list(indices)

    a, b = points[0], points[-1]
    dmax, idx = 0.0, 0

    for i in range(1, len(points) - 1):
        d = _perp_dist(points[i], a, b)
        if d > dmax:
            idx, dmax = i, d

    if dmax > epsilon:
        left_pts, left_idxs = simplify_rdp_with_indices(
            points[:idx + 1],
            indices[:idx + 1],
            epsilon
        )
        right_pts, right_idxs = simplify_rdp_with_indices(
            points[idx:],
            indices[idx:],
            epsilon
        )
        return left_pts[:-1] + right_pts, left_idxs[:-1] + right_idxs

    return [a, b], [indices[0], indices[-1]]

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