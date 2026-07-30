import gc
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QSettings
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import (
    QWidget, QLabel, QPushButton, QLineEdit, QVBoxLayout, QHBoxLayout, QSplitter, 
    QFrame, QSizePolicy, QComboBox, QGroupBox, QGridLayout, QSpacerItem, QSpinBox, 
    QStyleFactory, QFileDialog, QMessageBox, QScrollArea
)
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import matplotlib.pyplot as plt 
from .drawing_view import DrawingView
from core.simulation_actual import SimulationEngine
from ui.custom_file_dialog import CustomFileSelector as QFileDialog
import json
import os



class BarChart(FigureCanvas):
    """
    Gráfico de Matplotlib con tema oscuro integrado.
    """
    def __init__(self, parent=None):
        plt.close('all')

        self.BG_COLOR = "#0b1220"     
        self.PLOT_BG_COLOR = "#1e293b" 
        self.TEXT_COLOR = "#e2e8f0"   
        self.BAR_COLOR = "#2563eb"    
        self.LINE_COLOR = "#f59e0b"   
        self.BORDER_COLOR = "#334155" 
        
        self.fig = Figure(figsize=(3.2, 2.2), tight_layout=True)
        self.fig.patch.set_facecolor(self.BG_COLOR) 
        
        super().__init__(self.fig)
        self.setParent(parent)
        
        self.ax = self.fig.add_subplot(111)
        self.ax.set_facecolor(self.PLOT_BG_COLOR) 
        
        self.labels = ["MC", "DI", "OR", "CA", "EN"]
        self.values = [7, 6, 3, 5, 4]
        self.threshold = 4.0
        
        self.draw_bars()

    def set_values(self, values, threshold=None):
        if values and len(values) == 5:
            self.values = values
        if threshold is not None:
            self.threshold = threshold
        self.draw_bars()

    def draw_bars(self):
        if not self.figure or not self.ax: 
            return

        try:
            self.ax.clear()
            
            self.ax.tick_params(axis='x', colors=self.TEXT_COLOR, labelsize=9)
            self.ax.tick_params(axis='y', colors=self.TEXT_COLOR, labelsize=9)
            
            self.ax.spines['top'].set_visible(False)
            self.ax.spines['right'].set_visible(False)
            self.ax.spines['bottom'].set_color(self.BORDER_COLOR)
            self.ax.spines['left'].set_color(self.BORDER_COLOR)
            
            self.ax.bar(self.labels, self.values, color=self.BAR_COLOR, zorder=3)
            self.ax.axhline(self.threshold, linestyle="--", linewidth=1, color=self.LINE_COLOR, zorder=4)
            
            self.ax.grid(axis='y', linestyle=':', linewidth=0.5, color=self.BORDER_COLOR, zorder=0)
            
            ymax = max(7, max(self.values) + 1)
            self.ax.set_ylim(0, ymax)
            self.draw()
        except Exception:
            pass

    def cleanup(self):
        try:
            if self.fig:
                self.fig.canvas.mpl_disconnect('all')
            if self.fig:
                plt.close(self.fig)
            self.ax = None
            self.fig = None
            self.setParent(None)
        except Exception as e:
            print(f"Error en cleanup: {e}")
            

