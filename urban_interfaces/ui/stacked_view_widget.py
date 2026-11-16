from __future__ import annotations

from collections import defaultdict
from math import radians, tan

import numpy as np

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QMatrix4x4, QVector3D
from PyQt5.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

try:
    import pyqtgraph.opengl as gl
    from pyqtgraph import Vector
except Exception as exc:  # La importación se valida al activar la vista 3D.
    raise ImportError(
        "La vista 3D OpenGL requiere 'pyqtgraph' y 'PyOpenGL'. "
        "Instale ambos paquetes con: pip install pyqtgraph PyOpenGL"
    ) from exc

from shapely.geometry import GeometryCollection, MultiPolygon, Polygon
from shapely.ops import triangulate


CATEGORY_COLORS = {
    "fisico": "#3b82f6",
    "fisicos": "#3b82f6",
    "social": "#22c55e",
    "sociales": "#22c55e",
    "simbolico": "#a855f7",
    "simbolicos": "#a855f7",
    "compuesto": "#f59e0b",
    "compuestos": "#f59e0b",
}
DEFAULT_COLOR = "#64748b"


def _norm(value) -> str:
    return str(value or "").strip().lower()


def _short(text: str, limit: int = 26) -> str:
    text = str(text or "").strip()
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)] + "…"


def _rgba_float(color: str, alpha: float = 1.0):
    c = QColor(color)
    return (
        c.redF(),
        c.greenF(),
        c.blueF(),
        max(0.0, min(1.0, float(alpha))),
    )


