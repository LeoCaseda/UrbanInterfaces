import sys
import shutil 
import os
import json

from PyQt5.QtWidgets import (
    QMainWindow, QAction, QDockWidget, QWidget, QVBoxLayout, QLineEdit, 
    QToolBar, QActionGroup, QFormLayout, QLabel, QSlider, QComboBox, 
    QDoubleSpinBox, QSpinBox, QCheckBox, QPushButton, QFileDialog, 
    QMessageBox, QStyleFactory, QApplication, QGraphicsView, QUndoStack, QInputDialog
)
from PyQt5.QtCore import Qt, QSettings, pyqtSignal
from PyQt5.QtGui import QIcon

from ui.custom_file_dialog import CustomFileSelector as QFileDialog

# --- Importaciones Reales del Proyecto ---
try:
    from .drawing_view import DrawingView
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
        # Señal simulada si no existe en la clase real importada
        if not hasattr(DrawingView, 'zoomChanged'):
            DrawingView.zoomChanged = pyqtSignal(float)

import os

class Drawing_Frame(QMainWindow):
    
    closed = pyqtSignal()
    
    def __init__(self, rules=None, parent = None):
        super().__init__(parent)
        
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setStyle(QStyleFactory.create("Fusion"))
        self.setObjectName("DrawingFrame")
         
        self.rules = rules or {}
        
        # Extraemos la lista de factores del diccionario de reglas cargado
        # Si no hay, pasamos una lista vacía o None
        lista_factores = self.rules.get("factores", [])
        
        # Convertir claves de json (str) a int para el mapa
        meta_raw = self.rules.get("metadata_categorias", {})
        mapa_categorias = {int(k): v for k,v in meta_raw.items()}
        
        self.view = DrawingView(
            parent=self, 
            enable_drawing=True, 
            current_factors=lista_factores,
            categories_map=mapa_categorias
        )
        self.view.selectedShapeChanged.connect(self._on_selected_shape_changed)
        self.setCentralWidget(self.view)
        
        self.undo_stack = QUndoStack(self)
        # 2. Pasarle la pila a la vista para que pueda guardar acciones
        if hasattr(self.view, 'set_undo_stack'):
            self.view.set_undo_stack(self.undo_stack)

        # --- State ---
        self.settings = QSettings("ProyectoSimulacion", "DrawingApp")
        icon_path = os.path.join(os.path.dirname(__file__), "..", "logo_interfases.ico")
        icon_path = os.path.abspath(icon_path)
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        # --- UI: Menus, Toolbars, Docks, Status ---
        self.create_options_menu()
        self.create_toolbars()
        self.create_docks() # Ahora crea los paneles dinámicos
        self.create_statusbar()
        self.create_input_box()
        
        # Iniciar herramienta por defecto
        self._apply_tool("Selección", source="init")
        
        self.setWindowTitle("Editor de Proyecto")
        self.resize(1200, 900)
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
        self.text_dock.setObjectName("InputDock") 
        self.text_dock.setObjectName("DockValorBorde")

        container = QWidget()
        container.setObjectName("DockContainer") 
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(5)

        self.input_value = QLineEdit()
        self.input_value.setPlaceholderText("Ingrese un número")
        self.input_value.setFixedWidth(120)
        self.input_value.textChanged.connect(self.save_value)

        self.lbl_edge_preview = QLabel("Próximo tramo: negro | valor: 0")
        self.lbl_edge_preview.setWordWrap(True)

        self.lbl_edge_hint = QLabel(
            "El valor ingresado se aplicará al próximo tramo dibujado."
        )
        self.lbl_edge_hint.setWordWrap(True)
        self.lbl_edge_hint.setObjectName("Subtitle")

        # Ahora sí seteamos el valor inicial
        self.input_value.setText("0")

        self.btn_apply_edge_to_shape = QPushButton("Aplicar a figura seleccionada")
        self.btn_apply_edge_to_shape.setObjectName("Ghost")
        self.btn_apply_edge_to_shape.clicked.connect(
            self._apply_edge_value_to_selected_shape
        )

        self.chk_segment_paint_mode = QCheckBox("Modo pincel de segmentos")
        self.chk_segment_paint_mode.setToolTip(
            "Con este modo activo, hacé clic o arrastrá sobre segmentos base "
            "para aplicar el valor de borde actual."
        )
        self.chk_segment_paint_mode.toggled.connect(self._toggle_segment_paint_mode)

        self.lbl_segment_paint_hint = QLabel(
            "Pincel: clic o arrastre sobre segmentos base para aplicar el valor actual."
        )
        self.lbl_segment_paint_hint.setWordWrap(True)
        self.lbl_segment_paint_hint.setObjectName("Subtitle")
        self.lbl_segment_paint_hint.setVisible(False)

        layout.addWidget(self.chk_segment_paint_mode)
        layout.addWidget(self.lbl_segment_paint_hint)

        layout.addWidget(self.input_value, alignment=Qt.AlignTop)
        layout.addWidget(self.lbl_edge_preview)
        layout.addWidget(self.lbl_edge_hint)
        layout.addWidget(self.btn_apply_edge_to_shape)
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
            self._update_edge_preview(valor_numerico)

            # Sincronizar combo Color con el valor numérico.
            if hasattr(self, "cmb_color"):
                self.cmb_color.blockSignals(True)
                self.cmb_color.setCurrentText("Rojo" if valor_numerico > 0 else "Negro")
                self.cmb_color.blockSignals(False)

            if hasattr(self, "chk_segment_paint_mode") and self.chk_segment_paint_mode.isChecked():
                self.view.set_edge_value(valor_numerico)

        except ValueError:
            if hasattr(self, "lbl_edge_preview"):
                self.lbl_edge_preview.setText("Valor inválido")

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

        # Conexiones de Zoom (usando las señales/slots de DrawingView si existen, o lambdas seguros)
        self.act_zoom_in.triggered.connect(lambda: self._safe_view_zoom("zoom_in_at_cursor"))
        self.act_zoom_out.triggered.connect(lambda: self._safe_view_zoom("zoom_out_at_cursor"))
        self.act_zoom_fit.triggered.connect(lambda: self._safe_view_zoom("zoom_to_percent_at", 100))

        # Edit toolbar
        tb_edit = QToolBar("Edición", self)
        tb_edit.setMovable(True)
        tb_edit.setObjectName("ToolbarEdicion")
        self.addToolBar(Qt.TopToolBarArea, tb_edit)

        # Shortcuts
        self.act_select.setShortcut("V")
        self.act_poly.setShortcut("P")
        self.act_free.setShortcut("F")
        self.act_hand.setShortcut("H")
        self.act_zoom_in.setShortcut("Ctrl++")
        self.act_zoom_out.setShortcut("Ctrl+-")
        self.act_zoom_fit.setShortcut("Ctrl+1")

    def _safe_view_zoom(self, method_name, *args):
        """Helper para llamar métodos de zoom y actualizar etiqueta de forma segura."""
        if hasattr(self.view, method_name):
            getattr(self.view, method_name)(*args)
            if hasattr(self.view, "get_zoom_percent"):
                self._update_zoom_label(self.view.get_zoom_percent())

    # ---------------------------- DOCKS DINÁMICOS ----------------------------
    def create_docks(self):
        self.props_dock = QDockWidget("Propiedades", self)
        self.props_dock.setObjectName("DockPropiedades")
        self.props_dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)

        # Contenedor principal del dock
        container = QWidget()
        container.setObjectName("DockContainer")
        self.dock_layout = QVBoxLayout(container)
        self.dock_layout.setContentsMargins(10, 10, 10, 10)
        self.dock_layout.setSpacing(15)

        # 1. Grupo Herramienta (Siempre Visible)
        lbl_tool = QLabel("Herramienta:")
        self.cmb_tool = QComboBox()
        self.cmb_tool.addItems(["Selección", "Polilínea", "Forma libre", "Mano/Pan"])
        self.cmb_tool.currentIndexChanged.connect(lambda: self._apply_tool(self.cmb_tool.currentText(), "combo"))
        
        self.dock_layout.addWidget(lbl_tool)
        self.dock_layout.addWidget(self.cmb_tool)

        # 2. Grupo Apariencia (Color/Grosor) - Contenedor para mostrar/ocultar
        self.group_appearance = QWidget()
        lay_app = QVBoxLayout(self.group_appearance)
        lay_app.setContentsMargins(0, 0, 0, 0)
        lay_app.setSpacing(8)
        
        self.cmb_color = QComboBox()
        self.cmb_color.addItems(["Negro", "Rojo"])
        self.cmb_color.currentIndexChanged.connect(self._on_color_changed)
        
        self.sp_width = QDoubleSpinBox()
        self.sp_width.setRange(0.5, 20.0)
        self.sp_width.setSingleStep(0.5)
        self.sp_width.setValue(2.0)
        self.sp_width.valueChanged.connect(self.view.set_pen_width)

        lay_app.addWidget(QLabel("Color del próximo tramo:"))
        lay_app.addWidget(self.cmb_color)
        lbl_color_hint = QLabel(
            "El color se deriva del valor de borde: rojo si es positivo, negro si es 0 o negativo."
        )
        lbl_color_hint.setWordWrap(True)
        lbl_color_hint.setObjectName("Subtitle")
        lay_app.addWidget(lbl_color_hint)
        lay_app.addWidget(QLabel("Grosor:"))
        lay_app.addWidget(self.sp_width)
        
        self.dock_layout.addWidget(self.group_appearance)

        # 3. Grupo Opciones Freehand (Controles avanzados)
        self.group_freehand = self._create_freehand_controls()
        self.dock_layout.addWidget(self.group_freehand)

        self.dock_layout.addStretch() # Empuja todo hacia arriba

        self.props_dock.setWidget(container)
        self.addDockWidget(Qt.RightDockWidgetArea, self.props_dock)

    def _create_freehand_controls(self):
        """Crea el panel de opciones específicas para Forma libre."""
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # ------------------------------------------------------------
        # 1) Control simple para usuarios no técnicos
        # ------------------------------------------------------------
        lbl_preset = QLabel("Detalle del contorno:")
        self.cmb_freehand_preset = QComboBox()
        self.cmb_freehand_preset.addItems([
            "Muy fiel",
            "Equilibrado",
            "Simplificado",
            "Personalizado"
        ])
        self.cmb_freehand_preset.setCurrentText("Equilibrado")
        self.cmb_freehand_preset.setToolTip(
            "Define cuántos detalles conserva la figura dibujada a mano alzada."
        )
        self.cmb_freehand_preset.currentTextChanged.connect(
            self._on_freehand_preset_changed
        )

        layout.addWidget(lbl_preset)
        layout.addWidget(self.cmb_freehand_preset)

        self.lbl_freehand_edge_warning = QLabel(
            "Nota: se recomienda ajustar primero la forma del contorno "
            "y después editar los valores de borde. "
            "Si modifica el detalle del contorno, la distancia mínima o RDP "
            "luego de pintar segmentos, algunos valores de borde pueden reiniciarse."
        )
        self.lbl_freehand_edge_warning.setWordWrap(True)
        self.lbl_freehand_edge_warning.setObjectName("Subtitle")
        self.lbl_freehand_edge_warning.setStyleSheet(
            "color: #fbbf24; font-size: 12px; padding: 6px;"
            "border: 1px solid #92400e; border-radius: 6px;"
            "background-color: rgba(120, 53, 15, 80);"
        )

        layout.addWidget(self.lbl_freehand_edge_warning)

        # ------------------------------------------------------------
        # 2) Suavizado, suficientemente simple para dejarlo visible
        # ------------------------------------------------------------
        self.spin_chaikin = QSpinBox()
        self.spin_chaikin.setRange(0, 3)
        self.spin_chaikin.setValue(0)
        self.spin_chaikin.setToolTip(
            "0 = sin suavizado. 3 = suavizado más alto."
        )
        self.spin_chaikin.valueChanged.connect(
            lambda v: self._set_freehand_attr("chaikin", v)
        )

        layout.addWidget(QLabel("Suavizado de borde:"))
        layout.addWidget(self.spin_chaikin)

        # ------------------------------------------------------------
        # 3) Modo avanzado: parámetros técnicos
        # ------------------------------------------------------------
        self.chk_freehand_advanced = QCheckBox("Mostrar parámetros técnicos")
        self.chk_freehand_advanced.setChecked(False)
        self.chk_freehand_advanced.toggled.connect(
            self._set_freehand_advanced_visible
        )
        layout.addWidget(self.chk_freehand_advanced)

        self.advanced_freehand_widgets = []

        def add_advanced_param(label, widget):
            lbl = QLabel(label)
            layout.addWidget(lbl)
            layout.addWidget(widget)
            self.advanced_freehand_widgets.append(lbl)
            self.advanced_freehand_widgets.append(widget)

        # Distancia mínima
        self.spin_min = QDoubleSpinBox()
        self.spin_min.setRange(0.1, 50.0)
        self.spin_min.setValue(2.0)
        self.spin_min.setSingleStep(0.5)
        self.spin_min.setToolTip(
            "Elimina puntos demasiado cercanos entre sí. "
            "Valores más altos simplifican más el trazo."
        )
        self.spin_min.valueChanged.connect(
            lambda v: self._set_freehand_attr("min_step", v)
        )
        add_advanced_param("Distancia mínima entre puntos (px):", self.spin_min)

        # RDP epsilon
        self.spin_rdp = QDoubleSpinBox()
        self.spin_rdp.setRange(0.1, 50.0)
        self.spin_rdp.setValue(3.0)
        self.spin_rdp.setSingleStep(0.5)
        self.spin_rdp.setToolTip(
            "Controla cuánto se simplifica la figura. "
            "Valores más altos reducen más puntos."
        )
        self.spin_rdp.valueChanged.connect(
            lambda v: self._set_freehand_attr("rdp_eps", v)
        )
        add_advanced_param("Simplificación RDP (epsilon, px):", self.spin_rdp)

        # Ocultar técnicos por defecto
        self._set_freehand_advanced_visible(False)

        return container
    

    def _freehand_presets(self):
        """
        Presets simples para usuarios no técnicos.

        min_step:
            distancia mínima entre puntos capturados.

        rdp_eps:
            nivel de simplificación geométrica.
        """
        return {
            "Muy fiel": {
                "min_step": 1.0,
                "rdp_eps": 1.5,
            },
            "Equilibrado": {
                "min_step": 2.0,
                "rdp_eps": 3.0,
            },
            "Simplificado": {
                "min_step": 4.0,
                "rdp_eps": 6.0,
            },
        }


    def _set_freehand_advanced_visible(self, visible: bool):
        """
        Muestra u oculta los parámetros técnicos de Freehand.
        """
        for w in getattr(self, "advanced_freehand_widgets", []):
            try:
                w.setVisible(bool(visible))
            except Exception:
                pass


    def _on_freehand_preset_changed(self, preset_name: str):
        """
        Aplica un preset visual de simplificación.

        Si el usuario elige 'Personalizado', no se toca nada.
        """
        if preset_name == "Personalizado":
            return

        presets = self._freehand_presets()
        preset = presets.get(preset_name)

        if not preset:
            return

        item = self._current_freehand_item()

        if item is not None:
            if not self._confirm_freehand_simplification_change(item):
                self._restore_freehand_controls_from_item(item)
                return

        min_step = float(preset["min_step"])
        rdp_eps = float(preset["rdp_eps"])

        self.spin_min.blockSignals(True)
        self.spin_rdp.blockSignals(True)

        try:
            self.spin_min.setValue(min_step)
            self.spin_rdp.setValue(rdp_eps)
        finally:
            self.spin_min.blockSignals(False)
            self.spin_rdp.blockSignals(False)

        # Para evitar dos confirmaciones, aplicamos directo luego de haber confirmado.
        self._set_freehand_attr_without_confirmation("min_step", min_step)
        self._set_freehand_attr_without_confirmation("rdp_eps", rdp_eps)

        try:
            self._sync_preset_combo_from_values()
        except Exception:
            pass


    def _sync_preset_combo_from_values(self):
        """
        Sincroniza el combo de preset según los valores actuales.
        Si no coinciden exactamente con un preset, muestra 'Personalizado'.
        """
        if not hasattr(self, "cmb_freehand_preset"):
            return

        min_step = round(float(self.spin_min.value()), 3)
        rdp_eps = round(float(self.spin_rdp.value()), 3)

        selected = "Personalizado"

        for name, values in self._freehand_presets().items():
            p_min = round(float(values["min_step"]), 3)
            p_rdp = round(float(values["rdp_eps"]), 3)

            if min_step == p_min and rdp_eps == p_rdp:
                selected = name
                break

        self.cmb_freehand_preset.blockSignals(True)
        try:
            self.cmb_freehand_preset.setCurrentText(selected)
        finally:
            self.cmb_freehand_preset.blockSignals(False)
    

    def _on_selected_shape_changed(self, item):
        """
        Cuando el usuario selecciona una figura, setea los controles con los params
        de esa figura. Cuando no hay figura seleccionada, muestra los defaults,
        pero SIN disparar valueChanged.
        """

        self.spin_min.blockSignals(True)
        self.spin_rdp.blockSignals(True)
        self.spin_chaikin.blockSignals(True)

        if hasattr(self, "cmb_freehand_preset"):
            self.cmb_freehand_preset.blockSignals(True)

        try:
            if item is None:
                self.spin_min.setValue(
                    float(getattr(self.view, "freehand_min_step_default", 2.0))
                )
                self.spin_rdp.setValue(
                    float(getattr(self.view, "freehand_rdp_eps_default", 3.0))
                )
                self.spin_chaikin.setValue(
                    int(getattr(self.view, "freehand_chaikin_default", 0))
                )
            else:
                min_step = float(getattr(item, "min_step", 2.0))
                rdp_eps = float(getattr(item, "rdp_eps", 3.0))
                chaikin = int(getattr(item, "chaikin", 0))

                self.spin_min.setValue(min_step)
                self.spin_rdp.setValue(rdp_eps)
                self.spin_chaikin.setValue(chaikin)

        finally:
            self.spin_min.blockSignals(False)
            self.spin_rdp.blockSignals(False)
            self.spin_chaikin.blockSignals(False)

            if hasattr(self, "cmb_freehand_preset"):
                self.cmb_freehand_preset.blockSignals(False)

        self._sync_preset_combo_from_values()


    def _set_freehand_attr(self, attr_name, value):
        v = self.view

        # 1) Primero: figura seleccionada
        item = getattr(v, "_selected_shape", None)

        # 2) Si no hay seleccionada: item activo mientras se está dibujando
        if item is None:
            item = getattr(v, "editable_item", None)

        # Si hay figura, modificamos esa figura
        if item is not None:
            
             # Aviso PREVENTIVO:
            # RDP y distancia mínima reconstruyen handles base.
            # Si la figura ya tiene bordes personalizados, pedimos confirmación antes.
            if attr_name in ("min_step", "rdp_eps"):
                if not self._confirm_freehand_simplification_change(item):
                    self._restore_freehand_controls_from_item(item)
                    return
            
            if attr_name == "min_step":
                if hasattr(item, "set_min_step"):
                    item.set_min_step(float(value))
                else:
                    item.min_step = float(value)

            elif attr_name == "rdp_eps":
                if hasattr(item, "set_rdp_eps"):
                    item.set_rdp_eps(float(value))
                else:
                    item.rdp_eps = float(value)

            elif attr_name == "chaikin":
                if hasattr(item, "set_chaikin"):
                    item.set_chaikin(int(value))
                else:
                    item.chaikin = int(value)

            try:
                self.view.show_intersections()
            except Exception:
                pass

            self._sync_preset_combo_from_values()
            return

        # Si NO hay figura seleccionada ni activa, recién ahí cambiamos defaults
        if attr_name == "min_step":
            v.set_freehand_min_step(float(value))
        elif attr_name == "rdp_eps":
            v.set_freehand_rdp(float(value))
        elif attr_name == "chaikin":
            v.set_freehand_chaikin(int(value))

        self._sync_preset_combo_from_values()



    def _on_editable_toggled(self, checked):
        """Actualiza texto del botón y llama a la lógica."""
        self.btn_editable.setText(f"Modo editable: {'ON' if checked else 'OFF'}")
        
        # Intentamos llamar a setEditableMode en el view o set_editable en el tool
        if hasattr(self.view, 'setEditableMode'):
            self.view.setEditableMode(checked)
        elif hasattr(self.view, 'freehand') and hasattr(self.view.freehand, 'set_editable'):
            self.view.freehand.set_editable(checked)


    def _call_freehand_method(self, method_name, *args):
        """Intenta llamar un método en el objeto freehand del view."""
        tool = None
        if hasattr(self.view, 'freehand'): tool = self.view.freehand
        elif hasattr(self.view, 'freehand_tool'): tool = self.view.freehand_tool
        
        if tool and hasattr(tool, method_name):
            getattr(tool, method_name)(*args)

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
        
        # Conectar señales con chequeo seguro
        if hasattr(self.view, 'cursorMoved'):
            self.view.cursorMoved.connect(self._update_coords)
        if hasattr(self.view, 'zoomChanged'):
            self.view.zoomChanged.connect(self._update_zoom_label)

    def _update_coords(self, x: float, y: float):
        self.lbl_coords.setText(f"x: {x:.1f} , y: {y:.1f}")

    def _update_zoom_label(self, percent: float):
        self.lbl_zoom.setText(f"{int(percent)}%")
        val = int(percent)
        if abs(self.slider_zoom.value() - val) >= 1:
            self.slider_zoom.blockSignals(True)
            self.slider_zoom.setValue(val)
            self.slider_zoom.blockSignals(False)

    def _apply_tool(self, tool_name: str, source: str = "combo"):
        # 1. Sincronizar UI (Combo y Toolbar)
        if source != "combo":
            idx = self.cmb_tool.findText(tool_name)
            if idx >= 0:
                self.cmb_tool.blockSignals(True)
                self.cmb_tool.setCurrentIndex(idx)
                self.cmb_tool.blockSignals(False)
        
        actions = {"Selección": self.act_select, "Polilínea": self.act_poly, 
                   "Forma libre": self.act_free, "Mano/Pan": self.act_hand}
        if tool_name in actions: 
            actions[tool_name].setChecked(True)

        # 2. Configurar la Vista
        is_pan = (tool_name == "Mano/Pan")
        self.view.set_pan_mode(is_pan)
        
        # Asumiendo que DrawingView tiene setFreehandMode o set_draw_mode
        if hasattr(self.view, 'setFreehandMode'):
            self.view.setFreehandMode(tool_name == "Forma libre")
        
        mode_map = {"Selección": "Select", "Polilínea": "Polyline", 
                    "Forma libre": "Freehand", "Mano/Pan": "Pan"}
        target_mode = mode_map.get(tool_name, "Select")
        self.view.set_draw_mode(target_mode)

        # 3. ACTUALIZAR VISIBILIDAD DEL DOCK
        self._update_dock_visibility(tool_name)

    def _update_dock_visibility(self, tool_name):
        """Muestra u oculta widgets del dock según la herramienta."""
        
        # Ocultar todo por defecto
        self.group_appearance.hide()
        self.group_freehand.hide()

        # Lógica de visibilidad
        if tool_name == "Polilínea":
            self.group_appearance.show()
            
        elif tool_name == "Forma libre":
            self.group_appearance.show()
            self.group_freehand.show()
            
        # Selección y Mano no muestran grupos extra (solo la herramienta arriba)

    def _on_tool_changed(self, idx: int):
        txt = self.cmb_tool.currentText()
        self._apply_tool(txt, source="combo")

    def _on_color_changed(self, idx: int):
        """
        El combo de color funciona como atajo del valor de borde:

        - Negro -> valor 0
        - Rojo  -> valor 1

        El color real siempre se deriva del valor de borde.
        """
        txt = self.cmb_color.currentText()

        value = 1.0 if txt == "Rojo" else 0.0

        # Actualizar campo numérico sin generar inconsistencias.
        if hasattr(self, "input_value"):
            self.input_value.blockSignals(True)
            self.input_value.setText(str(int(value)))
            self.input_value.blockSignals(False)

        try:
            self.view.set_edge_value(value)
        except Exception:
            pass

        try:
            self._update_edge_preview(value)
        except Exception:
            pass

    # ---------------------------- Settings save/restore ----------------------------
    def _restore_window_state(self):
        geom = self.settings.value("geometry")
        state = self.settings.value("state")
        if geom is not None: self.restoreGeometry(geom)
        if state is not None: self.restoreState(state)
            
    def _show_properties_dock(self):
        self.props_dock.show()
        self.props_dock.raise_()

