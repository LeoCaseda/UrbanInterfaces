import sys 

import gc
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QIcon, QBrush, QColor, QPen 
from PyQt5.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton, QLineEdit, QVBoxLayout, 
    QHBoxLayout, QProgressBar, QGraphicsView, QGraphicsScene,
    QSplitter, QFrame, QSizePolicy, QComboBox, QGroupBox, QGridLayout,
    QSpacerItem, QSpinBox, QStyleFactory 
)
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import matplotlib.pyplot as plt 
import os

# --- Stubs de simulación ---
def run_step(v):
    import time
    time.sleep(0.01) 
    return v + 1

def compute_nia(values):
    import numpy as np
    return np.mean(values)
# ---------------------------


class BarChart(FigureCanvas):
    """
    Gráfico de Matplotlib con tema oscuro integrado.
    """
    def __init__(self, parent=None):
        # --- Limpieza Preventiva Global ---
        # Cerramos cualquier figura que haya quedado colgando de sesiones anteriores
        plt.close('all')

        # --- Colores del Tema ---
        self.BG_COLOR = "#0b1220"     
        self.PLOT_BG_COLOR = "#1e293b" 
        self.TEXT_COLOR = "#e2e8f0"   
        self.BAR_COLOR = "#2563eb"    
        self.LINE_COLOR = "#f59e0b"   
        self.BORDER_COLOR = "#334155" 
        
        # Creamos la figura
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
        # Verificación de seguridad: si el objeto ha sido borrado, no dibujar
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
            pass # Evitar crash si se dibuja mientras se cierra

    def cleanup(self):
        try:
            # Desconectar eventos
            if self.fig:
                self.fig.canvas.mpl_disconnect('all')
                
            # Cerrar figura
            if self.fig:
                plt.close(self.fig)
                
            # Limpiar referencias
            self.ax = None
            self.fig = None
            
            # Remover del parent
            self.setParent(None)
            
        except Exception as e:
            print(f"Error en cleanup: {e}")


