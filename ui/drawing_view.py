from PyQt5.QtWidgets import (
    QGraphicsView, QGraphicsScene, QGraphicsPixmapItem,
    QFileDialog, QGraphicsPathItem
)
from PyQt5.QtGui import QPixmap, QPen, QColor, QPainter, QPainterPath, QBrush, QPolygonF
from PyQt5.QtCore import Qt, QPointF, pyqtSignal, QTimer
from .editable_path_item_2 import EditablePathItem, HandleItem
from .load_frame import FactorDialog

#Import Intersecciones
from itertools import combinations
from shapely.geometry import LineString, Polygon, MultiPolygon, GeometryCollection
from shapely.ops import unary_union, polygonize

#Import Modelo y gestor de factores
from core.factor_registry import FactorRegistry
from core.factor_model import FactorModel

from core.intersection_model import IntersectionModel
from core.intersection_registry import IntersectionRegistry



class DrawingView(QGraphicsView):
    
    cursorMoved = pyqtSignal(float, float)
    zoomChanged = pyqtSignal(float)
    selectedShapeChanged = pyqtSignal(object) 
    shapeSelected = pyqtSignal(dict) 
    
    def __init__(self, parent=None, enable_drawing: bool = True, current_factors=None, categories_map=None):
        super().__init__()
        
        # Guardamos la lista de factores del archivo de reglas
        self.current_factors = current_factors
        self.categories_map = categories_map
        
        self._next_shape_id = 1  # <-- NUEVO ID
        self._intersections_data = []  # <-- NUEVO (opcional, para consultar luego)
        self._intersection_visuals = []
        self._intersection_timer = QTimer()
        self._intersection_timer.setSingleShot(True)
        self._intersection_timer.timeout.connect(self._delayed_show_intersections)

        self.scene = QGraphicsScene()
        self.setScene(self.scene)
        
        self.setBackgroundBrush(QBrush(Qt.white))

        self.factor_registry = FactorRegistry() #Esta clase se encarga de almacenar los factores (solo props)
        self.intersection_registry = IntersectionRegistry() # Esta clase se encarga de almacenar intersecciones que se van encontrando (solo props)
        self.shapes = []
        self.file_path = None
        
        # Configuración View
        self.setMouseTracking(True)
        self.setRenderHint(QPainter.Antialiasing)
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorUnderMouse)
        self.setFocusPolicy(Qt.StrongFocus)
        
        # Configuracion del viewport
        self.viewport().setMouseTracking(True)

        self.enable_drawing = bool(enable_drawing)
        self.draw_mode = "Polyline" if self.enable_drawing else "Select"
        # --- Modo selección solo-visual (Main_frame) ---
        self.read_only_select = (not self.enable_drawing)
        # --- Overlay para resaltar selección de figura (solo visual) ---
        self._selection_overlay = None
        # --- Overlay para resaltar selección de interseccion (solo visual) ---
        self._intersection_overlay = None

        self.pan_mode = False
        self._panning = False
        self._pan_last = None
        self.editable_item = None
        self._selected_shape = None
        self._freehand_drawing_active = False
        self._dragging_handle = None

        self.pen = QPen(Qt.black, 2)
        self.temp_pen = QPen(Qt.red, 2, Qt.DashLine)
        self.color = "Black" 

        self.freehand_min_step_default = 2.0
        self.freehand_rdp_eps_default  = 3.0
        self.freehand_chaikin_default = 0.0

        self._last_mouse_viewport_pos = None
        
        if self.enable_drawing: self.load_background_image()

    # =================================================================
    # INTERSECCIONES MEJORADAS
    # =================================================================
    def _editable_item_to_shapely(self, item: EditablePathItem):
        """
        Convierte un EditablePathItem a región Shapely robusta.
        Política: UNION de polygonize + filtro por área mínima de componentes.
        """
        try:
            path = item.path()
            path_scene = item.mapToScene(path)
            poly_qt = path_scene.toFillPolygon()
            if poly_qt.size() < 3:
                return None

            coords = [(p.x(), p.y()) for p in poly_qt]
            if coords[0] != coords[-1]:
                coords.append(coords[0])

            # 1) Interpretar el dibujo como contorno (línea)
            line = LineString(coords)
            if line.is_empty:
                return None

            # 2) Nodear intersecciones internas
            noded = unary_union(line)

            # 3) Reconstruir todas las caras cerradas
            faces = [
                p for p in polygonize(noded)
                if p is not None and not p.is_empty and p.area > 0
            ]

            if not faces:
                return None

            # 4) Filtro de componentes por área mínima
            #    (ajustable según escala de tu escena)
            MIN_COMPONENT_AREA = 6.0

            big_faces = [p for p in faces if p.area >= MIN_COMPONENT_AREA]

            # Si todas son pequeñas, al menos quedarnos con la mayor
            if not big_faces:
                biggest = max(faces, key=lambda p: p.area)
                big_faces = [biggest]

            # 5) Unión final
            geom = unary_union(big_faces)

            if geom.is_empty:
                return None

            return geom

        except Exception as e:
            print(f"Error _editable_item_to_shapely: {e}")
            return None


    def _shapely_polygon_to_qpath(self, poly: Polygon) -> QPainterPath:
        """
        Convierte un shapely Polygon a QPainterPath (incluye agujeros).
        """
        path = QPainterPath()
        path.setFillRule(Qt.OddEvenFill)

        # Exterior
        ext = list(poly.exterior.coords)
        qpoly = QPolygonF([QPointF(x, y) for (x, y) in ext])
        path.addPolygon(qpoly)

        # Holes (interiors)
        for ring in poly.interiors:
            coords = list(ring.coords)
            qring = QPolygonF([QPointF(x, y) for (x, y) in coords])
            path.addPolygon(qring)

        return path


    def _shapely_geom_to_qpath(self, geom) -> QPainterPath:
        """
        Convierte Polygon/MultiPolygon/GeometryCollection a QPainterPath.
        """
        out = QPainterPath()
        out.setFillRule(Qt.OddEvenFill)

        if geom is None or geom.is_empty:
            return out

        if isinstance(geom, Polygon):
            out.addPath(self._shapely_polygon_to_qpath(geom))
            return out

        if isinstance(geom, MultiPolygon):
            for p in geom.geoms:
                if not p.is_empty:
                    out.addPath(self._shapely_polygon_to_qpath(p))
            return out

        if isinstance(geom, GeometryCollection):
            for g in geom.geoms:
                if isinstance(g, (Polygon, MultiPolygon)) and not g.is_empty:
                    out.addPath(self._shapely_geom_to_qpath(g))
            return out

        return out

    def _avg_numeric_props(self, items):
        """
        Promedia props numéricas (int/float) de get_properties() en una sola dict.
        """
        acc = {}
        count = {}

        for it in items:
            props = it.get_properties() if hasattr(it, "get_properties") else {}
            for k, v in (props or {}).items():
                if isinstance(v, (int, float)):
                    acc[k] = acc.get(k, 0.0) + float(v)
                    count[k] = count.get(k, 0) + 1

        return {k: (acc[k] / count[k]) for k in acc if count.get(k, 0) > 0}

    def show_intersections(self):
        """
        Programa el cálculo de intersecciones con un pequeño retraso
        para evitar cálculos repetitivos durante el arrastre.
        """
        self._intersection_timer.stop()
        self._intersection_timer.start(100)  # 100ms de retraso

    def _intersection_brush_for_order(self, k: int) -> QBrush:
        """
        Devuelve un brush rojo con intensidad (alpha) según el orden k.
        k=2 más transparente, k grande más intenso.
        """
        # Escalón suave (ajustá a gusto)
        alpha_map = {
            2: 100,
            3: 140,
            4: 180,
            5: 220,
            6: 260,
        }
        a = alpha_map.get(int(k), 210)

        # Rojo consistente con tu proyecto
        return QBrush(QColor(255, 0, 0, a), Qt.SolidPattern)

    
    def _delayed_show_intersections(self):
        """
        Calcula y muestra intersecciones visuales EXCLUSIVAS entre figuras VISIBLES.
        - Orden 2: solo regiones de exactamente 2 figuras
        - Orden 3: solo regiones de exactamente 3 figuras
        etc.
        """
        # --------------------------------------------------
        # 1) LIMPIAR INTERSECCIONES PREVIAS
        # --------------------------------------------------
        for item in self._intersection_visuals:
            self.scene.removeItem(item)
        self._intersection_visuals.clear()

        # data real (modelo)
        self.intersection_registry.clear()

        # --------------------------------------------------
        # 2) FILTRAR FIGURAS VÁLIDAS
        # --------------------------------------------------
        valid_items = []
        for s in self.shapes:
            try:
                if (
                    s is not None
                    and s.scene() == self.scene
                    and isinstance(s, EditablePathItem)
                    and s.isVisible()
                ):
                    valid_items.append(s)
            except RuntimeError:
                continue

        n = len(valid_items)
        if n < 2:
            return

        # --------------------------------------------------
        # 3) PARÁMETROS
        # --------------------------------------------------
        MAX_ORDER = min(9, n)
        MIN_AREA = 4.0
        MIN_BOUNDS = 1.0

        # --------------------------------------------------
        # 4) MAP ITEM -> FACTOR_ID (fuente de verdad: registry/modelo)
        # --------------------------------------------------
        # Recomendado: que EditablePathItem.get_id() coincida con FactorModel.factor_id.
        # Pero por seguridad armamos un mapping desde el registry si existe get_by_item.

        validated_items = []
        item_to_factor_id = {}

        for it in valid_items:
            fid = None

            try:
                item_id = int(it.get_id())
                fm = self.factor_registry.get(item_id)
                if fm is not None:
                    fid = int(fm.factor_id)
            except Exception:
                fid = None

            if fid is None:
                continue

            item_to_factor_id[it] = fid
            validated_items.append(it)

        valid_items = validated_items
        n = len(valid_items)
        
        if n < 2:
            return

        # --------------------------------------------------
        # 5) PRECONVERSIÓN A SHAPELY
        # --------------------------------------------------
        geoms = []
        factor_ids = []
        bounds = []

        for it in valid_items:
            g = self._editable_item_to_shapely(it)
            g_ok = g if g is not None and not g.is_empty else None
            geoms.append(g_ok)
            factor_ids.append(item_to_factor_id.get(it))
            bounds.append(g_ok.bounds if g_ok else None)

        def bounds_intersect(b1, b2):
            if b1 is None or b2 is None:
                return False

            return (b1[0] <= b2[2] and b1[2] >= b2[0] and b1[1] <= b2[3] and b1[3] >= b2[1])

        # --------------------------------------------------
        # 6) CALCULAR INTERSECCIONES CRUDAS (NO VISUALES)
        # --------------------------------------------------
        base_geoms = {}   # frozenset(indices) -> shapely geom
        base_meta = {}    # frozenset(indices) -> { parent_ids, order }

        for k in range(2, MAX_ORDER + 1):
            for comb in combinations(range(n), k):

                # pruning por bounds
                if not all(
                    bounds_intersect(bounds[comb[i]], bounds[comb[j]])
                    for i in range(len(comb))
                    for j in range(i + 1, len(comb))
                ):
                    continue

                inter = geoms[comb[0]]
                if inter is None:
                    continue

                empty = False
                for idx in comb[1:]:
                    g = geoms[idx]
                    if g is None:
                        empty = True
                        break

                    inter = inter.intersection(g)
                    if not inter.is_valid:
                        inter = inter.buffer(0)

                    if inter.is_empty:
                        empty = True
                        break

                if empty or inter.is_empty:
                    continue

                try:
                    if inter.area < MIN_AREA:
                        continue
                except Exception:
                    pass

                key = frozenset(comb)

                # parent_ids reales (factor_id), no ids del item
                parent_ids = [factor_ids[i] for i in comb]
                if any(pid is None for pid in parent_ids):
                    # si no pudimos mapear algún item a factor_id, descartamos
                    continue

                base_geoms[key] = inter
                base_meta[key] = {
                    "parent_ids": parent_ids,
                    "order": k,
                }

        if not base_geoms:
            return

        # --------------------------------------------------
        # 7) CONSTRUIR INTERSECCIONES EXCLUSIVAS
        # --------------------------------------------------
        exclusive_geoms = {}
        by_size = {}

        for kset in base_geoms:
            by_size.setdefault(len(kset), []).append(kset)

        max_k = max(by_size.keys())

        for key in sorted(base_geoms.keys(), key=lambda s: len(s), reverse=True):
            geom = base_geoms[key]
            k = len(key)

            supersets = []
            for kk in range(k + 1, max_k + 1):
                for sup in by_size.get(kk, []):
                    if key.issubset(sup):
                        gsup = base_geoms.get(sup)
                        if gsup and not gsup.is_empty:
                            supersets.append(gsup)

            if supersets:
                try:
                    geom = geom.difference(unary_union(supersets))
                    if not geom.is_valid:
                        geom = geom.buffer(0)
                except Exception:
                    pass

            if geom.is_empty:
                continue

            try:
                if geom.area < MIN_AREA:
                    continue
            except Exception:
                pass

            exclusive_geoms[key] = geom

        # --------------------------------------------------
        # 8) DIBUJAR + REGISTRAR MODELOS (visual guarda solo intersection_id)
        # --------------------------------------------------
        models_to_store = []

        for key, geom in exclusive_geoms.items():
            meta = base_meta[key]
            order = int(meta["order"])
            parent_ids = [int(x) for x in meta["parent_ids"]]

            parent_models = []
            for fid in parent_ids:
                try:
                    parent_models.append(self.factor_registry.get(fid))
                except Exception:
                    pass

            if len(parent_models) < 2:
                continue

            area_val = 0.0
            try:
                area_val = float(getattr(geom, "area", 0.0) or 0.0)
            except Exception:
                area_val = 0.0

            model = IntersectionModel.build(
                parent_models,
                exclusive=True,
                order=order,
                area=area_val,
                iteration=getattr(self, "sim_iteration", None),
            )
            models_to_store.append(model)

            qpath = self._shapely_geom_to_qpath(geom)
            if qpath.isEmpty():
                continue

            brect = qpath.boundingRect()
            if brect.width() <= MIN_BOUNDS or brect.height() <= MIN_BOUNDS:
                continue

            visual_item = QGraphicsPathItem(qpath)
            visual_item.setBrush(self._intersection_brush_for_order(order))
            visual_item.setZValue(0)
            visual_item.setAcceptedMouseButtons(Qt.NoButton)
            visual_item.setFlag(QGraphicsPathItem.ItemIsSelectable, False)
            visual_item.setFlag(QGraphicsPathItem.ItemIsFocusable, False)

            # ✅ SOLO ID
            visual_item.setData(0, model.intersection_id)

            visual_item.setToolTip(f"Intersección EXACTA {order}x: {model.name}")

            self.scene.addItem(visual_item)
            self._intersection_visuals.append(visual_item)

        self.intersection_registry.upsert_many(models_to_store)


    def _clear_selection_overlay(self):
        if self._selection_overlay is not None:
            try:
                if self._selection_overlay.scene() == self.scene:
                    self.scene.removeItem(self._selection_overlay)
            except Exception:
                pass
            self._selection_overlay = None

    def _highlight_shape_readonly(self, item: EditablePathItem):
        """Overlay estético para resaltar figura sin modificar su pen real."""
        self._clear_selection_overlay()
        if item is None:
            return

        try:
            base_path = item.path()
            scene_path = item.mapToScene(base_path)
        except Exception:
            return

        overlay = QGraphicsPathItem(scene_path)
        overlay.setZValue(10000)
        overlay.setAcceptedMouseButtons(Qt.NoButton)
        overlay.setFlag(QGraphicsPathItem.ItemIsSelectable, False)
        overlay.setFlag(QGraphicsPathItem.ItemIsFocusable, False)

        # Estética: contorno celeste suave, grosor un poco mayor (coherente con tu UI dark)
        pen = QPen(QColor(56, 189, 248, 220), 4.0)  # sky-ish
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        overlay.setPen(pen)
        overlay.setBrush(QBrush(Qt.NoBrush))

        self.scene.addItem(overlay)
        self._selection_overlay = overlay

    def _clear_intersection_overlay(self):
        if self._intersection_overlay is not None:
            try:
                if self._intersection_overlay.scene() == self.scene:
                    self.scene.removeItem(self._intersection_overlay)
            except Exception:
                pass
            self._intersection_overlay = None

    def _highlight_intersection(self, it: QGraphicsPathItem):
        """Highlight visible para intersección: overlay arriba (no modifica el item real)."""
        if it is None:
            return

        self._clear_intersection_overlay()
        self._clear_selection_overlay()  # si querés que no queden ambos a la vez

        overlay = QGraphicsPathItem(it.path())
        overlay.setAcceptedMouseButtons(Qt.NoButton)
        overlay.setFlag(QGraphicsPathItem.ItemIsSelectable, False)
        overlay.setFlag(QGraphicsPathItem.ItemIsFocusable, False)

        # MUY ARRIBA para que se vea aunque la intersección real esté en z bajo
        overlay.setZValue(20000)

        # Estética consistente: relleno rojo más intenso + borde rojo suave
        overlay.setBrush(QBrush(QColor(56, 189, 248, 220), Qt.SolidPattern))
        pen = QPen(QColor(255, 0, 0, 0), 0)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        overlay.setPen(pen)

        self.scene.addItem(overlay)
        self._intersection_overlay = overlay

    def _unhighlight_intersection(self):
        """Quita el overlay de intersección."""
        self._clear_intersection_overlay()


    # =================================================================
    # RESTO DEL CÓDIGO (con llamadas a show_intersections agregadas)
    # =================================================================
    

    def get_zoom_percent(self) -> float:
        return round(self.transform().m11() * 100.0, 1)
    
    def zoom_to_percent(self, percent: float):
        if percent < 10:
            percent = 10
        elif percent > 400:
            percent = 400
        self.resetTransform()
        scale = percent / 100.0
        self.scale(scale, scale)

    def zoom_in_at_cursor(self):
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.scale(1.15, 1.15)
        self.zoomChanged.emit(self.get_zoom_percent())

    def zoom_out_at_cursor(self):
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.scale(1 / 1.15, 1 / 1.15)
        self.zoomChanged.emit(self.get_zoom_percent())
        
    def zoom_to_percent_at(self, percent: float):
        percent = max(10.0, min(400.0, float(percent)))
        current_zoom = self.transform().m11()
        target_zoom = percent / 100.0
        factor = target_zoom / current_zoom
        self.setTransformationAnchor(QGraphicsView.AnchorViewCenter)
        self.scale(factor, factor)
        self.zoomChanged.emit(self.get_zoom_percent())

    def set_pan_mode(self, enabled: bool):
        self.pan_mode = enabled
        self.setDragMode(QGraphicsView.NoDrag)
        self.setCursor(Qt.OpenHandCursor if enabled else Qt.ArrowCursor)

    def load_background_image_from_path(self, path: str):
        if not path:
            return

        pixmap = QPixmap(path)
        if pixmap.isNull():
            return

        # Eliminar fondo anterior
        for it in self.scene.items():
            if hasattr(it, "zValue") and it.zValue() == -1:
                self.scene.removeItem(it)

        # Tamaño disponible del lienzo visible
        viewport_size = self.viewport().size()
        available_width = viewport_size.width()
        available_height = viewport_size.height()

        if available_width <= 0 or available_height <= 0:
            return

        # Escalar sin deformar, adaptándose lo mejor posible al espacio disponible
        scaled_pixmap = pixmap.scaled(
            available_width * 2,
            available_height * 2,
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation
        )

        item = QGraphicsPixmapItem(scaled_pixmap)
        item.setZValue(-1)

        # Centrar la imagen dentro del espacio disponible
        x = (available_width - scaled_pixmap.width()) / 2
        y = (available_height - scaled_pixmap.height()) / 2
        item.setPos(x, y)

        self.scene.addItem(item)
        self.file_path = path

        # El sceneRect representa el área visible del lienzo
        self.setSceneRect(0, 0, available_width, available_height)

        self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)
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
        # Si hay una figura en progreso que NO fue confirmada (no está en self.shapes),
        # y el usuario cambia de herramienta, la descartamos para que no quede “fantasma”.
        if self.editable_item is not None and self.editable_item not in self.shapes:
            try:
                # Si estabas en freehand dibujando, apagar flag
                self._freehand_drawing_active = False

                # Remover de la escena
                if self.editable_item.scene() == self.scene:
                    self.scene.removeItem(self.editable_item)
            except Exception:
                pass
            finally:
                self.editable_item = None

        # (opcional pero recomendado) al pasar a Select, desactivar edición previa
        if mode == "Select":
            if self._selected_shape is not None:
                try:
                    self._selected_shape.setEditable(False)
                except Exception:
                    pass

        self.draw_mode = mode
        self.show_intersections()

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

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            old_ta = self.transformationAnchor()
            old_ra = self.resizeAnchor()
            self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
            self.setResizeAnchor(QGraphicsView.AnchorUnderMouse)
            factor = 1.15 if event.angleDelta().y() > 0 else (1 / 1.15)
            self.scale(factor, factor)
            self.setTransformationAnchor(old_ta)
            self.setResizeAnchor(old_ra)
            event.accept()
            self.zoomChanged.emit(self.get_zoom_percent())
        else:
            super().wheelEvent(event)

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

        grabber = self.scene.mouseGrabberItem()
        if isinstance(grabber, HandleItem):
            # IMPORTANTE: Recalcular intersecciones mientras arrastras
            self.show_intersections()
            return super().mouseMoveEvent(event)

        if self.draw_mode == "Freehand" and self._freehand_drawing_active and self.editable_item is not None and (event.buttons() & Qt.LeftButton):
            self.editable_item.add_point(scene_pos, self.pen)
            return

        return super().mouseMoveEvent(event)

    def mouseDoubleClickEvent(self, event):
        # Solo para Main_frame (solo visual)
        if not self.read_only_select or self.draw_mode != "Select" or event.button() != Qt.LeftButton:
            return super().mouseDoubleClickEvent(event)

        scene_pos = self.mapToScene(event.pos())
        items = self.scene.items(scene_pos)

        # Buscar intersección bajo el cursor
        inter = None
        for it in items:
            if it in self._intersection_visuals:
                inter = it
                break

        if inter is not None:
            # limpiar highlight de figura
            self._clear_selection_overlay()

            # resaltar intersección
            self._highlight_intersection(inter)

            # ✅ ahora el item guarda SOLO intersection_id
            iid = inter.data(0)

            # defensivo: si no es string válido, no hacemos nada
            if not isinstance(iid, str) or not iid.startswith("I:"):
                event.accept()
                return

            # ✅ lookup en el registry (fuente de verdad)
            model = self.intersection_registry.get(iid)
            if model is None:
                event.accept()
                return

            # ✅ emitir datos al panel desde el modelo
            props_out = {
                "id": model.intersection_id,
                "nombre_factor": model.name,
                "tipo_factor": "Interseccion",
                #"id": list(model.key.parent_ids),     # ids de factores (padres)
                "masa_critica": float(model.props.get("masa_critica", 0.0)),
                "diversidad": float(model.props.get("diversidad", 0.0)),
                "orden": float(model.props.get("orden", 0.0)),
                "entropia": float(model.props.get("entropia", 0.0)),
                "calidad": float(model.props.get("calidad", 0.0)),
                "coef_valoracion": model.coef_valoracion,
            }
            self.shapeSelected.emit(props_out)

            event.accept()
            return

        event.accept()
        return super().mouseDoubleClickEvent(event)


    def mousePressEvent(self, event):
        if self.pan_mode and event.button() == Qt.LeftButton:
            self._panning = True
            self._pan_last = event.pos()
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
            return

        scene_pos = self.mapToScene(event.pos())

        if event.button() == Qt.LeftButton and self.draw_mode == "Select":
            # 3) click vacío -> deseleccionar
            if self._selected_shape is not None:
                self._selected_shape.setEditable(False)
            self._selected_shape = None
            self.selectedShapeChanged.emit(None)
            self.editable_item = None

            scene_pos = self.mapToScene(event.pos())
            items = self.scene.items(scene_pos)

            # =========================================================
            # A) MAIN_FRAME: SOLO VISUAL (click = figura)
            # =========================================================
            if self.read_only_select:
                # click simple: siempre “figura”, nunca intersección
                self._unhighlight_intersection()   # si había una intersección resaltada, se apaga

                clicked_shape = None
                for it in items:
                    editable = self._editable_from_clicked_item(it)
                    if editable is not None and editable in self.shapes:
                        clicked_shape = editable
                        break

                self._clear_selection_overlay()

                if clicked_shape is not None:
                    # no editable
                    try:
                        clicked_shape.setEditable(False)
                    except Exception:
                        pass

                    self._selected_shape = clicked_shape
                    self.selectedShapeChanged.emit(clicked_shape)

                    # overlay estético
                    self._highlight_shape_readonly(clicked_shape)

                    # props al panel (formato PLANO compatible con Main_frame.py)
                    data_out = {"tipo": "figura"}

                    try:
                        factor_id = clicked_shape.get_id() if hasattr(clicked_shape, "get_id") else None
                        data_out["id"] = factor_id
                        
                        model = self.factor_registry.get(int(factor_id)) if (factor_id is not None and hasattr(self, "factor_registry")) else None

                        if model is not None:
                            # --- Metadata ---
                            data_out.update({
                                "tipo_factor": model.tipo_factor,
                                "componente": model.componente,
                                "nombre_factor": model.nombre,
                                "tipo_rol": model.tipo_rol,
                                "tipo_permeabilidad": model.permeabilidad,
                                "evaluacion_social": model.evaluacion_social,
                            })

                            # --- Props actuales ---
                            data_out.update({
                                "masa_critica": float(model.prev_props.get("masa_critica", 0.0)),
                                "diversidad": float(model.prev_props.get("diversidad", 0.0)),
                                "orden": float(model.prev_props.get("orden", 0.0)),
                                "entropia": float(model.prev_props.get("entropia", 0.0)),
                                "calidad": float(model.prev_props.get("calidad", 0.0)),
                            })

                            # --- Coefs ---
                            data_out.update({
                                "coef_crecimiento": float(model.coef_crecimiento),
                                "coef_mantenimiento": float(model.coef_mantenimiento),
                            })

                            # opcional si tu panel los quiere:
                            # data_out["I_raw"] = float(model.I_raw)
                            # data_out["alive"] = bool(model.alive)

                        else:
                            # fallback transición (archivos viejos / modelo no creado)
                            if hasattr(clicked_shape, "get_properties"):
                                data_out.update(clicked_shape.get_properties())

                    except Exception:
                        if hasattr(clicked_shape, "get_properties"):
                            data_out.update(clicked_shape.get_properties())

                    self.shapeSelected.emit(data_out)

                else:
                    # click en vacío
                    self._selected_shape = None
                    self.selectedShapeChanged.emit(None)
                    self.shapeSelected.emit({})

                event.accept()
                return

            # =========================================================
            # B) DRAWING_FRAME: EDITABLE (tu lógica actual)
            # =========================================================

            # 1) si tocó un handle -> habilitar edición del editable correspondiente
            for it in items:
                if isinstance(it, HandleItem):
                    editable = self._editable_from_clicked_item(it)
                    if editable is not None and editable in self.shapes:
                        if self._selected_shape is not None and self._selected_shape is not editable:
                            self._selected_shape.setEditable(False)
                        self._selected_shape = editable
                        self.editable_item = editable
                        editable.setEditable(True)
                    return super().mousePressEvent(event)

            # 2) si tocó figura -> seleccionarla y habilitar edición
            editable = None
            for it in items:  # items = self.scene.items(scene_pos)
                # SALTEAR intersecciones visuales
                if it in self._intersection_visuals:
                    continue
                candidate = self._editable_from_clicked_item(it)
                if candidate is not None and candidate in self.shapes:
                    editable = candidate
                    break

            if editable is not None:
                if self._selected_shape is not None and self._selected_shape is not editable:
                    self._selected_shape.setEditable(False)
                self._selected_shape = editable
                self.selectedShapeChanged.emit(editable)
                self.editable_item = editable
                editable.setEditable(True)
                return super().mousePressEvent(event)
            if editable is not None and editable in self.shapes:
                if self._selected_shape is not None and self._selected_shape is not editable:
                    self._selected_shape.setEditable(False)
                self._selected_shape = editable
                self.selectedShapeChanged.emit(editable)
                self.editable_item = editable
                editable.setEditable(True)
                return super().mousePressEvent(event)

            # 3) click vacío -> deseleccionar
            if self._selected_shape is not None:
                self._selected_shape.setEditable(False)
            self._selected_shape = None
            self.selectedShapeChanged.emit(None)
            self.editable_item = None
            return super().mousePressEvent(event)

        elif event.button() == Qt.LeftButton and self.draw_mode == "Polyline":
            if self.editable_item is None:
                # Polyline (cuando editable_item es None)
                new_id = self._allocate_shape_id()
                self.editable_item = EditablePathItem(self.pen, scene_pos, "Polyline", shape_id=new_id)
                self.scene.addItem(self.editable_item)
                self.setFocus()
            else:
                self.editable_item.add_point(scene_pos, self.pen)
            return

        elif event.button() == Qt.LeftButton and self.draw_mode == "Freehand" and self.editable_item is None:
            # Freehand (cuando editable_item es None)
            new_id = self._allocate_shape_id()
            self.editable_item = EditablePathItem(self.pen, scene_pos, "Freehand", shape_id=new_id)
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
        # --- NUEVO: limpiar drag de handle siempre ---
        was_dragging_handle = (getattr(self, "_dragging_handle", None) is not None)
        self._dragging_handle = None

        # --- Lógica de Panning (Mano) ---
        if self._panning and event.button() == Qt.LeftButton:
            self._panning = False
            self._pan_last = None
            self.setCursor(Qt.ArrowCursor)
            event.accept()

            # Si venías de editar algo (o querés consistencia visual), recalculá
            if was_dragging_handle:
                self.show_intersections()
            return

        # --- Lógica de Finalizar Dibujo (Forma Libre) ---
        elif event.button() == Qt.LeftButton and self.draw_mode == "Freehand" and self.editable_item is not None:
            if self._freehand_drawing_active:

                # 1. Simplificar y cerrar la figura
                self.editable_item.simplify_freehand()
                self.editable_item.close(self.pen)

                # 2. DEFINIR EL CALLBACK PARA GUARDAR DATOS
                current_shape = self.editable_item

                def save_callback(propiedades):
                    # ID puente item -> modelo
                    factor_id = current_shape.get_id() if hasattr(current_shape, "get_id") else None
                    if factor_id is None:
                        # fallback (no debería pasar)
                        factor_id = id(current_shape)

                    # prev_props = lo ingresado por el usuario
                    prev_props = {
                        "masa_critica": float(propiedades.get("masa_critica", 0.0)),
                        "orden": float(propiedades.get("orden", 0.0)),
                        "calidad": float(propiedades.get("calidad", 0.0)),
                        "entropia": float(propiedades.get("entropia", 0.0)),
                        "diversidad": float(propiedades.get("diversidad", 0.0)),
                    }

                    # props = copia + aplicar coeficientes (pre-reglas)
                    tipo_factor = propiedades.get("tipo_factor", "Fisicos")
                    componente = propiedades.get("componente", "")
                    nombre = propiedades.get("nombre_factor", "")  # o la key real que uses
                    tipo_rol = propiedades.get("tipo_rol", "Gestor")
                    permeabilidad = propiedades.get("tipo_permeabilidad", "Cerrado")
                    val_social = propiedades.get("valoracion_social", "Media")
                    props = dict(prev_props)
                    coef_crec = float(propiedades.get("coef_crecimiento", 1.0))
                    coef_mant = float(propiedades.get("coef_mantenimiento", 1.0))

                    # init (por ahora si no existe, queda auto)
                    init_mode = propiedades.get("init_mode", "auto")

                    trends = [0] * 5
                    if(coef_crec > 1) :
                        trends[0] = 1
                    elif (coef_crec < 1):
                        trends[0] = -1
                    
                    trends = [0] * 5
                    if(coef_mant > 1) :
                        trends[0] = 1
                    elif (coef_mant < 1):
                        trends[0] = -1
            
                    init_trends = propiedades.get("init_trends", trends)  # dict prop->(-1/0/1) o None

                    # Crear y registrar el modelo
                    model = FactorModel(
                        factor_id=int(factor_id),

                        tipo_factor=tipo_factor,
                        componente=componente,
                        nombre=nombre,
                        tipo_rol=tipo_rol,
                        permeabilidad=permeabilidad,
                        valoracion_social=val_social,

                        prev_props=prev_props,
                        props=props,
                        coef_crecimiento=coef_crec,
                        coef_mantenimiento=coef_mant,
                        init_mode=init_mode,
                        init_trends=init_trends,
                        trends=init_trends,
                        alive=True,
                    )

                    model.compute_intelligence()
                    self.factor_registry.add(model)

                    # Compatibilidad temporal: mantené esto mientras el resto del proyecto
                    # siga leyendo item.get_properties() en algunos lugares.
                    #if hasattr(current_shape, 'set_properties'):
                    #    current_shape.set_properties(propiedades)


                # 3. ABRIR EL DIÁLOGO CON EL CALLBACK
                dlg = FactorDialog(on_save_callback=save_callback, 
                    parent=self.window(),
                    allowed_factors=self.current_factors,
                    categories_map=self.categories_map
                )

                # 4. Verificar si el usuario guardó
                if dlg.exec_():
                    self.shapes.append(self.editable_item)
                else:
                    self.scene.removeItem(self.editable_item)

                # 5. Limpieza
                self.editable_item = None
                self._freehand_drawing_active = False

                # 6. Recalcular intersecciones
                self.show_intersections()
            return

        # --- Comportamiento estándar para otras herramientas ---
        super().mouseReleaseEvent(event)

        # --- Recalcular intersecciones (incluye mover handles) ---
        # Si moviste handles o moviste figuras, esto mantiene todo consistente
        self.show_intersections()


    def keyPressEvent(self, event):
        if self.draw_mode == "Select" and self._selected_shape is not None:
            if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
                h = self._current_selected_handle()
                if h is not None:
                    try:
                        self._selected_shape.remove_handle(h)
                        self.show_intersections()  # ← CLAVE
                    except Exception:
                        pass
                    return

                self._remove_factor_item(self._selected_shape)
                
                self._selected_shape = None
                self.editable_item = None
                self.show_intersections()  # ← CLAVE
                return

        if self.editable_item is not None:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                if self.draw_mode == "Polyline":
                    self.editable_item.close(self.pen)

                # ✅ Guardar referencia al item actual
                current_shape = self.editable_item

                def save_callback(propiedades):
                    # --- Crear/registrar FactorModel en el registry ---
                    factor_id = current_shape.get_id() if hasattr(current_shape, "get_id") else None
                    if factor_id is None:
                        factor_id = id(current_shape)  # fallback

                    # prev_props = lo ingresado por el usuario
                    prev_props = {
                        "masa_critica": float(propiedades.get("masa_critica", 0.0)),
                        "orden": float(propiedades.get("orden", 0.0)),
                        "calidad": float(propiedades.get("calidad", 0.0)),
                        "entropia": float(propiedades.get("entropia", 0.0)),
                        "diversidad": float(propiedades.get("diversidad", 0.0)),
                    }
                    
                    # props = copia + aplicar coeficientes (pre-reglas)
                    tipo_factor = propiedades.get("tipo_factor", "Fisicos")
                    componente = propiedades.get("componente", "")
                    nombre = propiedades.get("nombre_factor", "")  # o la key real que uses
                    tipo_rol = propiedades.get("tipo_rol", "Gestor")
                    permeabilidad = propiedades.get("tipo_permeabilidad", "Cerrado")
                    val_social = propiedades.get("valoracion_social", "Media")
                    props = dict(prev_props)
                    coef_crec = float(propiedades.get("coef_crecimiento", 1.0))
                    coef_mant = float(propiedades.get("coef_mantenimiento", 1.0))

                    # init (si todavía no existe en el dialog, queda auto)
                    init_mode = propiedades.get("init_mode", "auto")
                    trends = [0] * 5
                    if(coef_crec > 1) :
                        trends[0] = 1
                    elif (coef_crec < 1):
                        trends[0] = -1
                    
                    trends = [0] * 5
                    if(coef_mant > 1) :
                        trends[0] = 1
                    elif (coef_mant < 1):
                        trends[0] = -1

                    init_trends = propiedades.get("init_trends", trends)  # dict prop->(-1/0/1) o None

                    model = FactorModel(
                        factor_id=int(factor_id),

                        tipo_factor=tipo_factor,
                        componente=componente,
                        nombre=nombre,
                        tipo_rol=tipo_rol,
                        permeabilidad=permeabilidad,
                        valoracion_social=val_social,

                        prev_props=prev_props,
                        props=props,
                        coef_crecimiento=coef_crec,
                        coef_mantenimiento=coef_mant,
                        init_mode=init_mode,
                        init_trends=init_trends,
                        alive=True,
                    )

                    model.compute_intelligence()
                    self.factor_registry.add(model)

                    # ✅ Compatibilidad temporal: mantené las props en el item mientras migra el proyecto
                    if hasattr(current_shape, "set_properties"):
                        current_shape.set_properties(propiedades)

                # ✅ Pasar callback igual que en Freehand
                dlg = FactorDialog(on_save_callback=save_callback, 
                    parent=self.window(),
                    allowed_factors=self.current_factors,
                    categories_map=self.categories_map
                )

                if dlg.exec_():
                    self.shapes.append(self.editable_item)

                    self.editable_item = None
                    
                    self.show_intersections()
                else:
                    # (recomendado) si “cancelan”, borrá la figura para no dejar basura
                    try:
                        self.scene.removeItem(self.editable_item)
                    except Exception:
                        pass
                    self.editable_item = None
                return

            elif event.key() == Qt.Key_E:
                try:
                    visible = not self.editable_item.handles()[0].isVisible()
                    self.editable_item.setEditable(visible)
                except:
                    pass
                return

            elif event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
                h = self._current_selected_handle()
                if h is not None:
                    self.editable_item.remove_handle(h)
                    self.show_intersections()  # ← CLAVE
                return

        return super().keyPressEvent(event)

    def _current_selected_handle(self):
        item = self._selected_shape if self._selected_shape is not None else self.editable_item
        if item is None:
            return None
        for h in item.handles():
            if h.isSelected():
                return h
        return None
    
    def _editable_from_clicked_item(self, item):
        it = item
        while it is not None and not isinstance(it, EditablePathItem):
            it = it.parentItem()
        return it if isinstance(it, EditablePathItem) else None
    
    def set_freehand_min_step(self, val): 
        self.freehand_min_step_default = float(val)

    def set_freehand_rdp(self, val): 
        self.freehand_rdp_eps_default = float(val)

    def set_freehand_chaikin(self, val): 
        self.freehand_chaikin_default = int(val)

    def _allocate_shape_id(self) -> int:
        v = int(getattr(self, "_next_shape_id", 1))
        self._next_shape_id = v + 1
        return v

    def _sync_next_shape_id_from_shapes(self):
        max_id = 0
        for s in self.shapes:
            try:
                if hasattr(s, "get_id") and s.get_id() is not None:
                    max_id = max(max_id, int(s.get_id()))
            except Exception:
                pass
        self._next_shape_id = max_id + 1

    def _remove_factor_item(self, item):
        """Remueve un factor de shapes, scene y factor_registry (si existe)."""
        if item is None:
            return

        # 1) sacar del registry
        try:
            if hasattr(self, "factor_registry") and hasattr(item, "get_id"):
                self.factor_registry.remove(int(item.get_id()))
        except Exception:
            pass

        # 2) sacar de shapes
        try:
            if item in self.shapes:
                self.shapes.remove(item)
        except Exception:
            pass

        # 3) sacar de scene
        try:
            self.scene.removeItem(item)
        except Exception:
            pass


        
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////   GUARDADO Y CARGA DE FIGURAS   ///////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
    def get_scene_data(self):
        """
        Devuelve un diccionario con TODOS los datos del proyecto actual.
        No guarda en disco, solo retorna la estructura de datos.

        Mantiene el formato 'properties' tal cual (compatibilidad),
        y agrega opcionalmente 'init_mode' e 'init_trends' por item.
        También guarda el QPen por-handle (penToNext).
        """
        items_data = []

        for item in self.shapes:
            if not hasattr(item, "to_dict"):
                continue

            d = item.to_dict()

            # --- Guardar properties desde FactorModel (source of truth) ---
            try:
                if hasattr(self, "factor_registry") and hasattr(item, "get_id"):
                    m = self.factor_registry.get(int(item.get_id()))
                    if m is not None:
                        d["properties"] = {
                            # metadata
                            "tipo_factor": m.tipo_factor,
                            "componente": m.componente,
                            "nombre_factor": m.nombre,
                            "tipo_rol": m.tipo_rol,
                            "tipo_permeabilidad": m.permeabilidad,
                            "valoracion_social": m.valoracion_social,

                            # props numéricas (estado actual)
                            "diversidad": float(m.prev_props.get("diversidad", 0.0)),
                            "masa_critica": float(m.prev_props.get("masa_critica", 0.0)),
                            "orden": float(m.prev_props.get("orden", 0.0)),
                            "entropia": float(m.prev_props.get("entropia", 0.0)),
                            "calidad": float(m.prev_props.get("calidad", 0.0)),

                            # coeficientes
                            "coef_crecimiento": float(m.coef_crecimiento),
                            "coef_mantenimiento": float(m.coef_mantenimiento),
                        }

                        # --- NUEVO: init (opcional) ---
                        d["init_mode"] = getattr(m, "init_mode", "auto")
                        d["init_trends"] = getattr(m, "init_trends", None)
                        d["trends"] = getattr(m, "trends", None)
            except Exception as e:
                print(f"[save] No se pudo volcar FactorModel->properties/init: {e}")

            # --- NUEVO: guardar pen por handle (penToNext) ---
            try:
                if hasattr(item, "handles"):
                    handle_pens = []
                    for h in item.handles():
                        if hasattr(h, "penToNext"):
                            p = h.penToNext()
                            handle_pens.append({
                                "color": p.color().name(),
                                "width": float(p.widthF()),
                            })
                    if handle_pens:
                        d["handle_pens"] = handle_pens
            except Exception as e:
                print(f"[save] No se pudo serializar handle_pens: {e}")

            items_data.append(d)

        return {
            "version": "1.2",  # subí versión por init_mode/init_trends (opcional)
            "canvas_width": self.scene.width(),
            "canvas_height": self.scene.height(),
            "items": items_data
        }

    def load_scene_from_data(self, project_data):
        """
        Recibe un diccionario y reconstruye la escena.
        Restaura geometría, handle_pens y reconstruye FactorRegistry.
        Restaura propiedades en EditablePathItem (incluyendo init_trends) para la UI.
        Usa properties + init_mode/init_trends para construir FactorModel.
        """

        # 1. Limpiar todo
        self.scene.clear()
        self.shapes.clear()
        self._intersection_visuals.clear()
        self.factor_registry = FactorRegistry()
        

        # 1.1 Restaurar imagen de fondo (si viene en el JSON)
        bg_path = project_data.get("background_image")
        try:
            import os
            if bg_path and os.path.exists(bg_path):
                self.load_background_image_from_path(bg_path)
        except Exception as e:
            print(f"No se pudo cargar la imagen de fondo: {e}")

        items_list = project_data.get("items", [])

        for item_dict in items_list:
            points = item_dict.get("points", [])
            if not points:
                continue

            # A. Preparar datos básicos
            first_pt = QPointF(points[0][0], points[0][1])
            base_color = QColor(item_dict.get("pen_color", "#000000"))
            base_width = float(item_dict.get("pen_width", 2.0))
            base_pen = QPen(base_color, base_width)
            shape_type = item_dict.get("shape_type", "Freehand")

            # B. Instanciar
            loaded_id = item_dict.get("id", None)
            new_item = EditablePathItem(base_pen, first_pt, shape_type, shape_id=loaded_id)

            if loaded_id is not None and hasattr(new_item, "set_id"):
                new_item.set_id(int(loaded_id))

            # C. Reconstruir geometría
            qpoints = [QPointF(p[0], p[1]) for p in points]
            new_item.rebuild_from_points(qpoints, base_pen)

            # D. Cerrar (si corresponde)
            if item_dict.get("closed", False):
                new_item.close(base_pen)

            # --- E. RESTAURAR PROPIEDADES (UI + Lógica) ---
            # 1. Obtener el dict de propiedades base
            props = item_dict.get("properties", {}).copy() if item_dict.get("properties") else {}

            # 2. Recuperar init_trends/mode de la raíz del JSON
            init_mode = item_dict.get("init_mode", "auto")
            init_trends = item_dict.get("init_trends", None)
            tendency = item_dict.get("trends", None)


            # --- F. RECONSTRUIR FactorModel (Simulación) ---
            try:
                # id puente
                fid = new_item.get_id() if hasattr(new_item, "get_id") else loaded_id
                if fid is None: fid = id(new_item)
                fid = int(fid)

                # prev_props = valores ingresados (base)
                prev_props = {
                    "masa_critica": float(props.get("masa_critica", 0.0)),
                    "orden": float(props.get("orden", 0.0)),
                    "calidad": float(props.get("calidad", 0.0)),
                    "entropia": float(props.get("entropia", 0.0)),
                    "diversidad": float(props.get("diversidad", 0.0)),
                }

                # props actuales = copia + coeficientes (pre-reglas)
                coef_crec = float(props.get("coef_crecimiento", 1.0))
                coef_mant = float(props.get("coef_mantenimiento", 1.0))
                
                cur_props = dict(prev_props)

                model = FactorModel(
                    factor_id=fid,

                    # metadata
                    tipo_factor=str(props.get("tipo_factor", "Fisicos")),
                    componente=str(props.get("componente", "")),
                    nombre=str(props.get("nombre_factor", "")),
                    tipo_rol=str(props.get("tipo_rol", "Gestor")),
                    permeabilidad=str(props.get("tipo_permeabilidad", "Cerrado")),
                    valoracion_social=str(props.get("valoracion_social", "Media")),

                    # dinámica
                    prev_props=prev_props,
                    props=cur_props,
                    coef_crecimiento=coef_crec,
                    coef_mantenimiento=coef_mant,
                    init_mode=init_mode,
                    init_trends=init_trends,
                    trends=tendency,
                    alive=True,
                )
                
                model.compute_intelligence()
                self.factor_registry.add(model)

            except Exception as e:
                print(f"[load] No se pudo reconstruir FactorModel: {e}")

            # --- G. Restaurar pen por handle (penToNext) ---
            handle_pens = item_dict.get("handle_pens", None)
            if handle_pens and hasattr(new_item, "handles"):
                try:
                    hs = new_item.handles()
                    n = min(len(hs), len(handle_pens))

                    for i in range(n):
                        hp = handle_pens[i] or {}
                        c = QColor(hp.get("color", base_pen.color().name()))
                        w = float(hp.get("width", base_pen.widthF()))
                        p = QPen(c, w)
                        hs[i].setPenToNext(p)
                except Exception as e:
                    print(f"[load] No se pudo restaurar handle_pens: {e}")

            # H. Agregar a escena
            self.scene.addItem(new_item)
            self.shapes.append(new_item)

            # Restaurar Z si la guardaste
            if "z_value" in item_dict:
                try:
                    new_item.setZValue(item_dict["z_value"])
                except Exception:
                    pass

        # 2. Recalcular intersecciones visuales
        self.show_intersections()

    def filter_by_component(self, component_name):
        """
        Muestra solo las figuras cuyo componente coincida con component_name.
        Si component_name es el default -> muestra todo.
        Respeta alive=False: los muertos siempre se ocultan.
        """
        DEFAULT_OPTION = "Seleccione un factor"
        target = (component_name or "").strip()
        filtering = bool(target and target != DEFAULT_OPTION)

        for item in list(self.shapes):
            if item is None:
                continue

            # buscar modelo
            model = None
            try:
                fid = item.get_id() if hasattr(item, "get_id") else None
                model = self.factor_registry.get(int(fid)) if (fid is not None and hasattr(self, "factor_registry")) else None
            except Exception:
                model = None

            # muertos siempre ocultos
            if model is not None and not getattr(model, "alive", True):
                item.setVisible(False)
                continue

            # sin filtro => visible
            if not filtering:
                item.setVisible(True)
                continue

            # componente desde modelo (fallback legacy si no hay modelo)
            if model is not None:
                item_component = str(getattr(model, "componente", "") or "").strip()
            else:
                item_component = ""
                if hasattr(item, "get_properties"):
                    try:
                        props = item.get_properties() or {}
                        item_component = str(props.get("componente", "") or "").strip()
                    except Exception:
                        item_component = ""

            item.setVisible(item_component == target)

        self.show_intersections()
       
    def filter_by_multiple_indices(self, indices):
        """
        Muestra solo las figuras cuyo componente (ej: '12 - ESPACIO PÚBLICO')
        tenga un índice numérico incluido en `indices` (lista de ints).
        Respeta alive=False: los muertos siempre se ocultan.
        """
        # normalizar set de índices
        try:
            idx_set = {int(x) for x in (indices or [])}
        except Exception:
            idx_set = set()

        show_all = (len(idx_set) == 0)

        for item in list(self.shapes):
            if item is None:
                continue

            # buscar modelo
            model = None
            try:
                fid = item.get_id() if hasattr(item, "get_id") else None
                model = self.factor_registry.get(int(fid)) if (fid is not None and hasattr(self, "factor_registry")) else None
            except Exception:
                model = None

            # muertos siempre ocultos
            if model is not None and not getattr(model, "alive", True):
                item.setVisible(False)
                continue

            # sin filtro => visible
            if show_all:
                item.setVisible(True)
                continue

            # componente desde modelo (fallback legacy si no hay modelo)
            if model is not None:
                comp_str = str(getattr(model, "componente", "") or "").strip()
            else:
                comp_str = ""
                if hasattr(item, "get_properties"):
                    try:
                        props = item.get_properties() or {}
                        comp_str = str(props.get("componente", "") or "").strip()
                    except Exception:
                        comp_str = ""

            # extraer índice numérico del componente "N - ..."
            comp_idx = None
            if comp_str:
                s = comp_str.strip()
                parts = s.split("-", 1)
                left = parts[0].strip()
                try:
                    comp_idx = int(left)
                except Exception:
                    comp_idx = None

            item.setVisible(comp_idx in idx_set)

        self.show_intersections()
        
    def filter_by_nia_levels(self, niveles_activos: set):
        """
        Muestra solo las figuras cuyo Nivel de Inteligencia Ambiental (NIA) 
        redondeado coincida con alguno de los números en `niveles_activos`.
        Si la lista está vacía, muestra todas las figuras.
        """
        show_all = len(niveles_activos) == 0

        for item in list(self.shapes):
            if item is None:
                continue

            # Buscar el modelo matemático de la figura
            model = None
            try:
                fid = item.get_id() if hasattr(item, "get_id") else None
                if fid is not None and hasattr(self, "factor_registry"):
                    model = self.factor_registry.get(int(fid))
            except Exception:
                pass

            # Las figuras "muertas" siempre permanecen ocultas
            if model is not None and not getattr(model, "alive", True):
                item.setVisible(False)
                continue

            # Si no hay ningún botón de filtro presionado, mostrar todo
            if show_all:
                item.setVisible(True)
                continue

            # Extraer y calcular el Nivel (del 1 al 7)
            nia = 0.0
            if model is not None:
                # El FactorModel ya calculó el NIA y lo guardó en I_raw
                nia = getattr(model, "I_raw", 0.0)
            else:
                # Fallback de seguridad por si es una figura sin modelo asociado aún
                if hasattr(item, "get_properties"):
                    try:
                        p = item.get_properties() or {}
                        nia = (float(p.get("masa_critica", 0)) + float(p.get("diversidad", 0)) + 
                               float(p.get("orden", 0)) + float(p.get("calidad", 0)) + 
                               float(p.get("entropia", 0))) / 5.0
                    except Exception:
                        pass

            # Redondeamos el NIA matemático al entero más cercano (ej. 3.6 se vuelve 4)
            # y lo forzamos a estar entre los límites 1 y 7 por seguridad.
            nivel_entero = max(1, min(7, int(round(nia))))

            # Mostrar u ocultar dependiendo de si su nivel está en los botones activos
            item.setVisible(nivel_entero in niveles_activos)

        # Siempre hay que recalcular las intersecciones visuales al ocultar/mostrar cosas
        self.show_intersections()
    
