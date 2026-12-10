import gc
import secrets
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QSettings
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import (
    QWidget, QLabel, QPushButton, QLineEdit, QVBoxLayout, QHBoxLayout, QSplitter,
    QFrame, QSizePolicy, QComboBox, QGroupBox, QGridLayout, QSpacerItem, QSpinBox,
    QStyleFactory, QFileDialog as QtFileDialog, QMessageBox, QScrollArea, QInputDialog, QDialog, QPlainTextEdit
)
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import matplotlib.pyplot as plt 
from ..core.graphics.drawing_view import DrawingView
from ..simulation.simulation_engine import SimulationEngine
from ..simulation.simulation_history_recorder import SimulationHistoryRecorder
from ..simulation.simulation_run_result import SimulationRunResult
from ..core.models.factor_model import role_weight
from ..core.models.metricas_vinculo import calcular_permeabilidad_interfase
from ..core.models.metricas_borde import resumen_borde_factor, resumen_borde_interfase
from ..persistence.project_repository import ProjectRepository, ProjectRepositoryError
from ..persistence.simulation_run_repository import SimulationRunRepository, SimulationRunRepositoryError
from ..application.services.scenario_comparison_service import ScenarioComparisonService, ScenarioComparisonError
from .dialogs.scenario_comparison_dialog import ScenarioComparisonDialog
from .dialogs.custom_file_dialog import CustomFileSelector as QFileDialog
import json
import os

from ..utils.paths import project_root, resource_path, projects_dir, rules_dir
from .guided_tour import launch_guided_tour, offer_tour_once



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
        self.values = [0, 0, 0, 0, 0]
        self.threshold = 4.0
        # OPT-03: reutilizar artistas de Matplotlib entre ticks.
        self._bars = None
        self._threshold_line = None
        
        self.draw_bars()

    def set_values(self, values, threshold=None):
        if values and len(values) == 5:
            self.values = values
        if threshold is not None:
            self.threshold = threshold
        self.draw_bars()

    def draw_bars(self):
        """Actualiza las cinco barras y el umbral sin reconstruir los ejes.

        Conserva la escala dinámica y el dibujo síncrono del gráfico original.
        """
        if not self.figure or not self.ax:
            return

        try:
            if self._bars is None or self._threshold_line is None:
                # Configuración estática: se realiza una sola vez al crear la vista.
                self.ax.clear()
                self.ax.tick_params(axis='x', colors=self.TEXT_COLOR, labelsize=9)
                self.ax.tick_params(axis='y', colors=self.TEXT_COLOR, labelsize=9)

                self.ax.spines['top'].set_visible(False)
                self.ax.spines['right'].set_visible(False)
                self.ax.spines['bottom'].set_color(self.BORDER_COLOR)
                self.ax.spines['left'].set_color(self.BORDER_COLOR)

                self._bars = self.ax.bar(
                    self.labels, self.values, color=self.BAR_COLOR, zorder=3
                )
                self._threshold_line = self.ax.axhline(
                    self.threshold, linestyle='--', linewidth=1,
                    color=self.LINE_COLOR, zorder=4
                )
                self.ax.grid(
                    axis='y', linestyle=':', linewidth=0.5,
                    color=self.BORDER_COLOR, zorder=0
                )
            else:
                # No se vuelven a crear barras, línea, ticks, grilla ni spines.
                for bar, value in zip(self._bars, self.values):
                    bar.set_height(value)
                self._threshold_line.set_ydata((self.threshold, self.threshold))

            ymax = max(7, max(self.values) + 1)
            if self.ax.get_ylim() != (0.0, float(ymax)):
                self.ax.set_ylim(0, ymax)
            # draw() (no draw_idle()): el instrumento PF-01 sigue observando
            # el resultado calculado, no una actualización diferida pendiente.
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
            

class FoldableGroupBox(QGroupBox):
    """Grupo plegable con contenido independiente y resumen del estado actual.

    El contenedor interior se oculta como una única unidad. No se ocultan
    widgets individuales: Qt puede reexponerlos al activar el layout, como
    sucedía en los paneles de componentes y filtros de la v44.

    Plegar solo modifica la presentación: NO desactiva los filtros aplicados.
    """

    def __init__(self, title, parent=None):
        super().__init__(title, parent)
        self._base_title = str(title)
        self._expanded = True
        self._expanded_min_height = 0

        self._summary = QLabel("", self)
        self._summary.setObjectName("FoldedPanelSummary")
        self._summary.setWordWrap(True)
        self._summary.setStyleSheet(
            "QLabel#FoldedPanelSummary { color: #cbd5e1; font-size: 11px; "
            "background: transparent; padding: 1px 0px 2px 0px; }"
        )
        self._summary.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        self._summary.hide()

        self._content = QWidget(self)
        self._content.setObjectName("FoldablePanelContent")
        self._content.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        self._outer_layout = QVBoxLayout(self)
        self._outer_layout.setContentsMargins(0, 0, 0, 0)
        self._outer_layout.setSpacing(0)
        self._outer_layout.addWidget(self._summary)
        self._outer_layout.addWidget(self._content)

        self.setToolTip("Clic en el encabezado para expandir o contraer este panel.")
        self._update_fold_title()

    def set_content_layout(self, layout):
        """Aloja los controles en un widget independiente del encabezado."""
        self._content.setLayout(layout)

    def set_summary_text(self, text):
        """Estado de la sección que permanece legible al estar plegada."""
        self._summary.setText(str(text))
        if not self._expanded:
            self._summary.updateGeometry()
            self.updateGeometry()

    def _update_fold_title(self):
        self.setTitle(("▼  " if self._expanded else "▶  ") + self._base_title)

    def is_expanded(self):
        return self._expanded

    def set_expanded(self, expanded):
        expanded = bool(expanded)
        if expanded == self._expanded:
            return
        if not expanded:
            self._expanded_min_height = self.minimumHeight()
        self._expanded = expanded

        # QWidget.hide() fija la visibilidad del CONTENEDOR incluso cuando
        # QScrollArea / QLayout reconstruyen la jerarquía durante el show().
        self._content.setVisible(expanded)
        self._summary.setVisible(not expanded)
        self.setMinimumHeight(self._expanded_min_height if expanded else 0)
        self._update_fold_title()
        self._outer_layout.invalidate()
        self._outer_layout.activate()
        self.updateGeometry()
        parent = self.parentWidget()
        if parent is not None and parent.layout() is not None:
            parent.layout().invalidate()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and event.pos().y() <= 28:
            self.set_expanded(not self._expanded)
            event.accept()
            return
        super().mousePressEvent(event)


