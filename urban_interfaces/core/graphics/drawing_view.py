from PyQt5.QtWidgets import (
    QGraphicsPathItem,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
)
from PyQt5.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PyQt5.QtCore import QPointF, Qt, QTimer, pyqtSignal

import copy
import json

from shapely.geometry import GeometryCollection, MultiPolygon, Polygon

from .editable_path_item import (
    EditablePathItem,
    HandleItem,
    SegmentItem,
    make_pen_from_edge_value,
)
from ...ui.dialogs.factor_dialog import FactorDialog
from ...ui.dialogs.custom_file_dialog import CustomFileSelector as QFileDialog

from ..models.factor_model import FactorModel
from ..registries.factor_registry import FactorRegistry
from ..registries.intersection_registry import IntersectionRegistry
from ...application.services.intersection_service import IntersectionService


from ..commands.edit_project_commands import (
    EditProjectCommand,
    CreateFactorCommand,
    DeleteFactorCommand,
    MoveShapeCommand,
    EditGeometryCommand,
    EditFactorDataCommand,
    EditEdgeValueCommand,
    ChangeSmoothingCommand,
)


class DrawingView(QGraphicsView):

    cursorMoved = pyqtSignal(float, float)
    zoomChanged = pyqtSignal(float)
    selectedShapeChanged = pyqtSignal(object)
    shapeSelected = pyqtSignal(dict)

    def __init__(self, parent=None, enable_drawing: bool = True, current_factors=None, categories_map=None):
        super().__init__(parent)

        # Guardamos la lista de factores del archivo de reglas
        self.current_factors = current_factors
        self.categories_map = categories_map

        self._next_shape_id = 1
        self._intersection_visuals = []

        # Filtro exclusivamente VISUAL de interfases por orden de superposición.
        # 0 = mostrar todos los órdenes disponibles.
        # 2, 3, ... = mostrar únicamente interfases de ese orden.
        # Este valor nunca modifica IntersectionRegistry ni el cálculo lógico.
        self._superposition_filter_level = 0

        self._intersection_timer = QTimer()
        self._intersection_timer.setSingleShot(True)
        self._intersection_timer.timeout.connect(self._delayed_show_intersections)

        self.scene = QGraphicsScene()
        self.setScene(self.scene)

        self.setBackgroundBrush(QBrush(Qt.white))

        self.factor_registry = FactorRegistry() #Esta clase se encarga de almacenar los factores (solo props)
        self.intersection_registry = IntersectionRegistry() # Esta clase se encarga de almacenar intersecciones que se van encontrando (solo props)
        self.intersection_service = IntersectionService( max_order=9, min_area=1.0, min_component_area=1.0,)
        self.shapes = []
        self.file_path = None
        self._background_item = None
        self._pending_background_fit = False

        # Configuración general de la vista
        self.setMouseTracking(True)
        self.setRenderHint(QPainter.Antialiasing)
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorUnderMouse)
        self.setFocusPolicy(Qt.StrongFocus)

        # Configuración del viewport
        self.viewport().setMouseTracking(True)

        self.enable_drawing = bool(enable_drawing)
        self.draw_mode = "Polyline" if self.enable_drawing else "Select"
        # --- Modo selección solo-visual (Main_frame) ---
        self.read_only_select = (not self.enable_drawing)

        # En Main_Frame el plano debe adaptarse automáticamente al tamaño
        # disponible mientras el usuario no haya hecho zoom/pan manual.
        self._auto_fit_background_on_resize = bool(self.read_only_select)
        self._fitting_background = False

        # Debounce para evitar llamar fitInView repetidamente durante
        # una maximización/redimensión continua de la ventana.
        self._background_resize_timer = QTimer(self)
        self._background_resize_timer.setSingleShot(True)
        self._background_resize_timer.setInterval(80)
        self._background_resize_timer.timeout.connect(
            lambda: self.fit_background_to_view(force=True)
        )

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

        # Modo pincel de segmentos:
        # permite aplicar el valor de borde activo haciendo clic o arrastrando sobre segmentos base.
        self.segment_paint_mode = False
        self._painted_segments_in_drag = set()

        # Valor de borde activo.
        # Este valor se aplicará al próximo tramo dibujado.
        self.edge_value = 0.0

        # El color del pen se deriva del valor de borde.
        self.pen = make_pen_from_edge_value(self.edge_value, 2.0)

        self.temp_pen = QPen(Qt.red, 2, Qt.DashLine)
        self.color = "Black"

        self.freehand_min_step_default = 2.0
        self.freehand_rdp_eps_default  = 3.0
        self.freehand_chaikin_default = 0.0

        self._last_mouse_viewport_pos = None

        # Infraestructura Undo/Redo. La pila pertenece a Drawing_Frame y se
        # inyecta mediante set_undo_stack().
        self._undo_stack = None
        self._undo_transaction = None
        self._restoring_undo_state = False
        # Se integrará con ProjectSession en la etapa de integración.
        self._project_session = None

        # No cargar la imagen acá.
        # La vista todavía no tiene su tamaño real y fitInView puede calcular mal la escala.
        # La carga inicial se dispara desde Drawing_Frame con QTimer.
        # if self.enable_drawing:
        #     self.load_background_image()

    # =================================================================
    # Undo / Redo
    # =================================================================

    def set_undo_stack(self, stack):
        self._undo_stack = stack

    def set_project_session(self, session):
        """Inyecta opcionalmente ProjectSession sin acoplar H3 a su implementación."""
        self._project_session = session

    def _capture_undo_state(self):
        """Captura únicamente estado lógico del proyecto para Undo/Redo.

        La selección/edición visual cambia temporalmente el ``zValue`` de la
        figura (por ejemplo, al llamar ``setEditable(True)``). Ese cambio es
        estado de interfaz y no una modificación del proyecto, por lo que no
        debe crear una entrada en el historial de Undo/Redo.
        """
        state = copy.deepcopy(self.get_scene_data())

        # ``z_value`` es transitorio: al seleccionar una figura pasa a un
        # valor alto para dibujarla sobre el resto. Si se deja en el snapshot,
        # un simple clic de selección parece una modificación del proyecto.
        for item in state.get("items", []):
            if isinstance(item, dict):
                item.pop("z_value", None)

        bg = getattr(self, "file_path", None)
        if bg:
            state["background_image"] = bg
        return state

    @staticmethod
    def _undo_state_signature(state):
        try:
            return json.dumps(state, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        except Exception:
            return repr(state)

    def begin_undo_transaction(self, text, command_cls=EditProjectCommand):
        if self._restoring_undo_state or self._undo_stack is None:
            return None
        if self._undo_transaction is None:
            self._undo_transaction = (
                str(text),
                command_cls or EditProjectCommand,
                self._capture_undo_state(),
            )
        return self._undo_transaction

    def cancel_undo_transaction(self):
        self._undo_transaction = None

    def commit_undo_transaction(self, text=None, command_cls=None):
        if self._restoring_undo_state or self._undo_stack is None:
            self._undo_transaction = None
            return False
        if self._undo_transaction is None:
            return False

        old_text, stored_command_cls, before = self._undo_transaction
        self._undo_transaction = None
        after = self._capture_undo_state()

        if self._undo_state_signature(before) == self._undo_state_signature(after):
            return False

        cls = command_cls or stored_command_cls or EditProjectCommand
        self._undo_stack.push(
            cls(
                self,
                before,
                after,
                text=text or old_text,
                session=getattr(self, "_project_session", None),
            )
        )
        return True

    def push_undo_from_before(self, before_state, text, command_cls=EditProjectCommand):
        if self._restoring_undo_state or self._undo_stack is None or before_state is None:
            return False
        after = self._capture_undo_state()
        if self._undo_state_signature(before_state) == self._undo_state_signature(after):
            return False
        cls = command_cls or EditProjectCommand
        self._undo_stack.push(
            cls(
                self,
                before_state,
                after,
                text=text,
                session=getattr(self, "_project_session", None),
            )
        )
        return True

    def _restore_undo_state(self, state):
        if not isinstance(state, dict):
            return

        # El zoom, pan y herramienta son estado de interfaz, no del proyecto.
        old_transform = self.transform()
        h_value = self.horizontalScrollBar().value()
        v_value = self.verticalScrollBar().value()

        self._restoring_undo_state = True
        self._undo_transaction = None
        try:
            self.load_scene_from_data(copy.deepcopy(state), project_base_dir=None)

            # load_background_image_from_path programa fitInView diferido.
            # Para Undo/Redo no queremos alterar la vista del usuario.
            self._pending_background_fit = False
            self.setTransform(old_transform)
            self.horizontalScrollBar().setValue(h_value)
            self.verticalScrollBar().setValue(v_value)

            self.clear_selection_state(emit_empty=True)
            self.refresh_intersections(immediate=True, reason="undo_redo")
        finally:
            self._restoring_undo_state = False

    # =================================================================
    # Intersecciones
    # =================================================================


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
    
    def refresh_intersections(self, immediate: bool = False, reason: str = ""):
        """
        Punto único para actualizar intersecciones.

        immediate=False:
            usa un pequeño retraso con timer.
            Es útil cuando el usuario mueve handles o edita geometría,
            porque evita recalcular muchas veces por segundo.

        immediate=True:
            recalcula en el momento.
            Es útil después de cargar un proyecto o editar datos de un factor.
        """
        try:
            if immediate:
                self._intersection_timer.stop()
                self._delayed_show_intersections()
            else:
                self._intersection_timer.stop()
                self._intersection_timer.start(100)

        except Exception as e:
            print(
                f"[intersections] No se pudieron refrescar intersecciones "
                f"({reason}): {e}"
            )

    def show_intersections(self):
        """
        Mantiene compatibilidad con el resto del código.

        Internamente delega en refresh_intersections().
        """
        self.refresh_intersections(
            immediate=False,
            reason="show_intersections"
        )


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
            6: 255,
        }
        a = alpha_map.get(int(k), 210)

        # Rojo consistente con tu proyecto
        return QBrush(QColor(255, 0, 0, a), Qt.SolidPattern)


    def _visible_factor_ids(self) -> set:
        """
        IDs de factores actualmente visibles en la capa gráfica.

        Se usa únicamente para decidir qué interfases se muestran cuando hay
        filtros visuales activos. No modifica FactorRegistry ni
        IntersectionRegistry.
        """
        visible_ids = set()

        for item in list(getattr(self, "shapes", [])):
            try:
                if item is None or not item.isVisible():
                    continue

                fid = item.get_id() if hasattr(item, "get_id") else None
                if fid is None:
                    continue

                model = self.factor_registry.get(int(fid))
                if model is None or not bool(getattr(model, "alive", True)):
                    continue

                visible_ids.add(int(fid))
            except Exception:
                continue

        return visible_ids


    def _intersection_matches_visual_filters(self, model, visible_factor_ids=None) -> bool:
        """
        Decide si una interfase debe MOSTRARSE.

        La decisión visual combina:
        1) filtros que ya ocultaron factores (componente / combinación / NIA);
        2) filtro por orden exacto de superposición.

        La interfase sigue existiendo en IntersectionRegistry aunque aquí
        devuelva False.
        """
        if model is None:
            return False

        if visible_factor_ids is None:
            visible_factor_ids = self._visible_factor_ids()

        # Para reproducir el comportamiento visual esperado de los filtros de
        # factores, una interfase se muestra solo si todos sus padres están
        # visibles en ese momento.
        try:
            parent_ids = {int(fid) for fid in model.parent_ids}
        except Exception:
            return False

        if not parent_ids.issubset(visible_factor_ids):
            return False

        # 0 significa "sin filtro de superposición".
        try:
            level = int(getattr(self, "_superposition_filter_level", 0) or 0)
        except Exception:
            level = 0

        if level <= 0:
            return True

        try:
            return int(model.order) == level
        except Exception:
            return False


    def _apply_intersection_visual_filters(self):
        """
        Actualiza solo la visibilidad de los QGraphicsPathItem de interfases.

        No recalcula geometría y, especialmente, NO toca
        IntersectionRegistry. Esto mantiene separada la capa de análisis
        visual del modelo lógico usado por la simulación.
        """
        visible_factor_ids = self._visible_factor_ids()

        for visual in list(getattr(self, "_intersection_visuals", [])):
            try:
                iid = visual.data(0)
                model = self.intersection_registry.get(iid) if isinstance(iid, str) else None

                visual.setVisible(
                    self._intersection_matches_visual_filters(
                        model,
                        visible_factor_ids=visible_factor_ids,
                    )
                )
            except Exception:
                try:
                    visual.setVisible(False)
                except Exception:
                    pass

        try:
            self.scene.update()
            self.viewport().update()
        except Exception:
            pass


    def filter_by_superposition_level(self, level: int):
        """
        Filtro VISUAL por orden exacto de superposición.

        level = 0:
            muestra todos los órdenes compatibles con los demás filtros.

        level = 2:
            muestra únicamente interfases 2x.

        level = 3:
            muestra únicamente interfases 3x.

        etc.

        El filtro no elimina ni recalcula las interfases lógicas.
        """
        try:
            level = int(level)
        except Exception:
            level = 0

        if level < 0:
            level = 0

        self._superposition_filter_level = level
        self._apply_intersection_visual_filters()


    def _delayed_show_intersections(self):
        """
        Recalcula intersecciones usando IntersectionService
        y luego las representa visualmente.

        Fuente de verdad:
        - self.shapes: geometría de las figuras.
        - self.factor_registry: datos reales de cada factor.
        - self.intersection_registry: registro lógico de interfases calculadas.

        Además:
        - elimina visuales viejos;
        - conserva props e iteration de intersecciones existentes;
        - actualiza nombre, área, orden y coeficiente según los factores actuales.
        """

        # ------------------------------------------------------------
        # 1. Eliminar visuales anteriores
        # ------------------------------------------------------------
        for visual in list(getattr(self, "_intersection_visuals", [])):
            try:
                if visual.scene() == self.scene:
                    self.scene.removeItem(visual)
            except Exception:
                pass

        try:
            self._intersection_visuals.clear()
        except Exception:
            self._intersection_visuals = []

        # ------------------------------------------------------------
        # 2. Guardar estado dinámico previo
        # ------------------------------------------------------------
        old_state_by_id = {}

        for inter in self.intersection_registry.all():
            try:
                old_state_by_id[inter.intersection_id] = {
                    "props": dict(inter.props) if isinstance(inter.props, dict) else None,
                    "prev_props": dict(inter.prev_props) if isinstance(getattr(inter, "prev_props", None), dict) else None,
                    "trends": list(inter.trends) if isinstance(getattr(inter, "trends", None), list) else None,
                    "iteration": int(getattr(inter, "iteration", 0)),
                }
            except Exception:
                pass

        # ------------------------------------------------------------
        # 3. Limpiar registro lógico
        # ------------------------------------------------------------
        try:
            self.intersection_registry.clear()
        except Exception:
            pass

        # ------------------------------------------------------------
        # 4. Validaciones mínimas
        # ------------------------------------------------------------
        shapes = list(getattr(self, "shapes", []))

        if len(shapes) < 2:
            try:
                self.scene.update()
                self.viewport().update()
            except Exception:
                pass
            return

        # ------------------------------------------------------------
        # 5. Diagnóstico preventivo: figuras sin FactorModel
        # ------------------------------------------------------------
        missing_factor_ids = []

        for item in shapes:
            try:
                fid = item.get_id() if hasattr(item, "get_id") else None

                if fid is None:
                    missing_factor_ids.append("sin ID")
                    continue

                model = self.factor_registry.get(int(fid))

                if model is None:
                    missing_factor_ids.append(str(fid))

            except Exception:
                missing_factor_ids.append("?")

        if missing_factor_ids:
            print(
                "[intersections] Aviso: hay figuras sin FactorModel asociado. "
                f"IDs: {', '.join(missing_factor_ids)}"
            )

        # ------------------------------------------------------------
        # 6. Calcular intersecciones con el servicio
        # ------------------------------------------------------------
        try:
            results = self.intersection_service.compute_exclusive_intersections(
                shapes,
                self.factor_registry,
                scene=self.scene,
            )
        except Exception as e:
            print(f"[intersections] Error calculando intersecciones: {e}")
            return

        if not results:
            try:
                self.scene.update()
                self.viewport().update()
            except Exception:
                pass
            return

        # ------------------------------------------------------------
        # 7. Restaurar estado dinámico anterior cuando corresponda
        # ------------------------------------------------------------
        for r in results:
            try:
                previous = old_state_by_id.get(r.model.intersection_id)

                if previous:
                    if previous["props"] is not None:
                        r.model.props = previous["props"]

                    if previous["prev_props"] is not None:
                        r.model.prev_props = previous["prev_props"]

                    if previous["trends"] is not None and len(previous["trends"]) == 5:
                        r.model.trends = previous["trends"]

                    r.model.iteration = previous["iteration"]
            except Exception:
                pass
            

        # ------------------------------------------------------------
        # 8. Registrar modelos lógicos actualizados
        # ------------------------------------------------------------
        try:
            self.intersection_registry.upsert_many(
                [r.model for r in results]
            )
        except Exception as e:
            print(f"[intersections] No se pudieron registrar intersecciones: {e}")

        # ------------------------------------------------------------
        # 9. Dibujar intersecciones
        # ------------------------------------------------------------
        MIN_BOUNDS = 1.0

        visible_factor_ids = self._visible_factor_ids()

        for r in results:
            try:
                qpath = self._shapely_geom_to_qpath(r.geom)

                if qpath.isEmpty():
                    continue

                brect = qpath.boundingRect()

                if brect.width() <= MIN_BOUNDS or brect.height() <= MIN_BOUNDS:
                    continue

                visual_item = QGraphicsPathItem(qpath)

                # Color según orden de intersección.
                visual_item.setBrush(
                    self._intersection_brush_for_order(r.order)
                )

                visual_item.setZValue(0)
                visual_item.setAcceptedMouseButtons(Qt.NoButton)
                visual_item.setFlag(QGraphicsPathItem.ItemIsSelectable, False)
                visual_item.setFlag(QGraphicsPathItem.ItemIsFocusable, False)

                visual_item.setData(0, r.model.intersection_id)

                # La interfase visual se crea siempre. Los filtros solo cambian
                # su visibilidad, de modo que al variar un filtro no sea
                # necesario recalcular ni recrear el modelo lógico.
                visual_item.setVisible(
                    self._intersection_matches_visual_filters(
                        r.model,
                        visible_factor_ids=visible_factor_ids,
                    )
                )

                area = 0.0
                coef = 0.0

                try:
                    area = float(getattr(r.model, "area", 0.0))
                except Exception:
                    area = 0.0

                try:
                    coef = float(getattr(r.model, "coef_valoracion", 0.0))
                except Exception:
                    coef = 0.0

                try:
                    nombre_visible = r.model.display_name(self.factor_registry)
                except Exception:
                    nombre_visible = getattr(r.model, "name", "Intersección")

                try:
                    componentes_txt = r.model.component_label(self.factor_registry)
                except Exception:
                    componentes_txt = ""

                if not componentes_txt:
                    componentes_txt = "Componentes no disponibles"

                visual_item.setToolTip(
                    f"Intersección exacta {r.order}x\n"
                    f"{nombre_visible}\n"
                    f"{componentes_txt}\n"
                    f"Área: {round(area, 2)}\n"
                    f"Coef. valoración: {round(coef, 2)}"
                )

                self.scene.addItem(visual_item)
                self._intersection_visuals.append(visual_item)

            except Exception as e:
                print(f"[intersections] No se pudo dibujar una intersección: {e}")

        # ------------------------------------------------------------
        # 10. Refrescar vista
        # ------------------------------------------------------------
        try:
            self.scene.update()
            self.viewport().update()
        except Exception:
            pass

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
    # Navegación y configuración de la vista
    # =================================================================


    def get_zoom_percent(self) -> float:
        return round(self.transform().m11() * 100.0, 1)

    def _disable_background_autofit_for_manual_navigation(self):
        """Preserva zoom/pan manual en Main_Frame frente a futuros resize."""
        if getattr(self, "read_only_select", False):
            self._auto_fit_background_on_resize = False

    def enable_background_autofit(self, refit: bool = True):
        """Reactiva el ajuste automático del plano en Main_Frame."""
        if not getattr(self, "read_only_select", False):
            return

        self._auto_fit_background_on_resize = True

        if refit and getattr(self, "_background_item", None) is not None:
            QTimer.singleShot(
                0,
                lambda: self.fit_background_to_view(force=True)
            )

    def zoom_to_percent(self, percent: float):
        self._disable_background_autofit_for_manual_navigation()
        if percent < 10:
            percent = 10
        elif percent > 400:
            percent = 400
        self.resetTransform()
        scale = percent / 100.0
        self.scale(scale, scale)

    def zoom_in_at_cursor(self):
        self._disable_background_autofit_for_manual_navigation()
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.scale(1.15, 1.15)
        self.zoomChanged.emit(self.get_zoom_percent())

    def zoom_out_at_cursor(self):
        self._disable_background_autofit_for_manual_navigation()
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.scale(1 / 1.15, 1 / 1.15)
        self.zoomChanged.emit(self.get_zoom_percent())

    def zoom_to_percent_at(self, percent: float):
        self._disable_background_autofit_for_manual_navigation()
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
        """
        Carga la imagen de fondo y programa el ajuste al tamaño real del lienzo.

        Importante:
        no se llama fitInView() directamente de forma definitiva, porque si la vista
        todavía no terminó de mostrarse, Qt puede calcular una escala incorrecta.
        """
        if not path:
            return

        pixmap = QPixmap(path)

        if pixmap.isNull():
            return

        # Eliminar fondo anterior si existe.
        try:
            if self._background_item is not None and self._background_item.scene() == self.scene:
                self.scene.removeItem(self._background_item)
        except Exception:
            pass

        # Compatibilidad: eliminar fondos viejos con z = -1.
        try:
            for it in list(self.scene.items()):
                if hasattr(it, "zValue") and it.zValue() == -1:
                    self.scene.removeItem(it)
        except Exception:
            pass

        item = QGraphicsPixmapItem(pixmap)
        item.setZValue(-1)

        self.scene.addItem(item)

        self._background_item = item
        self.file_path = path

        # Cada proyecto recién cargado en Main_Frame vuelve a modo
        # "ajustar al contenedor" hasta que el usuario haga zoom/pan manual.
        if getattr(self, "read_only_select", False):
            self._auto_fit_background_on_resize = True

        # La escena debe tener el tamaño real de la imagen.
        self.scene.setSceneRect(item.boundingRect())

        # Programar ajuste diferido.
        self._pending_background_fit = True
        QTimer.singleShot(0, self.fit_background_to_view)
        QTimer.singleShot(100, self.fit_background_to_view)

    def load_background_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Seleccionar plano base", "", "Imágenes (*.png *.jpg *.jpeg *.bmp *.gif)"
        )
        if path:
            self.load_background_image_from_path(path)

    def fit_background_to_view(self, force: bool = False):
        """
        Ajusta la imagen de fondo al tamaño visible del lienzo.

        Se usa de forma diferida para evitar que fitInView() se ejecute cuando
        el viewport todavía tiene un tamaño incorrecto.
        """
        if not force and not getattr(self, "_pending_background_fit", False):
            return

        item = getattr(self, "_background_item", None)

        if item is None:
            return

        try:
            if item.scene() != self.scene:
                return
        except Exception:
            return

        # Si el viewport todavía es demasiado chico, reintentamos.
        vw = self.viewport().width()
        vh = self.viewport().height()

        if vw <= 50 or vh <= 50:
            QTimer.singleShot(100, self.fit_background_to_view)
            return

        if getattr(self, "_fitting_background", False):
            return

        self._fitting_background = True
        try:
            self.resetTransform()
            self.scene.setSceneRect(item.boundingRect())
            self.fitInView(item, Qt.KeepAspectRatio)
            self.zoomChanged.emit(self.get_zoom_percent())
            self._pending_background_fit = False
        except Exception:
            pass
        finally:
            self._fitting_background = False

    def resizeEvent(self, event):
        super().resizeEvent(event)

        # Drawing_Frame:
        # solo completa el ajuste inicial pendiente; después respeta
        # el zoom/pan del usuario como hasta ahora.
        if not getattr(self, "read_only_select", False):
            if getattr(self, "_pending_background_fit", False):
                QTimer.singleShot(0, self.fit_background_to_view)
            return

        # Main_Frame:
        # mientras permanezca en modo auto-fit, cada cambio de tamaño
        # (incluida maximización/restauración) reajusta el plano al viewport.
        if (
            getattr(self, "_auto_fit_background_on_resize", False)
            and getattr(self, "_background_item", None) is not None
            and not getattr(self, "_fitting_background", False)
        ):
            try:
                self._background_resize_timer.start()
            except Exception:
                QTimer.singleShot(
                    80,
                    lambda: self.fit_background_to_view(force=True)
                )
        elif getattr(self, "_pending_background_fit", False):
            QTimer.singleShot(0, self.fit_background_to_view)

    def set_pen_width(self, width: float):
        try:
            w = float(width)
            if w <= 0:
                w = 1.0

            current_edge = float(getattr(self, "edge_value", 0.0))
            self.pen = make_pen_from_edge_value(current_edge, w)

        except Exception:
            pass

    def set_draw_mode(self, mode):
        """
        Cambia el modo de trabajo de la vista.

        Reglas:
        - Si hay una figura nueva en proceso y se cambia de herramienta, se descarta.
        - Si hay una figura existente seleccionada y se pasa a dibujar, se limpia la selección.
        - Las figuras ya guardadas nunca deben quedar como editable_item al entrar a Polilínea o Freehand.
        """

        # ------------------------------------------------------------
        # 1. Si había una figura nueva en proceso, descartarla.
        # ------------------------------------------------------------
        if self._is_draft_item(self.editable_item):
            try:
                self._freehand_drawing_active = False

                if self.editable_item.scene() == self.scene:
                    self.scene.removeItem(self.editable_item)

            except Exception:
                pass

            finally:
                self.editable_item = None
                self.cancel_undo_transaction()

        # ------------------------------------------------------------
        # 2. Si entramos a una herramienta de dibujo, limpiar selección previa.
        # ------------------------------------------------------------
        if mode in ("Polyline", "Freehand"):
            if self._selected_shape is not None:
                try:
                    self._selected_shape.setEditable(False)
                except Exception:
                    pass

            self._selected_shape = None
            self.editable_item = None

            try:
                self.selectedShapeChanged.emit(None)
            except Exception:
                pass

        # ------------------------------------------------------------
        # 3. Si pasamos a selección, no borrar la figura seleccionada,
        #    pero tampoco debe guardarse con Enter.
        # ------------------------------------------------------------
        if mode == "Select":
            if self._selected_shape is not None:
                try:
                    self._selected_shape.setEditable(False)
                except Exception:
                    pass

        self.draw_mode = mode

        try:
            self.show_intersections()
        except Exception:
            pass

    def set_draw_color(self, color):
        """
        Método de compatibilidad.

        El color ya no es un dato independiente:
        - Rojo  -> valor de borde positivo
        - Negro -> valor de borde 0

        Si el usuario quiere un valor específico, debe usar set_edge_value().
        """
        color_text = str(color).strip().lower()

        if color_text in ("red", "rojo"):
            self.set_edge_value(1.0)
        else:
            self.set_edge_value(0.0)

    def set_edge_value(self, edge):
        """
        Define el valor de borde activo.

        Este valor se usará para el próximo tramo dibujado.
        El color se deriva automáticamente:
        - valor > 0  -> rojo
        - valor <= 0 -> negro
        """
        try:
            self.edge_value = float(edge)
        except Exception:
            self.edge_value = 0.0

        try:
            width = self.pen.widthF()
        except Exception:
            width = 2.0

        self.pen = make_pen_from_edge_value(self.edge_value, width)
        self.color = "Red" if self.edge_value > 0 else "Black"

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            self._disable_background_autofit_for_manual_navigation()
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

        # =========================================================
        # MODO PINCEL DE SEGMENTOS POR ARRASTRE
        # =========================================================
        if (
            self.enable_drawing
            and not self.read_only_select
            and getattr(self, "segment_paint_mode", False)
            and (event.buttons() & Qt.LeftButton)
        ):
            if self._paint_segment_at_scene_pos(scene_pos):
                event.accept()
                return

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
            edge_value = getattr(
                self.editable_item,
                "_initial_edge_value",
                getattr(self, "edge_value", 0.0)
            )

            self.editable_item.add_point(
                scene_pos,
                self.pen,
                edge_value_to_next=edge_value
            )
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
            try:
                props_out = model.to_panel_dict(self.factor_registry)
            except Exception:
                props_out = {
                    "id": model.intersection_id,
                    "nombre_factor": model.name,
                    "tipo_factor": "Intersección",
                    "masa_critica": float(model.props.get("masa_critica", 0.0)),
                    "diversidad": float(model.props.get("diversidad", 0.0)),
                    "orden": float(model.props.get("orden", 0.0)),
                    "entropia": float(model.props.get("entropia", 0.0)),
                    "calidad": float(model.props.get("calidad", 0.0)),
                    "coef_valoracion": float(model.coef_valoracion),
                }

            self.shapeSelected.emit(props_out)

            event.accept()
            return

        event.accept()
        return super().mouseDoubleClickEvent(event)


    def mousePressEvent(self, event):
        if self.pan_mode and event.button() == Qt.LeftButton:
            self._disable_background_autofit_for_manual_navigation()
            self._panning = True
            self._pan_last = event.pos()
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
            return

        scene_pos = self.mapToScene(event.pos())

        # =========================================================
        # MODO PINCEL DE SEGMENTOS
        # =========================================================
        if (self.enable_drawing
            and not self.read_only_select
            and getattr(self, "segment_paint_mode", False)
            and event.button() == Qt.LeftButton
        ):
            self._painted_segments_in_drag = set()
            self.begin_undo_transaction("Editar valor de borde", EditEdgeValueCommand)

            if self._paint_segment_at_scene_pos(scene_pos):
                event.accept()
                return

        # =========================================================
        # MODO SELECCION
        # =========================================================
        if event.button() == Qt.LeftButton and self.draw_mode == "Select":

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
            # B) DRAWING_FRAME: EDITABLE
            # =========================================================

            # 1) Si tocó un handle, NO deseleccionar antes.
            for it in items:
                if isinstance(it, HandleItem):
                    editable = self._editable_from_clicked_item(it)

                    if editable is not None and editable in self.shapes:
                        self.begin_undo_transaction("Editar geometría", EditGeometryCommand)
                        if self._selected_shape is not None and self._selected_shape is not editable:
                            self._selected_shape.setEditable(False)

                        self._selected_shape = editable
                        self.selectedShapeChanged.emit(editable)
                        self.editable_item = editable
                        editable.setEditable(True)

                        return super().mousePressEvent(event)

            # 2) Si tocó una figura o segmento, seleccionarla.
            editable = None

            for it in items:
                if it in self._intersection_visuals:
                    continue

                candidate = self._editable_from_clicked_item(it)

                if candidate is not None and candidate in self.shapes:
                    editable = candidate
                    break

            if editable is not None:
                self.begin_undo_transaction("Mover o editar figura", MoveShapeCommand)
                if self._selected_shape is not None and self._selected_shape is not editable:
                    self._selected_shape.setEditable(False)

                self._selected_shape = editable
                self.selectedShapeChanged.emit(editable)
                self.editable_item = editable
                editable.setEditable(True)

                return super().mousePressEvent(event)

            # 3) Recién acá, si no tocó ni handle ni figura, es click vacío.
            if self._selected_shape is not None:
                self._selected_shape.setEditable(False)

            self._selected_shape = None
            self.editable_item = None
            self.selectedShapeChanged.emit(None)

            return super().mousePressEvent(event)

        # =========================================================
        # MODO POLYLINE
        # =========================================================
        elif event.button() == Qt.LeftButton and self.draw_mode == "Polyline":
            if self.editable_item is None:
                self.begin_undo_transaction("Crear factor", CreateFactorCommand)
                # Polyline (cuando editable_item es None)
                new_id = self._allocate_shape_id()
                self.editable_item = EditablePathItem(self.pen, scene_pos, "Polyline", shape_id=new_id, edge_value_to_next=getattr(self, "edge_value", 0.0))
                self.scene.addItem(self.editable_item)
                self.setFocus()
            else:
                self.editable_item.add_point(scene_pos, self.pen, edge_value_to_next=getattr(self, "edge_value", 0.0))
            return

        # =========================================================
        # MODO FREEHAND
        # =========================================================
        elif event.button() == Qt.LeftButton and self.draw_mode == "Freehand" and self.editable_item is None:
            self.begin_undo_transaction("Crear factor", CreateFactorCommand)
            # Freehand (cuando editable_item es None)
            new_id = self._allocate_shape_id()

            current_edge = getattr(self, "edge_value", 0.0)

            self.editable_item = EditablePathItem(self.pen, scene_pos, "Freehand", shape_id=new_id, edge_value_to_next=current_edge)

            self.editable_item._initial_edge_value = current_edge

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

        was_segment_paint = bool(getattr(self, "segment_paint_mode", False))

        if was_segment_paint:
            self._painted_segments_in_drag = set()

        # Limpiar estado de arrastre de handle siempre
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
                    self.upsert_factor_for_item(current_shape, propiedades)


                # 3. ABRIR EL DIÁLOGO CON EL CALLBACK
                dlg = FactorDialog(on_save_callback=save_callback,
                    parent=self.window(),
                    allowed_factors=self.current_factors,
                    categories_map=self.categories_map
                )

                # 4. Verificar si el usuario guardó
                if dlg.exec_():
                    self.shapes.append(self.editable_item)
                    self.commit_undo_transaction("Crear factor", CreateFactorCommand)
                else:
                    self.scene.removeItem(self.editable_item)
                    self.cancel_undo_transaction()

                # 5. Limpieza
                self.editable_item = None
                self._freehand_drawing_active = False

                # 6. Recalcular intersecciones
                self.show_intersections()
            return

        # --- Comportamiento estándar para otras herramientas ---
        super().mouseReleaseEvent(event)

        if was_segment_paint:
            self.commit_undo_transaction("Editar valor de borde", EditEdgeValueCommand)
        elif self.draw_mode == "Select":
            self.commit_undo_transaction()

        # --- Recalcular intersecciones (incluye mover handles) ---
        # Si moviste handles o moviste figuras, esto mantiene todo consistente
        self.show_intersections()


    def keyPressEvent(self, event):
        if self.draw_mode == "Select" and self._selected_shape is not None:
            if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
                h = self._current_selected_handle()
                if h is not None:
                    before_state = self._capture_undo_state() if self._undo_stack is not None else None
                    try:
                        self._selected_shape.remove_handle(h)
                        self.show_intersections()  # ← CLAVE
                        self.push_undo_from_before(before_state, "Eliminar vértice", EditGeometryCommand)
                    except Exception:
                        pass
                    return

                before_state = self._capture_undo_state() if self._undo_stack is not None else None
                self._remove_factor_item(self._selected_shape)

                # INC-EG-001: al eliminar, limpiar selección y notificar
                # inmediatamente a los paneles conectados.
                self.clear_selection_state(emit_empty=True)
                self.show_intersections()  # ← CLAVE
                self.push_undo_from_before(before_state, "Eliminar factor", DeleteFactorCommand)
                return

        if self.editable_item is not None:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                
                # Enter solo debe confirmar figuras nuevas en proceso.
                # Si editable_item ya está en self.shapes, significa que es una figura existente
                # seleccionada/editada, por lo tanto NO debe volver a guardarse.
                if not self._is_draft_item(self.editable_item):
                    event.accept()
                    return

                if self.draw_mode == "Polyline":
                    self.editable_item.close(self.pen)

                # ✅ Guardar referencia al item actual
                current_shape = self.editable_item

                def save_callback(propiedades):
                    self.upsert_factor_for_item(current_shape, propiedades)

                # ✅ Pasar callback igual que en Freehand
                dlg = FactorDialog(on_save_callback=save_callback,
                    parent=self.window(),
                    allowed_factors=self.current_factors,
                    categories_map=self.categories_map
                )

                if dlg.exec_():
                    if self.editable_item not in self.shapes:
                        self.shapes.append(self.editable_item)

                    self.editable_item = None
                    self._selected_shape = None

                    self.show_intersections()
                    self.commit_undo_transaction("Crear factor", CreateFactorCommand)
                else:
                    # Si cancelan, borrar la figura y no registrar comando.
                    try:
                        self.scene.removeItem(self.editable_item)
                    except Exception:
                        pass
                    self.editable_item = None
                    self.cancel_undo_transaction()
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
    
    def _is_draft_item(self, item) -> bool:
        """
        Devuelve True si el item es una figura nueva en proceso de dibujo,
        es decir, todavía no fue confirmada ni agregada a self.shapes.
        """
        return item is not None and item not in self.shapes

    def _editable_from_clicked_item(self, item):
        it = item
        while it is not None and not isinstance(it, EditablePathItem):
            it = it.parentItem()
        return it if isinstance(it, EditablePathItem) else None

    def apply_edge_value_to_selected_shape(self, value=None, width=None) -> bool:
        """
        Aplica el valor de borde indicado a todos los segmentos de la figura seleccionada.

        Si value es None, usa el valor de borde activo actual.
        """
        item = getattr(self, "_selected_shape", None)

        if item is None:
            item = getattr(self, "editable_item", None)

        if item is None:
            return False

        if value is None:
            value = getattr(self, "edge_value", 0.0)

        try:
            value = float(value)
        except Exception:
            value = 0.0

        if hasattr(item, "apply_edge_value_to_all_segments"):
            before_state = self._capture_undo_state() if self._undo_stack is not None else None
            item.apply_edge_value_to_all_segments(value, width=width)

            try:
                self.scene.update()
            except Exception:
                pass

            self.push_undo_from_before(before_state, "Aplicar borde a figura", EditEdgeValueCommand)
            return True

        return False

    def set_segment_paint_mode(self, enabled: bool):
        """
        Activa/desactiva el modo pincel de segmentos.

        Cuando está activo:
        - clic izquierdo sobre un segmento base aplica el valor de borde actual;
        - arrastrar sobre varios segmentos los pinta rápidamente.
        """
        self.segment_paint_mode = bool(enabled)

        if self.segment_paint_mode:
            self.setCursor(Qt.CrossCursor)
        else:
            if self.pan_mode:
                self.setCursor(Qt.OpenHandCursor)
            else:
                self.setCursor(Qt.ArrowCursor)

        self._painted_segments_in_drag = set()


    def _segment_from_scene_items(self, items):
        """
        Busca un SegmentItem dentro de los items bajo el cursor.

        Se usa para el modo pincel, porque el usuario debe pintar
        sobre el segmento base entre handles.
        """
        for it in items:
            if isinstance(it, SegmentItem):
                return it

        return None


    def _paint_segment_at_scene_pos(self, scene_pos: QPointF) -> bool:
        """
        Aplica el valor de borde activo al segmento base ubicado bajo scene_pos.
        Devuelve True si pintó un segmento.
        """
        items = self.scene.items(scene_pos)
        seg = self._segment_from_scene_items(items)

        if seg is None:
            return False

        # Evita repintar el mismo segmento muchas veces durante un arrastre.
        seg_key = id(seg)

        if seg_key in self._painted_segments_in_drag:
            return True

        self._painted_segments_in_drag.add(seg_key)

        value = getattr(self, "edge_value", 0.0)

        try:
            width = self.pen.widthF()
        except Exception:
            width = 2.0

        try:
            seg.apply_edge_value(value, width=width)
        except Exception:
            return False

        # Aseguramos que la figura quede seleccionada/editable.
        parent = seg.parentItem()

        if parent is not None and parent in self.shapes:
            if self._selected_shape is not None and self._selected_shape is not parent:
                try:
                    self._selected_shape.setEditable(False)
                except Exception:
                    pass

            self._selected_shape = parent
            self.editable_item = parent

            try:
                parent.setEditable(True)
            except Exception:
                pass

            try:
                self.selectedShapeChanged.emit(parent)
            except Exception:
                pass

        try:
            self.scene.update()
        except Exception:
            pass

        try:
            self.show_intersections()
        except Exception:
            pass

        return True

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
        """
        Sincroniza _next_shape_id a partir de las figuras cargadas.
        Evita reutilizar IDs después de abrir un proyecto.
        """
        max_id = 0

        for item in getattr(self, "shapes", []):
            try:
                fid = item.get_id() if hasattr(item, "get_id") else None

                if fid is not None:
                    max_id = max(max_id, int(fid))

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

    def get_factor_model_for_item(self, item):
        """
        Obtiene el FactorModel asociado a una figura.

        La figura solo conoce su ID.
        Los datos reales viven en factor_registry.
        """
        if item is None:
            return None

        try:
            fid = item.get_id()
        except Exception:
            fid = None

        if fid is None:
            return None

        try:
            return self.factor_registry.get(int(fid))
        except Exception:
            return None


    def factor_model_to_dialog_data(self, model) -> dict:
        """
        Convierte un FactorModel a un dict compatible con FactorDialog.
        """
        if model is None:
            return {}

        trend_keys = ["masa_critica", "diversidad", "orden", "entropia", "calidad"]

        raw_trends = getattr(model, "init_trends", None)

        if raw_trends is None:
            raw_trends = getattr(model, "trends", None)

        if isinstance(raw_trends, dict):
            trend_dict = {
                k: int(raw_trends.get(k, 0))
                for k in trend_keys
            }
        elif isinstance(raw_trends, list):
            trend_dict = {}

            for i, k in enumerate(trend_keys):
                try:
                    trend_dict[k] = int(raw_trends[i])
                except Exception:
                    trend_dict[k] = 0
        else:
            trend_dict = {k: 0 for k in trend_keys}

        prev_props = getattr(model, "prev_props", None) or getattr(model, "props", {}) or {}

        return {
            "factor_id": int(model.factor_id),

            "tipo_factor": getattr(model, "tipo_factor", "Fisicos"),
            "componente": getattr(model, "componente", ""),
            "nombre_factor": getattr(model, "nombre", ""),
            "tipo_rol": getattr(model, "tipo_rol", "Gestor"),
            "tipo_permeabilidad": getattr(model, "permeabilidad", "Cerrado"),
            "valoracion_social": getattr(model, "valoracion_social", "Media"),

            "masa_critica": float(prev_props.get("masa_critica", 0.0)),
            "diversidad": float(prev_props.get("diversidad", 0.0)),
            "orden": float(prev_props.get("orden", 0.0)),
            "entropia": float(prev_props.get("entropia", 0.0)),
            "calidad": float(prev_props.get("calidad", 0.0)),

            "coef_crecimiento": float(getattr(model, "coef_crecimiento", 1.0)),
            "coef_mantenimiento": float(getattr(model, "coef_mantenimiento", 1.0)),

            "init_mode": getattr(model, "init_mode", "auto"),
            "init_trends": trend_dict,
            "tendencia_manual": getattr(model, "init_mode", "auto") == "manual",
        }


    def _trend_list_from_dialog_data(self, data: dict) -> list[int]:
        """
        Convierte las tendencias del formulario a lista ordenada.
        Orden:
        masa_critica, diversidad, orden, entropia, calidad
        """
        keys = ["masa_critica", "diversidad", "orden", "entropia", "calidad"]

        raw = data.get("init_trends", None)

        if isinstance(raw, dict):
            return [int(raw.get(k, 0)) for k in keys]

        if isinstance(raw, list):
            out = []

            for i in range(len(keys)):
                try:
                    out.append(int(raw[i]))
                except Exception:
                    out.append(0)

            return out

        return [
            int(data.get(f"tendencia_{k}", 0))
            for k in keys
        ]


    def build_factor_model_from_dialog_data(self, factor_id: int, data: dict) -> FactorModel:
        """
        Crea un FactorModel a partir de los datos del formulario.

        Esta es la única conversión oficial entre UI y modelo.
        """
        prev_props = {
            "masa_critica": float(data.get("masa_critica", 0.0)),
            "orden": float(data.get("orden", 0.0)),
            "calidad": float(data.get("calidad", 0.0)),
            "entropia": float(data.get("entropia", 0.0)),
            "diversidad": float(data.get("diversidad", 0.0)),
        }

        current_props = dict(prev_props)

        trend_list = self._trend_list_from_dialog_data(data)

        manual_flag = bool(data.get("tendencia_manual", False))
        raw_init_mode = str(data.get("init_mode", "")).strip().lower()

        init_mode = "manual" if manual_flag or raw_init_mode == "manual" else "auto"

        model = FactorModel(
            factor_id=int(factor_id),

            tipo_factor=str(data.get("tipo_factor", "Fisicos")),
            componente=str(data.get("componente", "")),
            nombre=str(data.get("nombre_factor", "")),
            tipo_rol=str(data.get("tipo_rol", "Gestor")),
            permeabilidad=str(data.get("tipo_permeabilidad", data.get("permeabilidad", "Cerrado"))),
            valoracion_social=str(data.get("valoracion_social", "Media")),

            prev_props=prev_props,
            props=current_props,
            coef_crecimiento=float(data.get("coef_crecimiento", 1.0)),
            coef_mantenimiento=float(data.get("coef_mantenimiento", 1.0)),
            init_mode=init_mode,
            init_trends=list(trend_list),
            trends=list(trend_list),
            alive=True,
        )

        try:
            model.compute_intelligence()
        except Exception:
            pass

        return model


    def upsert_factor_for_item(self, item, data: dict):
        """
        Actualiza o crea el FactorModel asociado a una figura.
        La figura conserva solo el ID.
        """
        if item is None:
            return None

        try:
            fid = item.get_id()
        except Exception:
            fid = None

        if fid is None:
            fid = int(getattr(self, "_next_shape_id", 1))
            self._next_shape_id = fid + 1

            if hasattr(item, "set_id"):
                item.set_id(fid)

        model = self.build_factor_model_from_dialog_data(int(fid), data)

        self.factor_registry.add(model)

        try:
            item.setToolTip(f"{model.nombre} ({model.componente})")
        except Exception:
            pass

        try:
            self.refresh_intersections(immediate=True, reason="upsert_factor_for_item")
        except Exception:
            pass

        try:
            self.selectedShapeChanged.emit(item)
        except Exception:
            pass

        return model

    def _safe_props_dict(self, raw=None) -> dict:
        """
        Normaliza un diccionario de propiedades del modelo.

        Garantiza que siempre existan las 5 propiedades principales.
        """
        raw = raw if isinstance(raw, dict) else {}

        return {
            "masa_critica": float(raw.get("masa_critica", 0.0)),
            "orden": float(raw.get("orden", 0.0)),
            "calidad": float(raw.get("calidad", 0.0)),
            "entropia": float(raw.get("entropia", 0.0)),
            "diversidad": float(raw.get("diversidad", 0.0)),
        }


    def _normalize_trend_list(self, raw=None) -> list[int]:
        """
        Normaliza tendencias a lista de 5 valores.

        Orden:
        masa_critica, diversidad, orden, entropia, calidad
        """
        keys = ["masa_critica", "diversidad", "orden", "entropia", "calidad"]

        if isinstance(raw, dict):
            return [int(raw.get(k, 0)) for k in keys]

        if isinstance(raw, list):
            out = [0, 0, 0, 0, 0]

            for i in range(min(5, len(raw))):
                try:
                    out[i] = int(raw[i])
                except Exception:
                    out[i] = 0

            return out

        return [0, 0, 0, 0, 0]


    def factor_model_to_project_dict(self, model: FactorModel) -> dict:
        """
        Convierte un FactorModel a un diccionario serializable para el JSON del proyecto.

        Este bloque pertenece a la sección 'factors', no a 'items'.
        """
        if model is None:
            return {}

        return {
            "factor_id": int(model.factor_id),

            "tipo_factor": str(getattr(model, "tipo_factor", "Fisicos")),
            "componente": str(getattr(model, "componente", "")),
            "nombre": str(getattr(model, "nombre", "")),
            "tipo_rol": str(getattr(model, "tipo_rol", "Gestor")),
            "permeabilidad": str(getattr(model, "permeabilidad", "Cerrado")),
            "valoracion_social": str(getattr(model, "valoracion_social", "Media")),

            "prev_props": self._safe_props_dict(getattr(model, "prev_props", {})),
            "props": self._safe_props_dict(getattr(model, "props", {})),

            "coef_crecimiento": float(getattr(model, "coef_crecimiento", 1.0)),
            "coef_mantenimiento": float(getattr(model, "coef_mantenimiento", 1.0)),

            "init_mode": str(getattr(model, "init_mode", "auto")),
            "init_trends": self._normalize_trend_list(getattr(model, "init_trends", None)),
            "trends": self._normalize_trend_list(getattr(model, "trends", None)),

            "alive": bool(getattr(model, "alive", True)),
            "death_iter": getattr(model, "death_iter", None),
        }


    def factor_model_from_project_dict(self, data: dict) -> FactorModel | None:
        """
        Reconstruye un FactorModel desde la sección 'factors' del JSON.
        """
        if not isinstance(data, dict):
            return None

        try:
            factor_id = int(data.get("factor_id", data.get("id")))
        except Exception:
            return None

        prev_props = self._safe_props_dict(data.get("prev_props", None))
        props = self._safe_props_dict(data.get("props", prev_props))

        init_trends = self._normalize_trend_list(data.get("init_trends", None))
        trends = self._normalize_trend_list(data.get("trends", init_trends))

        model = FactorModel(
            factor_id=factor_id,

            tipo_factor=str(data.get("tipo_factor", "Fisicos")),
            componente=str(data.get("componente", "")),
            nombre=str(data.get("nombre", data.get("nombre_factor", ""))),
            tipo_rol=str(data.get("tipo_rol", "Gestor")),
            permeabilidad=str(data.get("permeabilidad", data.get("tipo_permeabilidad", "Cerrado"))),
            valoracion_social=str(data.get("valoracion_social", "Media")),

            prev_props=prev_props,
            props=props,
            coef_crecimiento=float(data.get("coef_crecimiento", 1.0)),
            coef_mantenimiento=float(data.get("coef_mantenimiento", 1.0)),
            init_mode=str(data.get("init_mode", "auto")),
            init_trends=init_trends,
            trends=trends,
            alive=bool(data.get("alive", True)),
        )

        try:
            model.death_iter = data.get("death_iter", None)
        except Exception:
            pass

        try:
            model.compute_intelligence()
        except Exception:
            pass

        return model


    def legacy_factor_data_from_item_dict(self, item_dict: dict) -> dict:
        """
        Lee datos de factor desde el formato viejo:
        item['properties'] + item['init_mode'] + item['init_trends'].

        Esto permite abrir proyectos versión 1.3 sin perder compatibilidad.
        """
        factor_data = {}

        saved_props = item_dict.get("properties", None)

        if isinstance(saved_props, dict):
            factor_data.update(saved_props)

        saved_factor = item_dict.get("factor", None)

        if isinstance(saved_factor, dict):
            factor_data.update(saved_factor)

        init_mode = item_dict.get(
            "init_mode",
            factor_data.get("init_mode", "auto")
        )

        init_trends = item_dict.get(
            "init_trends",
            factor_data.get("init_trends", None)
        )

        trends = item_dict.get(
            "trends",
            factor_data.get("trends", None)
        )

        if init_trends is None:
            init_trends = trends

        if init_trends is None:
            init_trends = [0, 0, 0, 0, 0]

        factor_data["init_mode"] = init_mode
        factor_data["init_trends"] = init_trends
        factor_data["tendencia_manual"] = str(init_mode).strip().lower() == "manual"

        return factor_data

    def clear_selection_state(self, emit_empty: bool = True):
        """
        Limpia completamente la selección visual actual.

        Importante para Main_Frame:
        en modo read_only_select se usa un overlay celeste separado
        (_selection_overlay / _intersection_overlay). Ese overlay NO desaparece
        con scene.clearSelection(), porque no es una selección real de Qt,
        sino un QGraphicsPathItem agregado manualmente.
        """
        # ------------------------------------------------------------
        # 1. Limpiar overlays visuales usados en Main_Frame
        # ------------------------------------------------------------
        try:
            if hasattr(self, "_clear_selection_overlay"):
                self._clear_selection_overlay()
        except Exception:
            pass

        try:
            if hasattr(self, "_clear_intersection_overlay"):
                self._clear_intersection_overlay()
        except Exception:
            pass

        try:
            if hasattr(self, "_unhighlight_intersection"):
                self._unhighlight_intersection()
        except Exception:
            pass

        # ------------------------------------------------------------
        # 2. Limpiar selección real de Qt
        # ------------------------------------------------------------
        try:
            self.scene.clearSelection()
        except Exception:
            pass

        # ------------------------------------------------------------
        # 3. Limpiar referencias internas
        # ------------------------------------------------------------
        try:
            if getattr(self, "_selected_shape", None) is not None:
                try:
                    self._selected_shape.setSelected(False)
                except Exception:
                    pass

                try:
                    if hasattr(self._selected_shape, "setEditable"):
                        self._selected_shape.setEditable(False)
                except Exception:
                    pass
        except Exception:
            pass

        self._selected_shape = None
        self.editable_item = None

        # ------------------------------------------------------------
        # 4. Asegurar que ningún item auxiliar quede seleccionado
        # ------------------------------------------------------------
        for item in list(getattr(self, "shapes", [])):
            try:
                item.setSelected(False)
            except Exception:
                pass

            try:
                if hasattr(item, "setEditable"):
                    item.setEditable(False)
            except Exception:
                pass

        # ------------------------------------------------------------
        # 5. Avisar a paneles conectados
        # ------------------------------------------------------------
        if emit_empty:
            try:
                self.shapeSelected.emit({})
            except Exception:
                pass

            try:
                self.selectedShapeChanged.emit(None)
            except Exception:
                pass

        # ------------------------------------------------------------
        # 6. Refrescar escena
        # ------------------------------------------------------------
        try:
            self.scene.update()
            self.viewport().update()
        except Exception:
            pass

