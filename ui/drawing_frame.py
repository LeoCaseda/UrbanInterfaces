from PyQt5.QtWidgets import (QMainWindow, QAction, QDockWidget, QWidget, QVBoxLayout, QLineEdit, 
    QToolBar, QActionGroup, QFormLayout, QLabel, QSlider, QComboBox, QDoubleSpinBox, QPushButton, QFileDialog, QMessageBox)
from PyQt5.QtCore import Qt, QSettings, pyqtSignal
from PyQt5.QtGui import QIcon

from core.drawing_view import DrawingView
from core.data_manager import save_project, load_project
import os

class Drawing_Frame(QMainWindow):
    
    closed = pyqtSignal()
    
    def __init__(self, rules=None, parent = None):
        super().__init__(parent)
        self.rules = rules or {}
        self.view = DrawingView()
        self.setCentralWidget(self.view)

        # --- State ---
        self.settings = QSettings("ProyectoSimulacion", "DrawingApp")
        self.undo_stack = None  # placeholder for future QUndoStack
        icon_path = os.path.join(os.path.dirname(__file__), "..", "logo_interfases.ico")
        icon_path = os.path.abspath(icon_path)
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        # --- UI: Menus, Toolbars, Docks, Status ---
        self.create_options_menu()
        self.create_toolbars()
        self.create_docks()
        self.create_statusbar()
        self.create_input_box()
        
        
        self._apply_tool("Polyline", source="init")
        self.setWindowTitle("Shape App")
        self.resize(1200, 900)

        # --- Restore layout ---
        self._restore_window_state()

    def create_options_menu(self):
        menubar = self.menuBar()
        menu = menubar.addMenu("Opciones")

        act_show_props = menu.addAction("Mostrar Propiedades")
        act_show_props.triggered.connect(self._show_properties_dock)

        menu.addSeparator()

        act_open_bg = menu.addAction("Cargar imagen de fondo...")
        act_open_bg.triggered.connect(self.view.load_background_image)

        menu.addSeparator()

        act_save = menu.addAction("Guardar proyecto...")
        act_save.triggered.connect(self._save_project_dialog)

        act_open = menu.addAction("Abrir proyecto...")
        act_open.triggered.connect(self._open_project_dialog)


    def create_input_box(self):
        self.text_dock = QDockWidget("Valor numérico borde", self)
        self.text_dock.setFeatures(QDockWidget.NoDockWidgetFeatures)

        container = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(5)

        self.input_value = QLineEdit()
        self.input_value.setPlaceholderText("Ingrese un número")
        self.input_value.setFixedWidth(120)

        self.input_value.textChanged.connect(self.save_value)

        layout.addWidget(self.input_value, alignment=Qt.AlignTop)
        container.setLayout(layout)

        self.text_dock.setWidget(container)
        self.addDockWidget(Qt.RightDockWidgetArea, self.text_dock)

    def save_value(self):
        text = self.input_value.text().strip()
        if not text:
            return
        try:
            valor_numerico = float(text)
            self.view.set_edge_value(valor_numerico)
        except ValueError:
            # opcional: feedback visual, pero evitamos romper la UI
            pass


    # ---------------------------- Toolbars ----------------------------
    def create_toolbars(self):
        # Tools toolbar
        tb_tools = QToolBar("Herramientas", self)
        tb_tools.setMovable(True)
        self.addToolBar(Qt.TopToolBarArea, tb_tools)

        self.tools_group = QActionGroup(self)
        self.tools_group.setExclusive(True)

        self.act_select = QAction(QIcon(), "Selección (V)", self, checkable=True)
        self.act_poly   = QAction(QIcon(), "Polilínea (P)", self, checkable=True)
        self.act_free   = QAction(QIcon(), "Forma libre (F)", self, checkable=True)
        self.act_hand   = QAction(QIcon(), "Mano/Pan (H)", self, checkable=True)

        for a in (self.act_select, self.act_poly, self.act_free, self.act_hand):
            self.tools_group.addAction(a)
            tb_tools.addAction(a)

        # Default tool
        self.act_select.setChecked(True)
        
        # Connect tool changes
        for action, name in (
            (self.act_select, "Selección"),
            (self.act_poly,   "Polilínea"),
            (self.act_free,   "Forma libre"),
            (self.act_hand,   "Mano/Pan"),
        ):
            action.triggered.connect(
                lambda checked, n=name: checked and self._apply_tool(n, source="toolbar")
            )


        # Zoom toolbar
        tb_zoom = QToolBar("Zoom", self)
        tb_zoom.setMovable(True)
        self.addToolBar(Qt.TopToolBarArea, tb_zoom)

        self.act_zoom_in  = QAction("Zoom +", self)
        self.act_zoom_out = QAction("Zoom -", self)
        self.act_zoom_fit = QAction("100%", self)

        tb_zoom.addAction(self.act_zoom_out)
        tb_zoom.addAction(self.act_zoom_in)
        tb_zoom.addAction(self.act_zoom_fit)

        self.act_zoom_in.triggered.connect(lambda: (self.view.zoom_in_at_cursor(), self._update_zoom_label(self.view.get_zoom_percent())))
        self.act_zoom_out.triggered.connect(lambda: (self.view.zoom_out_at_cursor(), self._update_zoom_label(self.view.get_zoom_percent())))
        self.act_zoom_fit.triggered.connect(lambda: (self.view.zoom_to_percent_at(100), self._update_zoom_label(100)))

        # Edit toolbar (placeholders for future undo/redo)
        tb_edit = QToolBar("Edición", self)
        tb_edit.setMovable(True)
        self.addToolBar(Qt.TopToolBarArea, tb_edit)

        self.act_undo = QAction("Deshacer", self)
        self.act_redo = QAction("Rehacer", self)
        self.act_undo.setEnabled(False)
        self.act_redo.setEnabled(False)
        tb_edit.addAction(self.act_undo)
        tb_edit.addAction(self.act_redo)

        # Shortcuts
        self.act_select.setShortcut("V")
        self.act_poly.setShortcut("P")
        self.act_free.setShortcut("F")
        self.act_hand.setShortcut("H")
        self.act_zoom_in.setShortcut("Ctrl++")
        self.act_zoom_out.setShortcut("Ctrl+-")
        self.act_zoom_fit.setShortcut("Ctrl+1")  # 100%
        # Fit to view could be Ctrl+0 if implemented; we keep Ctrl+1 for 100%

    # ---------------------------- Docks ----------------------------
    def create_docks(self):
        # --- Dock de Propiedades (único) ---
        self.props_dock = QDockWidget("Propiedades", self)
        self.props_dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)

        panel = QWidget()
        v = QVBoxLayout(panel)
        v.setContentsMargins(10, 10, 10, 10)
        v.setSpacing(8)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)

        # Herramienta (Select / Polyline / Freehand / Pan)
        self.cmb_tool = QComboBox()
        self.cmb_tool.addItems(["Selección", "Polilínea", "Forma libre", "Mano/Pan"])
        form.addRow("Herramienta:", self.cmb_tool)

        # Color
        self.cmb_color = QComboBox()
        self.cmb_color.addItems(["Negro", "Rojo"])
        form.addRow("Color:", self.cmb_color)

        # Grosor
        self.sp_width = QDoubleSpinBox()
        self.sp_width.setRange(0.5, 20.0)
        self.sp_width.setSingleStep(0.5)
        self.sp_width.setValue(2.0)
        form.addRow("Grosor:", self.sp_width)

        v.addLayout(form)

        self.props_dock.setWidget(panel)
        self.addDockWidget(Qt.RightDockWidgetArea, self.props_dock)

        # --- Conexiones lógicas ---
        self.cmb_tool.currentIndexChanged.connect(self._on_tool_changed)
        self.cmb_color.currentIndexChanged.connect(self._on_color_changed)
        self.sp_width.valueChanged.connect(self.view.set_pen_width)

        # Permitir tabbed docks/animated (si más adelante agregás otros)
        self.setDockOptions(self.dockOptions() | QMainWindow.AllowTabbedDocks | QMainWindow.AnimatedDocks)

    # ---------------------------- Status bar ----------------------------
    def create_statusbar(self):
        sb = self.statusBar()
        self.lbl_coords = QLabel("x: — , y: —")
        self.lbl_zoom = QLabel("100%")
        self.slider_zoom = QSlider(Qt.Horizontal)
        self.slider_zoom.setMinimum(10)
        self.slider_zoom.setMaximum(400)
        self.slider_zoom.setSingleStep(5)
        self.slider_zoom.setValue(100)
        self.slider_zoom.setFixedWidth(160)
        self.slider_zoom.valueChanged.connect(lambda v: (self.view.zoom_to_percent_at(v), self._update_zoom_label(v)))
        
        sb.addPermanentWidget(self.lbl_coords)
        sb.addPermanentWidget(self.lbl_zoom)
        sb.addPermanentWidget(self.slider_zoom)
        self._update_zoom_label(self.view.get_zoom_percent())
        self.view.cursorMoved.connect(self._update_coords)


    def _update_coords(self, x: float, y: float):
        self.lbl_coords.setText(f"x: {x:.1f} , y: {y:.1f}")

    def _update_zoom_label(self, percent: float):
        self.lbl_zoom.setText(f"{percent:.0f}%")
        # Avoid feedback loops: only set if different
        val = int(percent)
        if abs(self.slider_zoom.value() - val) >= 1:
            self.slider_zoom.blockSignals(True)
            self.slider_zoom.setValue(val)
            self.slider_zoom.blockSignals(False)

    def _adjust_zoom(self, factor: float):
        # Leer zoom actual desde la vista (no desde la etiqueta)
        try:
            cur = self.view.get_zoom_percent()
        except Exception:
            cur = 100.0
        newp = max(10.0, min(400.0, cur * factor))
        self.view.zoom_to_percent(newp)
        # Actualizar label/slider explícitamente
        self._update_zoom_label(newp)

    
    def _apply_tool(self, tool_name: str, source: str = "combo"):
        # 1) Aplica en la vista
        if tool_name == "Selección":
            self.view.set_pan_mode(False)
            self.view.set_draw_mode("Select")
        elif tool_name == "Polilínea":
            self.view.set_pan_mode(False)
            self.view.set_draw_mode("Polyline")
        elif tool_name == "Forma libre":
            self.view.set_pan_mode(False)
            self.view.set_draw_mode("Freehand")
        elif tool_name == "Mano/Pan":
            self.view.set_pan_mode(True)

        # 2) Sincroniza toolbar
        def _set_checked_safely(action, checked):
            old = action.blockSignals(True)
            action.setChecked(checked)
            action.blockSignals(old)

        mapping = {
            "Selección": self.act_select,
            "Polilínea": self.act_poly,
            "Forma libre": self.act_free,
            "Mano/Pan": self.act_hand,
        }
        for name, act in mapping.items():
            _set_checked_safely(act, name == tool_name)

        # 3) Si el cambio vino de toolbar o init, actualizamos el combo
        if source in ("toolbar", "init"):
            idx = self.cmb_tool.findText(tool_name)
            if idx >= 0:
                old = self.cmb_tool.blockSignals(True)
                self.cmb_tool.setCurrentIndex(idx)
                self.cmb_tool.blockSignals(old)


    
    def _on_tool_changed(self, idx: int):
        txt = self.cmb_tool.currentText()
        self._apply_tool(txt, source="combo")


    def _on_color_changed(self, idx: int):
        txt = self.cmb_color.currentText()
        color = "Black" if txt == "Negro" else "Red"
        self.view.set_draw_color(color)


    # ---------------------------- Settings save/restore ----------------------------
    def _restore_window_state(self):
        geom = self.settings.value("geometry")
        state = self.settings.value("state")
        if geom is not None:
            self.restoreGeometry(geom)
        if state is not None:
            self.restoreState(state)
            
    def _show_properties_dock(self):
        self.props_dock.show()
        self.props_dock.raise_()

    def _save_project_dialog(self):
        path, _ = QFileDialog.getSaveFileName(self, "Guardar proyecto", "", "Proyecto (*.json)")
        if not path:
            return
        data = {
            "background_image": getattr(self.view, "file_path", None),
            # TODO: agregar shapes/propiedades cuando tengas serialización
        }
        try:
            save_project(data, path)
            QMessageBox.information(self, "Proyecto", "Proyecto guardado correctamente.")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo guardar el proyecto:\\n{e}")

    def _open_project_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, "Abrir proyecto", "", "Proyecto (*.json)")
        if not path:
            return
        try:
            data = load_project(path)
            bg = data.get("background_image")
            if bg:
                self.view.load_background_image_from_path(bg)
            QMessageBox.information(self, "Proyecto", "Proyecto cargado correctamente.")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo abrir el proyecto:\\n{e}")
    
    
    def closeEvent(self, event):
        # En vez de cerrar la app, sólo ocultamos y avisamos al controlador
        self.hide()
        self.closed.emit()
        event.accept()

