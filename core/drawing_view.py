from PyQt5.QtWidgets import (
    QGraphicsView, QGraphicsScene, QGraphicsPixmapItem, QGraphicsPolygonItem, 
    QFileDialog, QGraphicsLineItem, QGraphicsPathItem, QAbstractScrollArea
)
from PyQt5.QtGui import QPixmap, QPen, QColor, QPainter, QPainterPath
from PyQt5.QtCore import Qt, QLineF, QPointF, QRectF, pyqtSignal, QPoint
from .editable_path_item_2 import EditablePathItem, HandleItem

from ui.load_frame import FactorDialog

import math
#Agregar esta biblioteca para el comando undo/redo
from PyQt5.QtWidgets import QUndoCommand 
try:
    from .commands import AddItemCommand, DeleteItemCommand
except ImportError:
    AddItemCommand = None
    DeleteItemCommand = None
    

    
# =============================== ALGORITMOS MATEMÁTICOS ===============================
def _dist2(a, b):
    dx, dy = a.x()-b.x(), a.y()-b.y()
    return dx*dx + dy*dy

def _perp_dist(p, a, b):
    ax, ay, bx, by, px, py = a.x(), a.y(), b.x(), b.y(), p.x(), p.y()
    vx, vy = bx-ax, by-ay
    if vx*vx + vy*vy == 0: return math.hypot(px-ax, py-ay)
    t = ((px-ax)*vx + (py-ay)*vy)/(vx*vx + vy*vy)
    t = max(0.0, min(1.0, t))
    qx, qy = ax + t*vx, ay + t*vy
    return math.hypot(px-qx, py-qy)

def simplify_rdp(points, epsilon):
    if len(points) < 3: return list(points)
    a, b = points[0], points[-1]
    dmax, idx = 0.0, 0
    for i in range(1, len(points)-1):
        d = _perp_dist(points[i], a, b)
        if d > dmax: idx, dmax = i, d
    if dmax > epsilon:
        return simplify_rdp(points[:idx+1], epsilon)[:-1] + simplify_rdp(points[idx:], epsilon)
    return [a, b]

def filter_min_step(points, min_step):
    if not points: return []
    out = [points[0]]
    ms2 = min_step*min_step
    for p in points[1:]:
        if _dist2(p, out[-1]) >= ms2: out.append(p)
    return out

def smooth_chaikin(points, iters=1, closed=False):
    if len(points) < 3: return list(points)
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

# =============================== COLORED OVERLAY ===============================
class ColoredOverlay:
    def __init__(self, scene, editable_item, chaikin_iters=0, sample_step_px=3.0):
        self.scene = scene
        self.editable = editable_item
        self.chaikin_iters = int(chaikin_iters)
        self.sample_step = float(sample_step_px)
        self._items = []

        # Conectar señales
        if hasattr(self.editable, 'segmentAdded'):
            self.editable.segmentAdded.connect(lambda _: self._hook_signals())
        self._hook_signals()
        self.update_overlay()

    def _hook_signals(self):
        for h in self.editable.handles():
            try: h.positionChanged.disconnect(self.update_overlay)
            except: pass
            h.positionChanged.connect(self.update_overlay)
            
            try: h.penToNextChanged.disconnect(self.update_overlay)
            except: pass
            h.penToNextChanged.connect(self.update_overlay)

    def set_chaikin_iters(self, iters):
        self.chaikin_iters = int(iters)
        self.update_overlay()

    def clear(self):
        for it in self._items:
            if it.scene() == self.scene:
                self.scene.removeItem(it)
        self._items.clear()

    def update_overlay(self):
        pts = self.editable.current_points()
        closed = self.editable.current_closed()
        if len(pts) < 2:
            self.clear()
            return

        # 1. Calcular curva suavizada
        curve = smooth_chaikin(pts, self.chaikin_iters, closed) if self.chaikin_iters > 0 else pts
        
        # 2. Resamplear para coloreado suave
        samples = resample_polyline(curve, closed, self.sample_step)
        
        # 3. Mapear al color del segmento base
        seg_indices = map_samples_to_base_segments(samples, pts, closed)
        
        self.clear()
        if len(samples) < 2: return

        i0 = 0
        for i in range(1, len(samples)):
            if seg_indices[i] != seg_indices[i-1]:
                pen = self.editable.current_segment_pen(seg_indices[i-1])
                self._add_subpath(samples[i0:i+1], pen)
                i0 = i
        
        pen = self.editable.current_segment_pen(seg_indices[-1])
        self._add_subpath(samples[i0:], pen)

    def _add_subpath(self, pts, pen):
        if len(pts) < 2: return
        p = QPainterPath(pts[0])
        for q in pts[1:]: p.lineTo(q)
        
        item = QGraphicsPathItem(p)
        new_pen = QPen(pen)
        new_pen.setCapStyle(Qt.RoundCap)
        item.setPen(new_pen)
        item.setZValue(self.editable.zValue() - 0.1) # Justo debajo de los nodos
        item.setAcceptedMouseButtons(Qt.NoButton)
        self.scene.addItem(item)
        self._items.append(item)    
    
    

