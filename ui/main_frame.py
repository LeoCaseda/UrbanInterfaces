from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import (
    QWidget, QLabel, QPushButton, QLineEdit, QVBoxLayout,
    QHBoxLayout, QProgressBar, QGraphicsView, QGraphicsScene,
    QSplitter, QFrame, QSizePolicy, QComboBox, QGroupBox, QGridLayout,
    QSpacerItem, QSpinBox
)
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import os

from core.simulation import run_step, compute_nia



class BarChart(FigureCanvas):
    def __init__(self, parent=None):
        fig = Figure(figsize=(3.2, 2.2), tight_layout=True)
        super().__init__(fig)
        self.setParent(parent)
        self.ax = self.figure.add_subplot(111)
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
        self.ax.clear()
        self.ax.bar(self.labels, self.values)
        self.ax.axhline(self.threshold, linestyle="--", linewidth=1)
        ymax = max(7, max(self.values) + 1)
        self.ax.set_ylim(0, ymax)
        self.draw()

class Main_Frame(QWidget):
    
    closed = pyqtSignal()
    
    def __init__(self, rules=None, parent = None):
        super().__init__(parent)

        self.rules = rules or {"threshold": 4.0}
        self.setWindowTitle("Interfaz de Simulación")
        icon_path = os.path.join(os.path.dirname(__file__), "..", "logo_interfases.ico")
        icon_path = os.path.abspath(icon_path)
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        self.resize(1400, 780)
        self.setMinimumSize(1200, 700)

        splitter = QSplitter(Qt.Horizontal, self)
        splitter.setCollapsible(0, False)
        splitter.setCollapsible(1, False)
        splitter.setCollapsible(2, False)

        # === Left controls
        controls_panel = QFrame()
        controls_panel.setFrameShape(QFrame.StyledPanel)
        controls_panel.setMaximumWidth(320)
        lyt_controls = QVBoxLayout(controls_panel)
        lyt_controls.setSpacing(10)
        lyt_controls.setContentsMargins(10, 10, 10, 10)

        lbl_archivo = QLabel("Archivo")
        lbl_archivo.setStyleSheet("color:#1f4e9d; font-weight:600;")
        cmb_archivo = QComboBox()
        cmb_archivo.addItems(["Seleccione una opción", "Nuevo", "Abrir...", "Guardar", "Guardar como..."])
        lyt_controls.addWidget(lbl_archivo)
        lyt_controls.addWidget(cmb_archivo)

        lbl_factor = QLabel("Seleccione un factor\npara ver sus interfaces")
        lbl_factor.setStyleSheet("color:#1f4e9d; font-weight:600;")
        cmb_factor = QComboBox()
        cmb_factor.addItems(["Seleccione un factor", "MC", "DI", "OR", "ESoc", "CA", "EN"])
        lyt_controls.addWidget(lbl_factor)
        lyt_controls.addWidget(cmb_factor)

        row_proj = QHBoxLayout()
        btn_cargar_proy = QPushButton("Cargar Proyecto")
        btn_delete = QPushButton("Delete")
        row_proj.addWidget(btn_cargar_proy)
        row_proj.addStretch(1)
        row_proj.addWidget(btn_delete)
        lyt_controls.addLayout(row_proj)

        btn_cambiar_img = QPushButton("Cambiar imagen")
        lyt_controls.addWidget(btn_cambiar_img)

        lyt_controls.addSpacerItem(QSpacerItem(0, 0, QSizePolicy.Minimum, QSizePolicy.Expanding))

        box = QGroupBox("PANEL DE MODIFICACIÓN DE VALORES")
        grid = QGridLayout(box)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        box.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)

        def add_row(idx, texto, botones="ok_cancel"):
            lbl = QLabel(texto)
            edit = QLineEdit()
            grid.addWidget(lbl, idx, 0)
            if botones == "ok_cancel":
                btn_ok = QPushButton("OK")
                btn_cancel = QPushButton("Cancel")
                grid.addWidget(edit, idx, 1)
                grid.addWidget(btn_ok, idx, 2)
                grid.addWidget(btn_cancel, idx, 3)
            elif botones == "ok":
                btn_ok = QPushButton("OK")
                grid.addWidget(edit, idx, 1)
                grid.addWidget(btn_ok, idx, 2, 1, 2)
            else:
                grid.addWidget(edit, idx, 1, 1, 3)
            return edit

        row = 0
        self.ed_mc  = add_row(row, "MC:",   "ok_cancel"); row += 1
        self.ed_di  = add_row(row, "DI:",   "ok_cancel"); row += 1
        self.ed_or  = add_row(row, "OR:",   "ok_cancel"); row += 1
        self.ed_eam = add_row(row, "ESoc:", "ok_cancel"); row += 1
        self.ed_ca  = add_row(row, "CA:",   "ok_cancel"); row += 1
        self.ed_en  = add_row(row, "EN:",   "ok_cancel"); row += 1

        lbl_vinc = QLabel("VINCULO")
        lbl_vinc.setAlignment(Qt.AlignCenter)
        lbl_vinc.setStyleSheet("color:#1f4e9d; font-weight:600;")
        grid.addWidget(lbl_vinc, row, 0, 1, 4); row += 1

        self.Tipo           = add_row(row, "Tipo",          "none"); row += 1
        self.Permeabilidad  = add_row(row, "Permeab.", "none"); row += 1

        self.ed_crecim = add_row(row, "Coef. Crecim.", "ok_cancel"); row += 1
        self.ed_manten = add_row(row, "Coef. Manten.", "ok_cancel"); row += 1
        self.ed_borde  = add_row(row, "Borde",         "ok_cancel"); row += 1

        lyt_controls.addWidget(box)

        # === Center canvas + progress ===
        center_panel = QFrame()
        center_panel.setFrameShape(QFrame.StyledPanel)
        lyt_center = QVBoxLayout(center_panel)

        self.scene = QGraphicsScene()
        self.canvas = QGraphicsView(self.scene)
        self.canvas.setBackgroundBrush(Qt.white)
        self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        lyt_center.addWidget(self.canvas, 1)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        lyt_center.addWidget(self.progress)

        row_sim = QHBoxLayout()
        self.btn_start = QPushButton("Iniciar simulación")
        self.btn_stop = QPushButton("Detener")
        self.btn_stop.setEnabled(False)
        row_sim.addWidget(self.btn_start)
        row_sim.addWidget(self.btn_stop)
        lyt_center.addLayout(row_sim)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick_progress)
        self.btn_start.clicked.connect(self._start_demo)
        self.btn_stop.clicked.connect(self._stop_demo)

        # === Right panel: chart + panels
        right_panel = QFrame()
        right_panel.setFrameShape(QFrame.StyledPanel)
        right_panel.setMaximumWidth(340)
        lyt_right = QVBoxLayout(right_panel)
        lyt_right.setSpacing(10)
        lyt_right.setContentsMargins(8, 8, 8, 8)

        title_nia = QLabel("NIVEL INTELIGENCIA AMBIENTAL")
        title_nia.setStyleSheet("color:#1f4e9d; font-weight:700;")
        lyt_right.addWidget(title_nia)

        grp_chart = QGroupBox()
        grp_chart.setMinimumHeight(250)
        lyt_chart = QVBoxLayout(grp_chart) 
        lyt_chart.setContentsMargins(8, 6, 8, 6)
        self.lbl_nia = QLabel("NIA: 4.2")
        self.lbl_nia.setAlignment(Qt.AlignCenter)
        self.chart = BarChart()
        self.chart.set_values([7, 6, 3, 5, 4], threshold=float(self.rules.get("threshold", 4.0)))
        lyt_chart.addWidget(self.lbl_nia)
        lyt_chart.addWidget(self.chart)
        lyt_right.addWidget(grp_chart)

        lyt_right.addStretch(1)

        grp_combo = QGroupBox("PANEL DE COMBINACION DE FACTORES\n(Seleccione más de un factor)")
        lyt_combo = QGridLayout(grp_combo)
        lyt_combo.setHorizontalSpacing(6)
        lyt_combo.setVerticalSpacing(6)
        self.combo_buttons = []
        cols = 5
        for i in range(32):
            b = QPushButton(str(i + 1))
            b.setCheckable(True)
            b.setMinimumWidth(36)
            b.setMinimumHeight(20)
            self.combo_buttons.append(b)
            r, c = divmod(i, cols)
            lyt_combo.addWidget(b, r, c)
        lyt_right.addWidget(grp_combo)

        grp_filter = QGroupBox("PANEL DE FILTRO DE DATOS")
        lyt_filter = QVBoxLayout(grp_filter)
        lbl_int = QLabel("SEGÚN NIVEL INTELIGENCIA\n(Seleccione el nivel deseado)")
        lbl_int.setStyleSheet("color:#1f4e9d;")
        lyt_filter.addWidget(lbl_int)

        grid_int = QGridLayout()
        grid_int.setHorizontalSpacing(6)
        grid_int.setVerticalSpacing(6)
        self.filter_buttons = []
        for i in range(7):
            b = QPushButton(str(i + 1))
            b.setCheckable(True)
            b.setMinimumWidth(36)
            b.setMinimumHeight(20)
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
        self.spin_super.setFixedSize(70, 30)
        row_sup.addWidget(self.spin_super)
        row_sup.addStretch(1)
        btn_ok_sup = QPushButton("OK")
        btn_cancel_sup = QPushButton("Cancel")
        row_sup.addWidget(btn_ok_sup)
        row_sup.addWidget(btn_cancel_sup)
        lyt_super.addLayout(row_sup)

        lyt_right.addWidget(grp_super)

        splitter.addWidget(controls_panel)
        splitter.addWidget(center_panel)
        splitter.addWidget(right_panel)

        splitter.setSizes([300, 900, 340])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)

        root = QHBoxLayout(self)
        root.addWidget(splitter)
        self.setLayout(root)

        self._draw_example()

    def _start_demo(self):
        self.progress.setValue(0)
        self.timer.start(35)
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)

    def _stop_demo(self):
        self.timer.stop()
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)

    def _tick_progress(self):
        v = run_step(self.progress.value())
        if v >= 100:
            self._stop_demo()
        self.progress.setValue(v)
        # Actualiza NIA con valores simulados (ejemplo)
        nia = compute_nia([7, 6, 3, 5, 4])
        self.lbl_nia.setText(f"NIA: {nia:.2f}")

    def _draw_example(self):
        self.scene.clear()
        self.scene.addRect(40, 40, 220, 120)
        self.scene.addEllipse(300, 100, 140, 140)
        self.scene.addText("Área de dibujo")
        
    def closeEvent(self, event):
        # En vez de cerrar la app, sólo ocultamos y avisamos al controlador
        self.hide()
        self.closed.emit()
        event.accept()