#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   PROYECTO: GUARDAR Y CARGAR (JSON)   ///////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////

    def _save_project_dialog(self):
        """
        Manejador del botón Guardar:
        OBLIGA al usuario a guardar en la carpeta '/projects' de la raíz.
        """
        # 1. Definir rutas base
        try:
            project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
            projects_dir = os.path.join(project_root, "projects")
            os.makedirs(projects_dir, exist_ok=True)

            # --- CORRECCIÓN VISUAL: Crear instancia de Diálogo para poder aplicar ESTILOS ---
            dialog = QInputDialog(self)
            dialog.setWindowTitle("Guardar Proyecto")
            dialog.setLabelText("Nombre del proyecto (se guardará en /projects):")
            dialog.setInputMode(QInputDialog.TextInput)
            
            
            # Ejecutar diálogo
            ok = dialog.exec_()
            nombre = dialog.textValue()
            
            if not ok or not nombre.strip():
                return # Cancelado o vacío

            # --- FIN DEL BLOQUE DEL DIÁLOGO ---

            # Asegurar extensión .json
            if not nombre.lower().endswith(".json"):
                nombre += ".json"
            
            # Ruta completa forzada
            final_path = os.path.join(projects_dir, nombre)

            # 3. Verificar si ya existe para pedir confirmación de sobrescritura
            if os.path.exists(final_path):
                reply = self._show_styled_question(
                    "Sobrescribir", 
                    f"El proyecto '{nombre}' ya existe.\n¿Desea sobrescribirlo?"
                )
                if reply != QMessageBox.Yes:
                    return

            # ---------------------------------------------------------
            # LOGICA DE GUARDADO (Igual que antes, gestionando imágenes)
            # ---------------------------------------------------------
            
            # A. Obtener datos
            project_data = self.view.get_scene_data()
            
            # B. Gestionar Imagen (Centralizar en /imagenes)
            bg_path_origen = getattr(self.view, "file_path", None)
            
            if bg_path_origen and os.path.exists(bg_path_origen):
                imagenes_central_dir = os.path.join(project_root, "imagenes")
                os.makedirs(imagenes_central_dir, exist_ok=True)
                
                nombre_img = os.path.basename(bg_path_origen)
                destino_img = os.path.join(imagenes_central_dir, nombre_img)
                
                # Copiar imagen si es necesario
                if os.path.abspath(bg_path_origen) != os.path.abspath(destino_img):
                    try:
                        import shutil
                        shutil.copy2(bg_path_origen, destino_img)
                    except Exception as e:
                        print(f"Error copiando imagen: {e}")

                # C. Guardar ruta limpia "imagenes/foto.jpg"
                ruta_limpia = os.path.join("imagenes", nombre_img)
                # Normalizamos slashes para JSON (opcional pero recomendable)
                project_data["background_image"] = ruta_limpia.replace("\\", "/")
                
                # Actualizar vista
                self.view.file_path = destino_img

            # 4. Escribir JSON en la ruta forzada
            with open(final_path, 'w', encoding='utf-8') as f:
                json.dump(project_data, f, indent=4)
                
            self._show_styled_message_box("Éxito", f"Proyecto guardado en:\n{nombre}")

        except Exception as e:
            print(f"Error guardando: {e}")
            import traceback
            traceback.print_exc()
            self._show_styled_message_box("Error", f"No se pudo guardar:\n{e}", QMessageBox.Critical)
            
                   
    def _open_project_dialog(self):
        """Manejador del botón Abrir: Reconstruye la ruta absoluta de la imagen."""
        path, _ = QFileDialog.getOpenFileName(self, "Abrir proyecto", "", "Proyecto (*.json)")
        if not path: 
            return
            
        try:
            # 1. Leer disco
            with open(path, 'r', encoding='utf-8') as f:
                project_data = json.load(f)
            
            # 2. Restaurar imagen de fondo
            rel_bg_path = project_data.get("background_image")
            
            if rel_bg_path:
                project_dir = os.path.dirname(path)
                abs_bg_path = os.path.abspath(os.path.join(project_dir, rel_bg_path))
                
                # Verificamos si existe la reconstruida
                if os.path.exists(abs_bg_path):
                    self.view.load_background_image_from_path(abs_bg_path)
                # Fallback: por si es un proyecto viejo con ruta absoluta que aún sirve
                elif os.path.exists(rel_bg_path):
                    self.view.load_background_image_from_path(rel_bg_path)
                else:
                    print(f"Aviso: No se encontró la imagen en {abs_bg_path}")
            
            # 3. Restaurar figuras
            self.view.load_scene_from_data(project_data)
            
            self._show_styled_message_box("Proyecto", "Proyecto cargado correctamente.")
            
        except Exception as e:
            print(f"Error abriendo: {e}")
            import traceback
            traceback.print_exc()
            self._show_styled_message_box("Error", f"No se pudo abrir:\n{e}", QMessageBox.Critical)


    def _show_styled_message_box(self, title, text, icon=QMessageBox.Information):
        """
        Muestra un cartel de aviso/error usando el estilo global (styles.py)
        """
        msg = QMessageBox(self)
        msg.setIcon(icon)
        msg.setWindowTitle(title)
        msg.setText(text)
        # El estilo y los colores los toma automáticamente de tu styles.py
        msg.addButton(QMessageBox.Ok)
        msg.exec_()

    def _show_styled_question(self, title, text):
        """
        Muestra un diálogo de pregunta (Yes/No) con estilo oscuro.
        Devuelve QMessageBox.Yes o QMessageBox.No
        """
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Question)
        msg.setWindowTitle(title)
        msg.setText(text)
        
        # 1. Estilo Fusion necesario para QSS
        msg.setStyle(QStyleFactory.create("Fusion"))

        # 3. Botones
        yes_btn = msg.addButton(QMessageBox.Yes)
        # --- AQUÍ TAMBIÉN LE AGREGAMOS EL COLOR ROJO ---
        yes_btn.setObjectName("Danger") 
        
        no_btn = msg.addButton(QMessageBox.No)
              
        msg.setDefaultButton(no_btn)
        msg.exec_()
        
        return QMessageBox.Yes if msg.clickedButton() == yes_btn else QMessageBox.No
    
    def closeEvent(self, event):
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("state", self.saveState())
        self.hide(); self.closed.emit(); event.accept()

    def _get_current_edge_value_from_input(self):
        """
        Lee el valor actual del campo de borde.
        Si el campo está vacío o es inválido, devuelve None.
        """
        text = self.input_value.text().strip()

        if not text:
            return None

        try:
            return float(text)
        except ValueError:
            return None


    def _update_edge_preview(self, value):
        """
        Actualiza el texto informativo del valor/color activo.
        """
        try:
            v = float(value)
        except Exception:
            v = 0.0

        color_name = "rojo" if v > 0 else "negro"

        if hasattr(self, "lbl_edge_preview"):
            self.lbl_edge_preview.setText(
                f"Próximo tramo: {color_name} | valor: {v:g}"
            )


    def _apply_edge_value_to_selected_shape(self):
        """
        Aplica el valor de borde actual a todos los segmentos de la figura seleccionada.
        """
        value = self._get_current_edge_value_from_input()

        if value is None:
            QMessageBox.warning(
                self,
                "Valor inválido",
                "Ingrese un valor numérico de borde antes de aplicarlo."
            )
            return

        ok = self.view.apply_edge_value_to_selected_shape(value)

        if not ok:
            QMessageBox.information(
                self,
                "Sin figura seleccionada",
                "Seleccione una figura antes de aplicar el valor de borde."
            )
            return

        self.statusBar().showMessage(
            "Valor de borde aplicado a toda la figura seleccionada.",
            3000
        )

    def _current_freehand_item(self):
        """
        Devuelve la figura Freehand actualmente seleccionada o activa.
        """
        item = getattr(self.view, "_selected_shape", None)

        if item is None:
            item = getattr(self.view, "editable_item", None)

        if item is None:
            return None

        if getattr(item, "_shape_type", None) != "Freehand":
            return None

        return item


    def _warn_if_freehand_edges_may_reset(self, item, attr_name: str):
        """
        Advierte si el usuario está por cambiar parámetros que reconstruyen
        los segmentos base de una Freehand con valores de borde personalizados.

        No bloquea la acción. Solo informa.
        """
        if item is None:
            return

        if getattr(item, "_shape_type", None) != "Freehand":
            return

        if attr_name not in ("min_step", "rdp_eps"):
            return

        try:
            has_custom_edges = item.has_custom_edge_values()
        except Exception:
            has_custom_edges = False

        if not has_custom_edges:
            return

        try:
            self.statusBar().showMessage(
                "Aviso: al modificar la simplificación de una Freehand con bordes editados, "
                "algunos valores de borde pueden reiniciarse. Ajuste primero la forma y luego los bordes.",
                6000
            )
        except Exception:
            pass

    def _confirm_freehand_simplification_change(self, item) -> bool:
        """
        Confirma preventivamente cambios de simplificación en una Freehand
        que ya tiene valores de borde personalizados.

        Devuelve:
        - True  -> el usuario acepta continuar.
        - False -> el usuario cancela el cambio.
        """
        if item is None:
            return True

        if getattr(item, "_shape_type", None) != "Freehand":
            return True

        try:
            has_custom_edges = item.has_custom_edge_values()
        except Exception:
            has_custom_edges = False

        if not has_custom_edges:
            return True

        resp = QMessageBox.warning(
            self,
            "Cambio de simplificación",
            "Esta figura Freehand tiene valores de borde personalizados.\n\n"
            "Si modifica el detalle del contorno, la distancia mínima o RDP, "
            "los segmentos base pueden reconstruirse y algunos valores de borde "
            "editados pueden reiniciarse o redistribuirse.\n\n"
            "Se recomienda ajustar primero la forma y luego editar los valores de borde.\n\n"
            "¿Desea continuar igualmente?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        return resp == QMessageBox.Yes
    
    def _restore_freehand_controls_from_item(self, item):
        """
        Restaura los controles del panel Freehand con los valores reales
        de la figura seleccionada, sin disparar señales.
        """
        if item is None:
            return

        widgets = [
            getattr(self, "spin_min", None),
            getattr(self, "spin_rdp", None),
            getattr(self, "spin_chaikin", None),
            getattr(self, "cmb_freehand_preset", None),
        ]

        for w in widgets:
            if w is not None:
                try:
                    w.blockSignals(True)
                except Exception:
                    pass

        try:
            if hasattr(self, "spin_min"):
                self.spin_min.setValue(float(getattr(item, "min_step", 2.0)))

            if hasattr(self, "spin_rdp"):
                self.spin_rdp.setValue(float(getattr(item, "rdp_eps", 3.0)))

            if hasattr(self, "spin_chaikin"):
                self.spin_chaikin.setValue(int(getattr(item, "chaikin", 0)))

        finally:
            for w in widgets:
                if w is not None:
                    try:
                        w.blockSignals(False)
                    except Exception:
                        pass

        try:
            self._sync_preset_combo_from_values()
        except Exception:
            pass

    def _set_freehand_attr_without_confirmation(self, attr_name: str, value):
        """
        Aplica un parámetro Freehand sin mostrar confirmación.
        Se usa cuando la confirmación ya fue realizada previamente,
        por ejemplo al aplicar un preset.
        """
        item = self._current_freehand_item()

        if item is None:
            if attr_name == "min_step":
                self.view.freehand_min_step_default = float(value)
            elif attr_name == "rdp_eps":
                self.view.freehand_rdp_eps_default = float(value)
            elif attr_name == "chaikin":
                self.view.freehand_chaikin_default = int(value)
            return

        if attr_name == "min_step":
            if hasattr(item, "set_min_step"):
                item.set_min_step(float(value))
            else:
                item.min_step = float(value)

        elif attr_name == "rdp_eps":
            if hasattr(item, "set_rdp_eps"):
                item.set_rdp_eps(float(value))
            else:
                item.rdp_eps = float(value)

        elif attr_name == "chaikin":
            if hasattr(item, "set_chaikin"):
                item.set_chaikin(int(value))
            else:
                item.chaikin = int(value)

        try:
            self.view.show_intersections()
        except Exception:
            pass

    def _toggle_segment_paint_mode(self, checked: bool):
        """
        Activa/desactiva el modo pincel de segmentos.

        Antes de activarlo, valida que exista un valor numérico de borde.
        """
        if checked:
            value = self._get_current_edge_value_from_input()

            if value is None:
                QMessageBox.warning(
                    self,
                    "Valor de borde inválido",
                    "Ingrese un valor numérico de borde antes de activar el modo pincel."
                )

                self.chk_segment_paint_mode.blockSignals(True)
                self.chk_segment_paint_mode.setChecked(False)
                self.chk_segment_paint_mode.blockSignals(False)

                try:
                    self.view.set_segment_paint_mode(False)
                except Exception:
                    pass

                if hasattr(self, "lbl_segment_paint_hint"):
                    self.lbl_segment_paint_hint.setVisible(False)

                return

            try:
                self.view.set_edge_value(value)
            except Exception:
                pass

        try:
            self.view.set_segment_paint_mode(bool(checked))
        except Exception:
            pass

        if hasattr(self, "lbl_segment_paint_hint"):
            self.lbl_segment_paint_hint.setVisible(bool(checked))

        try:
            if checked:
                self.statusBar().showMessage(
                    "Modo pincel activo: clic o arrastre sobre segmentos base para aplicar el valor de borde.",
                    4000
                )
            else:
                self.statusBar().showMessage(
                    "Modo pincel desactivado.",
                    2500
                )
        except Exception:
            pass