class DrawingView(QGraphicsView):
    
    # señal que emite x,y en coordenadas de escena
    cursorMoved = pyqtSignal(float, float)
    # señal que emite el nuevo nivel de zoom
    zoomChanged = pyqtSignal(float)
    # señal que emite el item (o None)
    selectedShapeChanged = pyqtSignal(object)  
    
    def __init__(self):
        super().__init__()

        self.scene = QGraphicsScene()
        self.setScene(self.scene)

        self.undo_stack = None #Esta variable es para guardar la pila
        self.shapes = []
        
        # Variables de configuración Freehand
        self.freehand_min_step = 2.0
        self.freehand_rdp_eps = 3.0
        self.freehand_chaikin = 0
        self.freehand_auto_close = True
        self.freehand_snap_px = 12.0
        self.freehand_force_close = False

        self.file_path = None
        self.pixmap_item = None
        
        # Configuración View
        self.setMouseTracking(True)
        self.setRenderHint(QPainter.Antialiasing)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorUnderMouse)
        self.setFocusPolicy(Qt.StrongFocus)
        self.load_background_image()  
        
        
        # Configuracion del viewport
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setRenderHint(QPainter.Antialiasing)
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        
        #Esto es lo que ayuda a que el zoom se sienta natural
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorUnderMouse)
                             
        self.setFocusPolicy(Qt.StrongFocus)  # para que funcione keyPressEvent

        self.scale_factor = 1.15

        self.draw_mode = "Polyline"
        self.pan_mode = False
        self._panning = False
        self._pan_last = None
        self.editable_item = None
        self._selected_shape = None
        self._freehand_drawing_active = False

        self.pen = QPen(Qt.black, 2)
        self.temp_pen = QPen(Qt.red, 2, Qt.DashLine)
        self.color = "Black" 

        self.freehand_min_step_default = 2.0
        self.freehand_rdp_eps_default  = 3.0
        self.freehand_chaikin_default = 0.0

        #Variables de dibujo
        self.drawing_path = None
        self.path_item = None
        self.drawing_temp_path = None
        self.temp_path_item = None
        self.current_coord = None
        self.editable_mode = False
        self.shape_path = []
        self._last_mouse_viewport_pos = None
    

    def set_undo_stack(self, stack):
        self.undo_stack = stack
    # ---------------------------- Metodos de Visualizacion ----------------------------
    def get_zoom_percent(self) -> float:
        # Usa la escala de la transformacion para estimar el zoom actual
        return round(self.transform().m11() * 100.0, 1)
    
    def zoom_to_percent(self, percent: float):
        # Limites razonables de zoom
        if percent < 10:
            percent = 10
        elif percent > 400:
            percent = 400

        # Reset y aplicar escala
        self.resetTransform()
        scale = percent / 100.0
        self.scale(scale, scale)
        
    # --- helpers de zoom centrado en un punto ---
    def zoom_at_viewport_pos(self, vp_pos, factor: float):
        if vp_pos is None:
            vp_pos = self.viewport().rect().center()
        old_scene_pos = self.mapToScene(vp_pos)
        self.scale(factor, factor)
        new_scene_pos = self.mapToScene(vp_pos)
        delta = new_scene_pos - old_scene_pos
        self.translate(delta.x(), delta.y())

    def zoom_in_at_cursor(self):
            """Acerca la imagen un 15%."""
            self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
            self.scale(1.15, 1.15)
            # IMPORTANTE: Esto avisa a la UI que cambió el zoom
            self.zoomChanged.emit(self.get_zoom_percent())

    def zoom_out_at_cursor(self):
            """Aleja la imagen."""
            self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
            self.scale(1 / 1.15, 1 / 1.15)
            # Avisa a la UI
            self.zoomChanged.emit(self.get_zoom_percent())
        
    def zoom_to_percent_at(self, percent: float):
            """Fija el zoom a un porcentaje específico (ej: 100 para tamaño original)."""
            # Limitar para que no se rompa
            percent = max(10.0, min(400.0, float(percent)))
            
            # Calcular el factor necesario para llegar al porcentaje deseado
            current_zoom = self.transform().m11()
            target_zoom = percent / 100.0
            factor = target_zoom / current_zoom
            
            self.setTransformationAnchor(QGraphicsView.AnchorViewCenter)
            self.scale(factor, factor)
            
            self.zoomChanged.emit(self.get_zoom_percent())

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            old_ta = self.transformationAnchor()
            old_ra = self.resizeAnchor()

            self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
            self.setResizeAnchor(QGraphicsView.AnchorUnderMouse)

            factor = 1.15 if event.angleDelta().y() > 0 else (1 / 1.15)
            self.scale(factor, factor)

            # restaurar
            self.setTransformationAnchor(old_ta)
            self.setResizeAnchor(old_ra)

            event.accept()
            self.zoomChanged.emit(self.get_zoom_percent())
        else:
            super().wheelEvent(event)


    def set_pan_mode(self, enabled: bool):
        self.pan_mode = enabled
        self.setDragMode(QGraphicsView.NoDrag)   # ✅ no usar ScrollHandDrag
        self.setCursor(Qt.OpenHandCursor if enabled else Qt.ArrowCursor)

    
    def load_background_image_from_path(self, path: str):
        if not path:
            return
        pixmap = QPixmap(path)
        if pixmap.isNull():
            return
        # Opcional: limpiar fondo anterior
        for it in self.scene.items():
            # z=-1 lo usamos para el fondo
            if hasattr(it, "zValue") and it.zValue() == -1:
                self.scene.removeItem(it)
        item = QGraphicsPixmapItem(pixmap)
        item.setZValue(-1)
        self.scene.addItem(item)
        self.file_path = path
        
        # Ajustar vista inicial
        self.setSceneRect(item.boundingRect())
        self.fitInView(item, Qt.KeepAspectRatio)
        self.zoomChanged.emit(self.get_zoom_percent())
        
    def load_background_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Seleccionar plano base", "", "Imágenes (*.png *.jpg *.jpeg *.bmp *.gif)"
        )
        if path:
            self.load_background_image_from_path(path)

    def set_pen_width(self, width: float):
        try:
            w = float(width)
            if w <= 0:
                w = 1.0
            self.pen.setWidthF(w)
        except Exception:
            pass
    
    def set_draw_mode(self, mode):
        self.draw_mode = mode

    def set_draw_color(self, color):
        self.pen.setColor(QColor(color))
        self.color = color

    def set_edge_value(self, edge):
        self.edge_value = edge
        self.pen.setColor(QColor("Black"))
        self.color = "Black"
        if (edge >= 0):
            self.pen.setColor(QColor("Red"))
            self.color = "Red"
            
          
    # ---------------------------- Metodos de Dibujo ----------------------------
    def mouseMoveEvent(self, event):
        scene_pos = self.mapToScene(event.pos())
        self._last_mouse_viewport_pos = event.pos()
        try:
            self.cursorMoved.emit(scene_pos.x(), scene_pos.y())
        except Exception:
            pass

        if self._panning and self._pan_last is not None:
            delta = event.pos() - self._pan_last
            self._pan_last = event.pos()

            hbar = self.horizontalScrollBar()
            vbar = self.verticalScrollBar()
            hbar.setValue(hbar.value() - delta.x())
            vbar.setValue(vbar.value() - delta.y())

            event.accept()
            return

        # ✅ Si un HandleItem tiene capturado el mouse, NO agregues puntos (dejá que se arrastre)
        grabber = self.scene.mouseGrabberItem()
        if isinstance(grabber, HandleItem):
            return super().mouseMoveEvent(event)

        # ✅ Solo dibujar freehand mientras estamos en “modo trazo” (no en edición)
        if self.draw_mode == "Freehand" and self._freehand_drawing_active and self.editable_item is not None and (event.buttons() & Qt.LeftButton):
            self.editable_item.add_point(scene_pos, self.pen)
            return

        return super().mouseMoveEvent(event)



    def mousePressEvent(self, event):
        if self.pan_mode and event.button() == Qt.LeftButton:
            self._panning = True
            self._pan_last = event.pos()
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
            return
        
        scene_pos = self.mapToScene(event.pos())
        
        item = self.itemAt(event.pos())

        # --- SELECT: click izquierdo sobre figura guardada => volverla editable ---
        if event.button() == Qt.LeftButton and self.draw_mode == "Select":
            scene_pos = self.mapToScene(event.pos())

            # 1) Prioridad absoluta: si hay un HandleItem bajo el cursor, dejar que lo maneje
            items = self.scene.items(scene_pos)  # ordenados de arriba hacia abajo
            for it in items:
                if isinstance(it, HandleItem):
                    # Si querés: opcionalmente activar como seleccionada su figura padre
                    editable = self._editable_from_clicked_item(it)
                    if editable is not None and editable in self.shapes:
                        if self._selected_shape is not None and self._selected_shape is not editable:
                            self._selected_shape.setEditable(False)
                        self._selected_shape = editable
                        self.editable_item = editable
                        editable.setEditable(True)

                    return super().mousePressEvent(event)

            # 2) Si no hay handle, seleccionar figura (EditablePathItem) clickeada
            top = self.itemAt(event.pos())
            editable = self._editable_from_clicked_item(top)
            if editable is not None and editable in self.shapes:
                if self._selected_shape is not None and self._selected_shape is not editable:
                    self._selected_shape.setEditable(False)
                self._selected_shape = editable
                self.selectedShapeChanged.emit(editable)
                self.editable_item = editable
                editable.setEditable(True)
                return super().mousePressEvent(event)

            # 3) Click en vacío: deseleccionar
            if self._selected_shape is not None:
                self._selected_shape.setEditable(False)
            self._selected_shape = None
            self.editable_item = None
            return super().mousePressEvent(event)


        # Si NO estamos en Select, y clickeo un HandleItem, dejo que el item maneje el drag.
        if isinstance(item, HandleItem):
            return super().mousePressEvent(event)        
        elif event.button() == Qt.LeftButton and self.draw_mode == "Polyline":
            if self.editable_item is None:
                self.editable_item = EditablePathItem(self.pen, scene_pos, "Polyline")
                self.scene.addItem(self.editable_item)  # o self.scene().addItem(...)
                self.setFocus()
            else:
                self.editable_item.add_point(scene_pos, self.pen)
            return
        elif event.button() == Qt.LeftButton and self.draw_mode == "Freehand" and self.editable_item is None:
            self.editable_item = EditablePathItem(self.pen, scene_pos, "Freehand")
            self.editable_item.set_simplify_params(
                min_step=getattr(self, "freehand_min_step_default", 2.0),
                rdp_eps=getattr(self, "freehand_rdp_eps_default", 3.0),
                chaikin=getattr(self, "freehand_chaikin_default", 0),
            )
            self.scene.addItem(self.editable_item)
            self._freehand_drawing_active = True
            self.setFocus()
            return
        return super().mousePressEvent(event)


    def mouseReleaseEvent(self, event):
        if self._panning and event.button() == Qt.LeftButton:
            self._panning = False
            self._pan_last = None
            self.setCursor(Qt.ArrowCursor)
            event.accept()
            return
        elif event.button() == Qt.LeftButton and self.draw_mode == "Freehand" and self.editable_item is not None:
            if self._freehand_drawing_active:
                self.editable_item.simplify_freehand()
                self.editable_item.close(self.pen)
                dlg = FactorDialog(parent=self.window())
                dlg.exec_()
                self.shapes.append(self.editable_item)
                self.editable_item = None
                self._freehand_drawing_active = False
            return
        return super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        # --- CASO 1: ELIMINAR FORMA SELECCIONADA ---
        if self.draw_mode == "Select" and self._selected_shape is not None:
            if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
                # Si tenemos undo_stack, usamos el comando
                if hasattr(self, 'undo_stack') and self.undo_stack is not None:
                    cmd = DeleteItemCommand(self.scene, self._selected_shape, self.shapes)
                    self.undo_stack.push(cmd)
                else:
                    # Fallback (tu código original) por si falla la carga del stack
                    try:
                        if self._selected_shape in self.shapes:
                            self.shapes.remove(self._selected_shape)
                        self.scene.removeItem(self._selected_shape)
                    except Exception: pass
                
                self._selected_shape = None
                self.editable_item = None
                return

        # --- CASO 2: CONFIRMAR CREACIÓN (ENTER) ---
        if self.editable_item is not None:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                
                # Cerrar geometría si es Polilínea
                if self.draw_mode == "Polyline":
                    self.editable_item.close(self.pen)
                
                # Abrir diálogo
                dlg = FactorDialog(parent=self.window())
                if dlg.exec_(): # Si el usuario da OK
                    
                    if hasattr(self, 'undo_stack') and self.undo_stack is not None:
                        # EMPUJAR COMANDO: Esto ejecutará 'redo()' automáticamente,
                        # lo que agregará el item a self.shapes de forma segura.
                        cmd = AddItemCommand(self.scene, self.editable_item, self.shapes, "Crear Forma")
                        self.undo_stack.push(cmd)
                    else:
                        # Fallback original
                        self.shapes.append(self.editable_item)
                    
                    self.editable_item = None # Soltar referencia para empezar uno nuevo
                else:
                    # Si cancela el diálogo, tal vez quieras borrar el dibujo pendiente?
                    # self.scene.removeItem(self.editable_item)
                    pass
                return

            # --- CASO 3: EDICIÓN DE NODOS ---
            elif event.key() == Qt.Key_E:
                # Tu código original
                try:
                    visible = not self.editable_item.handles()[0].isVisible()
                    self.editable_item.setEditable(visible)
                except: pass
                return

            elif event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
                # Tu código original para borrar nodos internos
                h = self._current_selected_handle()
                if h is not None:
                    self.editable_item.remove_handle(h)
                return

        return super().keyPressEvent(event)


    def _current_selected_handle(self):
        if self.editable_item is None:
            return None
        for h in self.editable_item.handles():
            if h.isSelected():
                return h
        return None
    
    
    def _editable_from_clicked_item(self, item):
        """
        Dado un item clickeado (puede ser HandleItem/SegmentItem u otro hijo),
        sube por la jerarquía hasta encontrar un EditablePathItem.
        """
        it = item
        while it is not None and not isinstance(it, EditablePathItem):
            it = it.parentItem()
        return it if isinstance(it, EditablePathItem) else None


    def _set_active_editable(self, editable: EditablePathItem | None):
        """
        Desactiva el editable actual (si existe) y activa el nuevo (si pertenece a self.shapes).
        """
        if self.editable_item is not None and self.editable_item is not editable:
            self.editable_item.setEditable(False)

        self.editable_item = editable

        if self.editable_item is not None:
            # Solo permitir edición si es una figura “guardada”
            if self.editable_item in self.shapes:
                self.editable_item.setEditable(True)
                self.setFocus()
            else:
                # Si por algún motivo no está en shapes, no la dejamos editable
                self.editable_item.setEditable(False)
                self.editable_item = None
    
    ##Setters de configuracion Freehand
    
    def _update_selected_shape_params(self):
        """Helper para refrescar la figura seleccionada si cambian los parámetros RDP/MinStep."""
        # Nota: Cambiar RDP/MinStep en una figura YA DIBUJADA es complejo porque implica
        # reconstruir los puntos base. Por ahora, estos parámetros suelen aplicar solo 
        # a trazos NUEVOS. Si quieres que apliquen a lo existente, necesitarías guardar
        # los puntos RAW originales en cada item, lo cual es más avanzado.
        # Por ahora, nos enfocamos en que Chaikin (suavizado visual) sí funcione en tiempo real.
        pass

    # --- Setters corregidos para conectar con Drawing_Frame ---

    def set_freehand_min_step(self, val): 
        # Actualizamos la variable _default que usa el mousePressEvent
        self.freehand_min_step_default = float(val)

    def set_freehand_rdp(self, val): 
        # Actualizamos la variable _default
        self.freehand_rdp_eps_default = float(val)

    def set_freehand_chaikin(self, val): 
        val = int(val)
        self.freehand_chaikin_default = val
        print(f"DEBUG: chaikin cambiado a {val}")
        # Lógica para actualizar en tiempo real si hay una figura seleccionada
        if self._selected_shape and hasattr(self._selected_shape, '_overlay_ref'):
            overlay = self._selected_shape._overlay_ref
            if overlay:
                overlay.set_chaikin_iters(val)
                self.scene.update()

    # Estos los dejamos por compatibilidad, aunque hayas quitado los botones visuales
    def set_freehand_snap(self, val): self.freehand_snap_px = float(val)
    def set_freehand_auto_close(self, val): self.freehand_auto_close = bool(val)
    def set_freehand_force_close(self, val): self.freehand_force_close = bool(val)

    def set_undo_stack(self, stack): self.undo_stack = stack
   
    # ---------------------------- LÓGICA INTERNA DE LOS BOTONES DE FREEHAND ----------------------------

    def _start_freehand(self, pos):
        self._freehand_active = True
        self._raw_points = [pos]
        self._temp_rubber_item = QGraphicsPathItem()
        self._temp_rubber_item.setPen(self.pen)
        self.scene.addItem(self._temp_rubber_item)

    def _update_freehand(self, pos):
        # Filtro básico de distancia para no saturar
        if _dist2(pos, self._raw_points[-1]) < self.freehand_min_step**2: return
        self._raw_points.append(pos)
        
        path = QPainterPath(self._raw_points[0])
        for p in self._raw_points[1:]: path.lineTo(p)
        self._temp_rubber_item.setPath(path)

    def _finish_freehand(self):
        self._freehand_active = False
        if self._temp_rubber_item:
            self.scene.removeItem(self._temp_rubber_item)
            self._temp_rubber_item = None

        # 1. Filtrar
        pts = filter_min_step(self._raw_points, self.freehand_min_step)
        if len(pts) < 2: return

        # 2. Cerrar (Snap)
        closed = False
        if self.freehand_force_close:
            closed = True
        elif self.freehand_auto_close and _dist2(pts[0], pts[-1]) <= self.freehand_snap_px**2:
            pts[-1] = pts[0]; closed = True

        # 3. Simplificar (RDP)
        base_pts = simplify_rdp(pts, self.freehand_rdp_eps)
        if len(base_pts) < 2: return

        # 4. Crear Item Editable
        item = EditablePathItem(self.pen, base_pts[0], "Freehand")
        for p in base_pts[1:]: item.add_point(p, self.pen)
        if closed: item.close(self.pen)
        
        self.scene.addItem(item)
        
        # 5. Agregar Overlay (Chaikin)
        # Guardamos referencia al overlay en el item para poder actualizarlo luego
        overlay = ColoredOverlay(self.scene, item, chaikin_iters=self.freehand_chaikin)
        item._overlay_ref = overlay 

        # 6. Finalizar
        self._finalize_creation(item)

    def _finalize_creation(self, item):
        # Diálogo de factores
        dlg = FactorDialog(parent=self.window())
        if dlg.exec_():
            if self.undo_stack and AddItemCommand:
                self.undo_stack.push(AddItemCommand(self.scene, item, self.shapes, "Crear Forma"))
            else:
                self.shapes.append(item)
        else:
            self.scene.removeItem(item)
            # Limpiar overlay si se cancela
            if hasattr(item, '_overlay_ref'): item._overlay_ref.clear()

        self.editable_item = None

    def _select_shape(self, item):
        self._deselect_all()
        self._selected_shape = item
        item.setEditable(True)
        self.selectedShapeChanged.emit(item)

    def _deselect_all(self):
        if self._selected_shape:
            self._selected_shape.setEditable(False)
        self._selected_shape = None

    def _delete_shape(self, item):
        if self.undo_stack and DeleteItemCommand:
            self.undo_stack.push(DeleteItemCommand(self.scene, item, self.shapes))
        else:
            if item in self.shapes: self.shapes.remove(item)
            self.scene.removeItem(item)
            if hasattr(item, '_overlay_ref'): item._overlay_ref.clear()
        self._selected_shape = None
   
   
    """
    def highlight_lines_in_rect(self, rect):
        for item in self.scene.items():
            if isinstance(item, QGraphicsPolygonItem):
                polygon = item.polygon()
                for i in range(len(polygon) - 1):
                    p1, p2 = polygon[i], polygon[i + 1]
                    if rect.contains(p1) and rect.contains(p2):
                        line_item = QGraphicsLineItem(QLineF(p1, p2))
                        line_item.setPen(QPen(QColor("yellow"), 2))
                        self.scene.addItem(line_item)

            elif isinstance(item, QGraphicsPathItem):
                path = item.path()
                for i in range(0, int(path.elementCount()) - 1):
                    e1 = path.elementAt(i)
                    e2 = path.elementAt(i + 1)
                    p1, p2 = QPointF(e1.x, e1.y), QPointF(e2.x, e2.y)
                    if rect.contains(p1) and rect.contains(p2):
                        line_item = QGraphicsLineItem(QLineF(p1, p2))
                        line_item.setPen(QPen(QColor("yellow"), 2))
                        self.scene.addItem(line_item)

            elif isinstance(item, QGraphicsLineItem):
                line = item.line()
                if rect.contains(line.p1()) and rect.contains(line.p2()):
                    pen = QPen(QColor("yellow"), 2)
                    item.setPen(pen)
"""