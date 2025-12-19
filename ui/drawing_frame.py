import sys
from PyQt5.QtWidgets import (QMainWindow, QAction, QDockWidget, QWidget, QVBoxLayout, QLineEdit, 
    QToolBar, QActionGroup, QFormLayout, QLabel, QSlider, QComboBox, QDoubleSpinBox, 
    QPushButton, QFileDialog, QMessageBox, QStyleFactory, QApplication, QGraphicsView)
from PyQt5.QtCore import Qt, QSettings, pyqtSignal
from PyQt5.QtGui import QIcon

# --- Importaciones Reales del Proyecto ---
try:
    from core.drawing_view import DrawingView
    from core.data_manager import save_project, load_project
except ImportError:
    print("Advertencia: No se pudieron importar los módulos 'core'. Usando simuladores (stubs).")
    # --- Stubs Mínimos para que el editor no marque error ---
    if 'DrawingView' not in locals(): 
        DrawingView = QGraphicsView 
        DrawingView.load_background_image = lambda self: print("Sim: Cargar imagen de fondo")
        DrawingView.set_edge_value = lambda self, v: print(f"Sim: set_edge_value {v}")
        DrawingView.get_zoom_percent = lambda self: 100.0
        DrawingView.zoom_in_at_cursor = lambda self: print("Sim: Zoom In")
        DrawingView.zoom_out_at_cursor = lambda self: print("Sim: Zoom Out")
        DrawingView.zoom_to_percent_at = lambda self, v: print(f"Sim: Zoom a {v}%")
        DrawingView.set_pan_mode = lambda self, v: print(f"Sim: Pan Mode {v}")
        DrawingView.set_draw_mode = lambda self, v: print(f"Sim: Draw Mode {v}")
        DrawingView.set_pen_width = lambda self, v: print(f"Sim: Pen Width {v}")
        DrawingView.set_draw_color = lambda self, v: print(f"Sim: Draw Color {v}")
        DrawingView.load_background_image_from_path = lambda self, p: print(f"Sim: Cargar desde {p}")
        DrawingView.cursorMoved = pyqtSignal(float, float)

    if 'save_project' not in locals(): save_project = lambda data, path: print(f"Sim: Guardar {path}")
    if 'load_project' not in locals(): load_project = lambda path: {"background_image": "sim/path.jpg"}

import os