class CadGLViewWidget(gl.GLViewWidget):
    """
    GLViewWidget con interacción cercana a un viewport CAD:

    - botón central + arrastre: pan (mouse);
    - botón izquierdo + arrastre: pan (alternativa touchpad);
    - Shift + botón central + arrastre: órbita (mouse);
    - Shift + botón izquierdo + arrastre: órbita (alternativa touchpad);
    - clic izquierdo sin arrastre: reservado para futura selección/picking;
    - rueda o desplazamiento del touchpad: zoom, con sesgo hacia el cursor.

    La proyección puede alternarse entre perspectiva y ortográfica.
    """

    cameraChanged = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent=parent, rotationMethod="euler")
        self.setFocusPolicy(Qt.StrongFocus)
        self.setBackgroundColor("#f8fafc")
        self._last_mouse_pos = None
        # Gesto iniciado con el mouse. Se fija al presionar para que la
        # navegación no dependa de cambios de modificadores durante el arrastre.
        self._drag_mode = None  # None | pending_pan | pending_orbit | pan | orbit
        self._drag_button = None
        self._press_mouse_pos = None
        self._projection_mode = "ortho"
        self._min_distance = 1.0
        self._max_distance = 1.0e9

    # ------------------------------------------------------------------
    # Proyección
    # ------------------------------------------------------------------
    def setProjectionMode(self, mode: str):
        mode = str(mode or "ortho").strip().lower()
        self._projection_mode = "persp" if mode.startswith("pers") else "ortho"
        self.update()

    def projectionMode(self) -> str:
        return self._projection_mode

    def projectionMatrix(self, region, viewport):
        if self._projection_mode == "persp":
            return super().projectionMatrix(region, viewport)

        x0, y0, w, h = viewport
        w = max(1.0, float(w))
        h = max(1.0, float(h))

        dist = max(1e-6, float(self.opts.get("distance", 10.0)))
        fov = max(1.0, min(179.0, float(self.opts.get("fov", 60.0))))

        # Mantenemos la misma relación visual distancia/fov que la perspectiva,
        # pero sin reducción de tamaño por profundidad.
        half_w = dist * tan(0.5 * radians(fov))
        half_h = half_w * h / w

        left = half_w * (((region[0] - x0) * (2.0 / w)) - 1.0)
        right = half_w * (((region[0] + region[2] - x0) * (2.0 / w)) - 1.0)
        bottom = half_h * (((region[1] - y0) * (2.0 / h)) - 1.0)
        top = half_h * (((region[1] + region[3] - y0) * (2.0 / h)) - 1.0)

        near_clip = max(1e-4, dist * 0.001)
        far_clip = max(near_clip + 1.0, dist * 1000.0)

        matrix = QMatrix4x4()
        matrix.ortho(left, right, bottom, top, near_clip, far_clip)
        return matrix

    # ------------------------------------------------------------------
    # Navegación
    # ------------------------------------------------------------------
    def mousePressEvent(self, event):
        pos = event.position() if hasattr(event, "position") else event.localPos()
        self._last_mouse_pos = pos
        self._press_mouse_pos = pos

        if event.button() == Qt.LeftButton:
            self.setFocus(Qt.MouseFocusReason)
            self._drag_button = Qt.LeftButton
            # El clic izquierdo simple no navega: queda disponible para una
            # futura selección 3D. Al superar el umbral de arrastre, se convierte
            # en Pan; con Shift presionado desde el inicio, se convierte en órbita.
            self._drag_mode = (
                "pending_orbit" if event.modifiers() & Qt.ShiftModifier
                else "pending_pan"
            )
            event.accept()
            return

        if event.button() == Qt.MiddleButton:
            self.setFocus(Qt.MouseFocusReason)
            self._drag_button = Qt.MiddleButton
            self._drag_mode = (
                "orbit" if event.modifiers() & Qt.ShiftModifier else "pan"
            )
            event.accept()
            return

        self._last_mouse_pos = None
        self._press_mouse_pos = None
        self._drag_mode = None
        self._drag_button = None
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        pos = event.position() if hasattr(event, "position") else event.localPos()
        if self._last_mouse_pos is None:
            self._last_mouse_pos = pos

        button_held = (
            self._drag_button is not None
            and bool(event.buttons() & self._drag_button)
        )

        # Para el botón izquierdo esperamos a superar el umbral estándar de Qt.
        # Así un clic breve no desplaza la cámara ni se confunde con un arrastre.
        if button_held and self._drag_mode in ("pending_pan", "pending_orbit"):
            origin = (
                self._press_mouse_pos
                if self._press_mouse_pos is not None
                else self._last_mouse_pos
            )
            total = pos - origin
            try:
                threshold = max(1, int(QApplication.startDragDistance()))
            except Exception:
                threshold = 8

            if (total.x() * total.x() + total.y() * total.y()) < threshold * threshold:
                self._last_mouse_pos = pos
                event.accept()
                return

            self._drag_mode = (
                "pan" if self._drag_mode == "pending_pan" else "orbit"
            )
            # Aplicamos el desplazamiento acumulado desde el punto inicial para
            # que el movimiento no pierda los píxeles recorridos antes del umbral.
            diff = total
            self._last_mouse_pos = pos
        else:
            diff = pos - self._last_mouse_pos
            self._last_mouse_pos = pos

        if button_held and self._drag_mode == "orbit":
            self.orbit(-diff.x() * 0.45, diff.y() * 0.45)
            self.cameraChanged.emit()
            event.accept()
            return

        if button_held and self._drag_mode == "pan":
            # El helper de pyqtgraph trabaja en unidades aproximadamente
            # equivalentes a píxeles cuando relative='view'.
            self.pan(diff.x(), -diff.y(), 0.0, relative="view")
            self.cameraChanged.emit()
            event.accept()
            return

        # Mientras se mantiene un botón izquierdo sin superar el umbral,
        # no dejamos que GLViewWidget active su órbita predeterminada.
        if event.buttons() & Qt.LeftButton:
            event.accept()
            return

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() in (Qt.MiddleButton, Qt.LeftButton):
            had_navigation_gesture = self._drag_mode in ("pan", "orbit")
            self._last_mouse_pos = None
            self._press_mouse_pos = None
            self._drag_mode = None
            self._drag_button = None
            if had_navigation_gesture:
                self.cameraChanged.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        angle_delta = event.angleDelta()
        delta = angle_delta.y() or angle_delta.x()

        if delta == 0:
            # Los touchpads de precisión suelen emitir pixelDelta en lugar de
            # angleDelta. Lo convertimos a una escala suave equivalente a rueda.
            pixel_delta = event.pixelDelta()
            pixel_value = pixel_delta.y() or pixel_delta.x()
            if pixel_value == 0:
                event.ignore()
                return
            delta = float(pixel_value) * 2.5

        old_distance = float(self.opts.get("distance", 10.0))
        factor = 0.999 ** float(delta)
        new_distance = max(self._min_distance, min(self._max_distance, old_distance * factor))

        # Sesgo hacia el cursor. No pretende ser un unproject/picking exacto;
        # simplemente evita la sensación de que todo zoom ocurre en el centro.
        try:
            p = event.position() if hasattr(event, "position") else event.posF()
            dx = float(p.x()) - self.width() / 2.0
            dy = float(p.y()) - self.height() / 2.0
            strength = max(-0.45, min(0.45, 1.0 - (new_distance / old_distance)))
            if abs(strength) > 1e-6:
                self.pan(-dx * strength, dy * strength, 0.0, relative="view")
        except Exception:
            pass

        self.opts["distance"] = new_distance
        self.update()
        self.cameraChanged.emit()
        event.accept()

    def zoomBy(self, factor: float):
        try:
            current = float(self.opts.get("distance", 10.0))
            self.opts["distance"] = max(
                self._min_distance,
                min(self._max_distance, current * float(factor)),
            )
            self.update()
            self.cameraChanged.emit()
        except Exception:
            pass

    def setDistanceLimits(self, min_distance: float, max_distance: float):
        self._min_distance = max(1e-6, float(min_distance))
        self._max_distance = max(self._min_distance * 1.01, float(max_distance))