class Main_Frame(QWidget):
    
    closed = pyqtSignal()
    
    def __init__(self, rules=None, parent=None, project_path=None):
        super().__init__(parent)
        
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setStyle(QStyleFactory.create("Fusion"))
        self.setObjectName("MainFrame") 

        self.rules = rules or {"threshold": 4.0}
        self.reglas_calculo = self.generar_reglas_para_calculo()

        self.simulation_engine = None
        self.project_loaded = False
        self._next_simulation_seed = None

        # Acceso centralizado a la persistencia de proyectos.
        # Toda apertura pasa por ProjectRepository para validar primero el JSON
        # y su estructura antes de modificar el estado de Main_Frame.
        self.project_repository = ProjectRepository()
        self.simulation_run_repository = SimulationRunRepository()
        self.scenario_comparison_service = ScenarioComparisonService()

        # Guarda las condiciones iniciales del escenario actualmente aplicado.
        self._scenario_snapshot = None

        # Registro de la corrida actual y ejecuciones finalizadas en memoria.
        # Los resultados se persisten en archivos .uirun.json independientes.
        self._simulation_history_recorder = None
        self._completed_simulation_runs = []

        # Ruta del proyecto cargado actualmente.
        # Sirve para sugerir nombre al guardar.
        self._current_project_path = None
        self._tutorial_example_name = None

        # Si Main_Frame fue abierta desde Login_Frame con un proyecto concreto,
        # se carga de forma diferida cuando toda la interfaz ya está construida.
        self._initial_project_path = (
            os.fspath(project_path) if project_path else None
        )
  
        # --- Extraer factores y categorías de las reglas ---
        self.allowed_factors_strings = self.rules.get("factores", [])
        meta_raw = self.rules.get("metadata_categorias", {})
        self.categories_map = {int(k): v for k, v in meta_raw.items()}
        
        # Si están vacíos, intentamos cargar por defecto
        if not self.allowed_factors_strings:
            try:
                from ..utils.component_catalog import get_default_factors_strings, get_default_factors_dict
                self.allowed_factors_strings = get_default_factors_strings()
                self.categories_map = get_default_factors_dict()
            except ImportError:
                pass
        
        self.setWindowTitle("Interfaz de Simulación")
        icon_path = resource_path("images", "logo_interfases.ico")
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.resize(1366, 720)
        self.setMinimumSize(1024, 600)

        # Main_Frame debe abrirse maximizada desde el primer momento.
        # El resize anterior queda como tamaño de respaldo.
        self._initial_show_pending = True
        self.setWindowState(self.windowState() | Qt.WindowMaximized)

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

        self.btn_guided_tour = QPushButton("Recorrido guiado")
        self.btn_guided_tour.setObjectName("Ghost")
        self.btn_guided_tour.setToolTip("Conocer los controles de la ventana de simulación.")
        self.btn_guided_tour.clicked.connect(self.start_guided_tour)
        lyt_controls.addWidget(self.btn_guided_tour)

        self.btn_tutorial_example = QPushButton("Abrir ejemplo didáctico")
        self.btn_tutorial_example.setObjectName("Ghost")
        self.btn_tutorial_example.setToolTip(
            "Carga el caso Pedro Vittori (20 %): tres factores y tres interfases. "
            "No modifica el archivo original del ejemplo."
        )
        self.btn_tutorial_example.clicked.connect(lambda: self._load_tutorial_example())
        lyt_controls.addWidget(self.btn_tutorial_example)

        # 1. Archivo
        lbl_archivo = QLabel("Archivo")
        lbl_archivo.setObjectName("Title")

        self.cmb_archivo = QComboBox()
        self.cmb_archivo.addItems([
            "Seleccione una opción",
            "Abrir proyecto...",
            "Abrir variante didáctica (10 %)...",
            "Guardar proyecto...",
            "Cargar reglas...",
            "Guardar resultados de simulación...",
            "Comparar escenarios...",
            "Reutilizar semilla de una ejecución..."
        ])

        self.btn_archivo_apply = QPushButton("Aplicar")
        self.btn_archivo_apply.setObjectName("Ghost")
        self.btn_archivo_apply.clicked.connect(self._on_archivo_action_clicked)

        lyt_controls.addWidget(lbl_archivo)
        lyt_controls.addWidget(self.cmb_archivo)
        lyt_controls.addWidget(self.btn_archivo_apply)
        lyt_controls.addSpacing(10)
        
        # 2. Factores (CORREGIDO: Empieza vacío y usa self.cmb_factor)
        lbl_factor = QLabel("Seleccione un componente\npara filtrar factores e interfases")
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
        self.btn_load_proj.setObjectName("PrimaryLarge")
        self.btn_load_proj.setEnabled(True)       # El proyecto puede cargarse independientemente de las reglas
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

        box = QGroupBox("PANEL DE MODIFICACIÓN DE ESCENARIO")
        grid = QGridLayout(box)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(10)

        def add_row(idx, texto, read_only=False):
            """
            Agrega una fila simple al panel.

            En Main_Frame ya no usamos OK/Cancel por fila, porque los cambios
            del escenario se aplican como conjunto mediante botones generales.
            """
            lbl = QLabel(texto)
            edit = QLineEdit()

            grid.addWidget(lbl, idx, 0)
            grid.addWidget(edit, idx, 1, 1, 3)

            edit.setReadOnly(bool(read_only))

            if read_only:
                edit.setObjectName("ReadOnly")

            return edit

        row = 0

        # ------------------------------------------------------------
        # Datos identificatorios
        # ------------------------------------------------------------
        self.ed_id = add_row(row, "ID:", read_only=True)
        row += 1

        self.ed_nombre = add_row(row, "Nombre:", read_only=True)
        row += 1

        self.ed_tipo = add_row(row, "Tipo:", read_only=True)
        row += 1

        self.ed_comp = add_row(row, "Comp.:", read_only=True)
        row += 1

        # ------------------------------------------------------------
        # Condiciones iniciales modificables del escenario
        # ------------------------------------------------------------
        self.ed_mc = add_row(row, "MC:", read_only=False)
        row += 1

        self.ed_di = add_row(row, "DI:", read_only=False)
        row += 1

        self.ed_or = add_row(row, "OR:", read_only=False)
        row += 1

        # Se mantiene el nombre interno ed_eam para no romper código existente.
        # En el panel representa Entropía.
        self.ed_eam = add_row(row, "EN:", read_only=False)
        row += 1

        self.ed_ca = add_row(row, "CA:", read_only=False)
        row += 1

        self.ed_crecim = add_row(row, "Coef. Crecim.:", read_only=False)
        row += 1

        self.ed_manten = add_row(row, "Coef. Manten.:", read_only=False)
        row += 1

        # ------------------------------------------------------------
        # Valor calculado, no editable
        # ------------------------------------------------------------
        self.ed_en = add_row(row, "ESoc:", read_only=True)
        row += 1

        # ------------------------------------------------------------
        # Botones generales de escenario
        # ------------------------------------------------------------
        self.btn_apply_scenario = QPushButton("Aplicar cambios")
        self.btn_apply_scenario.setObjectName("Primary")

        self.btn_cancel_scenario = QPushButton("Cancelar cambios")
        self.btn_cancel_scenario.setObjectName("Ghost")

        grid.addWidget(self.btn_apply_scenario, row, 0, 1, 2)
        grid.addWidget(self.btn_cancel_scenario, row, 2, 1, 2)
        row += 1

        self.btn_apply_scenario.clicked.connect(self._apply_scenario_changes)
        self.btn_cancel_scenario.clicked.connect(self._cancel_scenario_changes)

        # ------------------------------------------------------------
        # Vínculo
        # ------------------------------------------------------------
        lbl_vinc = QLabel("VÍNCULO")
        lbl_vinc.setAlignment(Qt.AlignCenter)
        lbl_vinc.setObjectName("Title")
        grid.addWidget(lbl_vinc, row, 0, 1, 4)
        row += 1

        self.Permeabilidad = add_row(row, "Permeab.:", read_only=True)
        row += 1

        self.ed_borde = add_row(row, "Borde prom.:", read_only=True)
        self.ed_borde.setToolTip("Promedio de borde ponderado por la longitud visible de cada tramo.")
        row += 1

        # Consulta de segmentos, exclusivamente en MainFrame y sin editar bordes.
        self.btn_inspeccionar_borde = QPushButton("Inspeccionar tramo de borde")
        self.btn_inspeccionar_borde.setObjectName("Ghost")
        self.btn_inspeccionar_borde.setCheckable(True)
        self.btn_inspeccionar_borde.setEnabled(False)
        self.btn_inspeccionar_borde.setToolTip(
            "Elegí un factor o interfase, activá el modo y hacé clic sobre "
            "un tramo del contorno. No modifica el proyecto."
        )
        grid.addWidget(self.btn_inspeccionar_borde, row, 0, 1, 4)
        row += 1
        self.lbl_tramo_borde = QLabel("Seleccioná un elemento para consultar sus bordes.")
        self.lbl_tramo_borde.setWordWrap(True)
        self.lbl_tramo_borde.setStyleSheet("color: #cbd5e1; font-size: 11px;")
        grid.addWidget(self.lbl_tramo_borde, row, 0, 1, 4)
        row += 1
        self._inspection_selected_id = ""
        self.btn_inspeccionar_borde.toggled.connect(self._toggle_border_inspection)

        self.scenario_box = box
        lyt_controls.addWidget(box)

        # === Center canvas + progress ===
        center_panel = QFrame()
        self.center_panel = center_panel
        lyt_center = QVBoxLayout(center_panel)
        lyt_center.setContentsMargins(10, 15, 10, 10) 

        # ✅ CRÍTICO: Solo crear DrawingView UNA VEZ
        self.view = DrawingView(parent=self, enable_drawing=False, current_factors=self.allowed_factors_strings, categories_map=self.categories_map)
        # MainFrame comunica el NIA de las interfases mediante color.
        # El modo inicial es escalonado y puede cambiarse a gradiente desde
        # el panel derecho sin recalcular la geometría.
        self.view.set_intersection_color_mode("nia_step")

        self.view.shapeSelected.connect(self._update_properties_panel)
        self.view.borderSegmentInspected.connect(self._on_border_segment_inspected)
        # Contadores exclusivos del tutorial: se incrementan solo con una
        # selección efectiva; no dependen de que el panel termine con cierto ID.
        self._tutorial_factor_selection_count = 0
        self._tutorial_intersection_selection_count = 0
        self.view.shapeSelected.connect(self._record_tutorial_selection)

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
        self.btn_start.setEnabled(False)  # Se habilita cuando existe un proyecto cargado
        
        self.btn_stop = QPushButton("Detener")
        self.btn_stop.setObjectName("Danger") 
        self.btn_stop.setEnabled(False)
        
        self.btn_reset = QPushButton("Reiniciar")
        self.btn_reset.setObjectName("Ghost")
        self.btn_reset.setEnabled(False)  # Se habilita cuando existe un proyecto cargado

        self.btn_diagnostics = QPushButton("Diagnóstico")
        self.btn_diagnostics.setObjectName("Ghost")
        self.btn_diagnostics.setToolTip(
            "Ver métricas de la corrida actual: clamps, configuración y últimos eventos."
        )
        self.btn_diagnostics.setEnabled(False)
        
        row_sim.addWidget(self.btn_start)
        row_sim.addWidget(self.btn_stop)
        row_sim.addWidget(self.btn_reset)
        row_sim.addWidget(self.btn_diagnostics)
        lyt_center.addLayout(row_sim)

        self.timer = QTimer(self)
        # OPT-04: temporizador preciso para el avance de ticks lógicos.
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._tick_progress)
        self.btn_start.clicked.connect(self._start_demo)
        self.btn_stop.clicked.connect(self._stop_demo)
        self.btn_reset.clicked.connect(self._reset_demo)
        self.btn_diagnostics.clicked.connect(self._show_simulation_diagnostics)
        # ---------------------------------------------------------------
 

        # === Right panel ====
        self.right_scroll = QScrollArea()
        self.right_scroll.setWidgetResizable(True)
        self.right_scroll.setFrameShape(QFrame.NoFrame)
        self.right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.right_scroll.setMinimumWidth(335) 

        right_panel = QFrame()
        right_panel.setObjectName("SidePanel") 
        right_panel.setMinimumWidth(310)
        self.right_scroll.setWidget(right_panel)

        lyt_right = QVBoxLayout(right_panel)
        lyt_right.setSpacing(6)
        lyt_right.setContentsMargins(10, 10, 10, 10)

        title_nia = QLabel("NIVEL INTELIGENCIA AMBIENTAL")
        title_nia.setObjectName("Title") 
        title_nia.setAlignment(Qt.AlignCenter)
        lyt_right.addWidget(title_nia)
        title_nia.setWordWrap(True)

        grp_chart = FoldableGroupBox("Análisis de Factores") 
        self.grp_chart = grp_chart
        grp_chart.setMinimumHeight(198)
        grp_chart.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed) #Esto evita el overlap
        self.lyt_chart = QVBoxLayout()
        grp_chart.set_content_layout(self.lyt_chart)
        grp_chart.set_summary_text("NIA: —")
        self.lyt_chart.setContentsMargins(7, 5, 7, 5)
        
        self.lbl_nia = QLabel("NIA: —")
        self.lbl_nia.setAlignment(Qt.AlignCenter)
        self.lbl_nia.setObjectName("NIA_Label") 
        
        self.chart = BarChart()
        self.chart.setMinimumHeight(142)
        self.chart.set_values([0, 0, 0, 0, 0], threshold=float(self.rules.get("threshold", 4.0)))
        
        self.lyt_chart.addWidget(self.lbl_nia)
        self.lyt_chart.addWidget(self.chart)
        lyt_right.addWidget(grp_chart)

        # ------------------------------------------------------------
        # Visualización cromática de las interfases según NIA
        # ------------------------------------------------------------
        grp_nia_view = FoldableGroupBox("VISUALIZACIÓN DE INTERFASES")
        self.grp_nia_view = grp_nia_view
        grp_nia_view.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        lyt_nia_view = QVBoxLayout()
        grp_nia_view.set_content_layout(lyt_nia_view)
        grp_nia_view.set_summary_text("Escalonado · Violeta ≤ 1 · Rojo ≥ 7")
        lyt_nia_view.setContentsMargins(8, 7, 8, 7)
        lyt_nia_view.setSpacing(5)

        row_nia_mode = QHBoxLayout()
        lbl_nia_mode = QLabel("Color según NIA:")
        self.cmb_nia_color_mode = QComboBox()
        self.cmb_nia_color_mode.addItems(["Escalonado", "Gradiente"])
        self.cmb_nia_color_mode.setToolTip(
            "Escalonado: redondea el NIA al nivel 1–7.\n"
            "Gradiente: usa el NIA continuo exacto entre violeta y rojo."
        )
        self.cmb_nia_color_mode.currentTextChanged.connect(
            self._on_nia_color_mode_changed
        )
        row_nia_mode.addWidget(lbl_nia_mode)
        row_nia_mode.addWidget(self.cmb_nia_color_mode, 1)
        lyt_nia_view.addLayout(row_nia_mode)

        palette_hex = [
            "#6d28d9", "#2563eb", "#06b6d4", "#22c55e",
            "#eab308", "#f97316", "#dc2626"
        ]

        # Leyenda escalonada: siete categorías visibles.
        self.nia_legend_steps = QWidget()
        steps_layout = QHBoxLayout(self.nia_legend_steps)
        steps_layout.setContentsMargins(0, 2, 0, 0)
        steps_layout.setSpacing(3)
        for level, color_hex in enumerate(palette_hex, start=1):
            cell = QWidget()
            cell_layout = QVBoxLayout(cell)
            cell_layout.setContentsMargins(0, 0, 0, 0)
            cell_layout.setSpacing(2)

            swatch = QFrame()
            swatch.setFixedHeight(14)
            swatch.setStyleSheet(
                f"QFrame {{ background: {color_hex}; border: 1px solid #475569; "
                "border-radius: 2px; }}"
            )
            number = QLabel(str(level))
            number.setAlignment(Qt.AlignCenter)
            number.setObjectName("Subtitle")

            cell_layout.addWidget(swatch)
            cell_layout.addWidget(number)
            steps_layout.addWidget(cell, 1)

        lyt_nia_view.addWidget(self.nia_legend_steps)

        # Leyenda continua para el modo gradiente.
        self.nia_legend_gradient = QWidget()
        grad_layout = QVBoxLayout(self.nia_legend_gradient)
        grad_layout.setContentsMargins(0, 2, 0, 0)
        grad_layout.setSpacing(2)

        grad_bar = QFrame()
        grad_bar.setFixedHeight(16)
        grad_bar.setStyleSheet(
            "QFrame {"
            " border: 1px solid #475569; border-radius: 2px;"
            " background: qlineargradient(x1:0, y1:0, x2:1, y2:0,"
            " stop:0 #6d28d9,"
            " stop:0.1667 #2563eb,"
            " stop:0.3333 #06b6d4,"
            " stop:0.5 #22c55e,"
            " stop:0.6667 #eab308,"
            " stop:0.8333 #f97316,"
            " stop:1 #dc2626);"
            " }"
        )
        grad_layout.addWidget(grad_bar)

        marks = QHBoxLayout()
        marks.setContentsMargins(0, 0, 0, 0)
        for txt in ("1", "3", "5", "7"):
            mark = QLabel(txt)
            mark.setObjectName("Subtitle")
            if txt == "1":
                mark.setAlignment(Qt.AlignLeft)
            elif txt == "7":
                mark.setAlignment(Qt.AlignRight)
            else:
                mark.setAlignment(Qt.AlignCenter)
            marks.addWidget(mark, 1)
        grad_layout.addLayout(marks)
        self.nia_legend_gradient.setVisible(False)
        lyt_nia_view.addWidget(self.nia_legend_gradient)

        lbl_nia_hint = QLabel(
            "Violeta: NIA ≤ 1   ·   Rojo: NIA ≥ 7"
        )
        lbl_nia_hint.setObjectName("Subtitle")
        lbl_nia_hint.setAlignment(Qt.AlignCenter)
        lbl_nia_hint.setWordWrap(True)
        lyt_nia_view.addWidget(lbl_nia_hint)

        lyt_right.addWidget(grp_nia_view)

        grp_combo = FoldableGroupBox("COMBINACIÓN DE COMPONENTES")
        self.grp_combo = grp_combo
        grp_combo.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

        lyt_combo = QGridLayout()
        grp_combo.set_content_layout(lyt_combo)
        grp_combo.set_summary_text("Sin selección · todos los componentes")
        lyt_combo.setHorizontalSpacing(2)
        lyt_combo.setVerticalSpacing(2)
        lyt_combo.setContentsMargins(7, 7, 7, 7)

        lbl_combo_hint = QLabel("(Seleccione uno o más componentes)")
        lbl_combo_hint.setObjectName("Subtitle")
        lbl_combo_hint.setAlignment(Qt.AlignLeft)
        lyt_combo.addWidget(lbl_combo_hint, 0, 0, 1, 5)

        self.combo_buttons = []
        cols = 5
        for i in range(32):
            b = QPushButton(str(i + 1))
            b.setCheckable(True)
            b.setObjectName("FilterButton")
            b.clicked.connect(self._on_combo_buttons_changed)
            self.combo_buttons.append(b)
            r, c = divmod(i, cols)
            lyt_combo.addWidget(b, r + 1, c)
        lyt_right.addWidget(grp_combo)

        grp_filter = FoldableGroupBox("FILTRO POR NIVEL DE NIA")
        self.grp_filter = grp_filter
        grp_filter.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        lyt_filter = QVBoxLayout()
        grp_filter.set_content_layout(lyt_filter)
        grp_filter.set_summary_text("Sin filtro · todos los niveles")
        lyt_filter.setContentsMargins(8, 7, 8, 7)
        lyt_filter.setSpacing(5)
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

        grp_super = FoldableGroupBox("NIVEL DE SUPERPOSICIÓN")
        self.grp_super = grp_super
        lyt_super = QVBoxLayout()
        grp_super.set_content_layout(lyt_super)
        grp_super.set_summary_text("Todos · sin filtro de superposición")
        self._applied_superposition_level = 0
        lyt_super.setContentsMargins(8, 7, 8, 7)

        row_sup = QHBoxLayout()
        self.spin_super = QSpinBox()

        max_superposition = 9
        try:
            max_superposition = int(
                getattr(self.view.intersection_service, "max_order", 9)
            )
        except Exception:
            pass

        self.spin_super.setRange(0, max_superposition)
        self.spin_super.setValue(0)
        self.spin_super.setSpecialValueText("Todos")
        self.spin_super.setToolTip(
            "Todos: muestra todas las interfases.\n"
            "2: muestra solo superposiciones exactas de 2 factores.\n"
            "3: muestra solo superposiciones exactas de 3 factores, etc."
        )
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
        lyt_right.addStretch(1)

        # Los 32 botones de componentes ocupan gran parte de las notebooks.
        # Se presentan plegados, pero se puede desplegar el panel con un clic.
        # El recorrido guiado los despliega automáticamente al explicarlos.
        self.grp_combo.set_expanded(False)

        # Agregamos las áreas de scroll en lugar de los paneles puros
        splitter.addWidget(self.left_scroll)
        splitter.addWidget(center_panel)
        splitter.addWidget(self.right_scroll)

        splitter.setCollapsible(0, False) 
        splitter.setCollapsible(1, False) 
        splitter.setCollapsible(2, False) 

        # Tamaños iniciales de los 3 bloques
        splitter.setSizes([340, 800, 345])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)  
        root.setSpacing(0)
        root.addWidget(splitter)
        self.setLayout(root)
        
        self._try_autoload_rules()

        # Si el flujo de inicio ya indicó qué proyecto simular, lo abrimos
        # automáticamente. QTimer garantiza que la vista, los paneles y el
        # splitter ya existan cuando se reconstruya la escena.
        if self._initial_project_path:
            initial_path = self._initial_project_path
            QTimer.singleShot(
                0,
                lambda p=initial_path: self._load_project_from_path(
                    p,
                    show_success=False
                )
            )

        offer_tour_once(
            self,
            "simulation",
            "¿Querés conocer la ventana de simulación?",
            "Este recorrido muestra cómo cargar un proyecto, filtrar factores e interfases, "
            "inspeccionar el NIA y controlar la ejecución de la simulación.",
            self.start_guided_tour,
        )

    def _reveal_tour_group(self, group):
        """Muestra el contenido durante el recorrido y lleva su título al viewport."""
        group.set_expanded(True)
        self.right_scroll.ensureWidgetVisible(group, 12, 12)

    def _record_tutorial_selection(self, props):
        """Cuenta acciones de selección reales para validar los ejercicios."""
        if not isinstance(props, dict):
            return
        selected_id = str(props.get("id", "")).strip()
        if selected_id.startswith("I:"):
            self._tutorial_intersection_selection_count += 1
        elif selected_id and selected_id not in ("None", "0"):
            try:
                int(selected_id)
            except ValueError:
                return
            self._tutorial_factor_selection_count += 1

    def _load_tutorial_example(self, *, alternative=False):
        """Abre una copia de Pedro Vittori sin asociarla al archivo de recursos."""
        filename = "proyecto_practica_10.json" if alternative else "proyecto_practica.json"
        intensity = 10 if alternative else 20
        example = resource_path("tutorial", filename)
        if not example.is_file():
            QMessageBox.warning(
                self, "Proyecto de ejemplo",
                "No se encontró el proyecto didáctico incluido con la aplicación."
            )
            return False
        if self.project_loaded:
            reply = QMessageBox.question(
                self,
                "Abrir proyecto didáctico",
                "Se reemplazará el escenario actual por una copia en memoria del "
                "proyecto de práctica. Los cambios de escenario que no hayas guardado "
                "podrían perderse.\n\n¿Querés continuar?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return False
        success = self._load_project_from_path(str(example), show_success=False)
        if success:
            # El ejemplo se ofrece para aprendizaje, NO como destino de guardado.
            self._current_project_path = None
            self._tutorial_example_name = f"Vittori_Intensidad_{intensity}.json"
            self.setWindowTitle(f"Interfaz de Simulación - Pedro Vittori ({intensity} %, sin guardar)")
            self._update_properties_panel({})
            QMessageBox.information(
                self, "Proyecto de práctica cargado",
                f"Caso Pedro Vittori: intensidad del {intensity} %. "
                "Seleccioná Uso1, Simbol1 o Flujo1 y después la interfase triple I:1-2-3.\n\n"
                "El ejemplo original no se modifica."
            )
        return success

    def start_guided_tour(self):
        """Aprendizaje con selección comprobada; nunca modifica geometría ni reglas."""
        steps = [
            {
                "title": "Preparar un escenario",
                "description": (
                    "Para practicar podés cargar tu propio proyecto o pulsar Abrir ejemplo "
                    "didáctico (Pedro Vittori, intensidad 20 %). El ejemplo incluye Uso1, "
                    "Simbol1 y Flujo1, dos interfases dobles y una triple. "
                    "Si ya tenés un escenario cargado, podés continuar directamente."
                ),
                "target": self.btn_tutorial_example,
                "before": lambda: self.left_scroll.ensureWidgetVisible(self.btn_tutorial_example, 12, 12),
                "check": lambda old: bool(self.project_loaded),
                "instruction": "Abrí el ejemplo o un proyecto existente. Siguiente se habilita cuando haya un proyecto cargado.",
            },
            {
                "title": "Seleccionar un factor",
                "description": (
                    "Hacé clic sobre una de las figuras del plano. El panel izquierdo "
                    "mostrará su ID, nombre, componente y propiedades, y el gráfico "
                    "derecho reflejará sus cinco dimensiones del NIA."
                ),
                "target": self.view,
                "capture": lambda: self._tutorial_factor_selection_count,
                "check": lambda old: self._tutorial_factor_selection_count > old,
                "instruction": "Seleccioná una figura sobre el lienzo. Si se superponen, elegí un factor en el menú de selección.",
            },
            {
                "title": "Leer los datos del factor",
                "description": (
                    "Observá el panel de modificación del escenario. Las propiedades "
                    "describen el factor seleccionado; la geometría y los vértices "
                    "solo se editan en DrawingFrame. No es necesario aplicar cambios aquí."
                ),
                "target": self.scenario_box,
                "before": lambda: self.left_scroll.ensureWidgetVisible(self.scenario_box, 12, 12),
                "instruction": "Compará el ID, componente, Masa Crítica, Diversidad, Orden, Entropía y Calidad.",
            },
            {
                "title": "Seleccionar una interfase",
                "description": (
                    "Una interfase aparece donde se superponen dos o más factores. "
                    "Hacé clic sobre una zona de superposición en el centro del lienzo "
                    "y elegí la interfase si aparece un menú de selección."
                ),
                "target": self.view,
                "capture": lambda: self._tutorial_intersection_selection_count,
                "check": lambda old: self._tutorial_intersection_selection_count > old,
                "instruction": (
                    "El ID de una interfase empieza con 'I:'. En Pedro Vittori, buscá "
                    "I:1-2-3, donde coinciden Uso1, Simbol1 y Flujo1."
                ),
            },
            {
                "title": "Interpretar el NIA",
                "description": (
                    "El gráfico presenta las dimensiones que componen el Nivel de "
                    "Inteligencia Ambiental del elemento seleccionado. Las interfases "
                    "también tienen valores derivados que podés inspeccionar. "
                    "Un NIA mayor no implica por sí solo una mejora: revisá las cinco propiedades, "
                    "en especial Orden, Calidad y Entropía."
                ),
                "target": self.grp_chart,
                "before": lambda: self._reveal_tour_group(self.grp_chart),
                "instruction": "Consultá el valor de NIA y las cinco barras del gráfico.",
            },
            {
                "title": "Cambiar la representación de colores",
                "description": "Probá alternar entre Escalonado y Gradiente.",
                "target": self.cmb_nia_color_mode,
                "before": lambda: self._reveal_tour_group(self.grp_nia_view),
                "capture": lambda: self.cmb_nia_color_mode.currentIndex(),
                "check": lambda old: self.cmb_nia_color_mode.currentIndex() != old,
                "instruction": "Cambiá el selector para observar los colores de las interfases.",
            },
            {
                "title": "Filtrar por componente",
                "description": (
                    "Desde este selector podés mostrar solo los factores de un componente "
                    "o restaurar la vista completa. El filtrado no altera el proyecto."
                ),
                "target": self.cmb_factor,
                "before": lambda: self.left_scroll.ensureWidgetVisible(self.cmb_factor, 12, 12),
                "capture": lambda: self.cmb_factor.currentIndex(),
                "check": lambda old: self.cmb_factor.currentIndex() != old,
                "instruction": "Elegí otro componente del selector; después podés volver al valor inicial.",
            },
            {
                "title": "Combinar filtros de componentes",
                "description": (
                    "Los 32 botones permiten seleccionar varios componentes. "
                    "Elegí al menos uno y observá el cambio en la escena."
                ),
                "target": self.grp_combo,
                "before": lambda: self._reveal_tour_group(self.grp_combo),
                "capture": lambda: tuple(btn.isChecked() for btn in self.combo_buttons),
                "check": lambda old: tuple(btn.isChecked() for btn in self.combo_buttons) != old,
                "instruction": "Pulsá un número del panel desplegado. Podés volver a pulsarlo para quitar el filtro.",
            },
            {
                "title": "Filtrar por nivel de NIA",
                "description": (
                    "Seleccioná uno o varios niveles entre 1 y 7. El filtro "
                    "solo afecta la visualización de las interfases."
                ),
                "target": self.grp_filter,
                "before": lambda: self._reveal_tour_group(self.grp_filter),
                "capture": lambda: tuple(btn.isChecked() for btn in self.filter_buttons),
                "check": lambda old: tuple(btn.isChecked() for btn in self.filter_buttons) != old,
                "instruction": "Activá un nivel NIA, observá el efecto y desactivalo cuando termines.",
            },
            {
                "title": "Inspeccionar niveles de superposición",
                "description": (
                    "Este control permite elegir un orden de superposición. "
                    "'Todos' recupera la vista completa; pulsá OK para aplicar."
                ),
                "target": self.grp_super,
                "before": lambda: self._reveal_tour_group(self.grp_super),
                "instruction": "Probá un orden y luego usá Cancelar para restablecer la vista.",
            },
            {
                "title": "Controlar la simulación",
                "description": (
                    "Iniciar / Continuar ejecuta la simulación, Detener pausa y "
                    "Reiniciar recupera el estado inicial. Diagnóstico informa sobre "
                    "la ejecución. Estas acciones se explican, pero NO se ejecutan automáticamente."
                ),
                "target": self.btn_start,
                "instruction": "Si solo querés aprender la navegación, no necesitás iniciar la simulación.",
            },
            {
                "title": "Explorar la hipótesis de Pedro Vittori",
                "description": (
                    "En el caso didáctico, la hipótesis plantea mayor Masa Crítica y Diversidad "
                    "junto con mayor Entropía y menor Orden y Calidad. Ejecutá una corrida, "
                    "pausala y observá Flujo1 y la interfase triple. Las tendencias son una "
                    "referencia cualitativa, no una predicción empírica."
                ),
                "target": self.btn_start,
                "instruction": "Si usás el ejemplo, probá observar los primeros ticks y el estado al tick 100.",
            },
            {
                "title": "Comparar dos ejecuciones",
                "description": (
                    "En Archivo, guardá los resultados del ejemplo al 20 %. Abrí la variante "
                    "didáctica (10 %), reutilizá la semilla de la primera ejecución y simulá "
                    "el mismo número de ticks. Guardá el segundo registro y elegí Comparar escenarios. "
                    "Solo cambia la intensidad de Entropía → Masa Crítica del flujo vehicular."
                ),
                "target": self.cmb_archivo,
                "before": lambda: self.left_scroll.ensureWidgetVisible(self.cmb_archivo, 12, 12),
                "instruction": "Seleccioná la acción en Archivo y pulsá Aplicar. Podés omitir este paso.",
            },
        ]
        launch_guided_tour(self, "simulation", steps)

    def _generate_simulation_seed(self) -> int:
        """Genera una semilla explícita o consume una solicitada para reutilización."""
        requested = getattr(self, "_next_simulation_seed", None)
        if requested is not None:
            self._next_simulation_seed = None
            return int(requested)
        return secrets.randbits(64)

    def set_next_simulation_seed(self, seed: int) -> None:
        """Programa una semilla para el próximo motor que se reconstruya."""
        self._next_simulation_seed = int(seed)
        applied_now = False
        if (
            getattr(self, "project_loaded", False)
            and getattr(self, "_simulation_history_recorder", None) is None
            and int(getattr(self, "current_tick", 0) or 0) == 0
            and not (hasattr(self, "timer") and self.timer.isActive())
        ):
            self._rebuild_simulation_engine()
            applied_now = (
                getattr(self.simulation_engine, "seed", None) == int(seed)
            )
        message = (
            "La semilla se aplicó al motor actual."
            if applied_now
            else "La próxima reconstrucción del motor utilizará la semilla seleccionada. Reiniciá la simulación antes de iniciar la nueva ejecución."
        )
        QMessageBox.information(self, "Semilla configurada", message)

    def _start_simulation_history_recording(self):
        """Crea el registro y captura el escenario inicial antes del tick 1."""
        if self._simulation_history_recorder is not None:
            return

        if getattr(self, "simulation_engine", None) is None:
            raise ValueError("No hay un motor de simulación inicializado.")

        scenario_snapshot = deepcopy(self.view.get_scene_data())
        try:
            scenario_snapshot = self._apply_snapshot_to_project_data(scenario_snapshot)
        except Exception:
            # La escena actual sigue siendo una fuente válida si el proyecto
            # todavía no tiene un snapshot de condiciones iniciales.
            scenario_snapshot = deepcopy(self.view.get_scene_data())

        # Los campos informativos de guardado y las rutas de recursos no forman
        # parte de la identidad conceptual del escenario.
        scenario_snapshot.pop("saved_from", None)
        scenario_snapshot.pop("saved_content", None)
        scenario_snapshot.pop("background_image", None)
        scenario_snapshot = self.scenario_comparison_service.normalize_scenario_snapshot(
            scenario_snapshot
        )
        rules_snapshot = deepcopy(self.rules if isinstance(self.rules, dict) else {})

        seed = getattr(self.simulation_engine, "seed", None)
        engine_config = {}
        try:
            engine_config = self.simulation_engine.get_diagnostics()
        except Exception:
            pass

        now = datetime.now(timezone.utc).isoformat()
        project_name = os.path.basename(
            getattr(self, "_current_project_path", "") or ""
        ) or getattr(self, "_tutorial_example_name", None) or "Proyecto sin nombre"
        scenario_fingerprint = self.scenario_comparison_service.scenario_fingerprint(scenario_snapshot)
        rules_fingerprint = self.scenario_comparison_service.fingerprint(rules_snapshot)

        metadata = {
            "run_id": str(uuid.uuid4()),
            "run_name": f"{Path(project_name).stem} · {datetime.now().strftime('%Y-%m-%d %H-%M')}",
            "project_name": project_name,
            "started_at": now,
            "model_version": str(getattr(self.simulation_engine, "MODEL_VERSION", "1.1")),
            "seed": seed,
            "scenario_snapshot": scenario_snapshot,
            "rules_snapshot": rules_snapshot,
            "scenario_fingerprint": scenario_fingerprint,
            "rules_fingerprint": rules_fingerprint,
            "engine_config": engine_config,
            "background_image_name": os.path.basename(
                getattr(self.view, "file_path", "") or ""
            ),
            "status": "running",
        }
        recorder = SimulationHistoryRecorder(metadata=metadata)
        recorder.start(
            self.view.factor_registry,
            self.view.intersection_registry,
        )
        self._simulation_history_recorder = recorder

    def _archive_simulation_history(self, status: str):
        """Conserva en memoria la corrida actual antes de reiniciar/cambiar proyecto."""
        recorder = getattr(self, "_simulation_history_recorder", None)
        if recorder is None:
            return

        try:
            if recorder.history:
                result = recorder.finish(status=status)
                self._completed_simulation_runs.append(result)
        except Exception as exc:
            print(f"[simulation-history] No se pudo cerrar el registro: {exc}")
        finally:
            self._simulation_history_recorder = None

    def _all_simulation_run_entries(self):
        entries = []
        recorder = getattr(self, "_simulation_history_recorder", None)
        if recorder is not None and recorder.history:
            entries.append(("Ejecución actual", recorder.result))
        for index, result in enumerate(getattr(self, "_completed_simulation_runs", []) or [], 1):
            entries.append((f"Ejecución archivada {index}", result))
        return entries

    @staticmethod
    def _run_last_tick(result) -> int:
        history = getattr(result, "history", []) or []
        return int(history[-1].get("tick", 0)) if history else 0

    def _simulation_run_is_unsaved(self, result) -> bool:
        last_tick = self._run_last_tick(result)
        saved_tick = getattr(result, "metadata", {}).get("last_saved_tick")
        if saved_tick is None:
            return True
        try:
            return last_tick > int(saved_tick)
        except (TypeError, ValueError):
            return True

    def _has_unsaved_simulation_runs(self) -> bool:
        return any(self._simulation_run_is_unsaved(result) for _, result in self._all_simulation_run_entries())

    def _save_simulation_run_dialog(self, result=None) -> bool:
        """Guarda una ejecución completa o una instantánea pausada en .uirun.json."""
        if hasattr(self, "timer") and self.timer.isActive():
            QMessageBox.information(
                self,
                "Guardar resultados",
                "Primero pausá la simulación con el botón Detener. "
                "Así se guarda un historial estable hasta el tick actual.",
            )
            return False

        entries = self._all_simulation_run_entries()
        if result is not None:
            entries = [(label, candidate) for label, candidate in entries if candidate is result]
            if not entries:
                entries = [("Ejecución seleccionada", result)]
        else:
            entries = [
                (label, candidate)
                for label, candidate in entries
                if self._simulation_run_is_unsaved(candidate)
            ]
        if not entries:
            QMessageBox.information(
                self,
                "Guardar resultados",
                "Todavía no hay una ejecución registrada. Iniciá una simulación para generar el historial.",
            )
            return False

        selected_result = result
        if selected_result is None:
            labels = []
            for index, (label, candidate) in enumerate(entries, 1):
                run_name = candidate.metadata.get("run_name", label)
                run_id = str(candidate.metadata.get("run_id", f"{index}"))[:8]
                labels.append(
                    f"{run_name} · {self._run_last_tick(candidate)} ticks · {run_id}"
                )
            if len(entries) == 1:
                selected_result = entries[0][1]
            else:
                selected_label, ok = QInputDialog.getItem(
                    self,
                    "Guardar resultados de simulación",
                    "Seleccioná la ejecución que querés guardar:",
                    labels,
                    0,
                    False,
                )
                if not ok:
                    return False
                selected_result = entries[labels.index(selected_label)][1]

        default_name = str(
            selected_result.metadata.get("run_name", "Ejecucion_UrbanInterfaces")
        ).strip() or "Ejecucion_UrbanInterfaces"
        run_name, ok = QInputDialog.getText(
            self,
            "Nombre de la ejecución",
            "Asigná un nombre identificatorio al registro:",
            text=default_name,
        )
        if not ok or not run_name.strip():
            return False
        run_name = run_name.strip()

        current_path = getattr(self, "_current_project_path", None)
        if current_path:
            start_dir = str(Path(current_path).expanduser().parent)
        else:
            start_dir = str(projects_dir(create=True))
        safe_name = "".join(ch if ch not in '<>:"/\\|?*' else "_" for ch in run_name)
        default_path = str(Path(start_dir) / f"{safe_name}.uirun.json")
        path, _ = QtFileDialog.getSaveFileName(
            self,
            "Guardar resultados de simulación",
            default_path,
            "Registros UrbanInterfaces (*.uirun.json)",
        )
        if not path:
            return False
        if not path.lower().endswith(".uirun.json"):
            path += ".uirun.json"
        if os.path.exists(path):
            reply = QMessageBox.question(
                self,
                "Sobrescribir registro",
                "El archivo seleccionado ya existe. ¿Deseás reemplazarlo?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return False

        tick = self._run_last_tick(selected_result)
        snapshot = SimulationRunResult(
            history=deepcopy(selected_result.history),
            metrics=deepcopy(selected_result.metrics),
            metadata=deepcopy(selected_result.metadata),
        )
        snapshot.metadata["run_name"] = run_name
        snapshot.metadata["last_saved_tick"] = tick
        snapshot.metadata["saved_at"] = datetime.now(timezone.utc).isoformat()
        if snapshot.metadata.get("status") == "running":
            snapshot.metadata["status"] = "paused_snapshot"

        try:
            saved_path = self.simulation_run_repository.save(path, snapshot)
        except SimulationRunRepositoryError as exc:
            QMessageBox.critical(self, "Guardar resultados", str(exc))
            return False

        selected_result.metadata["run_name"] = run_name
        selected_result.metadata["last_saved_tick"] = tick
        selected_result.metadata["saved_at"] = snapshot.metadata["saved_at"]
        QMessageBox.information(
            self,
            "Resultados guardados",
            "La ejecución se guardó correctamente en un archivo independiente.\n\n"
            f"Ticks registrados: {tick}\nArchivo:\n{saved_path}",
        )
        return True

    def _select_seed_from_saved_run(self):
        """Permite reutilizar la semilla de un registro .uirun.json anterior."""
        current_project = getattr(self, "_current_project_path", None)
        start_dir = str(Path(current_project).expanduser().parent) if current_project else os.getcwd()
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar ejecución para reutilizar su semilla",
            start_dir,
            "Registros UrbanInterfaces (*.uirun.json)",
        )
        if not path:
            return
        try:
            result = self.simulation_run_repository.load(path)
        except SimulationRunRepositoryError as exc:
            QMessageBox.warning(self, "Semilla no disponible", str(exc))
            return
        seed = result.metadata.get("seed")
        if seed is None:
            QMessageBox.warning(
                self,
                "Semilla no disponible",
                "El registro seleccionado no conserva una semilla reutilizable.",
            )
            return
        self.set_next_simulation_seed(seed)

    def _compare_simulation_runs_dialog(self):
        current_project = getattr(self, "_current_project_path", None)
        start_dir = str(Path(current_project).expanduser().parent) if current_project else os.getcwd()
        path_a, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar ejecución A",
            start_dir,
            "Registros UrbanInterfaces (*.uirun.json)",
        )
        if not path_a:
            return
        path_b, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar ejecución B",
            str(Path(path_a).parent),
            "Registros UrbanInterfaces (*.uirun.json)",
        )
        if not path_b:
            return
        if os.path.abspath(path_a) == os.path.abspath(path_b):
            QMessageBox.warning(
                self,
                "Comparar escenarios",
                "Seleccioná dos archivos de ejecución diferentes.",
            )
            return

        try:
            run_a = self.simulation_run_repository.load(path_a)
            run_b = self.simulation_run_repository.load(path_b)
            comparison = self.scenario_comparison_service.compare(run_a, run_b)
        except (SimulationRunRepositoryError, ScenarioComparisonError) as exc:
            QMessageBox.warning(self, "No se puede comparar", str(exc))
            return
        except Exception as exc:
            QMessageBox.critical(
                self,
                "Error de comparación",
                f"No se pudo preparar la comparación:\n{exc}",
            )
            return

        dialog = ScenarioComparisonDialog(comparison, self)
        dialog.exec_()

    def _confirm_current_history_transition(self, action_label: str) -> bool:
        """Antes de reiniciar/cambiar contexto, permite guardar, descartar o cancelar."""
        recorder = getattr(self, "_simulation_history_recorder", None)
        if recorder is None or not recorder.history or not self._simulation_run_is_unsaved(recorder.result):
            return True

        if hasattr(self, "timer") and self.timer.isActive():
            self.timer.stop()
            self.btn_start.setEnabled(True)
            self.btn_stop.setEnabled(False)

        box = QMessageBox(self)
        box.setWindowTitle("Ejecución sin guardar")
        box.setIcon(QMessageBox.Warning)
        box.setText(
            f"Hay una ejecución sin guardar antes de {action_label}.\n\n"
            "¿Querés guardar sus resultados, descartarlos o cancelar la operación?"
        )
        save_button = box.addButton("Guardar ejecución...", QMessageBox.AcceptRole)
        discard_button = box.addButton("Descartar", QMessageBox.DestructiveRole)
        cancel_button = box.addButton("Cancelar", QMessageBox.RejectRole)
        box.setDefaultButton(save_button)
        box.exec_()
        clicked = box.clickedButton()

        if clicked is save_button:
            return self._save_simulation_run_dialog(result=recorder.result)
        if clicked is discard_button:
            self._simulation_history_recorder = None
            return True
        return False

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
        
        try:
            # La primera pulsación registra el tick 0. Si estaba pausada,
            # el registrador existente conserva el historial y no duplica ese estado.
            self._start_simulation_history_recording()
        except (TypeError, ValueError, RuntimeError) as exc:
            QMessageBox.critical(
                self,
                "Registro de simulación",
                f"No se pudo iniciar el registro del escenario:\n{exc}",
            )
            return

        self._set_scenario_editing_enabled(False)
        
        self.timer.start(80)
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)

    def _stop_demo(self):
        self.timer.stop()
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)

    def _reset_demo(self):
        """
        Reinicia la simulación al último escenario inicial aplicado.

        No vuelve necesariamente al proyecto original cargado.
        Vuelve al último escenario confirmado con:
            - carga inicial del proyecto;
            - o Aplicar cambios al escenario.
        """
        if not self._confirm_current_history_transition("reiniciar la simulación"):
            return
        self._stop_demo()
        self._archive_simulation_history("reset")

        self.current_tick = 0
        self.lbl_ticks.setText("Ticks: 0")

        restored = self._restore_scenario_snapshot()

        if not restored:
            QMessageBox.warning(
                self,
                "Reiniciar",
                "No hay un escenario inicial guardado para restaurar.\n\n"
                "Cargá un proyecto o aplicá un escenario antes de reiniciar."
            )
            return

        # Reconstruir motor limpio desde el escenario restaurado.
        self._rebuild_simulation_engine()

        # Refrescar el panel si había un factor/intersección seleccionado.
        try:
            self._refresh_current_selection_panel()
        except Exception:
            pass

        # Volver a permitir edición si estamos en Tick 0.
        try:
            selected_id = self.ed_id.text().strip()
            is_intersection = selected_id.startswith("I:")

            self._set_scenario_editing_enabled(
                self._is_scenario_edit_allowed() and not is_intersection
            )
        except Exception:
            pass

    
    def _tick_progress(self):
        if not self.isVisible() or not hasattr(self, "chart") or self.chart is None:
            self.timer.stop()
            return

        try:
            if getattr(self, "simulation_engine", None) is None:
                self.timer.stop()
                self.btn_start.setEnabled(True)
                self.btn_stop.setEnabled(False)
                return

            # Garantizar que el estado inicial haya sido registrado antes
            # del primer paso del motor, incluso si el método se invoca desde
            # un flujo distinto al botón Iniciar / Continuar.
            self._start_simulation_history_recording()

            # 1. Ejecutar primero el tick completo t -> t+1.
            # El motor realiza snapshot global, commit simultáneo y luego
            # recalcula las interfases con los factores ya actualizados.
            self.simulation_engine.run_step_internal_only()

            # 2. Sincronizar el contador visible con la iteración real del motor.
            self.current_tick = int(getattr(self.simulation_engine, "iteracion", 0))
            self.lbl_ticks.setText(f"Ticks: {self.current_tick}")

            # 3. Registrar el estado posterior al tick. La captura incluye
            # todos los factores e interfases, no solamente los visibles.
            try:
                self._simulation_history_recorder.record_tick(
                    self.current_tick,
                    self.view.factor_registry,
                    self.view.intersection_registry,
                )
            except (TypeError, ValueError, RuntimeError) as exc:
                self.timer.stop()
                self.btn_start.setEnabled(False)
                self.btn_stop.setEnabled(False)
                self._archive_simulation_history("capture_error")
                QMessageBox.critical(
                    self,
                    "Error al registrar la simulación",
                    "El motor avanzó, pero no se pudo conservar el estado "
                    f"del tick {self.current_tick}:\n{exc}\n\n"
                    "La ejecución se detuvo para evitar continuar con un "
                    "historial incompleto. Reiniciá la simulación antes de "
                    "volver a ejecutarla.",
                )
                return

            # 3. Leer DESPUÉS del tick los valores actuales de la selección.
            valores_reales = [1.0, 1.0, 1.0, 1.0, 1.0]
            nia = 0.0
            str_id = self.ed_id.text().strip()

            if str_id and hasattr(self, "view"):
                model = None

                if str_id.startswith("I:") and hasattr(self.view, "intersection_registry"):
                    model = self.view.intersection_registry.get(str_id)
                elif hasattr(self.view, "factor_registry"):
                    try:
                        model = self.view.factor_registry.get(int(str_id))
                    except (TypeError, ValueError):
                        model = None

                if model is not None and isinstance(getattr(model, "props", None), dict):
                    props = model.props
                    valores_reales = [
                        float(props.get("masa_critica", 1.0)),
                        float(props.get("diversidad", 1.0)),
                        float(props.get("orden", 1.0)),
                        float(props.get("calidad", 1.0)),
                        float(props.get("entropia", 1.0)),
                    ]
                    nia = sum(valores_reales) / 5.0

                    self.ed_mc.setText(f"{valores_reales[0]:.1f}")
                    self.ed_di.setText(f"{valores_reales[1]:.1f}")
                    self.ed_or.setText(f"{valores_reales[2]:.1f}")
                    self.ed_ca.setText(f"{valores_reales[3]:.1f}")
                    self.ed_eam.setText(f"{valores_reales[4]:.1f}")

                    if not str_id.startswith("I:"):
                        try:
                            model.compute_intelligence()
                            self.ed_en.setText(
                                f"{float(getattr(model, 'evaluacion_social', 0.0)):.2f}"
                            )
                        except Exception:
                            pass

            self.chart.set_values(valores_reales)
            self._set_nia_label(f"NIA: {nia:.2f}")

            # Las props de las interfases cambian en cada tick, pero su
            # geometría no necesariamente. Recoloreamos sin recalcularla.
            try:
                self.view.refresh_intersection_colors()
            except Exception:
                pass

        except ValueError as exc:
            self.timer.stop()
            self.btn_start.setEnabled(True)
            self.btn_stop.setEnabled(False)
            QMessageBox.warning(
                self,
                "Escenario incompatible",
                str(exc)
            )
        except RuntimeError:
            self.timer.stop()



    def _show_simulation_diagnostics(self):
        """
        Muestra el diagnóstico de la corrida actual en un diálogo propio.

        Se evita QMessageBox.setDetailedText() porque, con algunos estilos de
        Qt/Windows, el panel desplegable de "Show Details..." puede no
        redimensionarse correctamente y quedar visualmente oculto.
        """
        engine = getattr(self, "simulation_engine", None)

        if engine is None:
            QMessageBox.information(
                self,
                "Diagnóstico de simulación",
                "No hay una simulación inicializada para diagnosticar."
            )
            return

        try:
            diagnostics = engine.get_diagnostics()
        except Exception as exc:
            QMessageBox.warning(
                self,
                "Diagnóstico de simulación",
                f"No se pudo obtener el diagnóstico de la simulación:\n{exc}"
            )
            return

        prop_labels = {
            "masa_critica": "MC",
            "diversidad": "DI",
            "orden": "OR",
            "entropia": "EN",
            "calidad": "CA",
        }

        ticks = int(diagnostics.get("iterations", getattr(engine, "iteracion", 0)))
        clamps_total = int(diagnostics.get("clamp_events_total", 0))
        clamps_factors = int(diagnostics.get("clamp_events_factors", 0))
        clamps_intersections = int(diagnostics.get("clamp_events_intersections", 0))
        clamps_by_prop = diagnostics.get("clamp_by_property", {}) or {}

        seed = diagnostics.get("seed", getattr(engine, "seed", None))
        seed_text = "no fijada" if seed is None else str(seed)

        average_emitters = bool(
            diagnostics.get(
                "average_external_by_emitters",
                getattr(engine, "average_external_by_emitters", False),
            )
        )
        impact_mode = (
            "promedio por emisores activos"
            if average_emitters
            else "suma bruta"
        )

        border_factor = float(
            diagnostics.get("border_factor", getattr(engine, "border_factor", 1.0))
        )
        threshold = float(
            diagnostics.get("trend_threshold", getattr(engine, "threshold", 0.1))
        )

        per_tick = (clamps_total / ticks) if ticks > 0 else 0.0

        summary_lines = [
            f"Ticks ejecutados: {ticks}",
            "",
            "CLAMPS",
            f"Total: {clamps_total}",
            f"Factores: {clamps_factors}",
            f"Interfases: {clamps_intersections}",
            f"Promedio por tick: {per_tick:.3f}",
            "",
            "Por propiedad:",
        ]

        for prop in ("masa_critica", "diversidad", "orden", "entropia", "calidad"):
            summary_lines.append(
                f"  {prop_labels[prop]}: {int(clamps_by_prop.get(prop, 0))}"
            )

        summary_lines.extend(
            [
                "",
                "CONFIGURACIÓN",
                f"Semilla: {seed_text}",
                f"Impactos externos: {impact_mode}",
                f"Factor de borde: {border_factor:.2f}",
                f"Umbral de tendencia: {threshold:.2f}",
            ]
        )

        # Información del nuevo registro de historial, útil para verificar
        # la captura sin depender de los filtros de visualización.
        recorder = getattr(self, "_simulation_history_recorder", None)
        summary_lines.extend(["", "REGISTRO DE HISTORIAL"])
        if recorder is not None and recorder.history:
            initial_state = recorder.history[0]
            summary_lines.extend(
                [
                    f"Estados capturados: {len(recorder.history)}",
                    f"Ticks registrados: {max(0, len(recorder.history) - 1)}",
                    f"Factores por estado: {len(initial_state.get('factors', []))}",
                    f"Interfases por estado: {len(initial_state.get('intersections', []))}",
                    "Estado: en curso o pausado",
                ]
            )
        else:
            summary_lines.append("No hay una ejecución actual registrada.")

        completed_runs = getattr(self, "_completed_simulation_runs", []) or []
        summary_lines.append(
            f"Ejecuciones archivadas en memoria: {len(completed_runs)}"
        )

        events = diagnostics.get("recent_clamp_events", []) or []
        detail_lines = []

        if events:
            # Más recientes primero. El motor conserva como máximo 100 eventos;
            # aquí se muestran los últimos 20 para mantener legibilidad.
            for event in reversed(events[-20:]):
                iteration = event.get("iteration", "?")
                entity_kind = event.get("entity_kind", "")
                entity_id = event.get("entity_id", "?")
                prop = prop_labels.get(event.get("property"), event.get("property", "?"))

                try:
                    raw = float(event.get("raw_value"))
                    clamped = float(event.get("clamped_value"))
                    value_text = f"{raw:.3f} → {clamped:.3f}"
                except Exception:
                    value_text = "valor no disponible"

                entity_text = (
                    f"Factor {entity_id}"
                    if entity_kind == "factor"
                    else f"Interfase {entity_id}"
                    if entity_kind == "intersection"
                    else str(entity_id)
                )

                detail_lines.append(
                    f"Tick {iteration} | {entity_text} | {prop} | {value_text}"
                )
        else:
            detail_lines.append("No se registraron eventos de clamp en la corrida actual.")

        dialog = QDialog(self)
        dialog.setWindowTitle("Diagnóstico de simulación")
        dialog.setModal(True)
        dialog.resize(600, 700)
        dialog.setMinimumSize(520, 560)

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(18, 18, 18, 16)
        layout.setSpacing(12)

        title = QLabel("DIAGNÓSTICO DE SIMULACIÓN")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(
            "font-size: 18px; font-weight: 700; color: #e2e8f0;"
        )
        layout.addWidget(title)

        summary = QLabel("\n".join(summary_lines))
        summary.setTextInteractionFlags(Qt.TextSelectableByMouse)
        summary.setStyleSheet(
            "color: #e2e8f0; font-size: 13px; padding: 4px 2px;"
        )
        layout.addWidget(summary)

        events_title = QLabel("ÚLTIMOS EVENTOS DE CLAMP")
        events_title.setStyleSheet(
            "font-size: 13px; font-weight: 700; color: #93c5fd;"
        )
        layout.addWidget(events_title)

        details = QPlainTextEdit(dialog)
        details.setReadOnly(True)
        details.setPlainText("\n".join(detail_lines))
        details.setMinimumHeight(125)
        details.setStyleSheet(
            "QPlainTextEdit {"
            " background-color: #0b1220;"
            " color: #e2e8f0;"
            " border: 1px solid #334155;"
            " border-radius: 7px;"
            " padding: 8px;"
            " font-family: Consolas;"
            " font-size: 12px;"
            "}"
        )
        layout.addWidget(details, 1)

        button_row = QHBoxLayout()
        button_row.addStretch(1)
        btn_close = QPushButton("Cerrar")
        btn_close.setMinimumWidth(100)
        btn_close.clicked.connect(dialog.accept)
        button_row.addWidget(btn_close)
        layout.addLayout(button_row)

        dialog.exec_()

  
  
    def _load_factors_from_json(self):
        """Intenta cargar los factores desde data/factores.json de forma robusta."""
        try:
            # Opción 1: Intentar usar tu gestor de datos existente (si tienes core.data_manager)
            try:
                from ..utils.component_catalog import load_factores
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
        
    def _fit_loaded_project_to_window(self):
        """
        Reajusta el plano base al tamaño actual del área central.

        Se utiliza cuando Main_Frame termina de mostrarse/maximizarse y
        después de reconstruir un proyecto. DrawingView conserva la proporción
        del plano mediante Qt.KeepAspectRatio.

        Si el usuario luego realiza zoom o pan manual, DrawingView puede
        desactivar su autoajuste para respetar esa navegación.
        """
        view = getattr(self, "view", None)

        if view is None:
            return

        try:
            if getattr(view, "_background_item", None) is None:
                return
        except Exception:
            pass

        # API de la versión actual de DrawingView.
        try:
            view.enable_background_autofit(refit=True)
            return
        except Exception:
            pass

        # Fallback defensivo para una versión anterior de DrawingView.
        try:
            view.fit_background_to_view(force=True)
        except Exception:
            pass


    def showEvent(self, event):
        """
        Abre Main_Frame maximizada y ajusta el proyecto al viewport definitivo.

        Se hacen dos ajustes diferidos porque Qt puede necesitar más de un
        ciclo de eventos para distribuir definitivamente splitter, paneles
        laterales y área central al maximizar la ventana.
        """
        super().showEvent(event)

        if getattr(self, "_initial_show_pending", False):
            self._initial_show_pending = False

            if not self.isMaximized():
                QTimer.singleShot(0, self.showMaximized)

            QTimer.singleShot(
                0,
                self._fit_loaded_project_to_window
            )
            QTimer.singleShot(
                120,
                self._fit_loaded_project_to_window
            )


    def closeEvent(self, event):
        """Protege las ejecuciones no guardadas y libera recursos antes de cerrar."""
        if hasattr(self, "timer") and self.timer.isActive():
            self.timer.stop()
            self.btn_start.setEnabled(True)
            self.btn_stop.setEnabled(False)

        if self._has_unsaved_simulation_runs():
            box = QMessageBox(self)
            box.setWindowTitle("Resultados de simulación sin guardar")
            box.setIcon(QMessageBox.Warning)
            box.setText(
                "Hay una o más ejecuciones que todavía no se guardaron por completo.\n\n"
                "Podés guardar las ejecuciones pendientes, descartarlas o cancelar el cierre."
            )
            save_button = box.addButton("Guardar pendientes...", QMessageBox.AcceptRole)
            discard_button = box.addButton("Descartar y cerrar", QMessageBox.DestructiveRole)
            cancel_button = box.addButton("Cancelar", QMessageBox.RejectRole)
            box.setDefaultButton(save_button)
            box.exec_()
            clicked = box.clickedButton()

            if clicked is save_button:
                while self._has_unsaved_simulation_runs():
                    if not self._save_simulation_run_dialog():
                        event.ignore()
                        return
            elif clicked is discard_button:
                self._simulation_history_recorder = None
                self._completed_simulation_runs.clear()
            else:
                event.ignore()
                return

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

    def _scenario_edit_fields(self):
        """
        Campos que representan condiciones iniciales modificables del escenario.
        """
        return [
            self.ed_mc,
            self.ed_di,
            self.ed_or,
            self.ed_eam,
            self.ed_ca,
            self.ed_crecim,
            self.ed_manten,
        ]


    def _is_scenario_edit_allowed(self) -> bool:
        """
        El escenario solo puede modificarse antes de iniciar la simulación.

        Regla:
        - proyecto cargado;
        - tick actual igual a 0;
        - timer detenido.
        """
        if not getattr(self, "project_loaded", False):
            return False

        if int(getattr(self, "current_tick", 0)) != 0:
            return False

        try:
            if self.timer.isActive():
                return False
        except Exception:
            pass

        return True


    def _set_scenario_editing_enabled(self, enabled: bool):
        """
        Habilita o bloquea la edición de condiciones iniciales.
        """
        enabled = bool(enabled)

        for field in self._scenario_edit_fields():
            try:
                field.setReadOnly(not enabled)
            except Exception:
                pass

        try:
            self.btn_apply_scenario.setEnabled(enabled)
            self.btn_cancel_scenario.setEnabled(enabled)
        except Exception:
            pass


    def _get_selected_factor_model_from_panel(self):
        """
        Devuelve el FactorModel seleccionado actualmente en el panel.

        Por ahora solo permitimos modificar factores.
        Las intersecciones quedan como solo lectura.
        """
        raw_id = self.ed_id.text().strip()

        if not raw_id:
            return None

        # Intersección: no editable por ahora.
        if raw_id.startswith("I:"):
            return None

        try:
            factor_id = int(raw_id)
        except Exception:
            return None

        try:
            return self.view.factor_registry.get(factor_id)
        except Exception:
            return None


    def _read_float_field(self, field, label: str, min_value=1.0, max_value=7.0):
        """
        Lee un número desde un QLineEdit y valida rango.
        """
        text = field.text().strip().replace(",", ".")

        try:
            value = float(text)
        except Exception:
            raise ValueError(f"{label} debe ser un número válido.")

        if value < min_value or value > max_value:
            raise ValueError(
                f"{label} debe estar entre {min_value:.0f} y {max_value:.0f}."
            )

        return value

    def _apply_scenario_changes(self):
        """
        Aplica al FactorModel seleccionado las condiciones iniciales escritas
        en el panel.

        No guarda automáticamente en archivo.
        Solo modifica el escenario actual en memoria.
        """
        if not self._is_scenario_edit_allowed():
            QMessageBox.warning(
                self,
                "Escenario",
                "Los cambios del escenario solo pueden aplicarse antes de iniciar la simulación.\n\n"
                "Para modificar valores, reiniciá la simulación y volvé a Tick 0."
            )
            return

        model = self._get_selected_factor_model_from_panel()

        if model is None:
            QMessageBox.information(
                self,
                "Escenario",
                "Seleccioná un factor para modificar sus condiciones iniciales.\n\n"
                "Las intersecciones se muestran como solo lectura."
            )
            return

        try:
            new_props = {
                "masa_critica": self._read_float_field(self.ed_mc, "MC"),
                "diversidad": self._read_float_field(self.ed_di, "DI"),
                "orden": self._read_float_field(self.ed_or, "OR"),
                "entropia": self._read_float_field(self.ed_eam, "EN"),
                "calidad": self._read_float_field(self.ed_ca, "CA"),
            }

            coef_crec = self._read_float_field(
                self.ed_crecim,
                "Coef. Crecim.",
                min_value=0.0,
                max_value=2.0
            )

            coef_mant = self._read_float_field(
                self.ed_manten,
                "Coef. Manten.",
                min_value=0.0,
                max_value=2.0
            )

        except ValueError as e:
            QMessageBox.warning(self, "Valor inválido", str(e))
            return

        # ------------------------------------------------------------
        # Actualizar modelo lógico
        # ------------------------------------------------------------
        model.props = dict(new_props)

        # Como son condiciones iniciales, prev_props debe quedar igual.
        # Así la simulación arranca desde este escenario, sin arrastrar
        # diferencias anteriores.
        model.prev_props = dict(new_props)

        model.coef_crecimiento = float(coef_crec)
        model.coef_mantenimiento = float(coef_mant)

        try:
            model.compute_intelligence()
        except Exception:
            pass

        # ------------------------------------------------------------
        # Actualizar panel y gráfico
        # ------------------------------------------------------------
        self.ed_en.setText(f"{float(getattr(model, 'evaluacion_social', 0.0)):.2f}")

        valores = [
            float(new_props["masa_critica"]),
            float(new_props["diversidad"]),
            float(new_props["orden"]),
            float(new_props["calidad"]),
            float(new_props["entropia"]),
        ]

        nia = sum(valores) / 5.0

        try:
            self.chart.set_values(valores)
            self._set_nia_label(f"NIA: {nia:.2f}")
        except Exception:
            pass

        # Recalcular intersecciones geométricas.
        try:
            self.view.refresh_intersections(
                immediate=True,
                reason="scenario_change"
            )
        except Exception:
            pass

        # Como el escenario cambió, las intersecciones vuelven a tomar
        # condiciones iniciales derivadas de sus factores padres.
        try:
            self._reset_intersections_to_initial_from_parents()
        except Exception:
            pass

        # El escenario aplicado pasa a ser el nuevo punto de partida
        # para futuros reinicios.
        try:
            self._capture_scenario_snapshot()
        except Exception:
            pass

        QMessageBox.information(
            self,
            "Escenario",
            "Cambios aplicados al escenario actual.\n\n"
            "Estos cambios quedan en memoria. Para conservarlos, luego se deberá guardar desde Archivo."
        )


    def _cancel_scenario_changes(self):
        """
        Cancela los cambios escritos en el panel y vuelve a cargar los valores
        actuales del FactorModel seleccionado.
        """
        model = self._get_selected_factor_model_from_panel()

        if model is None:
            return

        props = getattr(model, "prev_props", None)

        if not isinstance(props, dict):
            props = getattr(model, "props", {}) or {}

        self.ed_mc.setText(f"{float(props.get('masa_critica', 0.0)):.2f}")
        self.ed_di.setText(f"{float(props.get('diversidad', 0.0)):.2f}")
        self.ed_or.setText(f"{float(props.get('orden', 0.0)):.2f}")
        self.ed_eam.setText(f"{float(props.get('entropia', 0.0)):.2f}")
        self.ed_ca.setText(f"{float(props.get('calidad', 0.0)):.2f}")

        self.ed_crecim.setText(f"{float(getattr(model, 'coef_crecimiento', 1.0)):.2f}")
        self.ed_manten.setText(f"{float(getattr(model, 'coef_mantenimiento', 1.0)):.2f}")

        try:
            model.compute_intelligence()
            self.ed_en.setText(f"{float(getattr(model, 'evaluacion_social', 0.0)):.2f}")
        except Exception:
            self.ed_en.setText("")

        valores = [
            float(props.get("masa_critica", 0.0)),
            float(props.get("diversidad", 0.0)),
            float(props.get("orden", 0.0)),
            float(props.get("calidad", 0.0)),
            float(props.get("entropia", 0.0)),
        ]

        nia = sum(valores) / 5.0

        try:
            self.chart.set_values(valores)
            self._set_nia_label(f"NIA: {nia:.2f}")
        except Exception:
            pass

    def _scenario_prop_keys(self):
        """
        Propiedades dinámicas principales del modelo.
        """
        return ("masa_critica", "orden", "calidad", "entropia", "diversidad")


    def _safe_float(self, value, default=0.0):
        try:
            return float(value)
        except Exception:
            return float(default)


    def _props_copy(self, raw_props):
        """
        Copia segura de props o prev_props.
        """
        raw_props = raw_props if isinstance(raw_props, dict) else {}

        out = {}

        for k in self._scenario_prop_keys():
            out[k] = self._safe_float(raw_props.get(k, 1.0), 1.0)

        return out


    def _average_parent_props_for_intersection(self, inter_model):
        """
        Calcula las propiedades iniciales de una interfase mediante el
        promedio ponderado por rol definido por el motor v1.1.

        Se conserva el nombre histórico del método para no romper llamadas
        existentes.
        """
        keys = self._scenario_prop_keys()
        totals = {k: 0.0 for k in keys}
        total_weight = 0.0

        try:
            parent_ids = list(getattr(inter_model, "parent_ids", []))
        except Exception:
            parent_ids = []

        for pid in parent_ids:
            try:
                parent = self.view.factor_registry.get(int(pid))
            except Exception:
                parent = None

            if parent is None:
                continue

            props = getattr(parent, "props", None)
            if not isinstance(props, dict):
                props = getattr(parent, "prev_props", {}) or {}

            weight = role_weight(parent)

            for k in keys:
                totals[k] += self._safe_float(props.get(k, 1.0), 1.0) * weight

            total_weight += weight

        if total_weight <= 0.0:
            return {k: 1.0 for k in keys}

        return {k: totals[k] / total_weight for k in keys}


    def _reset_intersections_to_initial_from_parents(self):
        """
        Reinicia las intersecciones como condiciones iniciales derivadas
        de los factores padres.

        Esto es importante cuando el experto cambia un escenario:
        las intersecciones no se editan manualmente, sino que se recalculan
        como consecuencia del nuevo estado inicial de los factores.
        """
        if not hasattr(self, "view") or self.view is None:
            return

        if not hasattr(self.view, "intersection_registry"):
            return

        for inter in self.view.intersection_registry.all():
            try:
                props = self._average_parent_props_for_intersection(inter)

                inter.props = dict(props)
                inter.prev_props = dict(props)
                inter.trends = [0, 0, 0, 0, 0]
                inter.iteration = 0

            except Exception:
                pass

        try:
            self.view.refresh_intersection_colors()
        except Exception:
            pass


    def _capture_scenario_snapshot(self):
        """
        Guarda en memoria el escenario inicial actualmente aplicado.

        Este snapshot se usa para Reiniciar.
        No guarda una simulación en avance.
        """
        if not hasattr(self, "view") or self.view is None:
            self._scenario_snapshot = None
            return

        snapshot = {
            "factors": {},
            "intersections": {},
        }

        # ------------------------------------------------------------
        # Factores
        # ------------------------------------------------------------
        try:
            factor_models = self.view.factor_registry.all()
        except Exception:
            factor_models = []

        for model in factor_models:
            try:
                fid = int(model.factor_id)

                props = self._props_copy(getattr(model, "props", {}))
                prev_props = self._props_copy(getattr(model, "prev_props", props))

                snapshot["factors"][fid] = {
                    "props": dict(props),
                    "prev_props": dict(prev_props),
                    "trends": list(getattr(model, "trends", [0, 0, 0, 0, 0])),
                    "init_trends": list(getattr(model, "init_trends", [0, 0, 0, 0, 0])),
                    "coef_crecimiento": self._safe_float(getattr(model, "coef_crecimiento", 1.0), 1.0),
                    "coef_mantenimiento": self._safe_float(getattr(model, "coef_mantenimiento", 1.0), 1.0),
                    "alive": bool(getattr(model, "alive", True)),
                    "death_iter": getattr(model, "death_iter", None),
                }

            except Exception:
                pass

        # ------------------------------------------------------------
        # Intersecciones
        # ------------------------------------------------------------
        try:
            intersection_models = self.view.intersection_registry.all()
        except Exception:
            intersection_models = []

        for inter in intersection_models:
            try:
                iid = str(inter.intersection_id)

                snapshot["intersections"][iid] = {
                    "props": self._props_copy(getattr(inter, "props", {})),
                    "prev_props": self._props_copy(getattr(inter, "prev_props", {})),
                    "trends": list(getattr(inter, "trends", [0, 0, 0, 0, 0])),
                    "iteration": int(getattr(inter, "iteration", 0)),
                }

            except Exception:
                pass

        self._scenario_snapshot = snapshot


    def _restore_scenario_snapshot(self):
        """
        Restaura el último escenario inicial aplicado.

        Se usa al presionar Reiniciar.
        """
        snapshot = getattr(self, "_scenario_snapshot", None)

        if not snapshot:
            return False

        if not hasattr(self, "view") or self.view is None:
            return False

        # ------------------------------------------------------------
        # Restaurar factores
        # ------------------------------------------------------------
        factor_snap = snapshot.get("factors", {})

        try:
            factor_models = self.view.factor_registry.all()
        except Exception:
            factor_models = []

        for model in factor_models:
            try:
                fid = int(model.factor_id)
                data = factor_snap.get(fid)

                if not data:
                    continue

                model.props = dict(data.get("props", {}))
                model.prev_props = dict(data.get("prev_props", model.props))
                model.trends = list(data.get("trends", [0, 0, 0, 0, 0]))
                model.init_trends = list(data.get("init_trends", [0, 0, 0, 0, 0]))

                model.coef_crecimiento = self._safe_float(
                    data.get("coef_crecimiento", 1.0),
                    1.0
                )

                model.coef_mantenimiento = self._safe_float(
                    data.get("coef_mantenimiento", 1.0),
                    1.0
                )

                model.alive = bool(data.get("alive", True))
                model.death_iter = data.get("death_iter", None)

                try:
                    model.compute_intelligence()
                except Exception:
                    pass

            except Exception:
                pass

        # ------------------------------------------------------------
        # Recalcular intersecciones geométricas
        # ------------------------------------------------------------
        try:
            self.view.refresh_intersections(
                immediate=True,
                reason="restore_scenario_snapshot"
            )
        except Exception:
            pass

        # ------------------------------------------------------------
        # Restaurar estado inicial de intersecciones
        # ------------------------------------------------------------
        inter_snap = snapshot.get("intersections", {})

        try:
            intersection_models = self.view.intersection_registry.all()
        except Exception:
            intersection_models = []

        for inter in intersection_models:
            try:
                iid = str(inter.intersection_id)
                data = inter_snap.get(iid)

                if data:
                    inter.props = dict(data.get("props", {}))
                    inter.prev_props = dict(data.get("prev_props", inter.props))
                    inter.trends = list(data.get("trends", [0, 0, 0, 0, 0]))
                    inter.iteration = int(data.get("iteration", 0))
                else:
                    # Si apareció una intersección nueva, se inicializa desde padres.
                    props = self._average_parent_props_for_intersection(inter)
                    inter.props = dict(props)
                    inter.prev_props = dict(props)
                    inter.trends = [0, 0, 0, 0, 0]
                    inter.iteration = 0

            except Exception:
                pass

        try:
            self.view.refresh_intersection_colors()
        except Exception:
            pass

        return True


    def _rebuild_simulation_engine(self):
        """
        Reconstruye el motor con los registros actuales.

        Conviene hacerlo al reiniciar, para evitar que el motor arrastre
        referencias o estados internos de una corrida anterior.
        """
        try:
            self.simulation_engine = SimulationEngine(
                self.view.factor_registry,
                self.view.intersection_registry,
                self.reglas_calculo,
                seed=self._generate_simulation_seed()
            )
            if hasattr(self, "btn_diagnostics"):
                self.btn_diagnostics.setEnabled(True)
        except Exception as e:
            print(f"[main_frame] No se pudo reconstruir SimulationEngine: {e}")
            self.simulation_engine = None
            if hasattr(self, "btn_diagnostics"):
                self.btn_diagnostics.setEnabled(False)


    def _panel_data_from_factor_model(self, model):
        """
        Convierte un FactorModel al formato que espera _update_properties_panel().
        """
        if model is None:
            return {}

        props = getattr(model, "props", None)

        if not isinstance(props, dict):
            props = getattr(model, "prev_props", {}) or {}

        try:
            model.compute_intelligence()
        except Exception:
            pass

        return {
            "id": int(getattr(model, "factor_id", 0)),
            "nombre_factor": getattr(model, "nombre", ""),
            "tipo_factor": getattr(model, "tipo_factor", ""),
            "componente": getattr(model, "componente", ""),
            "masa_critica": self._safe_float(props.get("masa_critica", 0.0), 0.0),
            "diversidad": self._safe_float(props.get("diversidad", 0.0), 0.0),
            "orden": self._safe_float(props.get("orden", 0.0), 0.0),
            "entropia": self._safe_float(props.get("entropia", 0.0), 0.0),
            "calidad": self._safe_float(props.get("calidad", 0.0), 0.0),
            "evaluacion_social": self._safe_float(getattr(model, "evaluacion_social", 0.0), 0.0),
            "coef_crecimiento": self._safe_float(getattr(model, "coef_crecimiento", 1.0), 1.0),
            "coef_mantenimiento": self._safe_float(getattr(model, "coef_mantenimiento", 1.0), 1.0),
            "tipo_permeabilidad": getattr(model, "permeabilidad", ""),
        }


    def _panel_data_from_intersection_model(self, model):
        """
        Convierte una intersección al formato que espera _update_properties_panel().
        """
        if model is None:
            return {}

        props = getattr(model, "props", {}) or {}

        try:
            nombre_visible = model.display_name(self.view.factor_registry)
        except Exception:
            nombre_visible = getattr(model, "name", "Intersección")

        try:
            componente_visible = model.component_label(self.view.factor_registry)
        except Exception:
            componente_visible = ""

        return {
            "id": str(getattr(model, "intersection_id", "")),
            "nombre_factor": nombre_visible,
            "tipo_factor": "Intersección",
            "componente": componente_visible,
            "masa_critica": self._safe_float(props.get("masa_critica", 0.0), 0.0),
            "diversidad": self._safe_float(props.get("diversidad", 0.0), 0.0),
            "orden": self._safe_float(props.get("orden", 0.0), 0.0),
            "entropia": self._safe_float(props.get("entropia", 0.0), 0.0),
            "calidad": self._safe_float(props.get("calidad", 0.0), 0.0),
            "evaluacion_social": "",
            "coef_crecimiento": "",
            "coef_mantenimiento": "",
            "tipo_permeabilidad": "",
        }


    def _refresh_current_selection_panel(self):
        """
        Luego de reiniciar o aplicar cambios, refresca el panel según
        el ID que estaba seleccionado.
        """
        selected_id = self.ed_id.text().strip()

        if not selected_id:
            return

        if selected_id.startswith("I:"):
            try:
                model = self.view.intersection_registry.get(selected_id)
            except Exception:
                model = None

            self._update_properties_panel(
                self._panel_data_from_intersection_model(model)
            )
            return

        try:
            fid = int(selected_id)
            model = self.view.factor_registry.get(fid)
        except Exception:
            model = None

        self._update_properties_panel(
            self._panel_data_from_factor_model(model)
        )

    def _normalize_trends_for_save(self, raw):
        """
        Normaliza tendencias a lista de 5 enteros.

        Orden:
        [masa_critica, orden, calidad, entropia, diversidad]
        """
        keys = ["masa_critica", "orden", "calidad", "entropia", "diversidad"]
        out = [0, 0, 0, 0, 0]

        if isinstance(raw, dict):
            for i, k in enumerate(keys):
                try:
                    out[i] = int(raw.get(k, 0))
                except Exception:
                    out[i] = 0
            return out

        if isinstance(raw, list):
            for i in range(min(5, len(raw))):
                try:
                    out[i] = int(raw[i])
                except Exception:
                    out[i] = 0
            return out

        return out


    def _apply_snapshot_to_project_data(self, project_data: dict) -> dict:
        """
        Toma el JSON actual de la escena y reemplaza la sección 'factors'
        con las condiciones iniciales del último escenario aplicado.

        Importante:
        No guarda el estado avanzado de la simulación.
        Guarda el escenario inicial confirmado por el experto.
        """
        snapshot = getattr(self, "_scenario_snapshot", None)

        if not snapshot:
            raise ValueError(
                "No existe un escenario inicial aplicado para guardar."
            )

        factor_snapshot = snapshot.get("factors", {})

        if not isinstance(project_data, dict):
            project_data = {}

        factors_data = project_data.get("factors", [])

        if not isinstance(factors_data, list):
            factors_data = []

        for fdata in factors_data:
            if not isinstance(fdata, dict):
                continue

            try:
                fid = int(fdata.get("factor_id", fdata.get("id")))
            except Exception:
                continue

            snap = factor_snapshot.get(fid)

            if not snap:
                continue

            props = self._props_copy(snap.get("props", {}))
            prev_props = self._props_copy(snap.get("prev_props", props))

            init_trends = self._normalize_trends_for_save(
                snap.get("init_trends", snap.get("trends", [0, 0, 0, 0, 0]))
            )

            # ------------------------------------------------------------
            # Condiciones iniciales del escenario
            # ------------------------------------------------------------
            fdata["props"] = dict(props)
            fdata["prev_props"] = dict(prev_props)

            # Como se guarda un escenario inicial, tendencias actuales
            # e iniciales quedan alineadas.
            fdata["init_trends"] = list(init_trends)
            fdata["trends"] = list(init_trends)

            fdata["coef_crecimiento"] = self._safe_float(
                snap.get("coef_crecimiento", fdata.get("coef_crecimiento", 1.0)),
                1.0
            )

            fdata["coef_mantenimiento"] = self._safe_float(
                snap.get("coef_mantenimiento", fdata.get("coef_mantenimiento", 1.0)),
                1.0
            )

            fdata["alive"] = bool(snap.get("alive", True))
            fdata["death_iter"] = snap.get("death_iter", None)

        project_data["factors"] = factors_data

        # Marca informativa para dejar claro que este archivo representa
        # condiciones iniciales, no una simulación guardada en avance.
        project_data["saved_from"] = "Main_Frame"
        project_data["saved_content"] = "initial_conditions_only"

        return project_data

    def _save_initial_conditions_project_dialog(self):
        """
        Guarda un proyecto con las condiciones iniciales del último escenario
        aplicado.

        No guarda:
        - tick actual;
        - evolución intermedia;
        - estado avanzado de simulación;
        - historial de resultados.

        Guarda:
        - geometría del proyecto;
        - plano base autocontenido dentro de <proyecto>_assets;
        - factores con props iniciales del escenario aplicado;
        - coeficientes iniciales;
        - tendencias iniciales;
        - snapshot de reglas asociado al proyecto.

        La persistencia se delega completamente en ProjectRepository.
        """
        if not getattr(self, "project_loaded", False):
            QMessageBox.warning(
                self,
                "Guardar proyecto",
                "Primero cargá un proyecto antes de guardar."
            )
            return

        if getattr(self, "_scenario_snapshot", None) is None:
            QMessageBox.warning(
                self,
                "Guardar proyecto",
                "No hay condiciones iniciales aplicadas para guardar."
            )
            return

        try:
            projects_dir_path = projects_dir(create=True)

            # ------------------------------------------------------------
            # Nombre sugerido
            # ------------------------------------------------------------
            suggested_name = "escenario_inicial.json"

            try:
                if getattr(self, "_current_project_path", None):
                    suggested_name = os.path.basename(self._current_project_path)
            except Exception:
                pass

            dialog = QInputDialog(self)
            dialog.setWindowTitle("Guardar proyecto")
            dialog.setLabelText(
                "Nombre del archivo:\n"
                "Se guardarán solo las condiciones iniciales del escenario aplicado."
            )
            dialog.setInputMode(QInputDialog.TextInput)
            dialog.setTextValue(suggested_name)

            ok = dialog.exec_()
            nombre = dialog.textValue().strip()

            if not ok or not nombre:
                return

            if not nombre.lower().endswith(".json"):
                nombre += ".json"

            final_path = str(projects_dir_path / nombre)

            # ------------------------------------------------------------
            # Confirmar sobrescritura
            # ------------------------------------------------------------
            if os.path.exists(final_path):
                reply = QMessageBox.question(
                    self,
                    "Sobrescribir",
                    f"El archivo '{nombre}' ya existe.\n\n"
                    "¿Deseás sobrescribirlo?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No
                )

                if reply != QMessageBox.Yes:
                    return

            # ------------------------------------------------------------
            # Obtener estado actual y sustituir datos dinámicos por
            # condiciones iniciales del escenario.
            # ------------------------------------------------------------
            project_data = self.view.get_scene_data()
            project_data = self._apply_snapshot_to_project_data(project_data)

            # ------------------------------------------------------------
            # Persistencia autocontenida mediante ProjectRepository.
            # ------------------------------------------------------------
            saved_data = self.project_repository.save(
                final_path,
                project_data,
                background_source=getattr(self.view, "file_path", None),
                rules=self.rules,
            )

            self._current_project_path = final_path
            self._tutorial_example_name = None

            # ProjectRepository puede copiar el plano a un asset propio.
            # Mantener DrawingView apuntando al recurso realmente persistido.
            try:
                resolved_bg = self.project_repository.resolve_background_path(
                    final_path,
                    saved_data,
                )
                if resolved_bg is not None:
                    self.view.file_path = str(resolved_bg)
            except Exception:
                pass

            QMessageBox.information(
                self,
                "Guardar proyecto",
                "Proyecto guardado correctamente.\n\n"
                "Se guardaron las condiciones iniciales del escenario aplicado,\n"
                "no el estado avanzado de la simulación.\n\n"
                f"Archivo:\n{final_path}"
            )

        except ProjectRepositoryError as exc:
            QMessageBox.critical(
                self,
                "Error",
                f"No se pudo guardar el proyecto:\n{exc}"
            )

        except Exception as e:
            import traceback

            print(f"[save] Error guardando condiciones iniciales: {e}")
            print(traceback.format_exc())

            QMessageBox.critical(
                self,
                "Error",
                f"No se pudo guardar el proyecto:\n{e}"
            )

    def _permeabilidad_derivada_interfase(self, intersection_id):
        """Consulta en vivo la permeabilidad de los factores de una interfase.

        Devuelve texto visible y explicación para tooltip. No almacena datos,
        no modifica factores y no interviene en SimulationEngine.
        """
        no_disponible = (
            "No disponible",
            "No se pudo obtener la permeabilidad de todos los factores "
            "participantes. No se interpreta un dato faltante como valor cero.",
        )
        try:
            inter = self.view.intersection_registry.get(str(intersection_id))
            if inter is None:
                return no_disponible
            parent_ids = tuple(int(fid) for fid in inter.parent_ids)
            if len(parent_ids) < 2 or len(set(parent_ids)) != len(parent_ids):
                return no_disponible

            valores = []
            detalle = []
            for fid in parent_ids:
                factor = self.view.factor_registry.get(fid)
                if factor is None or not bool(getattr(factor, "alive", True)):
                    return no_disponible
                permeabilidad = getattr(factor, "permeabilidad", None)
                valores.append(permeabilidad)
                detalle.append((fid, permeabilidad))

            resultado = calcular_permeabilidad_interfase(valores)
        except (AttributeError, TypeError, ValueError, KeyError):
            return no_disponible

        valor_texto = (
            "0.00" if resultado.categoria == "Balanceada"
            else f"{resultado.valor:+.2f}"
        )
        display = f"{resultado.categoria} ({valor_texto})"
        sumandos = [
            "+5" if str(perm).strip().casefold() in ("abierto", "abierta")
            else "-5"
            for _, perm in detalle
        ]
        tooltip = (
            "Permeabilidad DERIVADA, calculada a partir de los factores.\n"
            + "\n".join(f"Factor {fid}: {perm}" for fid, perm in detalle)
            + f"\n({', '.join(sumandos)}) / {resultado.numero_factores} "
              f"= {resultado.valor:+.2f}\n"
            + f"Categoría: {resultado.categoria}."
        )
        if resultado.categoria == "Balanceada":
            tooltip += (
                "\nBalanceada significa que los aportes abiertos y cerrados "
                "se compensan; no significa que falte información."
            )
        return display, tooltip

    def _resumen_borde_seleccion(self, selected_id):
        """Obtiene media y diagnóstico desde tramos existentes, sin persistirlos."""
        try:
            if str(selected_id).startswith("I:"):
                inter = self.view.intersection_registry.get(str(selected_id))
                if inter is None:
                    return None
                return resumen_borde_interfase(getattr(inter, "boundary_segments", []))
            fid = int(selected_id)
            for item in self.view.shapes:
                if hasattr(item, "get_id") and int(item.get_id()) == fid:
                    return resumen_borde_factor(item.boundary_segments_scene())
        except (ValueError, TypeError, AttributeError, RuntimeError):
            return None
        return None

    def _toggle_border_inspection(self, checked):
        selected_id = str(self.ed_id.text() or "").strip()
        valid = bool(selected_id and self._resumen_borde_seleccion(selected_id))
        if checked and not valid:
            self.btn_inspeccionar_borde.setChecked(False)
            return
        if not hasattr(self, "view"):
            return
        self.view.set_border_inspection_target(selected_id if checked else None)
        self.lbl_tramo_borde.setText(
            "Hacé clic sobre un segmento del contorno (Esc para salir)."
            if checked else "Consulta de tramo desactivada."
        )

    def _on_border_segment_inspected(self, data):
        if not isinstance(data, dict) or not self.btn_inspeccionar_borde.isChecked():
            return
        if not data.get("hit"):
            self.lbl_tramo_borde.setText(
                "No se identificó un tramo cercano. Acercá el zoom o tocá el contorno."
            )
            return
        idx = int(data.get("index", 0)) + 1
        value = float(data.get("edge_value", 0.0))
        length = float(data.get("length", 0.0))
        self.lbl_tramo_borde.setText(
            f"Tramo {idx} · borde {value:+.2f} · longitud {length:.2f}"
        )
        sources = data.get("sources", [])
        if sources:
            origin = "; ".join(
                f"Factor {int(src['factor_id'])}, tramo {int(src['base_segment_index']) + 1}: "
                f"{float(src['edge_value']):+.2f}"
                for src in sources
            )
            note = "Fuentes heredadas: " + origin
        else:
            note = (
                "Sin fuentes directas; valor efectivo derivado 0."
                if data.get("kind") == "interfase"
                else "Valor del tramo base del factor."
            )
        self.lbl_tramo_borde.setToolTip(note)
        self.ed_borde.setToolTip(
            self.ed_borde.toolTip().split("\nTramo consultado:")[0]
            + f"\nTramo consultado: {idx} · {value:+.2f} · {length:.2f} unidades.\n"
            + note
        )

    def _live_selection_panel_props(self, props):
        """Obtiene el estado ACTUAL del factor seleccionado para el panel.

        DrawingView puede emitir ``prev_props`` (estado t-1) al seleccionar
        una figura. Las consultas de Main_Frame deben usar ``model.props``
        (estado t), sin cambiar la evolución del motor ni la persistencia.
        Se respeta la ruta existente de interfases, que ya lee valores actuales.
        """
        if not isinstance(props, dict) or not props:
            return props

        selected_id = str(props.get("id", "") or "").strip()
        if not selected_id or selected_id.startswith("I:"):
            return props

        try:
            model = self.view.factor_registry.get(int(selected_id))
        except (AttributeError, TypeError, ValueError, RuntimeError):
            return props

        if model is None or not isinstance(getattr(model, "props", None), dict):
            return props

        # Reutilizamos el mismo adaptador que emplea Reiniciar. Los datos del
        # registro (incluyendo las cinco propiedades) prevalecen sobre los
        # valores potencialmente desactualizados recibidos por la señal.
        live_props = self._panel_data_from_factor_model(model)
        return {**props, **live_props}

    def _update_properties_panel(self, props):
        """Actualiza el panel con el estado actual al seleccionar una entidad."""
        props = self._live_selection_panel_props(props)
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
            self.ed_borde.setToolTip("")
            self._inspection_selected_id = ""
            self.btn_inspeccionar_borde.setChecked(False)
            self.btn_inspeccionar_borde.setEnabled(False)
            self.lbl_tramo_borde.setText("Seleccioná un elemento para consultar sus bordes.")
            self.lbl_tramo_borde.setToolTip("")
            self.Permeabilidad.clear()
            self.Permeabilidad.setToolTip("")

            try:
                self.chart.set_values([0, 0, 0, 0, 0])
                self._set_nia_label("NIA: 0.00")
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
        selected_id = str(props.get("id", "") or "").strip()
        if selected_id != self._inspection_selected_id:
            self.btn_inspeccionar_borde.setChecked(False)
            self.lbl_tramo_borde.setToolTip("")
            self._inspection_selected_id = selected_id
        resumen = self._resumen_borde_seleccion(selected_id)
        if resumen is None:
            self.ed_borde.setText("No disponible")
            self.ed_borde.setToolTip("No hay tramos válidos de borde para calcular el promedio.")
        else:
            self.ed_borde.setText(f"{resumen.promedio:+.2f}")
            self.ed_borde.setToolTip(
                "Promedio firmado ponderado por longitud visual.\n"
                f"Longitud total: {resumen.longitud_total:.2f} unidades\n"
                f"Tramos válidos: {resumen.tramos_validos}\n"
                "Incluye tramos con valor cero. No modifica los bordes originales."
            )
        self.btn_inspeccionar_borde.setEnabled(resumen is not None)
        if selected_id.startswith("I:"):
            texto_perm, detalle_perm = self._permeabilidad_derivada_interfase(selected_id)
            self.Permeabilidad.setText(texto_perm)
            self.Permeabilidad.setToolTip(detalle_perm)
        else:
            # En factores se conserva la permeabilidad propia tal como estaba.
            self.Permeabilidad.setText(get_str("tipo_permeabilidad"))
            self.Permeabilidad.setToolTip("Permeabilidad propia del factor.")
        
        valores_reales = [
            float(props.get("masa_critica", 0.0)),
            float(props.get("diversidad", 0.0)),
            float(props.get("orden", 0.0)),
            float(props.get("calidad", 0.0)),
            float(props.get("entropia", 0.0))
        ]
        
        nia = sum(valores_reales) / 5.0
        
        self.chart.set_values(valores_reales)
        self._set_nia_label(f"NIA: {nia:.2f}")

        # Las intersecciones son solo lectura por ahora.
        try:
            selected_id = str(props.get("id", "")).strip()
            is_intersection = selected_id.startswith("I:")

            self._set_scenario_editing_enabled(
                self._is_scenario_edit_allowed() and not is_intersection
            )
        except Exception:
            pass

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

        elif action == "Abrir variante didáctica (10 %)...":
            self._load_tutorial_example(alternative=True)

        elif action == "Guardar proyecto...":
            self._save_initial_conditions_project_dialog()

        elif action == "Cargar reglas...":
            self._on_load_rules_clicked()

        elif action == "Guardar resultados de simulación...":
            self._save_simulation_run_dialog()

        elif action == "Comparar escenarios...":
            self._compare_simulation_runs_dialog()

        elif action == "Reutilizar semilla de una ejecución...":
            self._select_seed_from_saved_run()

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
        
    def _load_project_from_path(self, path, *, show_success=True):
        """
        Carga un proyecto concreto en Main_Frame.

        Esta función concentra la lógica real de carga para que pueda usarse
        tanto desde:
        - el botón "Cargar Proyecto";
        - el flujo de Login_Frame mediante project_path.

        La lectura y validación se delegan en ProjectRepository. El estado de
        Main_Frame solo se modifica después de que el archivo haya superado la
        validación sintáctica y estructural.
        """
        if not path:
            return False

        path = os.fspath(path)

        # ------------------------------------------------------------
        # 1. Leer y validar ANTES de tocar el estado actual.
        # ------------------------------------------------------------
        try:
            project_data = self.project_repository.load(path)
        except ProjectRepositoryError as exc:
            QMessageBox.critical(
                self,
                "Error",
                f"No se pudo abrir:\n{exc}"
            )
            return False

        # ------------------------------------------------------------
        # 2. Solo un proyecto válido llega a reconstruir Main_Frame.
        # ------------------------------------------------------------
        try:
            if not hasattr(self, "view") or self.view is None:
                QMessageBox.critical(
                    self,
                    "Error",
                    "La vista no está inicializada."
                )
                return False

            # El archivo ya fue validado. Antes de reemplazar la escena se
            # protege el historial actual y luego se conserva en memoria.
            if not self._confirm_current_history_transition("cargar otro proyecto"):
                return False
            self._stop_demo()
            self._archive_simulation_history("project_changed")

            # --------------------------------------------------------
            # 2.a Reglas autocontenidas del proyecto.
            #
            # En formato 2.1 el proyecto guarda su propio snapshot de
            # reglas. Si existe, debe tener prioridad sobre las reglas
            # externas/autocargadas para que el proyecto sea realmente
            # reproducible.
            # --------------------------------------------------------
            project_rules = project_data.get("rules")

            if isinstance(project_rules, dict) and project_rules:
                self.rules = project_rules
                self.rules_data = project_rules
                self.reglas_calculo = self.generar_reglas_para_calculo()

                self.allowed_factors_strings = project_rules.get(
                    "factores",
                    self.allowed_factors_strings
                )

                meta_raw = project_rules.get("metadata_categorias", {})
                try:
                    self.categories_map = {
                        int(k): v for k, v in meta_raw.items()
                    }
                except Exception:
                    self.categories_map = {}

                # Sincronizar catálogo/reglas con DrawingView.
                try:
                    self.view.current_factors = self.allowed_factors_strings
                    self.view.categories_map = self.categories_map
                except Exception:
                    pass

                # Sincronizar controles de Main_Frame.
                try:
                    self.factor_names = list(self.allowed_factors_strings)

                    self.cmb_factor.blockSignals(True)
                    self.cmb_factor.clear()
                    self.cmb_factor.addItem("Seleccione un factor")
                    self.cmb_factor.addItems(self.factor_names)
                    self.cmb_factor.setEnabled(True)
                    self.cmb_factor.blockSignals(False)

                    self._update_combo_buttons_labels(self.factor_names)
                except Exception:
                    pass

            # Si el proyecto carece de snapshot de reglas, el catálogo fijo sigue
            # permitiendo filtrar factores. No exige un archivo externo de reglas.
            if not self.cmb_factor.isEnabled() and self.allowed_factors_strings:
                self.cmb_factor.blockSignals(True)
                self.cmb_factor.clear()
                self.cmb_factor.addItem("Seleccione un factor")
                self.cmb_factor.addItems(list(self.allowed_factors_strings))
                self.cmb_factor.setEnabled(True)
                self.cmb_factor.blockSignals(False)
                self._update_combo_buttons_labels(self.allowed_factors_strings)

            # Carpeta base del JSON para resolver recursos relativos.
            project_dir = self.project_repository.project_base_dir(path)

            # Cargar escena completa.
            self.view.load_scene_from_data(
                project_data,
                project_base_dir=project_dir
            )

            # Main_Frame abre maximizada. Una vez reconstruida la escena,
            # reajustamos el plano al tamaño real del viewport.
            QTimer.singleShot(
                0,
                self._fit_loaded_project_to_window
            )
            QTimer.singleShot(
                120,
                self._fit_loaded_project_to_window
            )

            # La ruta actual se actualiza recién después de una reconstrucción
            # válida de la escena.
            self._current_project_path = path
            self._tutorial_example_name = None

            # Actualizar título con el proyecto activo.
            try:
                self.setWindowTitle(
                    f"Interfaz de Simulación - {os.path.basename(path)}"
                )
            except Exception:
                pass

            # Crear motor de simulación con los registros reconstruidos.
            self.simulation_engine = SimulationEngine(
                self.view.factor_registry,
                self.view.intersection_registry,
                self.reglas_calculo,
                seed=self._generate_simulation_seed()
            )

            # Las intersecciones arrancan como condiciones iniciales derivadas
            # de los factores cargados.
            self._reset_intersections_to_initial_from_parents()

            # Guardamos el escenario inicial cargado.
            self._capture_scenario_snapshot()

            self.project_loaded = True
            self.current_tick = 0

            # Controles disponibles porque ya existe un proyecto operativo.
            self.btn_start.setEnabled(True)
            self.btn_reset.setEnabled(True)
            self.btn_stop.setEnabled(False)
            self.btn_diagnostics.setEnabled(True)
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

            if show_success:
                QMessageBox.information(
                    self,
                    "Éxito",
                    "Proyecto cargado correctamente.\n\n"
                    f"Factores cargados: {factor_count}\n"
                    f"Intersecciones detectadas: {inter_count}"
                )

            return True

        except Exception as e:
            import traceback

            print(f"Error reconstruyendo proyecto: {e}")
            print(traceback.format_exc())

            QMessageBox.critical(
                self,
                "Error",
                f"El proyecto pasó la validación, pero no pudo reconstruirse:\n{e}"
            )
            return False


    def _on_load_project_clicked(self):
        """
        Abre el selector de archivos y delega la carga real en
        _load_project_from_path().
        """
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Cargar Proyecto",
            "",
            "Proyecto (*.json)"
        )

        if not path:
            return

        self._load_project_from_path(
            path,
            show_success=True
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
            
    def _set_nia_label(self, text):
        """Actualiza el indicador y su resumen sin depender de si está plegado."""
        self.lbl_nia.setText(text)
        self.grp_chart.set_summary_text(text)

    def _on_nia_color_mode_changed(self, text):
        """Alterna entre NIA escalonado y gradiente sin recalcular geometría."""
        mode = "nia_gradient" if str(text).strip().lower() == "gradiente" else "nia_step"
        self.grp_nia_view.set_summary_text(
            f"{text} · Violeta ≤ 1 · Rojo ≥ 7"
        )

        try:
            self.nia_legend_steps.setVisible(mode == "nia_step")
            self.nia_legend_gradient.setVisible(mode == "nia_gradient")
        except Exception:
            pass

        try:
            if hasattr(self, "view") and self.view is not None:
                self.view.set_intersection_color_mode(mode)
        except Exception:
            pass


    def _on_factor_filter_changed(self, text):
        """
        Aplica un filtro exclusivamente visual por componente.

        No recalcula ni modifica IntersectionRegistry.
        """
        self._clear_active_selection(reason="factor_filter_changed")

        if hasattr(self, "view") and self.view:
            self.view.filter_by_component(text)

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
        
        # El resumen muestra los filtros activados incluso con el panel plegado.
        if selected_ids:
            visible_ids = ", ".join(map(str, selected_ids[:8]))
            extra = f" y {len(selected_ids) - 8} más" if len(selected_ids) > 8 else ""
            self.grp_combo.set_summary_text(
                f"{len(selected_ids)} componentes: {visible_ids}{extra}"
            )
        else:
            self.grp_combo.set_summary_text("Sin selección · todos los componentes")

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
        
        # Informar siempre del filtro que está activo cuando el panel se pliega.
        self.grp_filter.set_summary_text(
            "Niveles activos: " + ", ".join(map(str, sorted(niveles_activos)))
            if niveles_activos else "Sin filtro · todos los niveles"
        )

        # Le enviamos la lista a nuestra vista de dibujo
        if hasattr(self, 'view') and self.view:
            self.view.filter_by_nia_levels(niveles_activos)

    def _on_superposition_ok_clicked(self):
        """
        Muestra únicamente interfases del orden exacto seleccionado.

        0 / "Todos" no aplica filtro de superposición.
        El filtro es exclusivamente visual: no modifica IntersectionRegistry
        ni los factores que participan de la simulación.
        """
        self._clear_active_selection(reason="superposition_ok")

        nivel = int(self.spin_super.value())
        self._applied_superposition_level = nivel
        self.grp_super.set_summary_text(
            f"Orden {nivel} · interfases de {nivel} factores"
            if nivel else "Todos · sin filtro de superposición"
        )

        if hasattr(self, "view") and self.view:
            self.view.filter_by_superposition_level(nivel)


    def _on_superposition_cancel_clicked(self):
        """
        Quita el filtro visual por nivel de superposición.
        """
        self._clear_active_selection(reason="superposition_cancel")

        self.spin_super.setValue(0)
        self._applied_superposition_level = 0
        self.grp_super.set_summary_text("Todos · sin filtro de superposición")

        if hasattr(self, "view") and self.view:
            self.view.filter_by_superposition_level(0)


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
        """Intenta cargar el último archivo de reglas usado.

        Las rutas relativas se resuelven siempre contra ``project_root()`` y no
        contra el directorio de trabajo actual. Esto es importante al iniciar
        una build de Nuitka desde un acceso directo o desde otra carpeta.
        """
        settings = QSettings("ProyectoSimulacion", "AppConfig")
        stored_path = settings.value("last_rules_path")

        if not stored_path or not isinstance(stored_path, str):
            print("No hay reglas previas guardadas.")
            return

        stored_path = stored_path.strip()
        if not stored_path:
            print("No hay reglas previas guardadas.")
            return

        if os.path.isabs(stored_path):
            candidates = [stored_path]
        else:
            candidates = [
                os.path.abspath(os.path.join(str(project_root()), stored_path)),
                # Compatibilidad con configuraciones anteriores que resolvían
                # la ruta relativa respecto del directorio de trabajo.
                os.path.abspath(stored_path),
                # Compatibilidad adicional con la antigua carpeta
                # resources/rules.
                str(resource_path("rules", os.path.basename(stored_path))),
            ]

        for candidate in candidates:
            if os.path.exists(candidate):
                self._load_rules_from_path(candidate)
                return

        print(f"El archivo de reglas guardado no existe: {stored_path}")
            
    def _on_load_rules_clicked(self):
        """Botón manual para cambiar de biblioteca de reglas."""
        start_dir = str(rules_dir(create=True))
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Cargar Reglas",
            start_dir,
            "Archivos JSON (*.json)",
        )
        if path:
            self._load_rules_from_path(path)

    def _remember_rules_path(self, path):
        """Persiste la última biblioteca de reglas sin depender de ``cwd``."""
        try:
            root = os.path.abspath(str(project_root()))
            absolute_path = os.path.abspath(str(path))
            try:
                rel_path = os.path.relpath(absolute_path, root)
                if rel_path == os.pardir or rel_path.startswith(os.pardir + os.sep):
                    stored_path = absolute_path
                else:
                    stored_path = rel_path
            except ValueError:
                stored_path = absolute_path

            settings = QSettings("ProyectoSimulacion", "AppConfig")
            settings.setValue("last_rules_path", stored_path)
        except Exception as exc:
            print(f"No se pudo recordar la ruta de reglas: {exc}")

    def _load_rules_from_path(self, path):
        """Lógica central de carga (usada por autoloader y botón manual)."""
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            if "factores" not in data or "reglas" not in data:
                # Si falla, no mostramos error crítico, solo print para no molestar al inicio
                print("El archivo JSON no tiene el formato de reglas correcto.")
                return

            if not self._confirm_current_history_transition("cambiar la configuración de reglas"):
                return
            if hasattr(self, "timer") and self.timer.isActive():
                QMessageBox.warning(
                    self,
                    "Cargar reglas",
                    "Pausá la simulación antes de cambiar la configuración de reglas.",
                )
                return

            # Guardar datos
            self.rules_data = data
            self.factor_names = data["factores"]
            self._remember_rules_path(path)

            # Actualizar reglas activas del Main_Frame.
            self.rules = data
            self.reglas_calculo = self.generar_reglas_para_calculo()

            # Si ya hay un escenario cargado, la siguiente ejecución debe usar
            # realmente estas reglas. Se cierra la corrida anterior y se
            # reconstruye el motor desde las condiciones iniciales confirmadas.
            if getattr(self, "project_loaded", False):
                self._stop_demo()
                self._archive_simulation_history("rules_changed")
                self._restore_scenario_snapshot()
                self._reset_intersections_to_initial_from_parents()
                self.current_tick = 0
                if hasattr(self, "lbl_ticks"):
                    self.lbl_ticks.setText("Ticks: 0")
                self._rebuild_simulation_engine()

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

            # La carga del proyecto ya está disponible desde el inicio.
            # Cargar reglas actualiza filtros y catálogo, pero no habilita/deshabilita
            # la posibilidad de abrir un proyecto.
            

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

        # Si una carga de reglas inhabilita componentes seleccionados,
        # el resumen no debe conservar una selección obsoleta.
        seleccionados = [i + 1 for i, btn in enumerate(self.combo_buttons) if btn.isChecked()]
        if seleccionados:
            visibles = ", ".join(map(str, seleccionados[:8]))
            extra = f" y {len(seleccionados) - 8} más" if len(seleccionados) > 8 else ""
            self.grp_combo.set_summary_text(f"{len(seleccionados)} componentes: {visibles}{extra}")
        else:
            self.grp_combo.set_summary_text("Sin selección · todos los componentes")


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
    
    