class Drawing_Frame(QMainWindow):
    
    closed = pyqtSignal()
    
    def __init__(self, rules=None, parent = None):
        super().__init__(parent)
        
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        
        self.setStyle(QStyleFactory.create("Fusion"))
        self.setObjectName("DrawingFrame")
        
        self.rules = rules or {}
        self.view = DrawingView()
        self.setCentralWidget(self.view)

        # --- State ---
        self.settings = QSettings("ProyectoSimulacion", "DrawingApp")
        self.undo_stack = None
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
        
        self.setWindowTitle("Editor de Proyecto")
        self.resize(1200, 900)
        self._restore_window_state()
        
        self._apply_styles()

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
        self.text_dock.setObjectName("InputDock") # ID para QSS
        
        
        self.text_dock.setObjectName("DockValorBorde")

        container = QWidget()
        container.setObjectName("DockContainer") # ID para fondo
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(5)

        self.input_value = QLineEdit()
        self.input_value.setPlaceholderText("Ingrese un número")
        self.input_value.setFixedWidth(120)
        self.input_value.textChanged.connect(self.save_value)

        layout.addWidget(self.input_value, alignment=Qt.AlignTop)
        layout.addStretch() 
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
            pass

    # ---------------------------- Toolbars ----------------------------
    def create_toolbars(self):
        # Tools toolbar
        tb_tools = QToolBar("Herramientas", self)
        tb_tools.setMovable(True)
       
        tb_tools.setObjectName("ToolbarHerramientas")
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

        self.act_select.setChecked(True)
        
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
       
        tb_zoom.setObjectName("ToolbarZoom")
        self.addToolBar(Qt.TopToolBarArea, tb_zoom)

        self.act_zoom_in   = QAction("Zoom +", self)
        self.act_zoom_out  = QAction("Zoom -", self)
        self.act_zoom_fit  = QAction("100%", self)

        tb_zoom.addAction(self.act_zoom_out)
        tb_zoom.addAction(self.act_zoom_in)
        tb_zoom.addAction(self.act_zoom_fit)

        

        # Acciones de Zoom
        self.act_zoom_in.triggered.connect(self.view.zoom_in_at_cursor)
        self.act_zoom_out.triggered.connect(self.view.zoom_out_at_cursor)
        # Usamos lambda para pasar el 100 fijo
        self.act_zoom_fit.triggered.connect(lambda: self.view.zoom_to_percent_at(100))

        # CONEXIÓN CLAVE: Cuando la vista cambie el zoom (por teclado, mouse o botón), actualiza la etiqueta
        self.view.zoomChanged.connect(self._update_zoom_label)

        # Edit toolbar (placeholders for future undo/redo)
        tb_edit = QToolBar("Edición", self)
        tb_edit.setMovable(True)
        
        tb_edit.setObjectName("ToolbarEdicion")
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
        self.act_zoom_fit.setShortcut("Ctrl+1")

    # ---------------------------- Docks ----------------------------
    def create_docks(self):
        self.props_dock = QDockWidget("Propiedades", self)
       
        self.props_dock.setObjectName("DockPropiedades")
        self.props_dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)

        panel = QWidget()
        panel.setObjectName("DockContainer") # ID para fondo
        v = QVBoxLayout(panel)
        v.setContentsMargins(10, 10, 10, 10)
        v.setSpacing(8)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.setRowWrapPolicy(QFormLayout.WrapAllRows) # Ayuda al layout

        self.cmb_tool = QComboBox()
        self.cmb_tool.addItems(["Selección", "Polilínea", "Forma libre", "Mano/Pan"])
        form.addRow("Herramienta:", self.cmb_tool)

        self.cmb_color = QComboBox()
        self.cmb_color.addItems(["Negro", "Rojo"]) # Puedes añadir más colores
        form.addRow("Color:", self.cmb_color)

        self.sp_width = QDoubleSpinBox()
        self.sp_width.setRange(0.5, 20.0)
        self.sp_width.setSingleStep(0.5)
        self.sp_width.setValue(2.0)
        form.addRow("Grosor:", self.sp_width)

        v.addLayout(form)
        v.addStretch() # Empuja el formulario hacia arriba

        self.props_dock.setWidget(panel)
        self.addDockWidget(Qt.RightDockWidgetArea, self.props_dock)

        self.cmb_tool.currentIndexChanged.connect(self._on_tool_changed)
        self.cmb_color.currentIndexChanged.connect(self._on_color_changed)
        self.sp_width.valueChanged.connect(self.view.set_pen_width)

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

    def _update_zoom_label(self, percent):
            self.lbl_zoom.setText(f"{int(percent)}%")
            
            # Bloquear señales para evitar bucle infinito con el slider
            self.slider_zoom.blockSignals(True)
            self.slider_zoom.setValue(int(percent))
            self.slider_zoom.blockSignals(False)

    def _adjust_zoom(self, factor: float):
        try:
            cur = self.view.get_zoom_percent()
        except Exception:
            cur = 100.0
        newp = max(10.0, min(400.0, cur * factor))
        self.view.zoom_to_percent_at(newp)
        self._update_zoom_label(newp)

    def _apply_tool(self, tool_name: str, source: str = "combo"):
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
        }
        try:
            save_project(data, path)
            self._show_styled_message_box("Proyecto", "Proyecto guardado correctamente.")
        except Exception as e:
            self._show_styled_message_box("Error", f"No se pudo guardar el proyecto:\n{e}", QMessageBox.Critical)

    def _open_project_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, "Abrir proyecto", "", "Proyecto (*.json)")
        if not path:
            return
        try:
            data = load_project(path)
            bg = data.get("background_image")
            if bg:
                self.view.load_background_image_from_path(bg)
            self._show_styled_message_box("Proyecto", "Proyecto cargado correctamente.")
        except Exception as e:
            self._show_styled_message_box("Error", f"No se pudo abrir el proyecto:\n{e}", QMessageBox.Critical)

    def _show_styled_message_box(self, title: str, text: str, icon: QMessageBox.Icon = QMessageBox.Information):
        msg = QMessageBox(self)
        msg.setIcon(icon)
        msg.setWindowTitle(title)
        msg.setText(text)
        
        msg.setStyle(QStyleFactory.create("Fusion"))
        msg.setStyleSheet("""
            QMessageBox {
                background-color: #0f172a; /* slate-900 */
            }
            QLabel {
                color: #e2e8f0;       /* slate-200 */
                font-size: 14px;
            }
        """)

        ok_btn = msg.addButton(QMessageBox.Ok)
        ok_btn.setStyleSheet("""
            QPushButton {
                background-color: #2563eb;  /* blue-600 */
                color: white;
                border: 1px solid #1d4ed8;
                border-radius: 10px;
                padding: 8px 14px;
                font-weight: 600;
                min-width: 60px; /* Ancho mínimo */
            }
            QPushButton:hover  { background-color: #1d4ed8; }
            QPushButton:pressed{ background-color: #2563eb; }
        """)
        msg.exec_()
    
    
    def closeEvent(self, event):
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("state", self.saveState())
        
        self.closed.emit()
        event.accept()

    def _apply_styles(self):
        self.setStyleSheet("""
            QMainWindow#DrawingFrame {
                background: #0f172a; /* slate-900 */
            }
            
            /* --- Menú Superior (de rules_loader) --- */
            QMenuBar {
                background-color: #0f172a; /* slate-900 */
                color: #e2e8f0; /* slate-200 */
                border-bottom: 1px solid #334155; /* slate-700 */
            }
            QMenuBar::item {
                background: transparent;
                padding: 4px 10px;
                border-radius: 4px;
            }
            QMenuBar::item:selected {
                background-color: #1e293b; /* slate-800 */
            }
            QMenu {
                background-color: #1e293b; /* slate-800 */
                color: #e2e8f0; /* slate-200 */
                border: 1px solid #334155; /* slate-700 */
                padding: 4px;
            }
            QMenu::item {
                padding: 6px 24px;
                border-radius: 4px;
            }
            QMenu::item:selected {
                background-color: #2563eb; /* blue-600 */
                color: white;
            }
            QMenu::separator {
                height: 1px;
                background: #334155; /* slate-700 */
                margin: 4px 0px;
            }
            
            /* --- Barras de Herramientas (QToolBar) --- */
            QToolBar {
                background: #0f172a; /* slate-900 */
                border-bottom: 1px solid #334155; /* slate-700 */
                padding: 4px;
                spacing: 4px;
            }
            /* Botones de la barra de herramientas */
            QToolButton {
                padding: 6px 8px;
                border-radius: 6px;
                background: transparent;
                color: #e2e8f0; /* slate-200 */
                font-weight: 500;
            }
            QToolButton:hover {
                background: #1e293b; /* slate-800 */
            }
            QToolButton:checked {
                background: #2563eb; /* blue-600 */
                color: white;
            }
            QToolButton:disabled {
                color: #475569; /* slate-600 */
            }
            
            /* --- Paneles Flotantes (QDockWidget) --- */
            QDockWidget {
                color: #e2e8f0; /* slate-200 */
                font-weight: 600;
            }
            QDockWidget::title {
                background: #1e293b; /* slate-800 */
                color: #e2e8f0;
                padding: 6px 10px;
                border-radius: 0px;
                border-bottom: 1px solid #334155; /* slate-700 */
            }
            /* Contenido de los Docks */
            QDockWidget QWidget#DockContainer {
                background: #0b1220; /* Más oscuro */
                border: 0px;
            }
            
            /* --- Barra de Estado (QStatusBar) --- */
            QStatusBar {
                background: #0f172a;
                border-top: 1px solid #334155; /* slate-700 */
                color: #94a3b8; /* slate-400 */
                font-size: 12px;
            }
            QStatusBar QLabel {
                color: #94a3b8; /* slate-400 */
                font-size: 12px;
                padding: 0 5px;
            }
            
            /* --- Slider (QSlider) --- */
            QSlider::groove:horizontal {
                border: 1px solid #334155; /* slate-700 */
                background: #1e293b; /* slate-800 */
                height: 8px;
                border-radius: 4px;
                margin: 2px 0;
            }
            QSlider::handle:horizontal {
                background: #e2e8f0; /* slate-200 */
                border: 1px solid #94a3b8; /* slate-400 */
                width: 14px;
                margin: -4px 0; /* Centra el handle */
                border-radius: 7px;
            }
            QSlider::add-page:horizontal {
                background: #1e293b; /* slate-800 */
            }
            QSlider::sub-page:horizontal {
                background: #2563eb; /* blue-600 */
                border-radius: 4px;
            }
            
            /* --- Lienzo (QGraphicsView) --- */
            QGraphicsView {
                background-color: #0b1220; /* Fondo del lienzo */
                border: 1px solid #334155; /* slate-700 */
                border-radius: 0px;
            }
            
            /* --- Estilos Globales de Controles --- */
            QLabel {
                color: #e2e8f0; /* slate-200 */
                font-size: 14px;
            }
            /* Etiquetas de Formularios (en Docks) */
            QFormLayout QLabel {
                color: #cbd5e1; /* slate-300 */
                font-size: 13px;
                font-weight: 500;
                padding-top: 4px;
            }

            QLineEdit, QComboBox, QDoubleSpinBox {
                background: #111827; /* gray-900 */
                color: #e5e7eb; /* gray-200 */
                border: 1px solid #334155; /* slate-700 */
                border-radius: 8px;
                padding: 6px 8px;
                font-size: 13px;
            }
            QComboBox::drop-down { border: 0px; }
            
            QComboBox QAbstractItemView {
                background: #1e293b; /* slate-800 */
                color: #e5e7eb;
                border: 1px solid #334155; /* slate-700 */
                selection-background-color: #2563eb; /* blue-600 */
            }
            
            /* --- Tooltips --- */
            QToolTip {
                background: #111827;
                color: #e5e7eb;
                border: 1px solid #374151;
            }
        """)