class StackedViewWidget(QWidget):
    """
    Visualización 3D OpenGL integrada en DrawingFrame.

    Es deliberadamente de solo lectura: DrawingView continúa siendo la fuente de
    verdad. La escena OpenGL se reconstruye a partir de sus factores cuando el
    usuario entra a esta vista o pulsa Actualizar.
    """

    statsChanged = pyqtSignal(str)

    def __init__(self, drawing_view, parent=None):
        super().__init__(parent)
        self.drawing_view = drawing_view
        self._records = []
        self._mode = "component"
        self._projection = "ortho"
        self._separation = 35
        self._show_labels = True
        self._include_hidden = False
        self._show_grid = True
        self._scene_center = QVector3D(0.0, 0.0, 0.0)
        self._scene_span = 100.0
        self._mesh_items = []
        self._outline_items = []
        self._label_items = []
        self._grid_item = None
        self._has_built_scene = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.info_label = QLabel(
            "Vista 3D · zoom: rueda/dos dedos · desplazar: central o izquierdo+arrastrar · orbitar: Shift+central/izquierdo"
        )
        self.info_label.setObjectName("StackedViewInfo")
        self.info_label.setStyleSheet(
            "QLabel#StackedViewInfo {"
            "background:#0f172a; color:#cbd5e1; padding:5px 9px;"
            "border-bottom:1px solid #334155; font-size:12px;"
            "}"
        )
        layout.addWidget(self.info_label)

        self.gl_view = CadGLViewWidget(self)
        self.gl_view.setProjectionMode("ortho")
        layout.addWidget(self.gl_view, 1)

    # ------------------------------------------------------------------
    # Configuración pública consumida por DrawingFrame
    # ------------------------------------------------------------------
    def setGroupingMode(self, mode: str):
        mode = str(mode or "component")
        if mode not in ("component", "factor"):
            mode = "component"
        if mode != self._mode:
            self._mode = mode
            self.rebuild_scene(preserve_camera=True)

    def groupingMode(self) -> str:
        return self._mode

    def setProjectionMode(self, mode: str):
        mode = "persp" if str(mode).lower().startswith("pers") else "ortho"
        self._projection = mode
        self.gl_view.setProjectionMode(mode)

    def setSeparationPercent(self, value: int):
        value = max(0, min(100, int(value)))
        if value != self._separation:
            self._separation = value
            self.rebuild_scene(preserve_camera=True)

    def setShowLabels(self, checked: bool):
        checked = bool(checked)
        if checked != self._show_labels:
            self._show_labels = checked
            self.rebuild_scene(preserve_camera=True)

    def setIncludeHidden(self, checked: bool):
        checked = bool(checked)
        if checked != self._include_hidden:
            self._include_hidden = checked
            self.refresh_from_model(preserve_camera=True)

    def setShowGrid(self, checked: bool):
        checked = bool(checked)
        if checked != self._show_grid:
            self._show_grid = checked
            self.rebuild_scene(preserve_camera=True)

    # ------------------------------------------------------------------
    # Datos
    # ------------------------------------------------------------------
    def _factor_records(self):
        view = self.drawing_view
        records = []

        for item in list(getattr(view, "shapes", [])):
            try:
                if item is None or item.scene() is None:
                    continue
                if not self._include_hidden and not item.isVisible():
                    continue

                fid = item.get_id() if hasattr(item, "get_id") else None
                if fid is None:
                    continue

                model = view.factor_registry.get(int(fid))
                if model is None:
                    continue

                scene_path = item.mapToScene(item.path())
                polygons = scene_path.toFillPolygons()
                poly_records = []

                for qpoly in polygons:
                    pts = [(float(p.x()), float(p.y())) for p in qpoly]
                    if len(pts) >= 3 and pts[0] == pts[-1]:
                        pts = pts[:-1]
                    if len(pts) >= 3:
                        poly_records.append(pts)

                if not poly_records:
                    continue

                component = str(getattr(model, "componente", "") or "Sin componente")
                try:
                    component_index = view.factor_registry.component_index(component)
                except Exception:
                    component_index = None

                tipo = str(getattr(model, "tipo_factor", "") or "")
                records.append(
                    {
                        "factor_id": int(fid),
                        "name": str(getattr(model, "nombre", "") or f"Factor {fid}"),
                        "component": component,
                        "component_index": component_index,
                        "category": tipo,
                        "color": CATEGORY_COLORS.get(_norm(tipo), DEFAULT_COLOR),
                        "polygons": poly_records,
                    }
                )
            except Exception as exc:
                print(f"[stacked view] factor omitido: {exc}")

        return records

    def refresh_from_model(self, preserve_camera: bool = True):
        self._records = self._factor_records()
        self.rebuild_scene(preserve_camera=preserve_camera)

    # ------------------------------------------------------------------
    # Capas
    # ------------------------------------------------------------------
    def _level_map(self):
        if self._mode == "factor":
            ordered = sorted(self._records, key=lambda r: int(r["factor_id"]))
            levels = {r["factor_id"]: i for i, r in enumerate(ordered, start=1)}
            labels = {
                i: f"ID {r['factor_id']} · {_short(r['name'], 20)}"
                for i, r in enumerate(ordered, start=1)
            }
            return (lambda r: levels[r["factor_id"]]), labels

        comps = {}
        for r in self._records:
            key = (
                int(r["component_index"])
                if r["component_index"] is not None
                else 10_000 + int(r["factor_id"])
            )
            comps.setdefault(key, r["component"])

        ordered_keys = sorted(comps.keys())
        levels = {key: i for i, key in enumerate(ordered_keys, start=1)}
        labels = {levels[key]: _short(comps[key], 24) for key in ordered_keys}

        def level_for(r):
            key = (
                int(r["component_index"])
                if r["component_index"] is not None
                else 10_000 + int(r["factor_id"])
            )
            return levels[key]

        return level_for, labels

    # ------------------------------------------------------------------
    # Geometría OpenGL
    # ------------------------------------------------------------------
    @staticmethod
    def _iter_valid_polygons(points):
        try:
            poly = Polygon(points)
            if not poly.is_valid:
                poly = poly.buffer(0)
            if poly.is_empty:
                return []
            if isinstance(poly, Polygon):
                return [poly]
            if isinstance(poly, MultiPolygon):
                return [p for p in poly.geoms if not p.is_empty]
            if isinstance(poly, GeometryCollection):
                return [p for p in poly.geoms if isinstance(p, Polygon) and not p.is_empty]
        except Exception:
            pass
        return []

    @staticmethod
    def _triangles_for_polygon(poly: Polygon, z: float):
        vertices = []
        faces = []

        try:
            tris = triangulate(poly)
        except Exception:
            tris = []

        for tri in tris:
            try:
                # triangulate() puede generar triángulos del convex hull. Conservamos
                # únicamente los que realmente pertenecen al polígono.
                rp = tri.representative_point()
                if not poly.covers(rp):
                    continue
                coords = list(tri.exterior.coords)[:3]
                if len(coords) != 3:
                    continue
                base = len(vertices)
                for x, y in coords:
                    # QGraphicsScene aumenta Y hacia abajo. Invertir Y mantiene una
                    # lectura espacial natural en OpenGL.
                    vertices.append((float(x), -float(y), float(z)))
                faces.append((base, base + 1, base + 2))
            except Exception:
                continue

        if not vertices or not faces:
            return None, None

        return np.asarray(vertices, dtype=np.float32), np.asarray(faces, dtype=np.uint32)

    @staticmethod
    def _outline_arrays_for_polygon(poly: Polygon, z: float):
        """
        Devuelve únicamente los anillos reales del polígono para dibujar el
        contorno. No usa las aristas de la triangulación de la cara.

        El exterior y los posibles huecos se entregan como line strips cerrados.
        """
        rings = []

        try:
            polygon_rings = [poly.exterior, *list(poly.interiors)]
        except Exception:
            polygon_rings = []

        for ring in polygon_rings:
            try:
                coords = list(ring.coords)
                if len(coords) < 2:
                    continue
                arr = np.asarray(
                    [(float(x), -float(y), float(z)) for x, y in coords],
                    dtype=np.float32,
                )
                if len(arr) >= 2:
                    rings.append(arr)
            except Exception:
                continue

        return rings

    def _clear_gl_items(self):
        try:
            self.gl_view.clear()
        except Exception:
            # Compatibilidad con versiones donde clear puede fallar durante la
            # destrucción del contexto: eliminamos uno a uno como fallback.
            for item in list(getattr(self.gl_view, "items", [])):
                try:
                    self.gl_view.removeItem(item)
                except Exception:
                    pass
        self._mesh_items = []
        self._outline_items = []
        self._label_items = []
        self._grid_item = None

    def rebuild_scene(self, preserve_camera: bool = True):
        camera = self.camera_state() if preserve_camera and self._has_built_scene else None
        self._clear_gl_items()

        if not self._records:
            self.info_label.setText("Vista 3D · no hay factores visibles para representar")
            self.statsChanged.emit("Vista 3D: sin factores visibles")
            self._has_built_scene = False
            return

        # GLViewWidget.addItem() inicializa de inmediato los recursos GPU si el
        # widget ya tiene un contexto válido. Por eso, durante una reconstrucción
        # posterior (por ejemplo al abrir otro proyecto) debemos asegurar que el
        # contexto de ESTE viewport sea el contexto corriente. Sin esto, Windows
        # puede dejar activo otro contexto tras un diálogo/modal y los IDs de
        # shader dejan de ser válidos (GL_INVALID_VALUE / 1281).
        context_acquired = False
        try:
            if self.gl_view.isValid():
                self.gl_view.makeCurrent()
                context_acquired = True
        except Exception as exc:
            print(f"[stacked view] No se pudo activar contexto OpenGL: {exc}")
            context_acquired = False

        try:
            level_for, level_labels = self._level_map()

            xs, ys = [], []
            levels_used = []
            for r in self._records:
                levels_used.append(int(level_for(r)))
                for poly in r["polygons"]:
                    xs.extend(float(p[0]) for p in poly)
                    ys.extend(float(p[1]) for p in poly)

            if not xs or not ys:
                return

            xmin, xmax = min(xs), max(xs)
            ymin, ymax = min(ys), max(ys)
            xspan = max(1.0, xmax - xmin)
            yspan = max(1.0, ymax - ymin)
            span = max(xspan, yspan)
            self._scene_span = span

            sep_ratio = self._separation / 100.0
            step_z = span * 0.12 * sep_ratio
            if step_z <= 0:
                step_z = span * 0.00001

            # Grilla SOLO XY. No hay paredes verticales ni caja tridimensional.
            if self._show_grid:
                grid = gl.GLGridItem(color=(100, 116, 139, 70))
                grid.setSize(x=xspan * 1.15, y=yspan * 1.15, z=1.0)
                spacing = max(span / 10.0, 1.0)
                grid.setSpacing(x=spacing, y=spacing, z=1.0)
                grid.translate((xmin + xmax) / 2.0, -(ymin + ymax) / 2.0, 0.0)
                self.gl_view.addItem(grid)
                self._grid_item = grid

            max_level = max(levels_used) if levels_used else 1

            for r in self._records:
                level = int(level_for(r))
                z = float(level) * step_z
                color = _rgba_float(r["color"], 0.62)

                all_pts = []
                for points in r["polygons"]:
                    all_pts.extend(points)
                    for poly in self._iter_valid_polygons(points):
                        vertices, faces = self._triangles_for_polygon(poly, z)
                        if vertices is None:
                            continue

                        # La triangulación existe solamente para que OpenGL pueda
                        # rellenar el polígono. Sus aristas internas NO forman parte
                        # de la geometría visible del factor.
                        mesh = gl.GLMeshItem(
                            vertexes=vertices,
                            faces=faces,
                            color=color,
                            smooth=False,
                            drawFaces=True,
                            drawEdges=False,
                            shader=None,
                        )
                        try:
                            mesh.setGLOptions("translucent")
                        except Exception:
                            pass
                        self.gl_view.addItem(mesh)
                        self._mesh_items.append(mesh)

                        # Contorno real del factor, separado mínimamente en Z para
                        # evitar z-fighting con la cara rellena.
                        outline_eps = max(span * 0.0006, step_z * 0.015)
                        outline_z = z + outline_eps
                        for outline_pos in self._outline_arrays_for_polygon(poly, outline_z):
                            try:
                                outline = gl.GLLinePlotItem(
                                    pos=outline_pos,
                                    color=(0.06, 0.09, 0.16, 0.95),
                                    width=1.35,
                                    antialias=True,
                                    mode="line_strip",
                                )
                                try:
                                    outline.setGLOptions("translucent")
                                except Exception:
                                    pass
                                self.gl_view.addItem(outline)
                                self._outline_items.append(outline)
                            except Exception:
                                pass

                if self._show_labels and all_pts:
                    try:
                        cx = sum(float(p[0]) for p in all_pts) / len(all_pts)
                        cy = -sum(float(p[1]) for p in all_pts) / len(all_pts)
                        font = QFont("Segoe UI", 9)
                        label = gl.GLTextItem(
                            pos=np.array([cx, cy, z + step_z * 0.08], dtype=float),
                            text=f"{r['factor_id']} · {_short(r['name'], 20)}",
                            color=QColor("#0f172a"),
                            font=font,
                        )
                        self.gl_view.addItem(label)
                        self._label_items.append(label)
                    except Exception:
                        # Las etiquetas son auxiliares; una versión vieja de pyqtgraph
                        # no debe impedir que la escena principal funcione.
                        pass

            center_x = (xmin + xmax) / 2.0
            center_y = -(ymin + ymax) / 2.0
            center_z = step_z * (max_level + 1) / 2.0
            self._scene_center = QVector3D(center_x, center_y, center_z)

            self.gl_view.setDistanceLimits(span * 0.08, span * 30.0)

            if camera is None:
                self.fit_all()
                self.set_isometric()
            else:
                self.restore_camera_state(camera)

            mode_name = "componente" if self._mode == "component" else "factor"
            stats = f"{len(self._records)} factores · {len(level_labels)} capas · agrupación por {mode_name}"
            self.info_label.setText(
                f"Vista 3D · {stats} · zoom: rueda/dos dedos · desplazar: central o izquierdo+arrastrar · orbitar: Shift+central/izquierdo"
            )
            self._has_built_scene = True
            self.statsChanged.emit(stats)

        finally:
            if context_acquired:
                try:
                    self.gl_view.doneCurrent()
                except Exception:
                    pass
            try:
                self.gl_view.update()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Cámara
    # ------------------------------------------------------------------
    def camera_state(self):
        try:
            center = self.gl_view.opts.get("center", Vector(0, 0, 0))
            return {
                "center": (float(center.x()), float(center.y()), float(center.z())),
                "distance": float(self.gl_view.opts.get("distance", 10.0)),
                "elevation": float(self.gl_view.opts.get("elevation", 30.0)),
                "azimuth": float(self.gl_view.opts.get("azimuth", 45.0)),
                "projection": self.gl_view.projectionMode(),
            }
        except Exception:
            return None

    def restore_camera_state(self, state):
        if not isinstance(state, dict):
            return
        try:
            c = state.get("center", (0.0, 0.0, 0.0))
            self.gl_view.setCameraPosition(
                pos=Vector(float(c[0]), float(c[1]), float(c[2])),
                distance=float(state.get("distance", self._scene_span * 1.8)),
                elevation=float(state.get("elevation", 24.0)),
                azimuth=float(state.get("azimuth", -58.0)),
            )
            self.gl_view.setProjectionMode(state.get("projection", self._projection))
        except Exception:
            pass

    def fit_all(self):
        # Distancia elegida para llenar buena parte del viewport sin recortar.
        distance = max(10.0, self._scene_span * 1.45)
        self.gl_view.setCameraPosition(pos=Vector(
            self._scene_center.x(),
            self._scene_center.y(),
            self._scene_center.z(),
        ), distance=distance)
        self.gl_view.update()

    def zoom_in(self):
        self.gl_view.zoomBy(0.82)

    def zoom_out(self):
        self.gl_view.zoomBy(1.22)

    def set_isometric(self):
        self.gl_view.setCameraPosition(elevation=28.0, azimuth=-45.0)
        self.gl_view.update()

    def set_top(self):
        self.gl_view.setCameraPosition(elevation=90.0, azimuth=-90.0)
        self.gl_view.update()

    def set_front(self):
        self.gl_view.setCameraPosition(elevation=0.0, azimuth=-90.0)
        self.gl_view.update()

    def reset_camera(self):
        self.fit_all()
        self.set_isometric()