class Main_Frame(QWidget):
    
    closed = pyqtSignal()
    
    def __init__(self, rules=None, parent=None):
        super().__init__(parent)
        
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setStyle(QStyleFactory.create("Fusion"))
        self.setObjectName("MainFrame") 

        self.rules = rules or {"threshold": 4.0}
        self.reglas_calculo = self.generar_reglas_para_calculo()

        self.simulation_engine = None
        self.project_loaded = False
  
        # --- Extraer factores y categorías de las reglas ---
        self.allowed_factors_strings = self.rules.get("factores", [])
        meta_raw = self.rules.get("metadata_categorias", {})
        self.categories_map = {int(k): v for k, v in meta_raw.items()}
        
        # Si están vacíos, intentamos cargar por defecto
        if not self.allowed_factors_strings:
            try:
                from data.data_manager import get_default_factors_strings, get_default_factors_dict
                self.allowed_factors_strings = get_default_factors_strings()
                self.categories_map = get_default_factors_dict()
            except ImportError:
                pass
        
        self.setWindowTitle("Interfaz de Simulación")
        icon_path = os.path.join(os.path.dirname(__file__), "..", "logo_interfases.ico")
        icon_path = os.path.abspath(icon_path)
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        self.resize(1366, 720)         
        self.setMinimumSize(1024, 600) 

        splitter = QSplitter(Qt.Horizontal, self)

        # === Left controls ===
        self.left_scroll = QScrollArea()
        self.left_scroll.setWidgetResizable(True)
        self.left_scroll.setFrameShape(QFrame.NoFrame)
        self.left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.left_scroll.setMinimumWidth(340) 

        controls_panel = QFrame()
        controls_panel.setObjectName("SidePanel") 
        self.left_scroll.setWidget(controls_panel)
        controls_panel.setMinimumWidth(320)

        lyt_controls = QVBoxLayout(controls_panel)
        lyt_controls.setSpacing(10)
        lyt_controls.setContentsMargins(15, 15, 15, 15)

        # 1. Archivo
        lbl_archivo = QLabel("Archivo")
        lbl_archivo.setObjectName("Title")

        self.cmb_archivo = QComboBox()
        self.cmb_archivo.addItems([
            "Seleccione una opción",
            "Abrir proyecto...",
            "Cargar reglas...",
            "Cambiar imagen..."
        ])

        self.btn_archivo_apply = QPushButton("Aplicar")
        self.btn_archivo_apply.setObjectName("Ghost")
        self.btn_archivo_apply.clicked.connect(self._on_archivo_action_clicked)

        lyt_controls.addWidget(lbl_archivo)
        lyt_controls.addWidget(self.cmb_archivo)
        lyt_controls.addWidget(self.btn_archivo_apply)
        lyt_controls.addSpacing(10)
        
        # 2. Factores (CORREGIDO: Empieza vacío y usa self.cmb_factor)
        lbl_factor = QLabel("Seleccione un factor\npara ver sus interfaces")
        lbl_factor.setObjectName("Title") 
        
        self.cmb_factor = QComboBox()
        self.cmb_factor.addItem("Esperando reglas...")
        self.cmb_factor.setEnabled(False) # Nace deshabilitado
        self.cmb_factor.currentTextChanged.connect(self._on_factor_filter_changed)

        lyt_controls.addWidget(lbl_factor)
        lyt_controls.addWidget(self.cmb_factor)
        lyt_controls.addSpacing(10)
        
        # 3. Botones Proyecto (CORREGIDO: Usa self.btn_load_proj)
        row_proj = QHBoxLayout()
        
        # IMPORTANTE: Usamos 'self.' para poder habilitarlo después
        self.btn_load_proj = QPushButton("Cargar Proyecto")
        self.btn_load_proj.setObjectName("Ghost") # Estilo gris inicial
        self.btn_load_proj.setEnabled(False)      # Bloqueado inicial
        self.btn_load_proj.clicked.connect(self._on_load_project_clicked)
        
        # btn_delete = QPushButton("Delete")
        # btn_delete.setObjectName("Danger")
        # 
        # Nota:
        # Se deja comentado porque Main_Frame no es una ventana de edición.
        # Eliminar factores o figuras desde esta ventana puede ser confuso.

        row_proj.addWidget(self.btn_load_proj)
        row_proj.addStretch(1)
        # row_proj.addWidget(btn_delete)

        lyt_controls.addLayout(row_proj)

        # 4. Cambiar Imagen
        # btn_cambiar_img = QPushButton("Cambiar imagen")
        # btn_cambiar_img.setObjectName("Ghost")
        # btn_cambiar_img.clicked.connect(self._on_change_image_clicked)
        # lyt_controls.addWidget(btn_cambiar_img)
        #
        # Nota:
        # Se deja comentado porque la acción ya está disponible desde:
        # Archivo → Cambiar imagen... → Aplicar
        
        lyt_controls.addSpacerItem(QSpacerItem(0, 0, QSizePolicy.Minimum, QSizePolicy.Expanding))

        box = QGroupBox("PANEL DE MODIFICACIÓN DE VALORES")
        grid = QGridLayout(box)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(10)

        def add_row(idx, texto, botones="ok_cancel", custom_widget=None):
            lbl = QLabel(texto)
            edit = custom_widget if custom_widget else QLineEdit()
            grid.addWidget(lbl, idx, 0)
            if botones == "ok_cancel":
                btn_ok = QPushButton("OK")
                btn_ok.setObjectName("Primary")
                btn_ok.setFixedWidth(36)
                btn_cancel = QPushButton("Cancel")
                btn_cancel.setObjectName("CancelButton")
                btn_cancel.setFixedWidth(28)
                grid.addWidget(edit, idx, 1)
                grid.addWidget(btn_ok, idx, 2)
                grid.addWidget(btn_cancel, idx, 3)
            elif botones == "ok":
                btn_ok = QPushButton("OK")
                btn_ok.setObjectName("Primary") 
                grid.addWidget(edit, idx, 1)
                grid.addWidget(btn_ok, idx, 2, 1, 2)
            else:
                grid.addWidget(edit, idx, 1, 1, 3)
            return edit

        row = 0
        self.ed_id = add_row(row, "ID:", "none")
        self.ed_id.setReadOnly(True)
        self.ed_id.setObjectName("ReadOnly")
        self.ed_id.setObjectName("ReadOnly")
        row += 1
        
        self.ed_nombre = add_row(row, "Nombre:", "none"); row += 1
        
        self.ed_tipo = add_row(row, "Tipo:", "none"); row += 1
        self.ed_tipo.setReadOnly(True)
        self.ed_tipo.setObjectName("ReadOnly")
        
        self.ed_comp = add_row(row, "Comp.:", "none"); row += 1
        self.ed_comp.setReadOnly(True)
        self.ed_comp.setObjectName("ReadOnly")

        # Conectar el cambio y poblar la lista inicial
        #self.Tipo.currentTextChanged.connect(self._actualizar_componentes)
        #self._actualizar_componentes(self.Tipo.currentText())
        #self.Tipo.currentTextChanged.connect(self._actualizar_componentes)
        #self._actualizar_componentes(self.Tipo.currentText())
        # -------------------------------

        self.ed_mc  = add_row(row, "MC:",   "ok_cancel"); row += 1
        self.ed_di  = add_row(row, "DI:",   "ok_cancel"); row += 1
        self.ed_or  = add_row(row, "OR:",   "ok_cancel"); row += 1
        self.ed_eam = add_row(row, "EN:", "ok_cancel"); row += 1
        self.ed_ca  = add_row(row, "CA:",   "ok_cancel"); row += 1
        self.ed_en  = add_row(row, "ESoc:",   "ok_cancel"); row += 1

        lbl_vinc = QLabel("VINCULO")
        lbl_vinc.setAlignment(Qt.AlignCenter)
        lbl_vinc.setObjectName("Title") 
        grid.addWidget(lbl_vinc, row, 0, 1, 4); row += 1

        self.Permeabilidad   = add_row(row, "Permeab.",   "none"); row += 1

        self.ed_crecim = add_row(row, "Coef. Crecim.", "ok_cancel"); row += 1
        self.ed_manten = add_row(row, "Coef. Manten.", "ok_cancel"); row += 1
        self.ed_borde  = add_row(row, "Borde",         "ok_cancel"); row += 1

        lyt_controls.addWidget(box)

        # === Center canvas + progress ===
        center_panel = QFrame()
        lyt_center = QVBoxLayout(center_panel)
        lyt_center.setContentsMargins(10, 15, 10, 10) 

        # ✅ CRÍTICO: Solo crear DrawingView UNA VEZ
        self.view = DrawingView(parent=self, enable_drawing=False, current_factors=self.allowed_factors_strings, categories_map=self.categories_map)

        self.view.shapeSelected.connect(self._update_properties_panel)

        self.canvas = self.view
        self.scene = self.view.scene  # (atributo) referencia a la escena

        self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        lyt_center.addWidget(self.canvas, 1)

        # --- REEMPLAZO DE LA BARRA DE PROGRESO POR CONTADOR DE TICKS ---
        self.current_tick = 0
        self.lbl_ticks = QLabel("Ticks: 0")
        self.lbl_ticks.setAlignment(Qt.AlignCenter)
        self.lbl_ticks.setObjectName("TicksLabel")
        lyt_center.addWidget(self.lbl_ticks)

        row_sim = QHBoxLayout()
        self.btn_start = QPushButton("Iniciar / Continuar")
        self.btn_start.setObjectName("PrimaryLarge") 
        
        self.btn_stop = QPushButton("Detener")
        self.btn_stop.setObjectName("Danger") 
        self.btn_stop.setEnabled(False)
        
        self.btn_reset = QPushButton("Reiniciar")
        self.btn_reset.setObjectName("Ghost") 
        
        row_sim.addWidget(self.btn_start)
        row_sim.addWidget(self.btn_stop)
        row_sim.addWidget(self.btn_reset)
        lyt_center.addLayout(row_sim)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick_progress)
        self.btn_start.clicked.connect(self._start_demo)
        self.btn_stop.clicked.connect(self._stop_demo)
        self.btn_reset.clicked.connect(self._reset_demo)
        # ---------------------------------------------------------------
 

        # === Right panel ====
        self.right_scroll = QScrollArea()
        self.right_scroll.setWidgetResizable(True)
        self.right_scroll.setFrameShape(QFrame.NoFrame)
        self.right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.right_scroll.setMinimumWidth(380) 

        right_panel = QFrame()
        right_panel.setObjectName("SidePanel") 
        right_panel.setMinimumWidth(350)
        self.right_scroll.setWidget(right_panel)

        lyt_right = QVBoxLayout(right_panel)
        lyt_right.setSpacing(10)
        lyt_right.setContentsMargins(15, 15, 15, 15)

        title_nia = QLabel("NIVEL INTELIGENCIA AMBIENTAL")
        title_nia.setObjectName("Title") 
        title_nia.setAlignment(Qt.AlignCenter)
        lyt_right.addWidget(title_nia)
        title_nia.setWordWrap(True)

        grp_chart = QGroupBox("Análisis de Factores") 
        grp_chart.setMinimumHeight(220)
        grp_chart.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed) #Esto evita el overlap
        self.lyt_chart = QVBoxLayout(grp_chart)
        self.lyt_chart.setContentsMargins(8, 6, 8, 6)
        
        self.lbl_nia = QLabel("NIA: 4.20")
        self.lbl_nia.setAlignment(Qt.AlignCenter)
        self.lbl_nia.setObjectName("NIA_Label") 
        
        self.chart = BarChart()
        self.chart.set_values([7, 6, 3, 5, 4], threshold=float(self.rules.get("threshold", 4.0)))
        
        self.lyt_chart.addWidget(self.lbl_nia)
        self.lyt_chart.addWidget(self.chart)
        lyt_right.addWidget(grp_chart)

        lyt_right.addStretch(1)

        grp_combo = QGroupBox("PANEL DE COMBINACION DE FACTORES\n(Seleccione más de un factor)")
        
        grp_combo.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        lyt_combo = QGridLayout(grp_combo)
        lyt_combo.setHorizontalSpacing(2)
        lyt_combo.setVerticalSpacing(2)
        lyt_combo.setContentsMargins(8, 20, 8, 8)  # Margen superior para el título del GroupBox
        self.combo_buttons = []
        cols = 5
        for i in range(32):
            b = QPushButton(str(i + 1))
            b.setCheckable(True)
            b.setObjectName("FilterButton") 
            b.clicked.connect(self._on_combo_buttons_changed)
            self.combo_buttons.append(b)
            r, c = divmod(i, cols)
            lyt_combo.addWidget(b, r, c)
        lyt_right.addWidget(grp_combo)

        grp_filter = QGroupBox("PANEL DE FILTRO DE DATOS")
        grp_filter.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        lyt_filter = QVBoxLayout(grp_filter)
        lbl_int = QLabel("SEGÚN NIVEL INTELIGENCIA\n(Seleccione el nivel deseado)")
        lbl_int.setObjectName("Subtitle") 
        lyt_filter.addWidget(lbl_int)

        grid_int = QGridLayout()
        grid_int.setHorizontalSpacing(2)
        grid_int.setVerticalSpacing(2)
        self.filter_buttons = []
        for i in range(7):
            b = QPushButton(str(i + 1))
            b.setCheckable(True)
            b.setObjectName("FilterButton") 
            b.clicked.connect(self._aplicar_filtro_nia)
            self.filter_buttons.append(b)
            row = 0 if i < 5 else 1
            col = i if i < 5 else (i - 5)
            grid_int.addWidget(b, row, col)
        lyt_filter.addLayout(grid_int)
        lyt_right.addWidget(grp_filter)

        grp_super = QGroupBox("SEGÚN NIVEL DE SUPERPOSICIÓN")
        lyt_super = QVBoxLayout(grp_super)

        row_sup = QHBoxLayout()
        self.spin_super = QSpinBox()
        self.spin_super.setRange(0, 32)
        self.spin_super.setValue(0)
        row_sup.addWidget(self.spin_super)
        row_sup.addStretch(1)
        
        btn_ok_sup = QPushButton("OK")
        btn_ok_sup.setObjectName("Primary") 

        btn_cancel_sup = QPushButton("Cancel")
        btn_cancel_sup.setObjectName("Ghost") 

        btn_ok_sup.clicked.connect(self._on_superposition_ok_clicked)
        btn_cancel_sup.clicked.connect(self._on_superposition_cancel_clicked)

        row_sup.addWidget(btn_ok_sup)
        row_sup.addWidget(btn_cancel_sup)
        lyt_super.addLayout(row_sup)

        lyt_right.addWidget(grp_super)

        # Agregamos las áreas de scroll en lugar de los paneles puros
        splitter.addWidget(self.left_scroll)
        splitter.addWidget(center_panel)
        splitter.addWidget(self.right_scroll)

        splitter.setCollapsible(0, False) 
        splitter.setCollapsible(1, False) 
        splitter.setCollapsible(2, False) 

        # Tamaños iniciales de los 3 bloques
        splitter.setSizes([340, 800, 380])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)  
        root.setSpacing(0)
        root.addWidget(splitter)
        self.setLayout(root)
        
        self._try_autoload_rules()

    def _start_demo(self):
        """
        Inicia la simulación solo si hay un proyecto cargado
        y el SimulationEngine fue creado correctamente.
        """
        if not getattr(self, "project_loaded", False):
            QMessageBox.warning(
                self,
                "Simulación",
                "Primero cargá un proyecto."
            )
            return

        if getattr(self, "simulation_engine", None) is None:
            QMessageBox.warning(
                self,
                "Simulación",
                "El motor de simulación no está inicializado."
            )
            return

        self.timer.start(100)
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)

    def _stop_demo(self):
        self.timer.stop()
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)

    def _reset_demo(self):
        """Pausa la simulación y vuelve los Ticks a 0."""
        self._stop_demo()
        self.current_tick = 0
        self.lbl_ticks.setText("Ticks: 0")
        
        # Aquí también reiniciarías las variables de tus figuras a su estado inicial
        self.chart.set_values([7, 6, 3, 5, 4])
        self.lbl_nia.setText("NIA: 4.20")

    
    def _tick_progress(self):
        if not self.isVisible() or not hasattr(self, 'chart') or self.chart is None:
            self.timer.stop()
            return

        try:
            # 1. Aumentar el contador de Ticks
            if hasattr(self, 'current_tick'):
                self.current_tick += 1
                self.lbl_ticks.setText(f"Ticks: {self.current_tick}")

            # 2. OBTENER LOS DATOS DE LA FIGURA SELECCIONADA
            valores_reales = [0.0, 0.0, 0.0, 0.0, 0.0]
            nia = 0.0
            
            # Leemos el ID actual que está en el recuadro "ID:" del panel izquierdo
            str_id = self.ed_id.text().strip()
            
            if str_id and hasattr(self, 'view'):
                # Caso 1: Es una intersección
                if str_id.startswith("I:") and hasattr(self.view, 'intersection_registry'):
                    model = self.view.intersection_registry.get(str_id)
                    if model and isinstance(getattr(model, 'props', None), dict):
                        valores_reales = [
                            float(model.props.get("masa_critica", 0.0)),
                            float(model.props.get("diversidad", 0.0)),
                            float(model.props.get("orden", 0.0)),
                            float(model.props.get("calidad", 0.0)),
                            float(model.props.get("entropia", 0.0))
                        ]
                        nia = sum(valores_reales) / 5.0
                        
                        # Actualizar los recuadros de texto en vivo
                        self.ed_mc.setText(f"{valores_reales[0]:.1f}")
                        self.ed_di.setText(f"{valores_reales[1]:.1f}")
                        self.ed_or.setText(f"{valores_reales[2]:.1f}")
                        self.ed_ca.setText(f"{valores_reales[3]:.1f}")
                        self.ed_eam.setText(f"{valores_reales[4]:.1f}")
                # Caso 2: Es un factor
                elif hasattr(self.view, 'factor_registry'):
                    try:
                        factor_id = int(str_id)
                        # Buscamos la figura exacta en el registro
                        model = self.view.factor_registry.get(factor_id)
                        
                        # Si el modelo existe y sigue "vivo"
                        if model and getattr(model, 'alive', True):
                            # Extraemos sus 5 propiedades previas
                            valores_reales = [
                                float(model.prev_props.get("masa_critica", 0.0)),
                                float(model.prev_props.get("diversidad", 0.0)),
                                float(model.prev_props.get("orden", 0.0)),
                                float(model.prev_props.get("calidad", 0.0)),
                                float(model.prev_props.get("entropia", 0.0))
                            ]
                            
                            # Calculamos el NIA específico de esta figura
                            nia = sum(valores_reales) / 5.0
                            
                            # Actualizar los recuadros de texto en vivo
                            self.ed_mc.setText(f"{valores_reales[0]:.1f}")
                            self.ed_di.setText(f"{valores_reales[1]:.1f}")
                            self.ed_or.setText(f"{valores_reales[2]:.1f}")
                            self.ed_ca.setText(f"{valores_reales[3]:.1f}")
                            self.ed_eam.setText(f"{valores_reales[4]:.1f}")
                            
                    except ValueError:
                        pass # El ID no era un número válido
            
            # 3. Ejecutar un paso del motor de simulación
            if getattr(self, "simulation_engine", None) is None:
                self.timer.stop()
                self.btn_start.setEnabled(True)
                self.btn_stop.setEnabled(False)
                return  
            
            self.simulation_engine.run_step_internal_only()

            # 4. ACTUALIZAR EL GRÁFICO Y EL NIA
            self.chart.set_values(valores_reales)
            self.lbl_nia.setText(f"NIA: {nia:.2f}")

        except RuntimeError:
            self.timer.stop()
  
  
    def _load_factors_from_json(self):
        """Intenta cargar los factores desde data/factores.json de forma robusta."""
        try:
            # Opción 1: Intentar usar tu gestor de datos existente (si tienes core.data_manager)
            try:
                from data.data_manager import load_factores
                factores = load_factores()
                if factores: return factores
            except ImportError:
                pass

            # Opción 2: Buscar el archivo manualmente
            # Buscamos subir un nivel (..) asumiendo que main_frame está en una subcarpeta (ej: UI/)
            base_dir = os.path.dirname(os.path.abspath(__file__)) 
            
            # Posibles rutas donde podría estar la carpeta 'data'
            paths_to_check = [
                os.path.join(base_dir, "..", "data", "factores.json")
            ]

            for path in paths_to_check:
                path = os.path.abspath(path) # Normalizar ruta
                if os.path.exists(path):
                    with open(path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        # El JSON podría ser una lista directa o un diccionario {"factores": [...]}
                        if isinstance(data, list):
                            return data
                        elif isinstance(data, dict):
                            return data.get("factores", [])
            
            print("Aviso: No se encontró data/factores.json")
            return []

        except Exception as e:
            print(f"Error leyendo factores: {e}")
            return []
        
    def closeEvent(self, event):
        """Limpia recursos ANTES de cerrar."""
        if hasattr(self, 'timer') and self.timer.isActive():
            self.timer.stop()
            self.timer.deleteLater()
        
        if hasattr(self, 'chart') and self.chart is not None:
            try:
                self.chart.cleanup()
                if self.lyt_chart is not None:
                    self.lyt_chart.removeWidget(self.chart)
                self.chart.deleteLater()
                self.chart = None
            except Exception as e:
                print(f"Error limpiando chart: {e}")
        
        if hasattr(self, 'scene') and self.scene is not None:
            try:
                self.scene.clear()
                self.scene.deleteLater()
            except RuntimeError:
                pass  # Ya fue destruida
            self.scene = None
        
        self.closed.emit()
        event.accept()
        gc.collect()
        
    def _update_properties_panel(self, props):
        """ Actualiza los campos al hacer clic en una figura. """
        if not props:
            self.ed_id.clear()
            self.ed_nombre.clear()
            self.ed_tipo.clear()
            self.ed_comp.clear()

            self.ed_mc.clear()
            self.ed_di.clear()
            self.ed_or.clear()
            self.ed_eam.clear()
            self.ed_ca.clear()
            self.ed_en.clear()

            self.ed_crecim.clear()
            self.ed_manten.clear()
            self.ed_borde.clear()
            self.Permeabilidad.clear()

            try:
                self.chart.set_values([0, 0, 0, 0, 0])
                self.lbl_nia.setText("NIA: 0.00")
            except Exception:
                pass

            return

        def get_str(key):
            val = props.get(key, None)
            if val is None:
                return ""
            try:
                return f"{float(val):.2f}"
            except Exception:
                return str(val)

        self.ed_id.setText(str(props.get("id", None)))
        self.ed_nombre.setText(get_str("nombre_factor"))
        self.ed_tipo.setText(get_str("tipo_factor"))
        self.ed_comp.setText(get_str("componente"))

        self.ed_tipo.setText(get_str("tipo_factor"))
        self.ed_comp.setText(get_str("componente"))
        self.ed_tipo.setText(get_str("tipo_factor"))
        self.ed_comp.setText(get_str("componente"))

        self.ed_tipo.setText(get_str("tipo_factor"))
        self.ed_comp.setText(get_str("componente"))
        self.ed_mc.setText(get_str("masa_critica"))
        self.ed_di.setText(get_str("diversidad"))
        self.ed_or.setText(get_str("orden"))
        self.ed_eam.setText(get_str("entropia")) 
        self.ed_ca.setText(get_str("calidad"))
        self.ed_en.setText(get_str("evaluacion_social"))
        self.ed_crecim.setText(get_str("coef_crecimiento"))
        self.ed_manten.setText(get_str("coef_mantenimiento"))
        self.Permeabilidad.setText(get_str("tipo_permeabilidad"))
        
        valores_reales = [
            float(props.get("masa_critica", 0.0)),
            float(props.get("diversidad", 0.0)),
            float(props.get("orden", 0.0)),
            float(props.get("calidad", 0.0)),
            float(props.get("entropia", 0.0))
        ]
        
        nia = sum(valores_reales) / 5.0
        
        self.chart.set_values(valores_reales)
        self.lbl_nia.setText(f"NIA: {nia:.2f}")

    def _on_archivo_action_clicked(self):
        """
        Ejecuta la acción seleccionada en el combo Archivo.

        Esta ventana no crea ni edita proyectos desde cero.
        Por eso se excluyen acciones como Nuevo / Limpiar escena.
        """
        action = self.cmb_archivo.currentText().strip()

        if action == "Seleccione una opción":
            QMessageBox.information(
                self,
                "Archivo",
                "Seleccioná una acción para ejecutar."
            )
            return

        if action == "Abrir proyecto...":
            self._on_load_project_clicked()

        elif action == "Cargar reglas...":
            self._on_load_rules_clicked()

        elif action == "Cambiar imagen...":
            self._on_change_image_clicked()

        else:
            QMessageBox.warning(
                self,
                "Archivo",
                f"La acción seleccionada no está disponible:\n{action}"
            )
            return

        # Volver el combo al estado inicial después de ejecutar.
        try:
            self.cmb_archivo.blockSignals(True)
            self.cmb_archivo.setCurrentIndex(0)
            self.cmb_archivo.blockSignals(False)
        except Exception:
            pass
        
    def _on_load_project_clicked(self):
        """
        Carga un proyecto en la ventana de simulación.

        Reconstruye:
        - imagen de fondo;
        - figuras;
        - FactorRegistry;
        - IntersectionRegistry;
        - SimulationEngine.
        """
        path, _ = QFileDialog.getOpenFileName(self, "Cargar Proyecto", "", "Proyecto (*.json)")

        if not path:
            return

        try:
            with open(path, "r", encoding="utf-8") as f:
                project_data = json.load(f)

            if not hasattr(self, "view") or self.view is None:
                QMessageBox.critical(
                    self,
                    "Error",
                    "La vista no está inicializada."
                )
                return

            # Carpeta base del JSON.
            # Sirve para resolver background_image relativo.
            project_dir = os.path.dirname(path)

            # Cargar escena completa.
            self.view.load_scene_from_data(
                project_data,
                project_base_dir=project_dir
            )

            # Recalcular intersecciones inmediatamente.
            try:
                self.view.refresh_intersections(
                    immediate=True,
                    reason="main_frame_load_project"
                )
            except Exception:
                pass

            # Crear motor de simulación con los registros reconstruidos.
            self.simulation_engine = SimulationEngine(
                self.view.factor_registry,
                self.view.intersection_registry,
                self.reglas_calculo
            )

            self.project_loaded = True
            self.current_tick = 0
            self.lbl_ticks.setText("Ticks: 0")

            # Limpiar panel hasta que el usuario seleccione una figura/intersección.
            try:
                self._update_properties_panel({})
            except Exception:
                pass

            # Contadores para verificar carga.
            try:
                factor_count = len(self.view.factor_registry.all())
            except Exception:
                factor_count = 0

            try:
                inter_count = len(self.view.intersection_registry.all())
            except Exception:
                inter_count = 0

            QMessageBox.information(
                self,
                "Éxito",
                "Proyecto cargado correctamente.\n\n"
                f"Factores cargados: {factor_count}\n"
                f"Intersecciones detectadas: {inter_count}"
            )

        except Exception as e:
            import traceback

            print(f"Error cargando: {e}")
            print(traceback.format_exc())

            QMessageBox.critical(
                self,
                "Error",
                f"No se pudo cargar el proyecto:\n{e}"
            )

    def _on_change_image_clicked(self):
        """Carga la imagen de fondo seleccionando un archivo local."""
        path, _ = QFileDialog.getOpenFileName(self, "Seleccionar Imagen", "", "Imágenes (*.png *.jpg *.jpeg *.bmp)")
        if not path:
            return
            
        try:
            self.view.load_background_image_from_path(path)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudo cargar la imagen:\n{e}")
            
    def _on_factor_filter_changed(self, text):
        """
        Llamado cuando el usuario cambia el valor del combo de factores.
        """
        self._clear_active_selection(reason="factor_filter_changed")

        if hasattr(self, "view") and self.view:
            self.view.filter_by_component(text)

            try:
                self.view.refresh_intersections(
                    immediate=True,
                    reason="main_frame_filter_component"
                )
            except Exception:
                pass

    def _on_combo_buttons_changed(self):
        """
        Recorre los 32 botones, ve cuáles están presionados,
        crea una lista de IDs y se la manda a la vista.
        """
        self._clear_active_selection(reason="combination_buttons_changed")

        selected_ids = []
        
        for i, btn in enumerate(self.combo_buttons):
            if btn.isChecked():
                # El índice i empieza en 0, pero tus factores son "1 - ...", "2 - ..."
                selected_ids.append(i + 1)
        
        # Enviamos la lista a DrawingView
        if hasattr(self, 'view') and self.view:
            self.view.filter_by_multiple_indices(selected_ids)
            
        # Opcional: Resetear el combo individual para no confundir filtros
        self.cmb_factor.blockSignals(True)
        self.cmb_factor.setCurrentIndex(0) 
        self.cmb_factor.blockSignals(False)
           
    def _aplicar_filtro_nia(self):
        """
        Recorre los 7 botones de Nivel de Inteligencia.
        Agrega a un conjunto (set) los números de los que están hundidos (checked)
        y se los manda a la vista para que filtre las figuras.
        """
        self._clear_active_selection(reason="nia_filter_changed")

        niveles_activos = set()
        
        # Como los botones están guardados en orden en la lista,
        # el índice 0 es el botón "1", el índice 1 es el botón "2", etc.
        for i, btn in enumerate(self.filter_buttons):
            if btn.isChecked():
                niveles_activos.add(i + 1)
        
        # Le enviamos la lista a nuestra vista de dibujo
        if hasattr(self, 'view') and self.view:
            self.view.filter_by_nia_levels(niveles_activos)

    def _on_superposition_ok_clicked(self):
        """
        Aplica el filtro por nivel de superposición.

        Por ahora limpia la selección activa y deja preparado el lugar
        para implementar la lógica real del filtro.
        """
        self._clear_active_selection(reason="superposition_ok")

        nivel = self.spin_super.value()

        # Pendiente: implementar lógica real de filtrado por superposición.
        # Ejemplo futuro:
        # if hasattr(self, "view") and self.view:
        #     self.view.filter_by_superposition_level(nivel)

        print(f"[superposición] Nivel seleccionado: {nivel}")


    def _on_superposition_cancel_clicked(self):
        """
        Cancela o resetea el filtro por superposición.
        """
        self._clear_active_selection(reason="superposition_cancel")

        self.spin_super.setValue(0)

        # Pendiente: resetear filtro real de superposición cuando exista.
        # Ejemplo futuro:
        # if hasattr(self, "view") and self.view:
        #     self.view.filter_by_superposition_level(0)

        print("[superposición] Filtro cancelado")

    def _clear_active_selection(self, reason: str = ""):
        """
        Limpia la selección activa cuando el usuario cambia el contexto visual:
        filtros, combinación de factores, superposición, etc.

        Esto evita que el panel lateral siga mostrando datos de un factor o
        intersección que ya no debería considerarse seleccionado.
        """
        if not hasattr(self, "view") or self.view is None:
            return

        try:
            if hasattr(self.view, "clear_selection_state"):
                self.view.clear_selection_state(emit_empty=True)
            else:
                self.view.scene.clearSelection()
        except Exception as e:
            print(f"[main_frame] No se pudo limpiar selección ({reason}): {e}")

        # Limpiar panel de modificación de valores.
        try:
            self._update_properties_panel({})
        except Exception as e:
            print(f"[main_frame] No se pudo limpiar panel ({reason}): {e}")
             
    def _compile_rules_for_simulation(self, raw_rules_data):
        """
        Convierte el JSON crudo (diccionarios anidados) a la estructura optimizada en memoria.
        NO modifica el archivo, solo genera una estructura temporal para usar en simulación.
        
        Salida: Diccionario { "FACTOR_A|FACTOR_B": [ (row, col, driver, req, eff), ... ] }
        """
        compiled_db = {}
        raw_rules = raw_rules_data.get("reglas", {})
        
        print("\n--- INICIANDO COMPILACIÓN DE REGLAS ---")

        for key, matrix_data in raw_rules.items():
            # key ejemplo: "1 - TRAZADO|2 - PARCELARIO"
            f1, f2 = key.split('|')
            
            # Caso Coeficientes (Mismo Factor)
            if f1 == f2:
                # Extraemos los valores de las posiciones fijas (1,1) y (3,3)
                # Nota: En el JSON las claves son strings "1", "3"
                row1 = matrix_data.get("1", {})
                coef_c = row1.get("1", 1.0)
                
                row3 = matrix_data.get("3", {})
                coef_m = row3.get("3", 1.0) # Corregido: Mantenimiento suele estar en (3,3) o (5,5) según tu diseño

                compiled_db[key] = {
                    "type": "coefficients",
                    "growth": float(coef_c),
                    "maintenance": float(coef_m)
                }
            
            # Caso Interacción (Distintos Factores)
            else:
                rules_list = []
                
                # Recorremos las claves de fila "1" a "5"
                for r in range(1, 6):
                    row_str = str(r)
                    if row_str not in matrix_data: continue
                    
                    row_data = matrix_data[row_str]
                    
                    # Recorremos las claves de columna "1" a "5"
                    for c in range(1, 6):
                        col_str = str(c)
                        if col_str not in row_data: continue
                        
                        cell_list = row_data[col_str]
                        
                        # cell_list es [[op1, target, op2], ...]
                        if isinstance(cell_list, list):
                            for cond in cell_list:
                                if len(cond) == 3:
                                    # Extraer datos crudos
                                    eff = cond[0]      # Efecto (+1, 0, -1)
                                    target_raw = cond[1] # Disparador (1..5)
                                    req = cond[2]      # Requisito (+1, 0, -1)
                                    
                                    # Convertir a 0-based
                                    row_idx = r - 1
                                    col_idx = c - 1
                                    driver_idx = target_raw - 1
                                    
                                    # TUPLA EXACTA: (row, col, driver, req, eff)
                                    rule_tuple = (row_idx, col_idx, driver_idx, req, eff)
                                    rules_list.append(rule_tuple)
                
                compiled_db[key] = {
                    "type": "interaction",
                    "rules": rules_list
                }
                
        print("--- COMPILACIÓN FINALIZADA ---\n")
        return compiled_db

    def _try_autoload_rules(self):
        """Intenta cargar el último archivo de reglas usado (convirtiendo ruta relativa a absoluta)."""
        settings = QSettings("ProyectoSimulacion", "AppConfig")
        rel_path = settings.value("last_rules_path")

        if rel_path and isinstance(rel_path, str):
            # Convertimos la relativa (data/reglas.json) a absoluta (C:/Users/.../data/reglas.json)
            abs_path = os.path.abspath(rel_path)
            
            if os.path.exists(abs_path):
                self._load_rules_from_path(abs_path)
            else:
                print(f"El archivo guardado no existe en: {abs_path}")
        else:
            print("No hay reglas previas guardadas.")
            
    def _on_load_rules_clicked(self):
        """Botón manual (por si quiere cambiar de archivo)."""
        path, _ = QFileDialog.getOpenFileName(self, "Cargar Reglas", "", "Archivos JSON (*.json)")
        if path:
            self._load_rules_from_path(path)

    def _load_rules_from_path(self, path):
        """Lógica central de carga (usada por autoloader y botón manual)."""
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            if "factores" not in data or "reglas" not in data:
                # Si falla, no mostramos error crítico, solo print para no molestar al inicio
                print("El archivo JSON no tiene el formato de reglas correcto.")
                return

            # Guardar datos
            self.rules_data = data
            self.factor_names = data["factores"]

            # Actualizar reglas activas del Main_Frame
            self.rules = data
            self.reglas_calculo = self.generar_reglas_para_calculo()
            
            self.allowed_factors_strings = data.get("factores", [])
            meta_raw = data.get("metadata_categorias", {})
            self.categories_map = {int(k): v for k, v in meta_raw.items()}

            # Sincronizar reglas/categorías con la vista
            if hasattr(self, "view") and self.view is not None:
                self.view.current_factors = self.allowed_factors_strings
                self.view.categories_map = self.categories_map
            # --------------------------------------------------------------

            # 1. Actualizar Combo de Factores (Ahora sí lo habilitamos)
            self.cmb_factor.blockSignals(True)
            self.cmb_factor.clear()
            self.cmb_factor.addItem("Seleccione un factor")
            self.cmb_factor.addItems(self.factor_names)
            self.cmb_factor.setEnabled(True)
            self.cmb_factor.blockSignals(False)

            self._update_combo_buttons_labels(self.factor_names)

            # 2. Habilitar carga de proyecto (Aquí es donde daba el error antes)
            self.btn_load_proj.setEnabled(True)
            self.btn_load_proj.setObjectName("PrimaryLarge") # Lo ponemos azul
            # Truco para refrescar el estilo inmediatamente:
            self.btn_load_proj.style().unpolish(self.btn_load_proj)
            self.btn_load_proj.style().polish(self.btn_load_proj)
            

        except Exception as e:
            print(f"Error cargando reglas: {e}")
            # No usar QMessageBox aquí si es autoload, para que sea silencioso

    def _update_combo_buttons_labels(self, factor_list):
        """
        Actualiza los tooltips de los botones numéricos (1-32) del panel derecho
        para que muestren el nombre del factor correspondiente al pasar el mouse.
        """
        # Calculamos cuántos botones podemos llenar (máximo 32 o los que haya en la lista)
        limit = min(len(self.combo_buttons), len(factor_list))
        
        for i in range(len(self.combo_buttons)):
            btn = self.combo_buttons[i]
            
            if i < limit:
                # Si hay un factor para este botón (ej: índice 0 es "1 - TRAZADO")
                factor_name = factor_list[i] 
                btn.setEnabled(True)
                btn.setToolTip(factor_name) # Esto hace que al dejar el mouse quieto se vea el nombre
            else:
                # Si no hay factor (ej: solo cargaste 10 factores, los botones 11-32 se apagan)
                btn.setEnabled(False) 
                btn.setToolTip("Sin asignar")
                btn.setChecked(False)


    def generar_reglas_para_calculo(self):
        import json
        import os

        # 1. Obtenemos solo el bloque "reglas" crudo (ignoramos la lista de 32 factores)
        reglas_crudas = self.rules.get("reglas", {})
        reglas_filtradas = {}

        # 2. Recorremos cada intersección (Ej: "1 - TRAZADO|2 - PARCELARIO")
        for combinacion, filas in reglas_crudas.items():
            filas_validas = {}

            # Recorremos cada fila (1 a 5)
            for fila_idx, columnas in filas.items():
                columnas_validas = {}

                # Recorremos cada celda (1 a 5)
                for col_idx, celda in columnas.items():
                    
                    # Filtro 1: Ignoramos si es solo un número (coeficientes)
                    if not isinstance(celda, dict):
                        continue
                    
                    # Filtro 2: Ignoramos si el tipo es autoreforzante
                    if celda.get("type") == "autoreforzante":
                        continue

                    # Filtro 3: Solo guardamos si es rules_v2 y la lista 'data' tiene contenido
                    if celda.get("type") in ["rules_v2", "rules"]:
                        data = celda.get("data", [])
                        if isinstance(data, list) and len(data) > 0:
                            # ¡Pasó todos los filtros! La guardamos
                            columnas_validas[col_idx] = celda

                # Si después de filtrar esta fila le quedó al menos una celda útil, la guardamos
                if columnas_validas:
                    filas_validas[fila_idx] = columnas_validas

            # Si la combinación entera tuvo al menos una fila útil, la guardamos en el dict final
            if filas_validas:
                reglas_filtradas[combinacion] = filas_validas

        # 3. Guardar el diccionario súper limpio en 'data/reglas_para_calculo.json' (Esto si queres eliminalo Leo, es solo para que veas el resultado. 
        # Igualmente creo que tenerlo en un archivo nos podría servir para usar este archivo solo para trabajar con las reglas en la simulación, 
        # sin cargar toda la info extra que no necesitamos)
        base_dir = os.path.dirname(os.path.abspath(__file__))
        data_dir = os.path.abspath(os.path.join(base_dir, "..", "data"))
        os.makedirs(data_dir, exist_ok=True)
        
        path = os.path.join(data_dir, "reglas_para_calculo.json")
        
        try:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(reglas_filtradas, f, indent=4, ensure_ascii=False)
            
        except Exception as e:
            print(f"Error guardando reglas_para_calculo: {e}")
            
        return reglas_filtradas
    
    