#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////   GUARDADO Y CARGA DE FIGURAS   ///////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
    def get_scene_data(self):
        """
        Devuelve la estructura completa del proyecto.

        Formato nuevo:
        - items: geometría y datos visuales.
        - factors: datos conceptuales del FactorModel.

        EditablePathItem no guarda propiedades urbanas.
        Solo conserva su ID y su geometría.
        """
        items_data = []
        shape_ids = set()

        # ------------------------------------------------------------
        # 1. Guardar figuras / geometría
        # ------------------------------------------------------------
        for item in self.shapes:
            if not hasattr(item, "to_dict"):
                continue

            d = item.to_dict()

            # La traslación de la figura vive en el QGraphicsObject padre.
            # Debe persistirse para que guardar/cargar y Undo/Redo conserven
            # correctamente los movimientos de la figura completa.
            try:
                ip = item.pos()
                d["item_pos"] = [float(ip.x()), float(ip.y())]
            except Exception:
                d["item_pos"] = [0.0, 0.0]

            try:
                fid = item.get_id() if hasattr(item, "get_id") else None
                if fid is not None:
                    shape_ids.add(int(fid))
            except Exception:
                pass

            # --------------------------------------------------------
            # IMPORTANTE:
            # No guardar properties acá.
            # Los datos del factor van en la sección 'factors'.
            # --------------------------------------------------------
            d.pop("properties", None)
            d.pop("factor", None)
            d.pop("init_mode", None)
            d.pop("init_trends", None)
            d.pop("trends", None)

            # --------------------------------------------------------
            # Guardar valores de borde y pen por handle
            # Esto sí pertenece a la figura porque describe segmentos.
            # --------------------------------------------------------
            try:
                if hasattr(item, "handles"):
                    handle_pens = []
                    edge_values = []

                    for h in item.handles():
                        if hasattr(h, "penToNext"):
                            p = h.penToNext()
                            handle_pens.append({
                                "color": p.color().name(),
                                "width": float(p.widthF()),
                            })

                        if hasattr(h, "edgeValueToNext"):
                            edge_values.append(float(h.edgeValueToNext()))
                        else:
                            edge_values.append(0.0)

                    if handle_pens:
                        d["handle_pens"] = handle_pens

                    if edge_values:
                        d["edge_values"] = edge_values

            except Exception as e:
                print(f"[save] No se pudo serializar valores de borde por segmento: {e}")

            items_data.append(d)

        # ------------------------------------------------------------
        # 2. Guardar factores desde FactorRegistry
        # ------------------------------------------------------------
        factors_data = []

        try:
            for fid in sorted(shape_ids):
                model = self.factor_registry.get(int(fid))

                if model is not None:
                    factors_data.append(
                        self.factor_model_to_project_dict(model)
                    )

        except Exception as e:
            print(f"[save] No se pudo serializar FactorRegistry: {e}")

        return {
            "version": "2.0",
            "canvas_width": self.scene.width(),
            "canvas_height": self.scene.height(),
            "items": items_data,
            "factors": factors_data,
        }

    def load_scene_from_data(self, project_data, project_base_dir=None):
        """
        Reconstruye la escena completa desde un diccionario de proyecto.

        Soporta dos formatos:

        1) Formato nuevo:
        {
            "items":   [geometría y datos visuales],
            "factors": [datos conceptuales del FactorModel]
        }

        2) Formato anterior:
        {
            "items": [
                {
                    "properties": {...},
                    "init_mode": "...",
                    "init_trends": [...]
                }
            ]
        }

        La figura conserva solamente:
        - geometría;
        - ID;
        - tipo de figura;
        - edición Freehand;
        - valores de borde por segmento.

        Los datos urbanos del factor se reconstruyen en FactorRegistry.
        """

        # ------------------------------------------------------------
        # 0. Validación básica
        # ------------------------------------------------------------
        if not isinstance(project_data, dict):
            print("[load] project_data no es un diccionario válido.")
            return

        # ------------------------------------------------------------
        # 1. Limpiar escena y registros
        # ------------------------------------------------------------
        try:
            self.scene.clear()
        except Exception:
            pass

        try:
            self.shapes.clear()
        except Exception:
            self.shapes = []

        try:
            self._intersection_visuals.clear()
        except Exception:
            self._intersection_visuals = []

        try:
            self.factor_registry = FactorRegistry()
        except Exception:
            pass

        try:
            self.intersection_registry.clear()
        except Exception:
            pass

        self.editable_item = None
        self._selected_shape = None
        self._freehand_drawing_active = False
        self._dragging_handle = None

        try:
            self._background_item = None
            self._selection_overlay = None
            self._intersection_overlay = None
        except Exception:
            pass

        # ------------------------------------------------------------
        # 1.1 Preparar factores guardados en formato nuevo
        # ------------------------------------------------------------
        factors_by_id = {}

        raw_factors = project_data.get("factors", [])

        if isinstance(raw_factors, list):
            for fdata in raw_factors:
                if not isinstance(fdata, dict):
                    continue

                try:
                    fid = int(fdata.get("factor_id", fdata.get("id")))
                    factors_by_id[fid] = fdata
                except Exception:
                    pass

        # ------------------------------------------------------------
        # 1.2 Restaurar imagen de fondo
        # ------------------------------------------------------------
        bg_path = project_data.get("background_image")

        try:
            import os

            resolved_bg_path = None

            if bg_path:
                # Caso A: ruta absoluta
                if os.path.isabs(bg_path) and os.path.exists(bg_path):
                    resolved_bg_path = bg_path

                # Caso B: ruta relativa al proyecto abierto
                elif project_base_dir:
                    candidate = os.path.abspath(os.path.join(project_base_dir, bg_path))

                    if os.path.exists(candidate):
                        resolved_bg_path = candidate

                # Caso C: fallback, por si la ruta relativa existe desde cwd
                elif os.path.exists(bg_path):
                    resolved_bg_path = bg_path

            if resolved_bg_path:
                self.load_background_image_from_path(resolved_bg_path)
            else:
                print(f"[load] No se encontró la imagen de fondo: {bg_path}")

        except Exception as e:
            print(f"[load] No se pudo cargar la imagen de fondo: {e}")

        # ------------------------------------------------------------
        # 2. Restaurar figuras
        # ------------------------------------------------------------
        items_list = project_data.get("items", [])

        if not isinstance(items_list, list):
            print("[load] El campo 'items' no es una lista válida.")
            return

        for item_dict in items_list:
            if not isinstance(item_dict, dict):
                continue

            points = item_dict.get("points", [])

            if not points:
                continue

            try:
                first_pt = QPointF(float(points[0][0]), float(points[0][1]))
            except Exception:
                print("[load] Item omitido: primer punto inválido.")
                continue

            # --------------------------------------------------------
            # A. Datos básicos de la figura
            # --------------------------------------------------------
            try:
                base_color = QColor(item_dict.get("pen_color", "#000000"))
            except Exception:
                base_color = QColor("#000000")

            try:
                base_width = float(item_dict.get("pen_width", 2.0))
            except Exception:
                base_width = 2.0

            base_pen = QPen(base_color, base_width)

            shape_type = str(item_dict.get("shape_type", "Freehand"))

            loaded_id = item_dict.get("id", None)

            # --------------------------------------------------------
            # B. Crear item gráfico
            # --------------------------------------------------------
            try:
                new_item = EditablePathItem(
                    base_pen,
                    first_pt,
                    shape_type,
                    shape_id=loaded_id
                )
            except Exception as e:
                print(f"[load] No se pudo crear EditablePathItem: {e}")
                continue

            if loaded_id is not None and hasattr(new_item, "set_id"):
                try:
                    new_item.set_id(int(loaded_id))
                except Exception:
                    pass

            # Restaurar traslación del item (proyectos previos: [0, 0]).
            try:
                item_pos = item_dict.get("item_pos", [0.0, 0.0])
                new_item.setPos(QPointF(float(item_pos[0]), float(item_pos[1])))
            except Exception:
                pass

            # --------------------------------------------------------
            # B.1 Restaurar configuración Freehand antes de reconstruir
            # --------------------------------------------------------
            freehand_data = item_dict.get("freehand", {}) or {}

            if shape_type == "Freehand":
                try:
                    new_item.min_step = float(freehand_data.get("min_step", 2.0))
                    new_item.rdp_eps = float(freehand_data.get("rdp_eps", 3.0))
                    new_item.chaikin = int(freehand_data.get("chaikin", 0))
                    new_item._manual_edit_applied = bool(
                        freehand_data.get("manual_edit_applied", False)
                    )
                except Exception as e:
                    print(f"[load] No se pudieron restaurar parámetros Freehand: {e}")

            # --------------------------------------------------------
            # C. Reconstruir geometría base
            # --------------------------------------------------------
            try:
                qpoints = [
                    QPointF(float(p[0]), float(p[1]))
                    for p in points
                ]
            except Exception as e:
                print(f"[load] No se pudieron convertir puntos de item: {e}")
                continue

            source_indices = None

            if shape_type == "Freehand":
                source_indices = freehand_data.get("base_source_indices", None)

            try:
                new_item.rebuild_from_points(
                    qpoints,
                    base_pen,
                    update_raw=False if shape_type == "Freehand" else True,
                    source_indices=source_indices
                )
            except Exception as e:
                print(f"[load] No se pudo reconstruir geometría base: {e}")
                continue

            # --------------------------------------------------------
            # C.1 Restaurar raw_original_points y raw_working_points
            # --------------------------------------------------------
            if shape_type == "Freehand":
                try:
                    raw_original_data = freehand_data.get("raw_original_points", [])
                    raw_working_data = freehand_data.get("raw_working_points", [])

                    raw_original = [
                        QPointF(float(p[0]), float(p[1]))
                        for p in raw_original_data
                    ]

                    raw_working = [
                        QPointF(float(p[0]), float(p[1]))
                        for p in raw_working_data
                    ]

                    # Fallback para proyectos viejos o datos incompletos.
                    if not raw_original:
                        raw_original = [QPointF(p) for p in qpoints]

                    if not raw_working:
                        raw_working = [QPointF(p) for p in qpoints]

                    new_item._raw_original_points = raw_original
                    new_item._raw_working_points = raw_working

                    if not getattr(new_item, "_base_source_indices", None):
                        new_item._base_source_indices = list(range(len(qpoints)))

                except Exception as e:
                    print(f"[load] No se pudieron restaurar puntos crudos Freehand: {e}")

                    new_item._raw_original_points = [QPointF(p) for p in qpoints]
                    new_item._raw_working_points = [QPointF(p) for p in qpoints]
                    new_item._base_source_indices = list(range(len(qpoints)))

            # --------------------------------------------------------
            # D. Cerrar figura si corresponde
            # --------------------------------------------------------
            try:
                if item_dict.get("closed", False):
                    new_item.close(base_pen)
            except Exception as e:
                print(f"[load] No se pudo cerrar figura: {e}")

            # --------------------------------------------------------
            # E. Restaurar valores de borde y grosor por segmento
            # --------------------------------------------------------
            handle_pens = item_dict.get("handle_pens", None)
            edge_values = item_dict.get("edge_values", None)

            if hasattr(new_item, "handles"):
                try:
                    hs = new_item.handles()

                    # 1) Restaurar grosor desde handle_pens.
                    #    Esto mantiene compatibilidad con proyectos anteriores.
                    if handle_pens:
                        n = min(len(hs), len(handle_pens))

                        for i in range(n):
                            hp = handle_pens[i] or {}

                            try:
                                c = QColor(hp.get("color", base_pen.color().name()))
                            except Exception:
                                c = QColor("#000000")

                            try:
                                w = float(hp.get("width", base_pen.widthF()))
                            except Exception:
                                w = float(base_pen.widthF())

                            p = QPen(c, w)

                            if hasattr(hs[i], "setPenToNext"):
                                hs[i].setPenToNext(p)

                    # 2) Restaurar valor real de borde.
                    #    Esta es la fuente de verdad actual.
                    if edge_values:
                        n = min(len(hs), len(edge_values))

                        for i in range(n):
                            try:
                                hs[i].setEdgeValueToNext(float(edge_values[i]))
                            except Exception:
                                pass

                    # 3) Reconstruir visual luego de restaurar bordes.
                    #    Importante para Freehand con Chaikin.
                    try:
                        new_item._after_geometry_changed()
                    except Exception:
                        pass

                except Exception as e:
                    print(f"[load] No se pudieron restaurar valores de borde por segmento: {e}")

            # --------------------------------------------------------
            # F. Agregar figura a la escena
            # --------------------------------------------------------
            try:
                self.scene.addItem(new_item)
                self.shapes.append(new_item)
            except Exception as e:
                print(f"[load] No se pudo agregar item a la escena: {e}")
                continue

            # Restaurar Z si existe.
            if "z_value" in item_dict:
                try:
                    new_item.setZValue(float(item_dict["z_value"]))
                except Exception:
                    pass

            # --------------------------------------------------------
            # G. Reconstruir FactorModel asociado
            # --------------------------------------------------------
            try:
                fid = new_item.get_id() if hasattr(new_item, "get_id") else loaded_id

                if fid is None:
                    fid = int(getattr(self, "_next_shape_id", 1))
                    self._next_shape_id = fid + 1

                    if hasattr(new_item, "set_id"):
                        new_item.set_id(fid)

                fid = int(fid)

                model = None

                # ----------------------------------------------------
                # Caso nuevo:
                # datos separados en project_data["factors"]
                # ----------------------------------------------------
                if fid in factors_by_id:
                    model = self.factor_model_from_project_dict(
                        factors_by_id[fid]
                    )

                # ----------------------------------------------------
                # Caso anterior:
                # datos del factor dentro del item
                # ----------------------------------------------------
                else:
                    legacy_data = self.legacy_factor_data_from_item_dict(item_dict)

                    if legacy_data:
                        model = self.build_factor_model_from_dialog_data(
                            fid,
                            legacy_data
                        )

                if model is not None:
                    self.factor_registry.add(model)

                    try:
                        new_item.setToolTip(f"{model.nombre} ({model.componente})")
                    except Exception:
                        pass

            except Exception as e:
                print(f"[load] No se pudo reconstruir FactorModel: {e}")

        # ------------------------------------------------------------
        # 3. Sincronizar próximo ID
        # ------------------------------------------------------------
        try:
            self._sync_next_shape_id_from_shapes()
        except Exception:
            pass

        # ------------------------------------------------------------
        # 4. Recalcular intersecciones visuales
        # ------------------------------------------------------------
        try:
            self.refresh_intersections(immediate=True, reason="load_scene_from_data")
        except Exception as e:
            print(f"[load] No se pudieron recalcular intersecciones: {e}")

        # ------------------------------------------------------------
        # 5. Refrescar vista
        # ------------------------------------------------------------
        try:
            self.scene.update()
            self.viewport().update()
        except Exception:
            pass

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

        # Filtro de análisis: solo cambia lo mostrado; el registro lógico no se recalcula.
        self._apply_intersection_visual_filters()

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

        # Filtro de análisis: solo cambia lo mostrado; el registro lógico no se recalcula.
        self._apply_intersection_visual_filters()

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

        # Filtro de análisis: solo cambia lo mostrado; el registro lógico no se recalcula.
        self._apply_intersection_visual_filters()

