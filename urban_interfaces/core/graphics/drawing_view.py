from PyQt5.QtWidgets import (
    QGraphicsPathItem,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
    QMenu,
    QApplication,
)
from PyQt5.QtGui import QBrush, QColor, QCursor, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal

import copy
import json
import math

from shapely.geometry import GeometryCollection, LineString, MultiPolygon, Polygon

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

    # Paleta NIA compartida por MainFrame: nivel 1 (violeta) -> 7 (rojo).
    # En modo escalonado se usa un color por nivel; en gradiente se interpola
    # continuamente entre estos mismos puntos de control.
    NIA_PALETTE_RGB = [
        (109, 40, 217),   # 1 - violeta
        (37, 99, 235),    # 2 - azul
        (6, 182, 212),    # 3 - celeste/cian
        (34, 197, 94),    # 4 - verde
        (234, 179, 8),    # 5 - amarillo
        (249, 115, 22),   # 6 - naranja
        (220, 38, 38),    # 7 - rojo
    ]

    cursorMoved = pyqtSignal(float, float)
    zoomChanged = pyqtSignal(float)
    selectedShapeChanged = pyqtSignal(object)
    shapeSelected = pyqtSignal(dict)
    borderSegmentInspected = pyqtSignal(dict)
    layersChanged = pyqtSignal()
    copyBufferChanged = pyqtSignal()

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

        # Sistema de capas derivado automáticamente del componente de cada factor.
        # Las capas no son entidades persistentes independientes: existen mientras
        # exista al menos un factor de ese componente. Su visibilidad es estado de UI.
        self._layer_visibility = {}

        # Capa visual especial de interfases (derivada, no editable).
        self._interfaces_visible = True

        # Modo de color de interfases. DrawingFrame usa superposición;
        # MainFrame lo cambia a nia_step o nia_gradient.
        self._intersection_color_mode = "superposition"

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
        self._border_inspection_target = None
        self._border_inspection_overlay = None

        self.pan_mode = False
        self._panning = False
        self._pan_last = None

        # Arrastre de figura completa desde cualquier punto de su interior.
        # Se gestiona en DrawingView para no interferir con los handles ni con
        # la desambiguación de factores superpuestos.
        self._dragging_shape = None
        self._drag_shape_start_scene = None
        self._drag_shape_start_pos = None
        self._drag_shape_moved = False
        self._drag_intersection_visibility = None
        self._ucs_move_cursor_cache = None

        # Margen de trabajo alrededor del plano base para permitir pan y dibujo
        # cerca de sus límites. El rectángulo puede expandirse, nunca se recorta
        # mientras se trabaja en el mismo proyecto.
        self._workspace_margin_ratio = 0.15
        self._workspace_min_margin = 140.0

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

        # El DrawingFrame puede registrar un proveedor del valor visible en su
        # panel. De esta forma el panel es la fuente de verdad al iniciar una
        # figura nueva y evitamos desincronizaciones entre UI y DrawingView.
        self._edge_value_provider = None

        # El color del pen se deriva del valor de borde.
        self.pen = make_pen_from_edge_value(self.edge_value, 3.0)

        self.temp_pen = QPen(Qt.red, 2, Qt.DashLine)
        self.color = "Cian"

        self.freehand_min_step_default = 2.0
        self.freehand_rdp_eps_default  = 3.0
        self.freehand_chaikin_default = 0.0

        self._last_mouse_viewport_pos = None

        # Portapapeles interno de factores. Se guarda una instantánea independiente
        # de la figura y de su FactorModel para que la copia siga siendo válida
        # aunque el factor original se edite después.
        self._factor_copy_buffer = None
        self._paste_point_mode = False
        # Evita que el clic derecho usado para cancelar 'Pegar en un punto'
        # abra inmediatamente el menú contextual normal.
        self._ignore_next_context_menu = False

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
    # Capas automáticas por componente
    # =================================================================

    @staticmethod
    def _layer_key_from_component(component) -> str:
        """Devuelve una clave estable de capa a partir del componente."""
        text = str(component or "").strip()

        try:
            idx = FactorRegistry.component_index(text)
        except Exception:
            idx = None

        if idx is not None:
            return f"component:{int(idx)}"

        if text:
            return "text:" + text.casefold()

        return "text:sin_componente"

    def _layer_key_for_model(self, model) -> str:
        return self._layer_key_from_component(
            getattr(model, "componente", "") if model is not None else ""
        )

    def _layer_label_for_model(self, model) -> str:
        text = str(getattr(model, "componente", "") or "").strip() if model is not None else ""
        return text or "Sin componente"

    def _layer_records_from_factors(self):
        """Construye las capas existentes a partir de los factores vivos."""
        records = {}

        try:
            models = list(self.factor_registry.all())
        except Exception:
            models = []

        for model in models:
            try:
                if model is None or not bool(getattr(model, "alive", True)):
                    continue

                key = self._layer_key_for_model(model)
                label = self._layer_label_for_model(model)

                rec = records.setdefault(
                    key,
                    {
                        "key": key,
                        "label": label,
                        "count": 0,
                        "component_index": None,
                    },
                )
                rec["count"] += 1

                try:
                    rec["component_index"] = FactorRegistry.component_index(label)
                except Exception:
                    rec["component_index"] = None
            except Exception:
                continue

        return records

    def _sync_layers_from_factors(self, *, emit=True, apply_visibility=True):
        """
        Sincroniza el registro visual de capas con los factores existentes.

        - capa nueva -> visible por defecto;
        - capa sin factores -> desaparece;
        - capa existente -> conserva su estado visible/oculta.
        """
        records = self._layer_records_from_factors()
        old = dict(getattr(self, "_layer_visibility", {}) or {})

        new_visibility = {
            key: bool(old.get(key, True))
            for key in records.keys()
        }

        self._layer_visibility = new_visibility

        if apply_visibility:
            self._apply_layer_visibility(refresh_intersections_visual=False)

        # Emitir siempre que se solicita: aunque las mismas capas sigan
        # existiendo, puede haber cambiado el número de factores o su rótulo.
        if emit:
            try:
                self.layersChanged.emit()
            except Exception:
                pass

        return records

    def reset_layer_visibility(self, sync=True):
        """Reinicia la visibilidad de capas; todas vuelven visibles."""
        self._layer_visibility = {}
        self._interfaces_visible = True
        if sync:
            self._sync_layers_from_factors(emit=True, apply_visibility=True)
            self._apply_intersection_visual_filters()

    def get_layers(self):
        """Devuelve capas de componentes + la capa visual especial INTERFASES."""
        records = self._sync_layers_from_factors(emit=False, apply_visibility=False)
        out = []

        for key, rec in records.items():
            item = dict(rec)
            item["visible"] = bool(self._layer_visibility.get(key, True))
            item["special"] = False
            out.append(item)

        def sort_key(rec):
            idx = rec.get("component_index")
            if idx is None:
                return (1, 10**9, str(rec.get("label", "")).casefold())
            return (0, int(idx), str(rec.get("label", "")).casefold())

        out = sorted(out, key=sort_key)

        try:
            inter_count = len(list(self.intersection_registry.all()))
        except Exception:
            inter_count = 0

        out.append({
            "key": "__interfaces__",
            "label": "INTERFASES",
            "count": int(inter_count),
            "component_index": None,
            "visible": bool(getattr(self, "_interfaces_visible", True)),
            "special": True,
        })
        return out

    def _apply_layer_visibility(self, *, refresh_intersections_visual=True):
        """Aplica únicamente visibilidad gráfica; nunca altera alive ni el cálculo."""
        selected_became_hidden = False

        for item in list(getattr(self, "shapes", [])):
            if item is None:
                continue

            model = self.get_factor_model_for_item(item)

            if model is None or not bool(getattr(model, "alive", True)):
                try:
                    item.setVisible(False)
                except Exception:
                    pass
                continue

            key = self._layer_key_for_model(model)
            visible = bool(self._layer_visibility.get(key, True))

            try:
                item.setVisible(visible)
            except Exception:
                pass

            if not visible and item is getattr(self, "_selected_shape", None):
                selected_became_hidden = True

        if selected_became_hidden:
            try:
                self.clear_selection_state(emit_empty=True)
            except Exception:
                pass

        if refresh_intersections_visual:
            # Las interfases se ocultan si al menos uno de sus factores padre
            # pertenece a una capa apagada. El modelo lógico no se recalcula.
            self._apply_intersection_visual_filters()

        try:
            self.scene.update()
            self.viewport().update()
        except Exception:
            pass

    def set_layer_visible(self, layer_key, visible: bool):
        key = str(layer_key)

        if key == "__interfaces__":
            self._interfaces_visible = bool(visible)
            self._apply_intersection_visual_filters()
            try:
                self.layersChanged.emit()
            except Exception:
                pass
            return True

        records = self._layer_records_from_factors()
        if key not in records:
            return False

        self._layer_visibility[key] = bool(visible)
        self._apply_layer_visibility(refresh_intersections_visual=True)

        try:
            self.layersChanged.emit()
        except Exception:
            pass

        return True

    def set_all_layers_visible(self, visible: bool):
        records = self._layer_records_from_factors()

        for key in records.keys():
            self._layer_visibility[key] = bool(visible)

        self._interfaces_visible = bool(visible)
        self._apply_layer_visibility(refresh_intersections_visual=True)

        try:
            self.layersChanged.emit()
        except Exception:
            pass

    def show_only_intersections(self):
        """Oculta factores y deja visible únicamente la capa derivada INTERFASES."""
        records = self._layer_records_from_factors()
        for key in records.keys():
            self._layer_visibility[key] = False
        self._interfaces_visible = True
        self._apply_layer_visibility(refresh_intersections_visual=True)
        try:
            self.layersChanged.emit()
        except Exception:
            pass

    def delete_layer(self, layer_key) -> int:
        """Elimina una capa derivada y todos los factores que la componen."""
        key = str(layer_key)
        if key == "__interfaces__":
            return 0
        victims = []

        for item in list(getattr(self, "shapes", [])):
            model = self.get_factor_model_for_item(item)
            if model is not None and self._layer_key_for_model(model) == key:
                victims.append(item)

        if not victims:
            self._sync_layers_from_factors(emit=True, apply_visibility=True)
            return 0

        before_state = self._capture_undo_state() if self._undo_stack is not None else None

        if getattr(self, "_selected_shape", None) in victims:
            try:
                self.clear_selection_state(emit_empty=True)
            except Exception:
                pass

        for item in victims:
            self._remove_factor_item(item, sync_layers=False)

        self._sync_layers_from_factors(emit=True, apply_visibility=True)
        self.refresh_intersections(immediate=True, reason="delete_layer")
        self.push_undo_from_before(before_state, "Eliminar capa", DeleteFactorCommand)

        return len(victims)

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


    def _intersection_nia(self, model) -> float:
        """Calcula el NIA actual de una interfase a partir de sus props."""
        if model is None:
            return 1.0

        props = getattr(model, "props", None)
        if not isinstance(props, dict):
            props = getattr(model, "prev_props", None)
        if not isinstance(props, dict):
            return 1.0

        keys = ("masa_critica", "diversidad", "orden", "entropia", "calidad")
        values = []
        for key in keys:
            try:
                values.append(float(props.get(key, 1.0)))
            except Exception:
                values.append(1.0)

        return sum(values) / float(len(values)) if values else 1.0

    @classmethod
    def _nia_color_for_value(cls, nia: float, *, stepped: bool, alpha: int = 150) -> QColor:
        """Devuelve el color NIA discreto o interpolado para un valor continuo."""
        try:
            value = float(nia)
        except Exception:
            value = 1.0

        value = max(1.0, min(7.0, value))
        palette = cls.NIA_PALETTE_RGB

        if stepped:
            level = max(1, min(7, int(round(value))))
            r, g, b = palette[level - 1]
            return QColor(r, g, b, int(alpha))

        # Gradiente continuo por tramos entre los siete colores base.
        pos = value - 1.0
        left = int(pos)
        if left >= 6:
            r, g, b = palette[6]
            return QColor(r, g, b, int(alpha))

        frac = pos - left
        r1, g1, b1 = palette[left]
        r2, g2, b2 = palette[left + 1]
        r = round(r1 + (r2 - r1) * frac)
        g = round(g1 + (g2 - g1) * frac)
        b = round(b1 + (b2 - b1) * frac)
        return QColor(r, g, b, int(alpha))

    def _intersection_brush_for_model(self, model, order: int = 2) -> QBrush:
        """
        Color de interfase según contexto.

        DrawingFrame:
            escala fría por nivel de superposición.

        MainFrame:
            nia_step     -> siete niveles discretos;
            nia_gradient -> gradiente continuo usando el NIA exacto.
        """
        mode = str(getattr(self, "_intersection_color_mode", "superposition") or "superposition")

        if bool(getattr(self, "read_only_select", False)) and mode in {"nia_step", "nia_gradient"}:
            nia = self._intersection_nia(model)
            return QBrush(
                self._nia_color_for_value(
                    nia,
                    stepped=(mode == "nia_step"),
                    alpha=155,
                ),
                Qt.SolidPattern,
            )

        palette = {
            2: (186, 230, 253, 125),
            3: (125, 211, 252, 135),
            4: (56, 189, 248, 145),
            5: (14, 165, 233, 155),
            6: (2, 132, 199, 165),
            7: (3, 105, 161, 175),
        }
        level = max(2, min(int(order), 7))
        rr, gg, bb, aa = palette.get(level, palette[7])
        return QBrush(QColor(rr, gg, bb, aa), Qt.SolidPattern)

    def set_intersection_color_mode(self, mode: str):
        """Cambia la paleta de interfases sin recalcular su geometría."""
        mode = str(mode or "").strip().lower()
        if mode not in {"superposition", "nia_step", "nia_gradient"}:
            mode = "superposition"
        self._intersection_color_mode = mode
        self.refresh_intersection_colors()

    def refresh_intersection_colors(self):
        """Recolorea las interfases existentes usando sus props actuales."""
        for visual in list(getattr(self, "_intersection_visuals", [])):
            try:
                iid = visual.data(0)
                model = self.intersection_registry.get(iid) if isinstance(iid, str) else None
                order = int(getattr(model, "order", 2)) if model is not None else 2
                visual.setBrush(self._intersection_brush_for_model(model, order))
            except Exception:
                continue

        try:
            self.scene.update()
            self.viewport().update()
        except Exception:
            pass


    @staticmethod
    def _xy_close(a, b, tol: float = 1e-6) -> bool:
        """Compara dos pares (x, y) con una tolerancia pequeña."""
        try:
            return (
                (float(a[0]) - float(b[0])) ** 2
                + (float(a[1]) - float(b[1])) ** 2
            ) <= float(tol) ** 2
        except Exception:
            return False

    def _interface_offset_rings(self, boundary_segments):
        """
        Reconstruye anillos cerrados de una interfase a partir de los
        subtramos ya derivados por IntersectionService.

        Cada arista del anillo conserva el effective_value del subtramo al que
        pertenece. Si un valor cambia a mitad de un lado geométrico, ese punto
        de cambio queda como nodo lógico del anillo, exactamente igual que un
        handle base de un factor.

        Devuelve una lista de dicts:
            {"points": [(x,y), ...], "edge_values": [v0, v1, ...]}
        con len(points) == len(edge_values) para anillos cerrados.
        """
        rings = []
        current_points = []
        current_values = []
        tol = 1e-6

        def finalize():
            nonlocal current_points, current_values

            if len(current_points) < 4 or not current_values:
                current_points = []
                current_values = []
                return

            # Un anillo llega normalmente con el primer punto repetido al final.
            if self._xy_close(current_points[0], current_points[-1], tol):
                current_points = current_points[:-1]

            if len(current_points) < 3:
                current_points = []
                current_values = []
                return

            # Para un polígono cerrado debe existir un valor por arista, por
            # tanto el número de valores coincide con el de vértices únicos.
            if len(current_values) != len(current_points):
                # Fallback conservador ante una geometría numéricamente extraña.
                n = min(len(current_values), len(current_points))
                current_points = current_points[:n]
                current_values = current_values[:n]

            if len(current_points) >= 3 and len(current_values) == len(current_points):
                rings.append({
                    "points": list(current_points),
                    "edge_values": [float(v) for v in current_values],
                })

            current_points = []
            current_values = []

        for data in list(boundary_segments or []):
            try:
                pts = [
                    (float(x), float(y))
                    for x, y in list(data.get("points", []) or [])
                ]
                if len(pts) < 2:
                    continue

                effective = float(data.get("effective_value", 0.0))

                # Si empieza una nueva componente de MultiPolygon/hueco,
                # cerramos primero el anillo anterior.
                if current_points and not self._xy_close(current_points[-1], pts[0], tol):
                    finalize()

                if not current_points:
                    current_points.append(pts[0])

                # Un subtramo puede contener más de dos coordenadas. Todas las
                # aristas internas del subtramo comparten su valor efectivo.
                for idx in range(len(pts) - 1):
                    a = pts[idx]
                    b = pts[idx + 1]

                    if not self._xy_close(current_points[-1], a, tol):
                        finalize()
                        current_points.append(a)

                    current_values.append(effective)
                    current_points.append(b)

                    # El componente quedó cerrado: guardarlo antes de continuar.
                    if (
                        len(current_points) >= 4
                        and self._xy_close(current_points[-1], current_points[0], tol)
                    ):
                        finalize()

            except Exception:
                continue

        finalize()
        return rings

    def _create_interface_offset_proxy(self, parent_item, ring_points, edge_values):
        """
        Construye el offset de una interfase usando literalmente
        EditablePathItem, es decir, el mismo motor geométrico empleado por los
        factores.

        El proxy no es seleccionable ni editable y sus handles/segmentos se
        ocultan; solamente quedan visibles sus capas internas de offset.
        """
        if parent_item is None or len(ring_points or []) < 3:
            return None
        if len(ring_points) != len(edge_values or []):
            return None

        try:
            qpoints = [QPointF(float(x), float(y)) for x, y in ring_points]
            base_pen = QPen(Qt.NoPen)

            proxy = EditablePathItem(
                base_pen,
                qpoints[0],
                "Polyline",
                parent=parent_item,
                shape_id=None,
                edge_value_to_next=0.0,
            )
            proxy.rebuild_from_points(qpoints, base_pen, update_raw=False)
            proxy.close(base_pen)

            # Cargar todos los valores en bloque. Evitamos emitir una cascada de
            # recalculados parciales y sincronizamos el offset una sola vez.
            for idx, handle in enumerate(list(getattr(proxy, "_handles", []) or [])):
                value = float(edge_values[idx]) if idx < len(edge_values) else 0.0
                try:
                    handle._edge_value_to_next = value
                    handle._pen_to_next = make_pen_from_edge_value(value, width=1.8)
                except Exception:
                    pass

            # El proxy existe únicamente para reutilizar el motor de offset.
            proxy.setAcceptedMouseButtons(Qt.NoButton)
            proxy.setFlag(proxy.GraphicsItemFlag.ItemIsSelectable, False)
            proxy.setFlag(proxy.GraphicsItemFlag.ItemIsFocusable, False)
            proxy.setZValue(1.0)

            for handle in list(getattr(proxy, "_handles", []) or []):
                try:
                    handle.setVisible(False)
                    handle.setAcceptedMouseButtons(Qt.NoButton)
                except Exception:
                    pass

            for seg in list(getattr(proxy, "_segments", []) or []):
                try:
                    seg.setVisible(False)
                    seg.setAcceptedMouseButtons(Qt.NoButton)
                except Exception:
                    pass

            # Fuerza el mismo cálculo de nodos internos, anchos variables,
            # uniones y bandas que usa cualquier factor del editor.
            proxy._sync_internal_offset()

            # Los items de offset quedan por encima del relleno de la interfase,
            # pero por debajo de las líneas exactas de borde/tooltip.
            for offset_item in list(getattr(proxy, "_internal_offset_items", []) or []):
                try:
                    offset_item.setZValue(3.25)
                    offset_item.setAcceptedMouseButtons(Qt.NoButton)
                except Exception:
                    pass

            return proxy

        except Exception:
            return None

    def _intersection_offset_width_for_value(self, geom, edge_value: float) -> float:
        """Ancho de banda heredada proporcional al tamaño de la interfase y |valor|."""
        try:
            v = float(edge_value)
        except Exception:
            v = 0.0
        if abs(v) <= 1e-9 or geom is None or geom.is_empty:
            return 0.0
        try:
            minx, miny, maxx, maxy = geom.bounds
            min_dim = min(float(maxx - minx), float(maxy - miny))
            area = abs(float(geom.area))
        except Exception:
            return 0.0
        if min_dim <= 4.0 or area <= 1e-6:
            return 0.0

        base = 0.03 * (area ** 0.5)
        upper_base = min(18.0, max(2.0, min_dim * 0.20))
        lower_base = min(5.0, upper_base)
        base = max(lower_base, min(base, upper_base))

        magnitude = min(abs(v), 7.0)
        if magnitude <= 1.0:
            multiplier = 0.80 + 0.20 * magnitude
        else:
            multiplier = 1.00 + ((magnitude - 1.0) / 6.0) * 0.80
        multiplier = max(0.80, min(multiplier, 1.80))

        upper = min(26.0, max(2.0, min_dim * 0.30))
        return max(2.0, min(base * multiplier, upper))

    def _intersection_offset_band_qpath(self, geom, points, edge_value: float):
        """Genera la banda interna del offset heredado para un tramo de interfase."""
        empty = QPainterPath()
        width = self._intersection_offset_width_for_value(geom, edge_value)
        if width <= 0.0 or len(points or []) < 2:
            return empty
        try:
            line = LineString([(float(x), float(y)) for x, y in points])
            if line.is_empty or line.length <= 1e-9:
                return empty
            band = line.buffer(width, cap_style=2, join_style=2).intersection(geom)
            if not band.is_valid:
                band = band.buffer(0)
            if band.is_empty:
                return empty
            return self._shapely_geom_to_qpath(band)
        except Exception:
            return empty

    @staticmethod
    def _intersection_offset_brush(edge_value: float) -> QBrush:
        try:
            v = float(edge_value)
        except Exception:
            v = 0.0
        c = QColor("#dc2626" if v > 0 else "#00e5ff")
        c.setAlpha(92)
        return QBrush(c, Qt.SolidPattern)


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

        # INTERFASES funciona como una capa derivada independiente. Así es
        # posible ocultar todas las capas de factores y conservar solo el mapa
        # de interfases del modelo.
        if not bool(getattr(self, "_interfaces_visible", True)):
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

        self._sync_factor_offset_masks_from_visible_intersections()

        try:
            self.scene.update()
            self.viewport().update()
        except Exception:
            pass


    def _sync_factor_offset_masks_from_visible_intersections(self):
        """Recorta offsets padres únicamente dentro de interfases visibles."""
        masks_by_factor = {}

        for visual in list(getattr(self, "_intersection_visuals", [])):
            try:
                if visual is None or not visual.isVisible():
                    continue
                iid = visual.data(0)
                model = self.intersection_registry.get(iid) if isinstance(iid, str) else None
                if model is None:
                    continue
                scene_path = QPainterPath(visual.path())
                if scene_path.isEmpty():
                    continue
                for fid in list(getattr(model, "parent_ids", []) or []):
                    masks_by_factor.setdefault(int(fid), []).append(scene_path)
            except Exception:
                continue

        for item in list(getattr(self, "shapes", [])):
            try:
                fid = int(item.get_id()) if hasattr(item, "get_id") else None
                masks = masks_by_factor.get(fid, []) if fid is not None else []
                if hasattr(item, "set_internal_offset_exclusion_paths"):
                    item.set_internal_offset_exclusion_paths(masks)
            except Exception:
                continue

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
            self._sync_factor_offset_masks_from_visible_intersections()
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
            self._sync_factor_offset_masks_from_visible_intersections()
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
                    self._intersection_brush_for_model(r.model, r.order)
                )

                # El contorno se dibuja por subtramos derivados de los bordes
                # de los factores padres. Evitamos el pen único por defecto.
                visual_item.setPen(QPen(Qt.NoPen))

                # Interfase por encima del relleno de factores, con alpha suficiente
                # para conservar legibilidad del escenario.
                visual_item.setZValue(20)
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

                # Sin tooltip técnico: la información de la interfase se consulta
                # mediante selección y paneles de MainFrame.


                # ----------------------------------------------------
                # Borde de interfase derivado de los factores padres.
                #
                # Primero reconstruimos anillos con un valor por segmento y
                # hacemos que cada anillo pase por EditablePathItem. De esta
                # forma la interfase usa exactamente el mismo procedimiento de
                # offset interno que un factor (anchos, normales, esquinas y
                # uniones), evitando bandas independientes con remates extraños.
                # ----------------------------------------------------
                boundary_segments = list(
                    getattr(r.model, "boundary_segments", []) or []
                )

                for ring in self._interface_offset_rings(boundary_segments):
                    self._create_interface_offset_proxy(
                        visual_item,
                        ring.get("points", []),
                        ring.get("edge_values", []),
                    )

                # Las líneas exactas se conservan aparte para color y tooltip
                # de procedencia. Ya no generan su propia banda de offset.
                for boundary_data in boundary_segments:
                    try:
                        pts = boundary_data.get("points", [])
                        if len(pts) < 2:
                            continue

                        border_path = QPainterPath(
                            QPointF(float(pts[0][0]), float(pts[0][1]))
                        )
                        for x, y in pts[1:]:
                            border_path.lineTo(QPointF(float(x), float(y)))

                        effective = float(boundary_data.get("effective_value", 0.0))

                        # Línea exacta del límite por encima de la banda.
                        border_item = QGraphicsPathItem(visual_item)
                        border_item.setPath(border_path)
                        border_item.setBrush(QBrush(Qt.NoBrush))
                        border_item.setPen(make_pen_from_edge_value(effective, width=1.8))
                        border_item.setZValue(2)
                        border_item.setAcceptedMouseButtons(Qt.NoButton)
                        border_item.setFlag(QGraphicsPathItem.ItemIsSelectable, False)
                        border_item.setFlag(QGraphicsPathItem.ItemIsFocusable, False)

                        # Sin tooltip técnico. La procedencia completa, los aportes
                        # dominantes y el valor efectivo permanecen disponibles
                        # dentro de boundary_data/modelo para cálculo y trazabilidad.

                    except Exception:
                        continue

                self.scene.addItem(visual_item)
                self._intersection_visuals.append(visual_item)

            except Exception as e:
                print(f"[intersections] No se pudo dibujar una intersección: {e}")

        # ------------------------------------------------------------
        # 10. Aplicar la visibilidad final de INTERFASES y recortar los
        #     offsets padres absorbidos por las interfases visibles.
        # ------------------------------------------------------------
        self._apply_intersection_visual_filters()

        # ------------------------------------------------------------
        # 11. Refrescar vista
        # ------------------------------------------------------------
        try:
            self.scene.update()
            self.viewport().update()
        except Exception:
            pass

    def set_border_inspection_target(self, target_id):
        """Habilita consulta puntual sin alterar las reglas de selección normales."""
        if not getattr(self, "read_only_select", False):
            return
        self._border_inspection_target = str(target_id) if target_id else None
        self._clear_border_inspection_overlay()
        if self._border_inspection_target:
            self.viewport().setCursor(Qt.CrossCursor)
        else:
            self.viewport().unsetCursor()

    def _clear_border_inspection_overlay(self):
        overlay = getattr(self, "_border_inspection_overlay", None)
        self._border_inspection_overlay = None
        if overlay is not None:
            try:
                if overlay.scene() == self.scene:
                    self.scene.removeItem(overlay)
            except (RuntimeError, AttributeError):
                pass

    @staticmethod
    def _distance_sq_point_to_segment(px, py, ax, ay, bx, by):
        dx, dy = bx - ax, by - ay
        den = dx * dx + dy * dy
        if den <= 1e-14:
            return (px - ax) ** 2 + (py - ay) ** 2
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / den))
        return (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2

    def _inspection_segments(self, target_id):
        """Segmentos VISUALES de factor o DERIVADOS de interfase.

        Devuelve entradas de geometría en coordenadas de escena. No reconstruye
        bordes desde colores ni modifica ningún modelo.
        """
        if str(target_id).startswith("I:"):
            inter = self.intersection_registry.get(str(target_id))
            if inter is None:
                return []
            out = []
            for i, seg in enumerate(getattr(inter, "boundary_segments", []) or []):
                pts = seg.get("points", []) if isinstance(seg, dict) else []
                if len(pts) < 2:
                    continue
                out.append({
                    "kind": "interfase",
                    "index": i,
                    "edge_value": float(seg.get("effective_value", 0.0)),
                    "points": list(pts),
                    "sources": list(seg.get("sources", []) or []),
                    "base_segment_index": None,
                })
            return out

        try:
            fid = int(target_id)
        except (ValueError, TypeError):
            return []
        for item in self.shapes:
            try:
                if int(item.get_id()) != fid:
                    continue
                out = []
                for i, seg in enumerate(item.boundary_segments_scene()):
                    out.append({
                        "kind": "factor",
                        "index": int(seg.get("base_segment_index", i)),
                        "base_segment_index": int(seg.get("base_segment_index", i)),
                        "edge_value": float(seg.get("edge_value", 0.0)),
                        "points": [seg["a"], seg["b"]],
                        "sources": [],
                    })
                return out
            except (RuntimeError, AttributeError, TypeError, ValueError, KeyError):
                continue
        return []

    def _inspect_border_at_scene_pos(self, scene_pos, mouse_pos):
        """Consulta el tramo MÁS CERCANO a <= 10 píxeles del clic.

        La distancia se calcula en viewport para que el radio de búsqueda sea
        independiente del zoom. Al inspeccionar NO se seleccionan otros factores.
        """
        target = getattr(self, "_border_inspection_target", None)
        if not target:
            return False
        segments = self._inspection_segments(target)
        px, py = float(mouse_pos.x()), float(mouse_pos.y())
        nearest = None
        nearest_d2 = 10.0 ** 2
        for seg in segments:
            pts = seg.get("points", [])
            for a, b in zip(pts, pts[1:]):
                try:
                    av = self.mapFromScene(QPointF(float(a[0]), float(a[1])))
                    bv = self.mapFromScene(QPointF(float(b[0]), float(b[1])))
                except (TypeError, ValueError, IndexError):
                    continue
                d2 = self._distance_sq_point_to_segment(
                    px, py, float(av.x()), float(av.y()), float(bv.x()), float(bv.y())
                )
                if d2 <= nearest_d2:
                    nearest, nearest_d2 = seg, d2

        self._clear_border_inspection_overlay()
        if nearest is None:
            self.borderSegmentInspected.emit({"hit": False, "target_id": target})
            return True

        # Con Freehand/Chaikin muchos tramos visuales comparten un segmento
        # base. Se resalta y suma su longitud total como UN tramo semántico.
        if nearest["kind"] == "factor":
            group = [seg for seg in segments
                     if seg["base_segment_index"] == nearest["base_segment_index"]]
        else:
            group = [nearest]
        path = QPainterPath()
        total_length = 0.0
        for seg in group:
            pts = seg["points"]
            if len(pts) < 2:
                continue
            path.moveTo(float(pts[0][0]), float(pts[0][1]))
            for a, b in zip(pts, pts[1:]):
                ax, ay = float(a[0]), float(a[1])
                bx, by = float(b[0]), float(b[1])
                total_length += math.hypot(bx - ax, by - ay)
                path.lineTo(bx, by)
        self._draw_border_inspected_path(path)
        self.borderSegmentInspected.emit({
            "hit": True,
            "target_id": target,
            "kind": nearest["kind"],
            "index": int(nearest["index"]),
            "edge_value": float(nearest["edge_value"]),
            "length": float(total_length),
            "sources": nearest.get("sources", []),
        })
        return True

    def _draw_border_inspected_path(self, path):
        if path is None or path.isEmpty():
            return
        overlay = QGraphicsPathItem(path)
        overlay.setZValue(30000)
        overlay.setAcceptedMouseButtons(Qt.NoButton)
        overlay.setFlag(QGraphicsPathItem.ItemIsSelectable, False)
        overlay.setBrush(QBrush(Qt.NoBrush))
        dark = QPen(QColor(7, 18, 34), 11.0)
        dark.setCosmetic(True)
        dark.setCapStyle(Qt.RoundCap)
        dark.setJoinStyle(Qt.RoundJoin)
        overlay.setPen(dark)
        accent = QGraphicsPathItem(path, overlay)
        accent.setZValue(1.0)
        accent.setAcceptedMouseButtons(Qt.NoButton)
        accent.setBrush(QBrush(Qt.NoBrush))
        pen = QPen(QColor(232, 121, 249), 5.0)
        pen.setCosmetic(True)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        accent.setPen(pen)
        self.scene.addItem(overlay)
        self._border_inspection_overlay = overlay

    def _clear_selection_overlay(self):
        self._clear_border_inspection_overlay()
        if self._selection_overlay is not None:
            try:
                if self._selection_overlay.scene() == self.scene:
                    self.scene.removeItem(self._selection_overlay)
            except Exception:
                pass
            self._selection_overlay = None

    def _make_readonly_selection_overlay(self, path: QPainterPath, *, intersection: bool):
        """Crea un resaltado de alto contraste sin cambiar los bordes reales.

        Una sola referencia al item raiz facilita limpiar todas las capas.
        El contorno exterior oscuro contrasta con fondos claros y fotografias;
        el interior amarillo es continuo para factores y discontinuo para
        interfases. Los dos QPen son cosmeticos: grosor fijo al hacer zoom.
        """
        if path is None or path.isEmpty():
            return None

        # La capa base dibuja el halo oscuro y UNICAMENTE un relleno suave.
        overlay = QGraphicsPathItem(path)
        overlay.setZValue(20000 if intersection else 10000)
        overlay.setAcceptedMouseButtons(Qt.NoButton)
        overlay.setFlag(QGraphicsPathItem.ItemIsSelectable, False)
        overlay.setFlag(QGraphicsPathItem.ItemIsFocusable, False)

        dark_pen = QPen(QColor(7, 18, 34, 240), 9.0)
        dark_pen.setCosmetic(True)
        dark_pen.setCapStyle(Qt.RoundCap)
        dark_pen.setJoinStyle(Qt.RoundJoin)
        overlay.setPen(dark_pen)

        # Alpha 18/255 (~7 %): no tapa la ortofoto ni la escala NIA.
        overlay.setBrush(QBrush(QColor(255, 214, 10, 18), Qt.SolidPattern))

        # Segunda pasada, vinculada al item raiz: se elimina en una sola accion.
        accent = QGraphicsPathItem(path, overlay)
        accent.setZValue(1.0)
        accent.setAcceptedMouseButtons(Qt.NoButton)
        accent.setFlag(QGraphicsPathItem.ItemIsSelectable, False)
        accent.setFlag(QGraphicsPathItem.ItemIsFocusable, False)
        accent.setBrush(QBrush(Qt.NoBrush))
        accent_pen = QPen(QColor(255, 214, 10, 255), 3.5)
        accent_pen.setCosmetic(True)
        accent_pen.setCapStyle(Qt.RoundCap)
        accent_pen.setJoinStyle(Qt.RoundJoin)
        if intersection:
            accent_pen.setStyle(Qt.DashLine)
        else:
            accent_pen.setStyle(Qt.SolidLine)
        accent.setPen(accent_pen)

        self.scene.addItem(overlay)
        return overlay

    def _highlight_shape_readonly(self, item: EditablePathItem):
        """Resalta un factor sin modificar los valores ni colores de su borde."""
        self._clear_selection_overlay()
        if item is None:
            return

        try:
            # Convierte geometria local a coordenadas globales de escena.
            scene_path = item.mapToScene(item.path())
        except Exception:
            return

        self._selection_overlay = self._make_readonly_selection_overlay(
            scene_path, intersection=False
        )

    def _clear_intersection_overlay(self):
        self._clear_border_inspection_overlay()
        if self._intersection_overlay is not None:
            try:
                if self._intersection_overlay.scene() == self.scene:
                    self.scene.removeItem(self._intersection_overlay)
            except Exception:
                pass
            self._intersection_overlay = None

    def _highlight_intersection(self, it: QGraphicsPathItem):
        """Resalta la interfase con doble contorno DISCONTINUO y relleno tenue."""
        self._clear_intersection_overlay()
        self._clear_selection_overlay()
        if it is None:
            return

        try:
            scene_path = it.mapToScene(it.path())
        except Exception:
            return

        self._intersection_overlay = self._make_readonly_selection_overlay(
            scene_path, intersection=True
        )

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

    def _workspace_padding_for_rect(self, rect: QRectF):
        """Calcula un margen proporcional al plano, con un mínimo práctico."""
        try:
            width = max(1.0, float(rect.width()))
            height = max(1.0, float(rect.height()))
        except Exception:
            width = height = 1.0

        ratio = float(getattr(self, "_workspace_margin_ratio", 0.15))
        minimum = float(getattr(self, "_workspace_min_margin", 140.0))
        return max(minimum, width * ratio), max(minimum, height * ratio)

    def _refresh_workspace_scene_rect(self, reset: bool = False):
        """Mantiene un área de trabajo mayor que la imagen y la amplía al crecer el proyecto.

        El plano base conserva su tamaño y posición originales. Solo se amplía
        el sceneRect de Qt para que las barras de desplazamiento permitan
        explorar un margen alrededor de la imagen y las figuras trasladadas.
        """
        content_rect = QRectF()

        background = getattr(self, "_background_item", None)
        try:
            if background is not None and background.scene() == self.scene:
                content_rect = background.mapRectToScene(background.boundingRect()).boundingRect()
        except Exception:
            pass

        for shape in list(getattr(self, "shapes", []) or []):
            try:
                if shape is None or shape.scene() != self.scene:
                    continue
                rect = shape.sceneBoundingRect()
                if rect.isValid() and not rect.isEmpty():
                    content_rect = rect if content_rect.isEmpty() else content_rect.united(rect)
            except Exception:
                continue

        if content_rect.isEmpty():
            try:
                content_rect = QRectF(self.scene.sceneRect())
            except Exception:
                return

        pad_x, pad_y = self._workspace_padding_for_rect(content_rect)
        target = content_rect.adjusted(-pad_x, -pad_y, pad_x, pad_y)

        if not reset:
            try:
                current = self.scene.sceneRect()
                if current.isValid() and not current.isEmpty():
                    target = target.united(current)
            except Exception:
                pass

        try:
            self.scene.setSceneRect(target)
        except Exception:
            pass

    def _ucs_move_cursor(self):
        """Cursor tipo UCS (ejes X/Y) para indicar el movimiento de una figura."""
        cached = getattr(self, "_ucs_move_cursor_cache", None)
        if cached is not None:
            return cached

        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing, True)

        # Sombra oscura para que el cursor conserve contraste sobre cualquier plano.
        shadow = QPen(QColor("#07111f"), 4.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(shadow)
        painter.drawLine(14, 18, 28, 18)  # X
        painter.drawLine(14, 18, 14, 3)   # Y
        painter.drawLine(23, 13, 28, 18)
        painter.drawLine(23, 23, 28, 18)
        painter.drawLine(9, 8, 14, 3)
        painter.drawLine(19, 8, 14, 3)

        # Ejes de color estilo UCS: X rojo, Y verde.
        painter.setPen(QPen(QColor("#ef4444"), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawLine(14, 18, 27, 18)
        painter.drawLine(22, 14, 27, 18)
        painter.drawLine(22, 22, 27, 18)

        painter.setPen(QPen(QColor("#22c55e"), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawLine(14, 18, 14, 4)
        painter.drawLine(10, 9, 14, 4)
        painter.drawLine(18, 9, 14, 4)

        painter.setPen(QPen(QColor("#ffffff"), 1.4))
        painter.setBrush(QColor("#0f172a"))
        painter.drawEllipse(QPointF(14, 18), 2.4, 2.4)
        painter.end()

        self._ucs_move_cursor_cache = QCursor(pixmap, 14, 18)
        return self._ucs_move_cursor_cache

    @staticmethod
    def _point_inside_factor(item, scene_pos: QPointF) -> bool:
        """Indica si el punto cae dentro del área cerrada de un factor."""
        try:
            if not bool(getattr(item, "_closed", False)):
                return False
            local_pos = item.mapFromScene(scene_pos)
            return bool(item.path().contains(local_pos))
        except Exception:
            return False

    def _factor_candidates_at_scene_pos(self, scene_pos: QPointF, scene_items=None):
        """Combina los items bajo el cursor con factores cuyo interior contiene el punto."""
        candidates = self._factor_candidates_from_scene_items(
            scene_items if scene_items is not None else self.scene.items(scene_pos)
        )
        seen = {id(item) for item in candidates}

        for item in list(getattr(self, "shapes", []) or []):
            try:
                if item is None or item in candidates or not item.isVisible():
                    continue
                if item.scene() != self.scene:
                    continue
                if self._point_inside_factor(item, scene_pos):
                    candidates.append(item)
                    seen.add(id(item))
            except Exception:
                continue

        # Mantener el orden visual: el factor de mayor Z aparece primero.
        try:
            candidates.sort(key=lambda item: float(item.zValue()), reverse=True)
        except Exception:
            pass
        return candidates

    def _begin_shape_drag(self, item, scene_pos: QPointF):
        """Inicia el arrastre de una figura completa desde su interior."""
        if item is None or self.read_only_select or not self.enable_drawing:
            return False

        self.begin_undo_transaction("Mover figura", MoveShapeCommand)
        try:
            self._intersection_timer.stop()
        except Exception:
            pass
        self._dragging_shape = item
        self._drag_shape_start_scene = QPointF(scene_pos)
        self._drag_shape_start_pos = QPointF(item.pos())
        self._drag_shape_moved = False

        # Evitar que las interfases derivadas queden visualmente fijas mientras
        # se desplaza uno de sus factores padres. Se recalculan al soltar.
        self._drag_intersection_visibility = []
        for visual in list(getattr(self, "_intersection_visuals", []) or []):
            try:
                was_visible = bool(visual.isVisible())
                self._drag_intersection_visibility.append((visual, was_visible))
                if was_visible:
                    visual.setVisible(False)
            except Exception:
                pass

        self.setCursor(self._ucs_move_cursor())
        return True

    def _finish_shape_drag(self):
        """Finaliza el movimiento, registra Undo y actualiza interfases/área de trabajo."""
        item = self._dragging_shape
        moved = bool(self._drag_shape_moved)

        self._dragging_shape = None
        self._drag_shape_start_scene = None
        self._drag_shape_start_pos = None
        self._drag_shape_moved = False
        self.setCursor(Qt.ArrowCursor)

        if moved:
            self._refresh_workspace_scene_rect(reset=False)
            self.commit_undo_transaction("Mover figura", MoveShapeCommand)
            self.show_intersections()
        else:
            # Un clic sin desplazamiento no debe dejar interfases ocultas.
            for visual, was_visible in (self._drag_intersection_visibility or []):
                try:
                    if visual.scene() == self.scene:
                        visual.setVisible(was_visible)
                except Exception:
                    pass
            self.cancel_undo_transaction()
            self.scene.update()
            self.viewport().update()

        self._drag_intersection_visibility = None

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

        # La imagen sigue ocupando su tamaño real, pero el área navegable
        # incorpora un margen alrededor para permitir pan más allá del borde.
        self._refresh_workspace_scene_rect(reset=True)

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
            self._refresh_workspace_scene_rect(reset=False)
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
        - Rojo -> valor de borde positivo
        - Azul -> valor de borde negativo
        - Cian (o Negro en proyectos antiguos) -> valor de borde 0

        Si el usuario quiere un valor específico, debe usar set_edge_value().
        """
        color_text = str(color).strip().lower()

        if color_text in ("red", "rojo"):
            self.set_edge_value(1.0)
        elif color_text in ("blue", "azul"):
            self.set_edge_value(-1.0)
        else:
            self.set_edge_value(0.0)

    def set_edge_value_provider(self, provider):
        """Registra una función que devuelve el valor de borde visible en la UI."""
        self._edge_value_provider = provider if callable(provider) else None

    def _active_edge_value(self) -> float:
        """
        Obtiene el valor de borde vigente para iniciar una operación de dibujo.
        Prioriza el panel de DrawingFrame si está disponible y usa el estado
        interno como fallback.
        """
        provider = getattr(self, "_edge_value_provider", None)
        if callable(provider):
            try:
                value = provider()
                if value is not None:
                    return float(value)
            except Exception:
                pass

        try:
            return float(getattr(self, "edge_value", 0.0))
        except Exception:
            return 0.0

    def set_edge_value(self, edge):
        """
        Define el valor de borde activo.

        Este valor se usará para el próximo tramo dibujado.
        El color se deriva automáticamente:
        - valor > 0 -> rojo
        - valor = 0 -> cian
        - valor < 0 -> azul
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
        self.color = "Red" if self.edge_value > 0 else ("Blue" if self.edge_value < 0 else "Cian")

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

        # Arrastre de figura completa desde cualquier punto interior.
        if self._dragging_shape is not None and (event.buttons() & Qt.LeftButton):
            try:
                delta_scene = scene_pos - self._drag_shape_start_scene
                parent = self._dragging_shape.parentItem()
                if parent is not None:
                    start_parent = parent.mapFromScene(self._drag_shape_start_scene)
                    current_parent = parent.mapFromScene(scene_pos)
                    delta = current_parent - start_parent
                else:
                    delta = delta_scene

                new_pos = self._drag_shape_start_pos + delta
                self._dragging_shape.setPos(new_pos)
                self._drag_shape_moved = (
                    abs(delta.x()) > 0.01 or abs(delta.y()) > 0.01
                )
                self.scene.update()
                event.accept()
                return
            except Exception as exc:
                print(f"[move factor] Error durante el arrastre: {exc}")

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

    def _intersection_visual_from_item(self, item):
        """
        Resuelve el QGraphicsPathItem raíz de una interfase a partir de cualquier
        item visual perteneciente a ella (relleno, línea de borde, proxy de
        offset, banda interna, etc.).
        """
        current = item
        visuals = getattr(self, "_intersection_visuals", [])

        while current is not None:
            try:
                if current in visuals:
                    return current
            except Exception:
                pass

            try:
                current = current.parentItem()
            except Exception:
                break

        return None

    def _intersection_visual_rank(self, visual):
        """
        Prioridad de selección de interfases solapadas.

        1) mayor orden (3x antes que 2x);
        2) a igual orden, menor área = región más específica;
        3) a igualdad, mayor Z.
        """
        order = 0
        area = float("inf")
        z = 0.0

        try:
            iid = visual.data(0)
            model = self.intersection_registry.get(iid) if iid else None
            if model is not None:
                order = int(getattr(model, "order", 0) or 0)
                area = float(getattr(model, "area", float("inf")) or float("inf"))
        except Exception:
            pass

        try:
            z = float(visual.zValue())
        except Exception:
            pass

        # max() elegirá mayor orden, luego menor área, luego mayor Z.
        return (order, -area, z)

    def _intersection_visual_candidates_at_scene_pos(self, scene_pos):
        """Devuelve todas las interfases visibles que contienen scene_pos."""
        candidates = []
        seen = set()

        def add_candidate(visual):
            if visual is None:
                return
            try:
                if not visual.isVisible():
                    return
            except Exception:
                return

            key = id(visual)
            if key in seen:
                return
            seen.add(key)
            candidates.append(visual)

        # Items/hijos directamente bajo el cursor.
        try:
            for item in self.scene.items(scene_pos):
                add_candidate(self._intersection_visual_from_item(item))
        except Exception:
            pass

        # Respaldo geométrico: importante para proxies transparentes al mouse y
        # para regiones de orden alto completamente contenidas en otras.
        for visual in list(getattr(self, "_intersection_visuals", [])):
            try:
                if visual is None or not visual.isVisible():
                    continue
                local_pos = visual.mapFromScene(scene_pos)
                if visual.path().contains(local_pos):
                    add_candidate(visual)
            except Exception:
                continue

        return candidates

    def _intersection_visual_at_scene_pos(self, scene_pos):
        """
        Devuelve la interfase más específica bajo scene_pos. Si conviven una
        interfase 2x y una 3x, siempre gana la de mayor orden.
        """
        candidates = self._intersection_visual_candidates_at_scene_pos(scene_pos)
        if not candidates:
            return None

        try:
            return max(candidates, key=self._intersection_visual_rank)
        except Exception:
            return candidates[0]

    def _select_intersection_visual(self, inter):
        """Selecciona una interfase visual y emite sus datos al panel."""
        if inter is None:
            return False

        self._clear_selection_overlay()
        self._highlight_intersection(inter)

        iid = inter.data(0)
        if not isinstance(iid, str) or not iid.startswith("I:"):
            return False

        model = self.intersection_registry.get(iid)
        if model is None:
            return False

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
        return True

    def mouseDoubleClickEvent(self, event):
        """
        En MainFrame la selección ya se resuelve con un solo clic. Consumimos
        el doble clic sobre una interfase para evitar que Qt cambie la selección
        o dispare comportamientos secundarios.
        """
        if not self.read_only_select or self.draw_mode != "Select" or event.button() != Qt.LeftButton:
            return super().mouseDoubleClickEvent(event)

        scene_pos = self.mapToScene(event.pos())
        inter = self._intersection_visual_at_scene_pos(scene_pos)

        if inter is not None:
            self._select_intersection_visual(inter)
            event.accept()
            return

        event.accept()
        return


    def keyPressEvent(self, event):
        if (event.key() == Qt.Key_Escape
                and getattr(self, "_border_inspection_target", None)):
            parent = self.parent()
            btn = getattr(parent, "btn_inspeccionar_borde", None)
            if btn is not None:
                btn.setChecked(False)
            else:
                self.set_border_inspection_target(None)
            event.accept()
            return
        return super().keyPressEvent(event)

    def mousePressEvent(self, event):
        # Modo temporal "Pegar en un punto": el siguiente clic izquierdo
        # fija el centro de la copia. Clic derecho cancela.
        if getattr(self, "_paste_point_mode", False):
            if event.button() == Qt.RightButton:
                self._ignore_next_context_menu = True
                self.cancel_paste_at_point()
                event.accept()
                return

            if event.button() == Qt.LeftButton:
                scene_pos = self.mapToScene(event.pos())
                self._paste_point_mode = False
                self.setCursor(Qt.ArrowCursor)

                pasted = self.paste_copied_factor(target_scene_pos=scene_pos)

                try:
                    win = self.window()
                    if hasattr(win, "statusBar"):
                        if pasted is not None:
                            win.statusBar().showMessage(
                                "Factor pegado en la posición elegida.", 3000
                            )
                        else:
                            win.statusBar().showMessage(
                                "Pegado cancelado.", 2500
                            )
                except Exception:
                    pass

                event.accept()
                return

        # La consulta de bordes tiene prioridad sobre el modo Pan temporal:
        # el clic no debe desplazar el escenario ni cambiar la seleccion.
        if (self.read_only_select and event.button() == Qt.LeftButton
                and getattr(self, "_border_inspection_target", None)):
            scene_pos = self.mapToScene(event.pos())
            if self._inspect_border_at_scene_pos(scene_pos, event.pos()):
                event.accept()
                return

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
                candidates = self._factor_candidates_from_scene_items(items)

                # En MainFrame una interfase tiene prioridad en el clic izquierdo:
                # la consulta debe ser inmediata y no depender de un timeout ni
                # de un doble clic. Alt+clic fuerza la selección de factores.
                force_factor_selection = bool(event.modifiers() & Qt.AltModifier)

                if not force_factor_selection:
                    inter = self._intersection_visual_at_scene_pos(scene_pos)
                    if inter is not None:
                        self._select_intersection_visual(inter)
                        event.accept()
                        return

                # Fuera de interfases (o con Alt presionado) se mantiene la
                # selección de factores. Si hay varios, el menú abre de inmediato.
                clicked_shape, selection_cancelled, _used_menu = self._resolve_factor_candidate(
                    candidates,
                    event=event,
                )

                if selection_cancelled:
                    event.accept()
                    return

                self._unhighlight_intersection()
                self._apply_readonly_factor_selection(clicked_shape)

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

            current_selected = getattr(self, "_selected_shape", None)

            # 2) Si el usuario pulsa uno de los segmentos de la figura seleccionada,
            #    conservar el comportamiento existente. Además, este orden preserva
            #    el doble clic sobre un segmento para insertar un nuevo vértice.
            #
            # 3) Si pulsa dentro del área de la figura seleccionada (sin tocar un
            #    handle/segmento), iniciar el movimiento completo.
            #    Para elegir otro factor superpuesto, primero se deselecciona con
            #    un clic en vacío y luego se usa el menú de desambiguación.
            if current_selected is not None:
                for it in items:
                    if not isinstance(it, SegmentItem):
                        continue

                    editable = self._editable_from_clicked_item(it)

                    if editable is current_selected and editable in self.shapes:
                        self.editable_item = editable

                        try:
                            editable.setEditable(True)
                        except Exception:
                            pass

                        self.begin_undo_transaction("Mover figura", MoveShapeCommand)
                        return super().mousePressEvent(event)

            if (
                current_selected is not None
                and current_selected in self.shapes
                and current_selected.isVisible()
                and self._point_inside_factor(current_selected, scene_pos)
            ):
                self.editable_item = current_selected
                try:
                    current_selected.setEditable(True)
                except Exception:
                    pass
                self._begin_shape_drag(current_selected, scene_pos)
                event.accept()
                return

            # 4) Si tocó una o más figuras/segmentos y no estamos manipulando
            #    directamente la figura ya seleccionada, resolver la selección.
            candidates = self._factor_candidates_at_scene_pos(scene_pos, items)
            editable, selection_cancelled, used_menu = self._resolve_factor_candidate(
                candidates,
                event
            )

            # Cerrar el menú sin elegir no debe borrar la selección previa.
            if selection_cancelled:
                event.accept()
                return

            if editable is not None:
                if self._selected_shape is not None and self._selected_shape is not editable:
                    self._selected_shape.setEditable(False)

                self._selected_shape = editable
                self.selectedShapeChanged.emit(editable)
                self.editable_item = editable
                editable.setEditable(True)

                # Cuando hubo desambiguación, este primer clic se usa únicamente
                # para elegir el factor. No se lo mueve accidentalmente al cerrar
                # el menú. Un clic/arrastre posterior conserva el comportamiento
                # normal de edición.
                if used_menu:
                    event.accept()
                    return

                clicked_its_segment = any(
                    isinstance(it, SegmentItem)
                    and self._editable_from_clicked_item(it) is editable
                    for it in items
                )
                if self._point_inside_factor(editable, scene_pos) and not clicked_its_segment:
                    self._begin_shape_drag(editable, scene_pos)
                    event.accept()
                    return

                self.begin_undo_transaction("Mover o editar figura", MoveShapeCommand)
                return super().mousePressEvent(event)

            # 4) Recién acá, si no tocó ni handle ni figura, es click vacío.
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

            # Tomar siempre el valor actual visible en el panel como fuente
            # de verdad al comenzar una nueva figura. Esto evita que una figura
            # posterior reutilice un estado interno obsoleto.
            current_edge = self._active_edge_value()
            self.set_edge_value(current_edge)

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

        if self._dragging_shape is not None and event.button() == Qt.LeftButton:
            self._finish_shape_drag()
            event.accept()
            return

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
                    self._refresh_workspace_scene_rect(reset=False)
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
            self._refresh_workspace_scene_rect(reset=False)

        # --- Recalcular intersecciones (incluye mover handles) ---
        # Si moviste handles o moviste figuras, esto mantiene todo consistente
        self.show_intersections()


    def keyPressEvent(self, event):
        if getattr(self, "_paste_point_mode", False) and event.key() == Qt.Key_Escape:
            self.cancel_paste_at_point()
            event.accept()
            return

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
                    self._refresh_workspace_scene_rect(reset=False)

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

    def _factor_candidates_from_scene_items(self, items):
        """
        Devuelve, sin duplicados, los factores reales presentes bajo el cursor.

        Un mismo factor puede aparecer varias veces en ``scene.items()`` porque
        Qt también devuelve sus handles o segmentos hijos. Para la selección
        desambiguada solo interesa el ``EditablePathItem`` padre.
        """
        candidates = []
        seen = set()

        for it in items or []:
            try:
                if it in getattr(self, "_intersection_visuals", []):
                    continue
            except Exception:
                pass

            editable = self._editable_from_clicked_item(it)

            if editable is None or editable not in self.shapes:
                continue

            key = id(editable)
            if key in seen:
                continue

            seen.add(key)
            candidates.append(editable)

        return candidates

    def _factor_candidate_label(self, item) -> str:
        """Etiqueta legible del selector: ID · componente · nombre."""
        factor_id = None
        component = "Sin componente"
        name = "Sin nombre"

        try:
            factor_id = item.get_id() if hasattr(item, "get_id") else None
        except Exception:
            factor_id = None

        model = None
        try:
            if factor_id is not None:
                model = self.factor_registry.get(int(factor_id))
        except Exception:
            model = None

        if model is not None:
            component = str(getattr(model, "componente", "") or "Sin componente").strip()
            name = str(getattr(model, "nombre", "") or "Sin nombre").strip()
        elif hasattr(item, "get_properties"):
            try:
                props = item.get_properties() or {}
                component = str(props.get("componente", "") or "Sin componente").strip()
                name = str(props.get("nombre_factor", props.get("nombre", "")) or "Sin nombre").strip()
            except Exception:
                pass

        # Evitar que un nombre muy largo haga inmanejable el menú.
        if len(name) > 60:
            name = name[:57] + "..."

        fid_text = str(factor_id) if factor_id is not None else "—"
        return f"ID {fid_text} · {component} · {name}"

    def _exec_menu_immediate(self, menu, global_pos):
        """Muestra un QMenu sin las animaciones de fade/slide de Qt.

        En Windows, QMenu puede respetar los efectos UI_FadeMenu y
        UI_AnimateMenu del estilo del sistema. Durante ese fade la ventana ya
        existe pero todavía se compone con opacidad parcial, lo que produce la
        sensacion de demora al intentar elegir una accion. Deshabilitamos esos
        efectos solo mientras este menu esta abierto y restauramos la
        configuracion anterior al cerrarlo.
        """
        previous = []

        for attr_name in ("UI_AnimateMenu", "UI_FadeMenu"):
            effect = getattr(Qt, attr_name, None)
            if effect is None:
                continue

            try:
                was_enabled = QApplication.isEffectEnabled(effect)
                previous.append((effect, bool(was_enabled)))
                QApplication.setEffectEnabled(effect, False)
            except Exception:
                pass

        try:
            # Evita una primera composicion incompleta del popup.
            try:
                menu.ensurePolished()
                menu.adjustSize()
                menu.setWindowOpacity(1.0)
            except Exception:
                pass

            return menu.exec_(global_pos)
        finally:
            for effect, was_enabled in previous:
                try:
                    QApplication.setEffectEnabled(effect, was_enabled)
                except Exception:
                    pass


    def _resolve_factor_candidate(self, candidates, event=None, global_pos=None):
        """
        Resuelve la selección cuando varias figuras ocupan el mismo punto.

        Retorna ``(item, cancelled, used_menu)``:
        - 0 candidatos -> (None, False, False)
        - 1 candidato  -> selección directa
        - 2+ candidatos -> menú contextual de desambiguación
        """
        candidates = list(candidates or [])

        if not candidates:
            return None, False, False

        if len(candidates) == 1:
            return candidates[0], False, False

        menu = QMenu(self)
        menu.setTitle("Seleccionar factor")

        header = menu.addAction("Seleccionar factor")
        header.setEnabled(False)
        menu.addSeparator()

        action_to_item = {}

        for item in candidates:
            action = menu.addAction(self._factor_candidate_label(item))
            action_to_item[action] = item

            # Marcar visualmente el factor actualmente seleccionado.
            if item is getattr(self, "_selected_shape", None):
                action.setCheckable(True)
                action.setChecked(True)

        if global_pos is None:
            try:
                global_pos = event.globalPos()
            except Exception:
                try:
                    global_pos = self.viewport().mapToGlobal(event.pos())
                except Exception:
                    global_pos = self.viewport().mapToGlobal(self.viewport().rect().center())

        chosen_action = self._exec_menu_immediate(menu, global_pos)

        if chosen_action is None:
            return None, True, True

        chosen_item = action_to_item.get(chosen_action)
        if chosen_item is None:
            return None, True, True

        return chosen_item, False, True

    def _apply_readonly_factor_selection(self, clicked_shape):
        """Aplica en MainFrame una seleccion de factor ya resuelta."""
        self._clear_selection_overlay()

        if clicked_shape is not None:
            try:
                clicked_shape.setEditable(False)
            except Exception:
                pass

            self._selected_shape = clicked_shape
            self.selectedShapeChanged.emit(clicked_shape)
            self._highlight_shape_readonly(clicked_shape)

            data_out = {"tipo": "figura"}

            try:
                factor_id = clicked_shape.get_id() if hasattr(clicked_shape, "get_id") else None
                data_out["id"] = factor_id

                model = self.factor_registry.get(int(factor_id)) if (factor_id is not None and hasattr(self, "factor_registry")) else None

                if model is not None:
                    data_out.update({
                        "tipo_factor": model.tipo_factor,
                        "componente": model.componente,
                        "nombre_factor": model.nombre,
                        "tipo_rol": model.tipo_rol,
                        "tipo_permeabilidad": model.permeabilidad,
                        "evaluacion_social": model.evaluacion_social,
                        "masa_critica": float(model.prev_props.get("masa_critica", 0.0)),
                        "diversidad": float(model.prev_props.get("diversidad", 0.0)),
                        "orden": float(model.prev_props.get("orden", 0.0)),
                        "entropia": float(model.prev_props.get("entropia", 0.0)),
                        "calidad": float(model.prev_props.get("calidad", 0.0)),
                        "coef_crecimiento": float(model.coef_crecimiento),
                        "coef_mantenimiento": float(model.coef_mantenimiento),
                    })
                elif hasattr(clicked_shape, "get_properties"):
                    data_out.update(clicked_shape.get_properties())

            except Exception:
                if hasattr(clicked_shape, "get_properties"):
                    try:
                        data_out.update(clicked_shape.get_properties())
                    except Exception:
                        pass

            self.shapeSelected.emit(data_out)
            return

        self._selected_shape = None
        self.selectedShapeChanged.emit(None)
        self.shapeSelected.emit({})

    def _notify_context_copy(self, info):
        """Actualiza la UI principal luego de copiar desde el menú contextual."""
        if not info:
            return

        try:
            win = self.window()
            if hasattr(win, "_update_copy_paste_actions"):
                win._update_copy_paste_actions()

            nombre = str(info.get("name", "") or "").strip()
            fid = info.get("source_id", "")
            detail = f"ID {fid}"
            if nombre:
                detail += f" · {nombre}"

            if hasattr(win, "statusBar"):
                win.statusBar().showMessage(
                    f"Factor copiado: {detail}.", 3500
                )
        except Exception:
            pass

    def _notify_context_paste(self, pasted, at_point=False):
        """Actualiza la UI principal luego de pegar desde menú contextual."""
        if pasted is None:
            return

        try:
            win = self.window()
            if hasattr(win, "_update_copy_paste_actions"):
                win._update_copy_paste_actions()
            if hasattr(win, "statusBar"):
                msg = (
                    "Factor pegado en el punto elegido. Se creó un nuevo ID."
                    if at_point
                    else "Factor pegado en el mismo lugar. Se creó un nuevo ID."
                )
                win.statusBar().showMessage(msg, 3500)
        except Exception:
            pass

    def contextMenuEvent(self, event):
        """
        Menú contextual de edición de factores.

        - Sobre una figura: permite copiarla directamente, sin exigir una
          selección previa. Si hay varias figuras superpuestas, el submenú
          identifica cada factor mediante ID, componente y nombre.
        - Sobre el lienzo: si existe una copia en memoria, permite pegarla en el
          mismo lugar del original o directamente en el punto del clic derecho.
        """
        if getattr(self, "_ignore_next_context_menu", False):
            self._ignore_next_context_menu = False
            event.accept()
            return

        try:
            scene_pos = self.mapToScene(event.pos())
            items = self.scene.items(scene_pos)
            candidates = self._factor_candidates_from_scene_items(items)
        except Exception:
            candidates = []
            scene_pos = self.mapToScene(event.pos())

        # MainFrame: clic derecho permite consultar directamente los factores
        # que quedan debajo de una interfase. Se usa un menu PLANO, sin
        # submenu, para evitar el retardo nativo de apertura de submenus de Qt
        # y permitir seleccionar el factor con un unico clic adicional.
        if self.read_only_select or not self.enable_drawing:
            if not candidates:
                return super().contextMenuEvent(event)

            menu = QMenu(self)

            header = menu.addAction("Seleccionar factor")
            header.setEnabled(False)
            menu.addSeparator()

            action_to_item = {}

            for item in candidates:
                act = menu.addAction(self._factor_candidate_label(item))
                action_to_item[act] = item

                if item is getattr(self, "_selected_shape", None):
                    act.setCheckable(True)
                    act.setChecked(True)

            chosen = self._exec_menu_immediate(menu, event.globalPos())
            selected = action_to_item.get(chosen)

            if selected is not None:
                self._unhighlight_intersection()
                self._apply_readonly_factor_selection(selected)

            event.accept()
            return

        menu = QMenu(self)

        # ---------------------------------------------------------
        # Clic derecho sobre uno o varios factores: COPIAR
        # ---------------------------------------------------------
        if candidates:
            if len(candidates) == 1:
                item = candidates[0]
                header = menu.addAction(self._factor_candidate_label(item))
                header.setEnabled(False)
                menu.addSeparator()
                act_copy = menu.addAction("Copiar factor")
                chosen = self._exec_menu_immediate(menu, event.globalPos())
                if chosen is act_copy:
                    info = self.copy_factor(item)
                    self._notify_context_copy(info)
                event.accept()
                return

            copy_menu = menu.addMenu("Copiar factor")
            action_to_item = {}
            for item in candidates:
                act = copy_menu.addAction(self._factor_candidate_label(item))
                action_to_item[act] = item

            chosen = self._exec_menu_immediate(menu, event.globalPos())
            item = action_to_item.get(chosen)
            if item is not None:
                info = self.copy_factor(item)
                self._notify_context_copy(info)

            event.accept()
            return

        # ---------------------------------------------------------
        # Clic derecho sobre lienzo: PEGAR
        # ---------------------------------------------------------
        if self.has_factor_copy_buffer():
            paste_menu = menu.addMenu("Pegar factor")
            act_same = paste_menu.addAction("En el mismo lugar")
            act_here = paste_menu.addAction("En este punto")

            chosen = self._exec_menu_immediate(menu, event.globalPos())

            if chosen is act_same:
                pasted = self.paste_copied_factor(target_scene_pos=None)
                self._notify_context_paste(pasted, at_point=False)
            elif chosen is act_here:
                pasted = self.paste_copied_factor(target_scene_pos=scene_pos)
                self._notify_context_paste(pasted, at_point=True)

            event.accept()
            return

        # Sin factor bajo el cursor ni contenido copiado: conservar el
        # comportamiento estándar de Qt.
        return super().contextMenuEvent(event)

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

    # =================================================================
    # Copiar / pegar factores
    # =================================================================

    def has_factor_copy_buffer(self) -> bool:
        """Indica si existe un factor copiado dentro de la sesión actual."""
        return isinstance(getattr(self, "_factor_copy_buffer", None), dict)

    def _factor_item_copy_snapshot(self, item) -> dict:
        """
        Captura toda la información geométrica necesaria para recrear una figura.

        La instantánea es independiente del proyecto serializado: además de los
        puntos conserva posición del item, Freehand, valores de borde y grosores.
        No conserva el ID porque cada pegado debe crear un factor nuevo.
        """
        if item is None or not hasattr(item, "to_dict"):
            return {}

        data = copy.deepcopy(item.to_dict() or {})
        data.pop("id", None)

        # zValue alto puede provenir únicamente de estar seleccionada/editable.
        # No debe propagarse a la copia.
        data.pop("z_value", None)

        try:
            pos = item.pos()
            data["item_pos"] = [float(pos.x()), float(pos.y())]
        except Exception:
            data["item_pos"] = [0.0, 0.0]

        try:
            center = item.mapRectToScene(item.boundingRect()).boundingRect().center()
            data["scene_center"] = [float(center.x()), float(center.y())]
        except Exception:
            data["scene_center"] = None

        try:
            data["initial_edge_value"] = float(
                getattr(item, "_initial_edge_value", 0.0)
            )
        except Exception:
            data["initial_edge_value"] = 0.0

        try:
            hs = item.handles() if hasattr(item, "handles") else []
            handle_pens = []
            edge_values = []

            for h in hs:
                try:
                    pen = h.penToNext()
                    handle_pens.append({
                        "color": pen.color().name(),
                        "width": float(pen.widthF()),
                    })
                except Exception:
                    handle_pens.append({})

                try:
                    edge_values.append(float(h.edgeValueToNext()))
                except Exception:
                    edge_values.append(0.0)

            data["handle_pens"] = handle_pens
            data["edge_values"] = edge_values
        except Exception:
            data["handle_pens"] = []
            data["edge_values"] = []

        return data

    def copy_factor(self, item=None):
        """
        Copia un factor concreto al portapapeles interno del editor.

        Si ``item`` es None utiliza la figura seleccionada. Esto permite reutilizar
        exactamente la misma lógica desde Ctrl+C y desde el menú contextual.
        """
        if item is None:
            item = getattr(self, "_selected_shape", None)

        if item is None or item not in getattr(self, "shapes", []):
            return None

        model = self.get_factor_model_for_item(item)
        if model is None:
            return None

        geometry = self._factor_item_copy_snapshot(item)
        factor_data = copy.deepcopy(self.factor_model_to_dialog_data(model))

        if not geometry or not factor_data:
            return None

        # El ID de origen es solo informativo. El pegado nunca lo reutiliza.
        source_id = int(getattr(model, "factor_id", item.get_id()))
        factor_data.pop("factor_id", None)

        self._factor_copy_buffer = {
            "source_id": source_id,
            "geometry": geometry,
            "factor_data": factor_data,
        }

        try:
            self.copyBufferChanged.emit()
        except Exception:
            pass

        return {
            "source_id": source_id,
            "name": str(getattr(model, "nombre", "") or ""),
            "component": str(getattr(model, "componente", "") or ""),
        }

    def copy_selected_factor(self):
        """Copia la figura actualmente seleccionada."""
        return self.copy_factor(getattr(self, "_selected_shape", None))

    def _build_item_from_copy_snapshot(self, snapshot: dict, new_id: int, target_scene_pos=None):
        """Reconstruye un EditablePathItem a partir del portapapeles interno."""
        if not isinstance(snapshot, dict):
            return None

        points = snapshot.get("points", []) or []
        if len(points) < 2:
            return None

        try:
            qpoints = [QPointF(float(p[0]), float(p[1])) for p in points]
        except Exception:
            return None

        try:
            base_color = QColor(snapshot.get("pen_color", "#000000"))
        except Exception:
            base_color = QColor("#000000")

        try:
            base_width = float(snapshot.get("pen_width", 2.0))
        except Exception:
            base_width = 2.0

        base_pen = QPen(base_color, base_width)
        shape_type = str(snapshot.get("shape_type", "Freehand"))

        try:
            initial_edge = float(snapshot.get("initial_edge_value", 0.0))
        except Exception:
            initial_edge = 0.0

        try:
            new_item = EditablePathItem(
                base_pen,
                qpoints[0],
                shape_type,
                shape_id=int(new_id),
                edge_value_to_next=initial_edge,
            )
        except Exception:
            return None

        # Freehand: restaurar parámetros antes de reconstruir la geometría.
        freehand_data = snapshot.get("freehand", {}) or {}
        if shape_type == "Freehand":
            try:
                new_item.min_step = float(freehand_data.get("min_step", 2.0))
                new_item.rdp_eps = float(freehand_data.get("rdp_eps", 3.0))
                new_item.chaikin = int(freehand_data.get("chaikin", 0))
                new_item._manual_edit_applied = bool(
                    freehand_data.get("manual_edit_applied", False)
                )
            except Exception:
                pass

        source_indices = (
            freehand_data.get("base_source_indices", None)
            if shape_type == "Freehand"
            else None
        )

        try:
            new_item.rebuild_from_points(
                qpoints,
                base_pen,
                update_raw=False if shape_type == "Freehand" else True,
                source_indices=source_indices,
            )
        except Exception:
            return None

        if shape_type == "Freehand":
            try:
                raw_original = [
                    QPointF(float(p[0]), float(p[1]))
                    for p in (freehand_data.get("raw_original_points", []) or [])
                ]
                raw_working = [
                    QPointF(float(p[0]), float(p[1]))
                    for p in (freehand_data.get("raw_working_points", []) or [])
                ]

                new_item._raw_original_points = (
                    raw_original or [QPointF(p) for p in qpoints]
                )
                new_item._raw_working_points = (
                    raw_working or [QPointF(p) for p in qpoints]
                )

                if source_indices:
                    new_item._base_source_indices = [int(i) for i in source_indices]
                else:
                    new_item._base_source_indices = list(range(len(qpoints)))
            except Exception:
                new_item._raw_original_points = [QPointF(p) for p in qpoints]
                new_item._raw_working_points = [QPointF(p) for p in qpoints]
                new_item._base_source_indices = list(range(len(qpoints)))

        try:
            if bool(snapshot.get("closed", False)):
                new_item.close(base_pen)
        except Exception:
            pass

        # Restaurar posición global original antes de una posible traslación.
        try:
            pos = snapshot.get("item_pos", [0.0, 0.0]) or [0.0, 0.0]
            new_item.setPos(QPointF(float(pos[0]), float(pos[1])))
        except Exception:
            new_item.setPos(QPointF(0.0, 0.0))

        # Restaurar ancho de tramos y luego el valor semántico del borde.
        try:
            hs = new_item.handles() if hasattr(new_item, "handles") else []
            handle_pens = snapshot.get("handle_pens", []) or []
            edge_values = snapshot.get("edge_values", []) or []

            for i, h in enumerate(hs):
                width = base_width

                if i < len(handle_pens):
                    hp = handle_pens[i] or {}
                    try:
                        width = float(hp.get("width", base_width))
                    except Exception:
                        width = base_width

                if i < len(edge_values):
                    try:
                        h.setEdgeValueToNext(float(edge_values[i]), width=width)
                    except Exception:
                        pass

            try:
                new_item._after_geometry_changed()
            except Exception:
                pass
        except Exception:
            pass

        # Pegar en un punto: el punto elegido representa el centro visual de la
        # figura. Calculamos el desplazamiento respecto del centro EN ESCENA que
        # se guardó al copiar. Esta estrategia es más robusta que consultar
        # mapRectToScene() antes de incorporar el nuevo item a la escena.
        if target_scene_pos is not None:
            try:
                target = QPointF(target_scene_pos)
                stored_center = snapshot.get("scene_center", None)

                if (
                    isinstance(stored_center, (list, tuple))
                    and len(stored_center) >= 2
                ):
                    source_center = QPointF(
                        float(stored_center[0]),
                        float(stored_center[1]),
                    )
                else:
                    # Fallback para buffers antiguos: como los factores no usan
                    # rotación/escala propia, pos + centro local equivale al
                    # centro de escena.
                    local_center = new_item.boundingRect().center()
                    source_center = new_item.pos() + local_center

                delta_scene = target - source_center
                new_item.setPos(new_item.pos() + delta_scene)
            except Exception as e:
                print(f"[paste factor point] No se pudo trasladar la copia: {e}")

        try:
            new_item.setEditable(False)
        except Exception:
            pass

        return new_item

    def paste_copied_factor(self, target_scene_pos=None):
        """
        Pega el factor copiado.

        - target_scene_pos=None: conserva exactamente la posición original.
        - target_scene_pos=QPointF: mueve el centro de la copia al punto elegido.

        Antes de crear el nuevo factor se abre FactorDialog precargado para que
        el usuario pueda cambiar componente, rol, propiedades, etc.
        """
        buffer = copy.deepcopy(getattr(self, "_factor_copy_buffer", None))
        if not isinstance(buffer, dict):
            return None

        initial_data = copy.deepcopy(buffer.get("factor_data", {}) or {})
        captured = {}

        def save_callback(props):
            captured.clear()
            captured.update(copy.deepcopy(props or {}))

        dlg = FactorDialog(
            on_save_callback=save_callback,
            parent=self.window(),
            allowed_factors=self.current_factors,
            categories_map=self.categories_map,
            initial_data=initial_data,
            edit_mode=False,
        )

        try:
            dlg.setWindowTitle("Pegar factor")
        except Exception:
            pass

        if not dlg.exec_():
            return None

        if not captured:
            return None

        before_state = self._capture_undo_state() if self._undo_stack is not None else None
        new_id = self._allocate_shape_id()
        new_item = self._build_item_from_copy_snapshot(
            buffer.get("geometry", {}) or {},
            new_id,
            target_scene_pos=target_scene_pos,
        )

        if new_item is None:
            return None

        try:
            self.scene.addItem(new_item)
            self.shapes.append(new_item)
            self._refresh_workspace_scene_rect(reset=False)
        except Exception:
            try:
                self.scene.removeItem(new_item)
            except Exception:
                pass
            return None

        model = self.upsert_factor_for_item(new_item, captured)
        if model is None:
            self._remove_factor_item(new_item)
            return None

        # La copia solo debe quedar seleccionada/editable cuando el usuario
        # realmente está trabajando con la herramienta Selección.
        #
        # IMPORTANTE:
        # El menú contextual de copiar/pegar está disponible también mientras
        # Polilínea, Forma libre, Pincel borde o Mano/Pan son la herramienta
        # activa. En esos casos NO debemos asignar la copia a editable_item,
        # porque editable_item es justamente el estado que las herramientas de
        # dibujo utilizan para saber si hay una figura nueva en curso. Si se
        # dejaba allí el factor pegado, la barra seguía mostrando Polilínea o
        # Forma libre pero el siguiente clic intentaba continuar la figura
        # pegada y parecía que la herramienta había quedado bloqueada.
        normal_select_mode = (
            self.draw_mode == "Select"
            and not bool(getattr(self, "segment_paint_mode", False))
            and not bool(getattr(self, "pan_mode", False))
        )

        try:
            if new_item.isVisible() and normal_select_mode:
                if self._selected_shape is not None and self._selected_shape is not new_item:
                    self._selected_shape.setEditable(False)

                self._selected_shape = new_item
                self.editable_item = new_item
                new_item.setEditable(True)
                self.selectedShapeChanged.emit(new_item)

            elif normal_select_mode:
                # Si la capa del nuevo factor está oculta, no puede quedar
                # seleccionado visualmente.
                self.clear_selection_state(emit_empty=True)

            else:
                # Pegado contextual desde otra herramienta: conservar el modo
                # activo y no contaminar su estado interno. La copia existe y
                # participa del modelo, pero no pasa a ser editable_item.
                try:
                    new_item.setEditable(False)
                except Exception:
                    pass
        except Exception:
            pass

        try:
            self.refresh_intersections(immediate=True, reason="paste_factor")
        except Exception:
            pass

        self.push_undo_from_before(before_state, "Pegar factor", CreateFactorCommand)
        return new_item

    def begin_paste_at_point(self) -> bool:
        """Activa un modo de un solo clic para elegir dónde pegar la copia."""
        if not self.has_factor_copy_buffer():
            return False

        self._paste_point_mode = True
        self.setCursor(Qt.CrossCursor)
        self.setFocus()
        return True

    def cancel_paste_at_point(self):
        if not getattr(self, "_paste_point_mode", False):
            return

        self._paste_point_mode = False

        try:
            if self.pan_mode:
                self.setCursor(Qt.OpenHandCursor)
            elif getattr(self, "segment_paint_mode", False):
                self.setCursor(Qt.CrossCursor)
            else:
                self.setCursor(Qt.ArrowCursor)
        except Exception:
            pass

        try:
            win = self.window()
            if hasattr(win, "statusBar"):
                win.statusBar().showMessage("Pegado en un punto cancelado.", 2500)
        except Exception:
            pass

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

    def _remove_factor_item(self, item, sync_layers=True):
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

        if sync_layers:
            try:
                self._sync_layers_from_factors(emit=True, apply_visibility=True)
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
            self._sync_layers_from_factors(emit=True, apply_visibility=True)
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
        en modo read_only_select se usa un resaltado de doble contorno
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

        # El sceneRect ahora incluye un margen de navegación alrededor del plano.
        # canvas_width/height siguen representando el tamaño lógico del plano base
        # para no alterar el significado del formato de proyecto.
        canvas_width = self.scene.width()
        canvas_height = self.scene.height()
        try:
            background = getattr(self, "_background_item", None)
            if background is not None and background.scene() == self.scene:
                base_rect = background.boundingRect()
                canvas_width = float(base_rect.width())
                canvas_height = float(base_rect.height())
        except Exception:
            pass

        return {
            "version": "2.0",
            "canvas_width": float(canvas_width),
            "canvas_height": float(canvas_height),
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
            self.scene.setSceneRect(QRectF())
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
        # 4. Reconstruir capas automáticas y aplicar su visibilidad
        # ------------------------------------------------------------
        try:
            self._sync_layers_from_factors(emit=True, apply_visibility=True)
        except Exception as e:
            print(f"[load] No se pudieron reconstruir capas: {e}")

        # ------------------------------------------------------------
        # 5. Recalcular intersecciones visuales
        # ------------------------------------------------------------
        try:
            self.refresh_intersections(immediate=True, reason="load_scene_from_data")
        except Exception as e:
            print(f"[load] No se pudieron recalcular intersecciones: {e}")

        # ------------------------------------------------------------
        # 6. Ampliar el área de trabajo para incluir todos los factores cargados.
        # ------------------------------------------------------------
        try:
            self._refresh_workspace_scene_rect(reset=False)
        except Exception:
            pass

        # 7. Refrescar vista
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

