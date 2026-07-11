from PyQt5.QtCore import QRectF, pyqtSignal, QPointF, Qt
from PyQt5.QtGui import QPainterPath, QPen, QBrush, QColor
from PyQt5.QtWidgets import QGraphicsObject, QGraphicsPathItem, QColorDialog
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
        self.setFlag(self.GraphicsItemFlag.ItemIsMovable, False)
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


# ========================= SegmentItem (tramo independiente) ==================
class SegmentItem(QGraphicsPathItem):
    def __init__(self, h1: HandleItem, h2: HandleItem, parent=None):
        super().__init__(parent)
        self._h1 = h1
        self._h2 = h2
        self.setZValue(5)

        self._editable = False
        self._dragging_parent = False
        self._drag_start_scene = None
        self._parent_start_pos = None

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

    def mousePressEvent(self, event):
        if not self._editable:
            return super().mousePressEvent(event)

        if event.button() == Qt.LeftButton:
            parent = self.parentItem()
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
                self._h1.setPenToNext(p)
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


# ========================= EditablePathItem (contenedor) ======================
class EditablePathItem(QGraphicsObject):
    
    segmentAdded = pyqtSignal(QGraphicsPathItem)

    def __init__(self, pen: QPen, first_point: QPointF, shape_type: str, parent=None, shape_id: int | None = None):
        super().__init__(parent)
        self._id = int(shape_id) if shape_id is not None else None  # <-- NUEVO ID
        self._properties = {}
        self._shape_type = str(shape_type)
        self._handles = []
        self._segments = []
        self._closed = False
        self._editing = False
        self._base_z = self.zValue()
        
        self._default_pen = QPen(pen)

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
                
        h0 = HandleItem(first_point, radius=4.0, parent=self, pen_to_next=self._default_pen)
        self._connect_handle(h0)
        self._handles.append(h0)

        self.setFlag(self.GraphicsItemFlag.ItemHasNoContents, True)

    # ========================================================================
    # MÉTODO CRÍTICO: path() - Construye el QPainterPath para intersecciones
    # ========================================================================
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

    # ========================================================================
    # Método alternativo: shape() - Define el área de colisión/selección
    # ========================================================================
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

    # ========================================================================
    # QGraphicsObject requeridos
    # ========================================================================
    def boundingRect(self) -> QRectF:
        if not self._handles and not self._segments:
            return QRectF(0, 0, 0, 0)
        
        # MÉTODO 1: Unión de bounding rects de hijos
        rect = None
        for it in [*self._handles, *self._segments]:
            r = it.mapToParent(it.boundingRect()).boundingRect()
            rect = r if rect is None else rect.united(r)
        
        if rect is not None:
            return rect
        
        # MÉTODO 2 (fallback): Calcular desde los handles directamente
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

    # ========================================================================
    # API pública
    # ========================================================================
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

    def add_point(self, pt: QPointF, pen: QPen) -> QGraphicsPathItem:
        if self._closed:
            return None

        # En Freehand guardamos también el punto crudo,
        # pero NO frenamos la creación visual del handle.
        if self._shape_type == "Freehand":
            p = QPointF(pt)
            self._raw_original_points.append(QPointF(p))
            self._raw_working_points.append(QPointF(p))

        h_new = HandleItem(pt, radius=4.0, parent=self, pen_to_next=self._default_pen)
        self._connect_handle(h_new)

        if self._handles:
            h_new.setEditable(self._handles[0].isVisible())

        if self._handles:
            h_last = self._handles[-1]
            h_last.setPenToNext(pen)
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
        h_last.setPenToNext(pen)
        seg = SegmentItem(h_last, h_first, parent=self)
        self._segments.append(seg)
        self._closed = True
        self.segmentAdded.emit(seg)
        self.prepareGeometryChange()
        self.setEditable(False)
        self._sync_visual_path()
        
        return seg


    def rebuild_from_points(self, points: list, pen: QPen, update_raw: bool = True, source_indices: list | None = None):
        
        if not points or len(points) < 2:
            return

        was_closed = bool(getattr(self, "_closed", False))
        was_editing = bool(getattr(self, "_editing", False))

        self._updating_from_internal_operation = True

        try:
            self.prepareGeometryChange()

            # CLAVE: eliminar realmente handles y segmentos anteriores
            self._clear_handles_and_segments()

            self._closed = False
            self._default_pen = QPen(pen)

            h0 = HandleItem(points[0], radius=4.0, parent=self, pen_to_next=self._default_pen)
            self._connect_handle(h0)
            self._handles.append(h0)

            for pt in points[1:]:
                h_new = HandleItem(pt, radius=4.0, parent=self, pen_to_next=self._default_pen)
                self._connect_handle(h_new)

                h_last = self._handles[-1]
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


    def _sync_visual_path(self):
        """
        Sincroniza el item visual suavizado.

        Si Chaikin está en 0, no se muestra un item visual extra.
        Si Chaikin > 0, se muestra la curva suavizada.
        Los segmentos base pueden seguir visibles durante edición para mostrar handles.
        """
        if not hasattr(self, "_visual_item") or self._visual_item is None:
            return

        visual_path = self.path()

        self.prepareGeometryChange()
        self._visual_item.setPath(visual_path)

        show_visual = (
            self._shape_type == "Freehand"
            and int(getattr(self, "chaikin", 0)) > 0
            and not visual_path.isEmpty()
        )

        self._visual_item.setVisible(show_visual)

        pen = QPen(self._default_pen)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        self._visual_item.setPen(pen)

        # Si hay suavizado y NO está en edición, ocultamos los segmentos rectos base
        # para que el usuario vea solo la curva limpia.
        # Si está en edición, dejamos segmentos + handles visibles como guía.
        for seg in self._segments:
            try:
                seg.setVisible((not show_visual) or bool(self._editing))
            except Exception:
                pass

        self.update()

    def simplify_freehand(self, min_step: float | None = None, rdp_eps: float | None = None, keep_at_least: int = 6):
        """
        Limpia el trazo freehand usando:
        1) distancia mínima
        2) RDP

        El resultado se convierte en handles base editables.
        Chaikin NO genera handles: solo se aplica visualmente desde esos puntos base.
        """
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

        self.rebuild_from_points(
            pts3,
            self._default_pen,
            update_raw=False,
            source_indices=idx3
        )

        self._sync_visual_path()
        self.update()

    def remove_handle(self, handle: 'HandleItem'):
        if handle not in self._handles:
            return
        if len(self._handles) <= 3:
            return

        self._handles.remove(handle)
        handle.setParentItem(None)
        self._rebuild_segments()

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

        h_new = HandleItem(new_pt, radius=4.0, parent=self, pen_to_next=old_pen)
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