from __future__ import annotations

from collections import defaultdict

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QTextEdit,
    QShortcut,
    QVBoxLayout,
    QWidget,
)

from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT as NavigationToolbar
from PyQt5.QtGui import QKeySequence

from matplotlib.figure import Figure
from matplotlib.patches import Patch
from mpl_toolkits.mplot3d.art3d import Poly3DCollection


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


def _short(text: str, limit: int = 28) -> str:
    text = str(text or "").strip()
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)] + "…"


class StackedViewDialog(QDialog):
    """
    Vista 3D/explotada de solo lectura del escenario del DrawingFrame.

    No modifica geometría ni datos. Toma una instantánea de los factores actuales
    y los representa en planos Z separados para hacer visibles superposiciones que
    en la vista 2D pueden ser imposibles de distinguir.
    """

    def __init__(self, drawing_view, parent=None):
        super().__init__(parent)
        self.drawing_view = drawing_view
        self.setWindowTitle("Vista apilada de componentes")
        self.resize(1180, 760)
        self.setMinimumSize(900, 600)
        self.setAttribute(Qt.WA_DeleteOnClose, True)

        self._records = []
        self._camera = (24.0, -58.0)
        # Límites X/Y elegidos por el usuario. Se conservan entre redibujos para
        # no perder zoom/encuadre al cambiar separación, etiquetas o agrupación.
        self._view_limits_xy = None
        self._full_limits_xy = None

        root = QHBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(10)

        # --------------------------------------------------------------
        # Área 3D
        # --------------------------------------------------------------
        plot_container = QWidget(self)
        plot_layout = QVBoxLayout(plot_container)
        plot_layout.setContentsMargins(0, 0, 0, 0)
        plot_layout.setSpacing(4)

        self.figure = Figure(figsize=(8, 6), tight_layout=True)
        self.figure.patch.set_facecolor("#f8fafc")
        self.canvas = FigureCanvas(self.figure)
        self.toolbar = NavigationToolbar(self.canvas, self)
        self.ax = self.figure.add_subplot(111, projection="3d")
        # Manejo tipo CAD: izquierdo rota, central desplaza, derecho queda libre.
        try:
            self.ax.mouse_init(rotate_btn=1, pan_btn=2, zoom_btn=3)
        except Exception:
            pass

        # Zoom directo con rueda, independientemente de la toolbar de Matplotlib.
        self._scroll_cid = self.canvas.mpl_connect("scroll_event", self._on_canvas_scroll)
        self._release_cid = self.canvas.mpl_connect("button_release_event", self._on_canvas_release)

        plot_layout.addWidget(self.toolbar)
        plot_layout.addWidget(self.canvas, 1)
        root.addWidget(plot_container, 1)

        # --------------------------------------------------------------
        # Controles
        # --------------------------------------------------------------
        controls = QWidget(self)
        controls.setFixedWidth(300)
        ctrl = QVBoxLayout(controls)
        ctrl.setContentsMargins(12, 12, 12, 12)
        ctrl.setSpacing(10)

        title = QLabel("VISTA APILADA")
        title.setStyleSheet("font-size: 17px; font-weight: 700; color: #e2e8f0;")
        ctrl.addWidget(title)

        help_lbl = QLabel(
            "Inspección tridimensional de solo lectura.\n"
            "Arrastre izquierdo: rotar · central: desplazar · rueda: zoom."
        )
        help_lbl.setWordWrap(True)
        help_lbl.setStyleSheet("color: #94a3b8;")
        ctrl.addWidget(help_lbl)

        ctrl.addWidget(QLabel("Organizar capas por:"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Componente", "component")
        self.mode_combo.addItem("Factor individual", "factor")
        self.mode_combo.currentIndexChanged.connect(self._render_cached)
        ctrl.addWidget(self.mode_combo)

        ctrl.addWidget(QLabel("Proyección:"))
        self.projection_combo = QComboBox()
        self.projection_combo.addItem("Ortográfica", "ortho")
        self.projection_combo.addItem("Perspectiva", "persp")
        self.projection_combo.currentIndexChanged.connect(self._on_projection_changed)
        ctrl.addWidget(self.projection_combo)

        ctrl.addWidget(QLabel("Vista rápida:"))
        view_row = QHBoxLayout()
        self.btn_iso = QPushButton("Isométrica")
        self.btn_top = QPushButton("Superior")
        self.btn_front = QPushButton("Frontal")
        self.btn_iso.clicked.connect(lambda: self._set_camera(24.0, -58.0))
        self.btn_top.clicked.connect(lambda: self._set_camera(90.0, -90.0))
        self.btn_front.clicked.connect(lambda: self._set_camera(0.0, -90.0))
        view_row.addWidget(self.btn_iso)
        view_row.addWidget(self.btn_top)
        view_row.addWidget(self.btn_front)
        ctrl.addLayout(view_row)

        zoom_row = QHBoxLayout()
        self.btn_zoom_in = QPushButton("Zoom +")
        self.btn_zoom_out = QPushButton("Zoom −")
        self.btn_fit = QPushButton("Encuadrar")
        self.btn_zoom_in.setToolTip("Acercar (Ctrl + +)")
        self.btn_zoom_out.setToolTip("Alejar (Ctrl + -)")
        self.btn_fit.setToolTip("Encuadrar todo (Ctrl + 0)")
        self.btn_zoom_in.clicked.connect(lambda: self._zoom_xy(0.82))
        self.btn_zoom_out.clicked.connect(lambda: self._zoom_xy(1.22))
        self.btn_fit.clicked.connect(self._fit_view)
        zoom_row.addWidget(self.btn_zoom_in)
        zoom_row.addWidget(self.btn_zoom_out)
        zoom_row.addWidget(self.btn_fit)
        ctrl.addLayout(zoom_row)

        self.sep_label = QLabel("Separación vertical: 35 %")
        ctrl.addWidget(self.sep_label)
        self.sep_slider = QSlider(Qt.Horizontal)
        self.sep_slider.setRange(0, 100)
        self.sep_slider.setValue(35)
        self.sep_slider.valueChanged.connect(self._on_sep_changed)
        ctrl.addWidget(self.sep_slider)

        self.chk_labels = QCheckBox("Mostrar ID y nombre sobre los factores")
        self.chk_labels.setChecked(True)
        self.chk_labels.toggled.connect(self._render_cached)
        ctrl.addWidget(self.chk_labels)

        self.chk_hidden = QCheckBox("Incluir capas ocultas en DrawingFrame")
        self.chk_hidden.setChecked(False)
        self.chk_hidden.toggled.connect(self.refresh_from_model)
        ctrl.addWidget(self.chk_hidden)

        self.chk_grid = QCheckBox("Mostrar rejilla 3D")
        self.chk_grid.setChecked(True)
        self.chk_grid.toggled.connect(self._render_cached)
        ctrl.addWidget(self.chk_grid)

        row = QHBoxLayout()
        btn_refresh = QPushButton("Actualizar")
        btn_refresh.clicked.connect(self.refresh_from_model)
        btn_camera = QPushButton("Restablecer cámara")
        btn_camera.clicked.connect(self._reset_camera)
        row.addWidget(btn_refresh)
        row.addWidget(btn_camera)
        ctrl.addLayout(row)

        self.stats_label = QLabel("Sin datos")
        self.stats_label.setWordWrap(True)
        self.stats_label.setStyleSheet("color: #cbd5e1; font-weight: 600;")
        ctrl.addWidget(self.stats_label)

        ctrl.addWidget(QLabel("Capas representadas:"))
        self.layers_text = QTextEdit()
        self.layers_text.setReadOnly(True)
        self.layers_text.setMinimumHeight(220)
        ctrl.addWidget(self.layers_text, 1)

        close_btn = QPushButton("Cerrar")
        close_btn.clicked.connect(self.close)
        ctrl.addWidget(close_btn)

        controls.setStyleSheet(
            "QWidget { background:#0f172a; color:#e2e8f0; }"
            "QComboBox, QTextEdit { background:#111827; color:#e5e7eb; "
            "border:1px solid #334155; border-radius:6px; padding:5px; }"
            "QPushButton { background:#334155; color:white; border:1px solid #475569; "
            "border-radius:6px; padding:7px; font-weight:600; }"
            "QPushButton:hover { background:#475569; }"
            "QCheckBox { spacing:7px; }"
        )
        root.addWidget(controls)

        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.timeout.connect(self._render_cached)

        # Atajos de zoom/encuadre. Ctrl+= cubre el teclado donde "+" comparte tecla.
        self._shortcuts = []
        for sequence, callback in (
            ("Ctrl++", lambda: self._zoom_xy(0.82)),
            ("Ctrl+=", lambda: self._zoom_xy(0.82)),
            ("Ctrl+-", lambda: self._zoom_xy(1.22)),
            ("Ctrl+0", self._fit_view),
        ):
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(callback)
            self._shortcuts.append(shortcut)

        self.refresh_from_model()

    # ------------------------------------------------------------------
    # Datos
    # ------------------------------------------------------------------
    def _factor_records(self):
        view = self.drawing_view
        include_hidden = self.chk_hidden.isChecked()
        records = []

        for item in list(getattr(view, "shapes", [])):
            try:
                if item is None or item.scene() is None:
                    continue
                if not include_hidden and not item.isVisible():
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

                for poly in polygons:
                    pts = [(float(p.x()), float(p.y())) for p in poly]
                    if len(pts) >= 3:
                        # QPolygonF a veces repite el primer punto al final.
                        if pts[0] == pts[-1]:
                            pts = pts[:-1]
                        if len(pts) >= 3:
                            poly_records.append(pts)

                if not poly_records:
                    continue

                component = str(getattr(model, "componente", "") or "Sin componente")
                comp_index = None
                try:
                    comp_index = view.factor_registry.component_index(component)
                except Exception:
                    pass

                tipo = str(getattr(model, "tipo_factor", "") or "")
                color = CATEGORY_COLORS.get(_norm(tipo), DEFAULT_COLOR)
                name = str(getattr(model, "nombre", "") or f"Factor {fid}")

                records.append(
                    {
                        "factor_id": int(fid),
                        "name": name,
                        "component": component,
                        "component_index": comp_index,
                        "category": tipo,
                        "color": color,
                        "polygons": poly_records,
                    }
                )
            except Exception as exc:
                print(f"[stacked view] factor omitido: {exc}")

        return records

    def refresh_from_model(self):
        self._records = self._factor_records()
        self._render_cached()

    # ------------------------------------------------------------------
    # Organización de niveles
    # ------------------------------------------------------------------
    def _level_map(self):
        mode = self.mode_combo.currentData()
        recs = self._records

        if mode == "factor":
            ordered = sorted(recs, key=lambda r: int(r["factor_id"]))
            levels = {r["factor_id"]: i for i, r in enumerate(ordered, start=1)}
            labels = {
                i: f"ID {r['factor_id']} · {_short(r['name'], 20)}"
                for i, r in enumerate(ordered, start=1)
            }
            return (
                lambda r: levels[r["factor_id"]],
                labels,
            )

        # Por componente: agrupamos componentes realmente presentes y eliminamos
        # huecos (p. ej. 1, 15, 22 se muestran en tres niveles consecutivos).
        comps = {}
        for r in recs:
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
    # Render
    # ------------------------------------------------------------------
    def _on_sep_changed(self, value):
        self.sep_label.setText(f"Separación vertical: {int(value)} %")
        # Debounce para no redibujar decenas de veces por segundo al arrastrar.
        self._render_timer.start(55)

    def _render_cached(self):
        if self.ax is None:
            return

        # Conservar cámara y zoom elegidos por el usuario entre redibujos.
        self._capture_view_state()

        self.ax.clear()
        self.ax.set_facecolor("#f8fafc")
        self.ax.set_title("Vista apilada del escenario", fontsize=13, pad=14)
        self.ax.set_xlabel("X")
        self.ax.set_ylabel("Y")

        # Proyección ortográfica por defecto: evita que las capas cercanas parezcan
        # artificialmente más grandes. El usuario puede cambiar a perspectiva.
        try:
            self.ax.set_proj_type(self.projection_combo.currentData() or "ortho")
        except Exception:
            pass

        # La altura Z sigue existiendo matemáticamente, pero no dibujamos su eje:
        # la lista lateral ya indica qué vive en cada nivel y el eje vertical saturaba.
        self.ax.set_zlabel("")
        self.ax.set_zticks([])
        try:
            self.ax.zaxis.line.set_visible(False)
            self.ax.zaxis.pane.set_visible(False)
            self.ax.xaxis.pane.set_alpha(0.04)
            self.ax.yaxis.pane.set_alpha(0.04)
        except Exception:
            pass

        show_grid = bool(self.chk_grid.isChecked())
        self.ax.grid(show_grid, alpha=0.12 if show_grid else 0.0)

        if not self._records:
            self.stats_label.setText("No hay factores visibles para representar.")
            self.layers_text.setPlainText("—")
            self.canvas.draw_idle()
            return

        level_for, level_labels = self._level_map()

        xs = []
        ys = []
        all_levels = []
        for r in self._records:
            level = int(level_for(r))
            all_levels.append(level)
            for poly in r["polygons"]:
                xs.extend(p[0] for p in poly)
                ys.extend(p[1] for p in poly)

        if not xs or not ys:
            self.canvas.draw_idle()
            return

        xmin, xmax = min(xs), max(xs)
        ymin, ymax = min(ys), max(ys)
        xspan = max(1.0, xmax - xmin)
        yspan = max(1.0, ymax - ymin)
        span = max(xspan, yspan)

        # El slider expresa separación relativa al tamaño del escenario, no unidades
        # absolutas. En 0 todas las capas vuelven a coincidir.
        sep_ratio = float(self.sep_slider.value()) / 100.0
        step_z = span * 0.12 * sep_ratio
        if step_z <= 0:
            step_z = span * 0.00001

        show_labels = self.chk_labels.isChecked()

        for r in self._records:
            level = int(level_for(r))
            z = float(level) * step_z

            for poly in r["polygons"]:
                verts = [[(x, y, z) for x, y in poly]]
                collection = Poly3DCollection(
                    verts,
                    facecolors=r["color"],
                    edgecolors="#0f172a",
                    linewidths=0.9,
                    alpha=0.55,
                )
                self.ax.add_collection3d(collection)

            if show_labels:
                # Centro aproximado de todos los puntos de la figura.
                pts = [p for poly in r["polygons"] for p in poly]
                if pts:
                    cx = sum(p[0] for p in pts) / len(pts)
                    cy = sum(p[1] for p in pts) / len(pts)
                    self.ax.text(
                        cx,
                        cy,
                        z + step_z * 0.06,
                        f"{r['factor_id']} · {_short(r['name'], 18)}",
                        fontsize=7,
                        color="#0f172a",
                        ha="center",
                        va="bottom",
                    )

        margin = span * 0.05
        full_xlim = (xmin - margin, xmax + margin)
        # QGraphicsScene crece hacia abajo en Y; invertir conserva orientación del plano.
        full_ylim = (ymax + margin, ymin - margin)
        self._full_limits_xy = (full_xlim, full_ylim)

        if self._view_limits_xy is None:
            self.ax.set_xlim(*full_xlim)
            self.ax.set_ylim(*full_ylim)
        else:
            self.ax.set_xlim(*self._view_limits_xy[0])
            self.ax.set_ylim(*self._view_limits_xy[1])

        max_level = max(all_levels) if all_levels else 1
        zmax = max(step_z * (max_level + 1), span * 0.08)
        self.ax.set_zlim(0.0, zmax)
        self.ax.set_zticks([])

        try:
            z_aspect = max(0.35, min(1.8, (zmax / span) * 1.8))
            self.ax.set_box_aspect((xspan, yspan, span * z_aspect))
        except Exception:
            pass

        self.ax.view_init(elev=self._camera[0], azim=self._camera[1])

        # Leyenda de categorías presentes.
        cats = {}
        for r in self._records:
            key = _norm(r["category"])
            label = str(r["category"] or "Sin categoría")
            cats.setdefault(key, (label, r["color"]))
        handles = [
            Patch(facecolor=color, edgecolor="#0f172a", label=label, alpha=0.65)
            for label, color in cats.values()
        ]
        if handles:
            self.ax.legend(handles=handles, loc="upper right", fontsize=7)

        mode_name = "componente" if self.mode_combo.currentData() == "component" else "factor"
        self.stats_label.setText(
            f"{len(self._records)} factores · {len(level_labels)} capas · agrupación por {mode_name}."
        )

        lines = []
        for level in sorted(level_labels):
            members = [r for r in self._records if int(level_for(r)) == level]
            lines.append(f"Capa {level}: {level_labels[level]}")
            for r in sorted(members, key=lambda x: x["factor_id"]):
                lines.append(f"   ID {r['factor_id']} · {r['name']}")
            lines.append("")
        self.layers_text.setPlainText("\n".join(lines).strip())

        self.canvas.draw_idle()

    # ------------------------------------------------------------------
    # Navegación / cámara
    # ------------------------------------------------------------------
    def _capture_view_state(self):
        try:
            # Antes del primer render Axes3D todavía tiene límites genéricos 0..1;
            # no deben interpretarse como un zoom elegido por el usuario.
            if self.ax is None or not self._records or self._full_limits_xy is None:
                return
            self._camera = (float(self.ax.elev), float(self.ax.azim))
            self._view_limits_xy = (
                tuple(float(v) for v in self.ax.get_xlim3d()),
                tuple(float(v) for v in self.ax.get_ylim3d()),
            )
        except Exception:
            pass

    def _on_canvas_release(self, event):
        # Al terminar una rotación/pan guardamos el estado para futuros redibujos.
        self._capture_view_state()

    def _on_canvas_scroll(self, event):
        if event is None or getattr(event, "inaxes", None) is not self.ax:
            return
        direction = getattr(event, "button", None)
        if direction == "up":
            self._zoom_xy(0.82)
        elif direction == "down":
            self._zoom_xy(1.22)

    @staticmethod
    def _scaled_limits(limits, factor):
        a, b = float(limits[0]), float(limits[1])
        center = (a + b) / 2.0
        half = (b - a) * float(factor) / 2.0
        return (center - half, center + half)

    def _zoom_xy(self, factor):
        if self.ax is None or not self._records:
            return
        try:
            xlim = tuple(float(v) for v in self.ax.get_xlim3d())
            ylim = tuple(float(v) for v in self.ax.get_ylim3d())

            new_x = self._scaled_limits(xlim, factor)
            new_y = self._scaled_limits(ylim, factor)

            # Evitar zooms extremos que vuelvan la escena inutilizable.
            if self._full_limits_xy is not None:
                fx = abs(self._full_limits_xy[0][1] - self._full_limits_xy[0][0])
                nx = abs(new_x[1] - new_x[0])
                if fx > 0 and (nx < fx * 0.03 or nx > fx * 8.0):
                    return

            self.ax.set_xlim(*new_x)
            self.ax.set_ylim(*new_y)
            self._view_limits_xy = (new_x, new_y)
            self.canvas.draw_idle()
        except Exception:
            pass

    def _fit_view(self):
        if self.ax is None or self._full_limits_xy is None:
            return
        try:
            self._view_limits_xy = None
            self.ax.set_xlim(*self._full_limits_xy[0])
            self.ax.set_ylim(*self._full_limits_xy[1])
            self.canvas.draw_idle()
        except Exception:
            pass

    def _set_camera(self, elev, azim):
        self._camera = (float(elev), float(azim))
        try:
            self.ax.view_init(elev=self._camera[0], azim=self._camera[1])
            self.canvas.draw_idle()
        except Exception:
            pass

    def _on_projection_changed(self):
        # Cambiar proyección no debe modificar zoom ni orientación.
        self._capture_view_state()
        self._render_cached()

    def _reset_camera(self):
        self._camera = (24.0, -58.0)
        self._set_camera(*self._camera)