class Main_Frame(QWidget):
    
    closed = pyqtSignal()
    
    def __init__(self, rules=None, parent = None):
        super().__init__(parent)
        
        # Habilitar destrucción automática al cerrar para liberar memoria C++
        self.setAttribute(Qt.WA_DeleteOnClose, True)

        self.setStyle(QStyleFactory.create("Fusion"))
        self.setObjectName("MainFrame") 

        self.rules = rules or {"threshold": 4.0}
        self.setWindowTitle("Interfaz de Simulación")
        icon_path = os.path.join(os.path.dirname(__file__), "..", "logo_interfases.ico")
        icon_path = os.path.abspath(icon_path)
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        self.resize(1400, 780)
        self.setMinimumSize(1200, 950)

        splitter = QSplitter(Qt.Horizontal, self)

        # === Left controls ===
        controls_panel = QFrame()
        controls_panel.setMaximumWidth(320)
        controls_panel.setObjectName("SidePanel") 
        lyt_controls = QVBoxLayout(controls_panel)
        lyt_controls.setSpacing(10)
        lyt_controls.setContentsMargins(15, 15, 15, 15)

        lbl_archivo = QLabel("Archivo")
        lbl_archivo.setObjectName("Title") 
        cmb_archivo = QComboBox()
        cmb_archivo.addItems(["Seleccione una opción", "Nuevo", "Abrir...", "Guardar", "Guardar como..."])
        lyt_controls.addWidget(lbl_archivo)
        lyt_controls.addWidget(cmb_archivo)
        lyt_controls.addSpacing(10)

        lbl_factor = QLabel("Seleccione un factor\npara ver sus interfaces")
        lbl_factor.setObjectName("Title") 
        cmb_factor = QComboBox()
        cmb_factor.addItems(["Seleccione un factor", "MC", "DI", "OR", "EN", "CA", "ESoc"])
        lyt_controls.addWidget(lbl_factor)
        lyt_controls.addWidget(cmb_factor)
        lyt_controls.addSpacing(10)

        row_proj = QHBoxLayout()
        btn_cargar_proy = QPushButton("Cargar Proyecto")
        btn_cargar_proy.setObjectName("Primary") 
        btn_delete = QPushButton("Delete")
        btn_delete.setObjectName("Danger") 
        row_proj.addWidget(btn_cargar_proy)
        row_proj.addStretch(1)
        row_proj.addWidget(btn_delete)
        lyt_controls.addLayout(row_proj)

        btn_cambiar_img = QPushButton("Cambiar imagen")
        btn_cambiar_img.setObjectName("Ghost") 
        lyt_controls.addWidget(btn_cambiar_img)

        lyt_controls.addSpacerItem(QSpacerItem(0, 0, QSizePolicy.Minimum, QSizePolicy.Expanding))

        box = QGroupBox("PANEL DE MODIFICACIÓN DE VALORES")
        grid = QGridLayout(box)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(10)

        def add_row(idx, texto, botones="ok_cancel"):
            lbl = QLabel(texto)
            edit = QLineEdit()
            grid.addWidget(lbl, idx, 0)
            if botones == "ok_cancel":
                btn_ok = QPushButton("OK")
                btn_ok.setObjectName("Primary")
                btn_cancel = QPushButton("Cancel")
                btn_cancel.setObjectName("CancelButton") 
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

        self.Tipo            = add_row(row, "Tipo",       "none"); row += 1
        self.Permeabilidad   = add_row(row, "Permeab.",   "none"); row += 1

        self.ed_crecim = add_row(row, "Coef. Crecim.", "ok_cancel"); row += 1
        self.ed_manten = add_row(row, "Coef. Manten.", "ok_cancel"); row += 1
        self.ed_borde  = add_row(row, "Borde",         "ok_cancel"); row += 1

        lyt_controls.addWidget(box)

        # === Center canvas + progress ===
        center_panel = QFrame()
        lyt_center = QVBoxLayout(center_panel)
        lyt_center.setContentsMargins(10, 15, 10, 10) 

        self.scene = QGraphicsScene()
        self.canvas = QGraphicsView(self.scene)
        self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        lyt_center.addWidget(self.canvas, 1)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False) 
        lyt_center.addWidget(self.progress)

        row_sim = QHBoxLayout()
        self.btn_start = QPushButton("Iniciar simulación")
        self.btn_start.setObjectName("Primary") 
        self.btn_stop = QPushButton("Detener")
        self.btn_stop.setObjectName("Danger") 
        self.btn_stop.setEnabled(False)
        row_sim.addWidget(self.btn_start)
        row_sim.addWidget(self.btn_stop)
        lyt_center.addLayout(row_sim)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick_progress)
        self.btn_start.clicked.connect(self._start_demo)
        self.btn_stop.clicked.connect(self._stop_demo)

        # === Right panel ===
        right_panel = QFrame()
        right_panel.setMaximumWidth(340)
        right_panel.setObjectName("SidePanel") 
        lyt_right = QVBoxLayout(right_panel)
        lyt_right.setSpacing(10)
        lyt_right.setContentsMargins(15, 15, 15, 15)

        title_nia = QLabel("NIVEL INTELIGENCIA AMBIENTAL")
        title_nia.setObjectName("Title") 
        title_nia.setAlignment(Qt.AlignCenter)
        lyt_right.addWidget(title_nia)

        grp_chart = QGroupBox("Análisis de Factores") 
        grp_chart.setMinimumHeight(250)
        # --- Guardamos el layout del gráfico para limpiarlo después ---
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
        lyt_combo = QGridLayout(grp_combo)
        lyt_combo.setHorizontalSpacing(6)
        lyt_combo.setVerticalSpacing(6)
        self.combo_buttons = []
        cols = 5
        for i in range(32):
            b = QPushButton(str(i + 1))
            b.setCheckable(True)
            b.setObjectName("FilterButton") 
            self.combo_buttons.append(b)
            r, c = divmod(i, cols)
            lyt_combo.addWidget(b, r, c)
        lyt_right.addWidget(grp_combo)

        grp_filter = QGroupBox("PANEL DE FILTRO DE DATOS")
        lyt_filter = QVBoxLayout(grp_filter)
        lbl_int = QLabel("SEGÚN NIVEL INTELIGENCIA\n(Seleccione el nivel deseado)")
        lbl_int.setObjectName("Subtitle") 
        lyt_filter.addWidget(lbl_int)

        grid_int = QGridLayout()
        grid_int.setHorizontalSpacing(6)
        grid_int.setVerticalSpacing(6)
        self.filter_buttons = []
        for i in range(7):
            b = QPushButton(str(i + 1))
            b.setCheckable(True)
            b.setObjectName("FilterButton") 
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
        row_sup.addWidget(btn_ok_sup)
        row_sup.addWidget(btn_cancel_sup)
        lyt_super.addLayout(row_sup)

        lyt_right.addWidget(grp_super)

        # 1. Añadir widgets PRIMERO
        splitter.addWidget(controls_panel)
        splitter.addWidget(center_panel)
        splitter.addWidget(right_panel)

        # 2. Configurar setCollapsible DESPUÉS
        splitter.setCollapsible(0, False) 
        splitter.setCollapsible(1, False) 
        splitter.setCollapsible(2, False) 

        splitter.setSizes([300, 900, 340])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)

        root = QHBoxLayout(self)
        root.addWidget(splitter)
        self.setLayout(root)

        self._draw_example()
        
        self._apply_styles()
        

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
        # 1. Chequeo de seguridad: ¿La ventana sigue visible?
        if not self.isVisible():
            self.timer.stop()
            return

        # 2. Chequeo de seguridad: ¿El gráfico aún existe?
        if not hasattr(self, 'chart') or self.chart is None:
            self.timer.stop()
            return

        try:
            v = run_step(self.progress.value())
            if v >= 100:
                v = 100
                self._stop_demo()
            self.progress.setValue(v)
            
            nia = compute_nia([7, 6, 3, 5, 4])
            self.lbl_nia.setText(f"NIA: {nia:.2f}")
        except RuntimeError:
            # Si el objeto C++ ya murió, detener timer
            self.timer.stop()

    def _draw_example(self):
        self.scene.clear()
        pen = QPen(QColor("#94a3b8")) 
        brush = QBrush(QColor("#1e293b")) 
        
        self.scene.addRect(40, 40, 220, 120, pen, brush)
        self.scene.addEllipse(300, 100, 140, 140, pen, brush)
        
        text = self.scene.addText("Área de dibujo")
        text.setDefaultTextColor(QColor("#e2e8f0"))
        
  
    def closeEvent(self, event):
        """Limpia recursos ANTES de cerrar."""
        # 1. Detener el timer
        if hasattr(self, 'timer') and self.timer.isActive():
            self.timer.stop()
            self.timer.deleteLater()
        
        # 2. Limpiar el gráfico de Matplotlib (CRÍTICO)
        if hasattr(self, 'chart') and self.chart is not None:
            try:
                self.chart.cleanup()
                # Remover del layout
                if self.lyt_chart is not None:
                    self.lyt_chart.removeWidget(self.chart)
                self.chart.deleteLater()
                self.chart = None
            except Exception as e:
                print(f"Error limpiando chart: {e}")
        
        # 3. Limpiar la escena gráfica
        if hasattr(self, 'scene') and self.scene is not None:
            self.scene.clear()
            self.scene.deleteLater()
            self.scene = None
        
        # 4. Emitir señal y cerrar
        self.closed.emit()
        event.accept()
        
        # 5. Forzar recolección de basura
        gc.collect()

    def _apply_styles(self):
        self.setStyleSheet("""
            /* --- Fondo Principal de la Ventana --- */
            QWidget#MainFrame {
                background: #0f172a; /* slate-900 */
            }
            
            /* --- Paneles Laterales (Izquierda y Derecha) --- */
            QFrame#SidePanel {
                background: #0b1220; /* Más oscuro */
                border-radius: 16px;
            }

            /* --- Títulos (Azul claro de Login) --- */
            QLabel#Title {
                color: #e2e8f0; /* slate-200 */
                font-size: 14px;
                font-weight: 700;
            }
            
            /* --- Subtítulos (Gris) --- */
            QLabel#Subtitle {
                color: #94a3b8; /* slate-400 */
                font-size: 12px;
            }
            
            /* --- Etiqueta NIA (Grande) --- */
            QLabel#NIA_Label {
                color: #e2e8f0; /* slate-200 */
                font-size: 20px;
                font-weight: 700;
                padding: 5px 0;
            }

            /* --- Texto general --- */
            QLabel {
                color: #e2e8f0; /* slate-200 */
                font-size: 13px; 
            }
            
            /* --- QGroupBox (NUEVO) --- */
            QGroupBox {
                background: #0f172a; /* slate-900 */
                border: 1px solid #1e293b; /* slate-800 */
                border-radius: 10px;
                margin-top: 20px; /* Espacio para el título */
                padding: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding: 0px 8px;
                left: 10px; /* Alinea el título con el padding */
                background-color: #0f172a; /* slate-900 */
                color: #94a3b8; /* slate-400 */
                font-size: 11px;
                font-weight: 600;
                border-radius: 4px;
            }

            /* --- Estilo para Inputs: QLineEdit, QComboBox, QSpinBox (NUEVO) --- */
            QLineEdit, QComboBox, QSpinBox {
                background: #111827; /* gray-900 */
                color: #e5e7eb; /* gray-200 */
                border: 1px solid #334155; /* slate-700 */
                border-radius: 8px; /* Menos redondeado para esta UI */
                padding: 6px 8px;
                font-size: 13px;
            }
            QComboBox::drop-down { border: 0px; }
            
            /* Estilo de la lista desplegable del ComboBox */
            QComboBox QAbstractItemView {
                background: #1e293b; /* slate-800 */
                color: #e5e7eb;
                border: 1px solid #334155; /* slate-700 */
                selection-background-color: #2563eb; /* blue-600 */
                selection-color: white;
                padding: 4px;
                outline: 0px; /* Sin borde de foco */
            }
            
            /* --- QGraphicsView (Lienzo - NUEVO) --- */
            QGraphicsView {
                background-color: #0b1220; /* Fondo del lienzo */
                border: 1px solid #334155; /* slate-700 */
                border-radius: 10px;
            }

            /* --- QProgressBar (NUEVO) --- */
            QProgressBar {
                border: 1px solid #334155; /* slate-700 */
                border-radius: 8px;
                background-color: #1e293b; /* slate-800 */
                text-align: center;
                color: white;
                font-weight: 600;
            }
            QProgressBar::chunk {
                background-color: #2563eb; /* blue-600 */
                border-radius: 8px;
            }
            
            /* --- QSplitter Handle (NUEVO) --- */
            QSplitter::handle:horizontal {
                background: #1e293b; /* slate-800 */
                width: 5px;
                margin: 2px 0;
                border-left: 1px solid #334155;
                border-right: 1px solid #334155;
            }

            /* --- Estilo general de botón --- */
            QPushButton {
                border-radius: 8px;
                padding: 8px 12px;
                font-weight: 600;
                font-size: 13px;
                background: #334155; /* slate-700 */
                color: white;
            }
            QPushButton:hover {
                background: #475569; /* slate-600 */
            }

            /* --- Botón Primario (azul) --- */
            QPushButton#Primary {
                background: #2563eb; /* blue-600 */
                color: white;
                border: 1px solid #1d4ed8; /* blue-700 */
            }
            QPushButton#Primary:hover {
                background: #1d4ed8;
            }
            
            /* --- Botón de Peligro (Rojo - NUEVO) --- */
            QPushButton#Danger {
                background: #dc2626; /* red-600 */
                color: white;
                border: 1px solid #b91c1c; /* red-700 */
            }
            QPushButton#Danger:hover {
                background: #b91c1c;
            }
            QPushButton#Danger:disabled {
                background: #451a1a; /* red-900/800 */
                color: #9ca3af;
                border-color: #451a1a;
            }

            /* --- Botón Fantasma (transparente) --- */
            QPushButton#Ghost {
                background: transparent;
                color: #93c5fd; /* blue-300 */
                border: 1px solid #334155; /* slate-700 */
            }
            QPushButton#Ghost:hover {
                background: #1e293b; /* slate-800 */
            }
            
            /* --- Botón Cancel (Gris) --- */
            QPushButton#CancelButton {
                min-width: 65px; 
                background: #475569; /* slate-600 */
                border: 1px solid #334155; /* slate-700 */
                color: #cbd5e1; /* slate-300 */
            }
            QPushButton#CancelButton:hover {
                background: #64748b; /* slate-500 */
            }
            
            /* --- Botón de Filtro (Checkeable - NUEVO) --- */
            QPushButton#FilterButton {
                background: #1e293b; /* slate-800 */
                color: #cbd5e1; /* slate-300 */
                border: 1px solid #334155;
                padding: 5px;
                font-size: 12px;
                min-width: 30px;
                max-width: 30px;
                min-height: 20px;
                max-height: 20px;
            }
            QPushButton#FilterButton:hover {
                background: #334155; /* slate-700 */
                border-color: #475569;
            }
            QPushButton#FilterButton:checked {
                background: #2563eb; /* blue-600 */
                color: white;
                border-color: #1d4ed8;
            }
            
            /* --- QSpinBox (corregido) --- */
            QSpinBox {
                padding-right: 15px; /* espacio para botones */
                text-align: left;
                padding: 6px 8px;
            }
            QSpinBox::up-button, QSpinBox::down-button {
                subcontrol-origin: border;
                width: 18px;
                border-left: 1px solid #334155;
                background: #1e293b;
            }
            QSpinBox::up-button {
                subcontrol-position: top right;
                border-top-right-radius: 8px;
            }
            QSpinBox::down-button {
                subcontrol-position: bottom right;
                border-bottom-right-radius: 8px;
            }
            QSpinBox::up-button:hover, QSpinBox::down-button:hover {
                background: #334155;
            }
            QSpinBox::up-arrow {
                image: url(data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIxNiIgaGVpZ2h0PSIxNiIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiBzdHJva2U9IiNlMmU4ZjAiIHN0cm9rZS13aWR0aD0iMiIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtaW5lam9pbj0icm91bmQiPjxwb2x5bGluZSBwb2ludHM9IjYgMTUgMTIgOSAxOCAxNSI+PC9wb2x5bGluZT48L3N2Zz4=);
                width: 10px; height: 10px;
            }
            QSpinBox::down-arrow {
                image: url(data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIxNiIgaGVpZ2h0PSIxNiIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiBzdHJva2U9IiNlMmU4ZjAiIHN0cm9rZS13aWR0aD0iMiIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIj48cG9seWxpbmUgcG9pbnRzPSI2IDkgMTIgMTUgMTggOSI+PC9wb2x5bGluZSB+PC9zdmc+);
                width: 10px; height: 10px;
            }

            /* --- Tooltips --- */
            QToolTip {
                background: #111827;
                color: #e5e7eb;
                border: 1px solid #374151;
            }
        """)

