import sys
import os
import pandas as pd  
import json
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QMenuBar, QAction, QComboBox, QLabel, QPushButton, QFrame, 
    QGridLayout, QSpacerItem, QSizePolicy, QStyleFactory,
    QInputDialog, QMessageBox, QScrollArea, QFileDialog, QDoubleSpinBox
)
from PyQt5.QtCore import pyqtSignal, Qt, QSettings
from PyQt5.QtGui import QIcon

# Importar funciones de gestión de datos
try:
    from core.data_manager import load_factores, save_rules_file, load_rules_file
except ImportError:
    load_factores = lambda: []
    save_rules_file = lambda x, y: None
    load_rules_file = lambda x: None

# --- Lógica de Path ---
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# --- MAPEOS NUMÉRICOS ---
OP_MAP = {">": 1, "<": -1, "=": 0}
OP_MAP_INV = {1: ">", -1: "<", 0: "="}

# Mapeo de los 5 factores de la matriz a índices 1-5
MATRIZ_MAP = {
    "Masa Critica": 1, 
    "Orden": 2, 
    "Calidad": 3, 
    "Entropía": 4, 
    "Diversidad": 5
}
MATRIZ_MAP_INV = {v: k for k, v in MATRIZ_MAP.items()}


class ConnectorRow(QWidget):
    """Fila que contiene solo el conector lógico (AND, OR, XOR)."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ConnectorRow")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setAlignment(Qt.AlignCenter)
        
        self.combo = QComboBox()
        self.combo.addItems(["AND", "OR", "XOR"])
        self.combo.setFixedWidth(65)
        # Estilo naranja/dorado para diferenciarlo visualmente
        self.combo.setStyleSheet("""
            QComboBox {
                color: #f59e0b; 
                font-weight: bold;
                border: 1px solid #d97706;
                background: #1e293b;
            }
        """)
        
        layout.addWidget(self.combo)

    def get_connector(self):
        return self.combo.currentText()

    def set_connector(self, text):
        self.combo.setCurrentText(str(text))


class ConditionRow(QWidget):
    """Fila individual: [op1] [si] [factor] [op2]"""
    def __init__(self, factor_list, parent=None):
        super().__init__(parent)
        self.setObjectName("ConditionRow")
        
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        self.combo_op1 = QComboBox()
        self.combo_op1.addItems([">", "<", "="])
        self.combo_op1.setMinimumWidth(45)
        
        self.lbl_si = QLabel("si")
        self.lbl_si.setObjectName("SiLabel")
        self.lbl_si.setAlignment(Qt.AlignCenter)
        self.lbl_si.setMinimumWidth(20)
        
        self.combo_factor = QComboBox()
        self.combo_factor.addItems(factor_list)
        self.combo_factor.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        
        self.combo_op2 = QComboBox()
        self.combo_op2.addItems([">", "<", "="])
        self.combo_op2.setMinimumWidth(45)

        layout.addWidget(self.combo_op1)
        layout.addWidget(self.lbl_si)
        layout.addWidget(self.combo_factor)
        layout.addWidget(self.combo_op2)

    def get_data(self):
        """Retorna un diccionario con los valores de texto UI."""
        return {
            "op1": self.combo_op1.currentText(),
            "target": self.combo_factor.currentText(),
            "op2": self.combo_op2.currentText()
        }

    def set_data(self, data):
        """Establece los valores en los combos."""
        op1 = data.get("op1")
        target = data.get("target")
        op2 = data.get("op2")

        if isinstance(op1, int): op1 = OP_MAP_INV.get(op1, ">")
        if isinstance(target, int): target = MATRIZ_MAP_INV.get(target, "Masa Critica")
        if isinstance(op2, int): op2 = OP_MAP_INV.get(op2, ">")

        self.combo_op1.setCurrentText(str(op1))
        self.combo_factor.setCurrentText(str(target))
        self.combo_op2.setCurrentText(str(op2))


class MatrixCellWidget(QWidget):
    """Celda contenedora de filas con lógica de conectores."""
    def __init__(self, factor_list, parent=None):
        super().__init__(parent)
        self.factor_list = factor_list
        self.setObjectName("MatrixCell")
        
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(2, 2, 2, 2)
        main_layout.setSpacing(2)

        # --- HEADER ---
        header_layout = QHBoxLayout()
        header_layout.setSpacing(4)
        
        lbl_int = QLabel("Int:")
        lbl_int.setStyleSheet("font-size: 10px; color: #94a3b8;")
        self.combo_int = QComboBox()
        self.combo_int.addItems(["20%", "40%", "60%", "80%", "100%"])
        self.combo_int.setCurrentText("100%")
        self.combo_int.setStyleSheet("font-size: 10px; padding: 1px;")
        
        lbl_prob = QLabel("Prob:")
        lbl_prob.setStyleSheet("font-size: 10px; color: #94a3b8;")
        self.combo_prob = QComboBox()
        self.combo_prob.addItems(["25%", "50%", "75%", "100%"])
        self.combo_prob.setCurrentText("100%")
        self.combo_prob.setStyleSheet("font-size: 10px; padding: 1px;")

        header_layout.addWidget(lbl_int)
        header_layout.addWidget(self.combo_int)
        header_layout.addWidget(lbl_prob)
        header_layout.addWidget(self.combo_prob)
        
        main_layout.addLayout(header_layout)

        # --- SCROLL AREA ---
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setObjectName("CellScrollArea")
        
        self.scroll_content = QWidget()
        self.scroll_content.setObjectName("CellScrollContent")
        self.rows_layout = QVBoxLayout(self.scroll_content)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(4)
        self.rows_layout.addStretch() 
        
        self.scroll_area.setWidget(self.scroll_content)
        
        # --- BOTONES ---
        btns_layout = QHBoxLayout()
        btns_layout.setSpacing(2)
        
        self.btn_add = QPushButton("Ag.")
        self.btn_add.setObjectName("MiniAddButton")
        self.btn_add.setToolTip("Agregar condición")
        self.btn_add.clicked.connect(self.add_condition_row)

        self.btn_del = QPushButton("El.")
        self.btn_del.setObjectName("MiniDelButton")
        self.btn_del.setToolTip("Eliminar última condición")
        self.btn_del.clicked.connect(self.remove_last_row)

        btns_layout.addWidget(self.btn_add)
        btns_layout.addWidget(self.btn_del)

        main_layout.addWidget(self.scroll_area)
        main_layout.addLayout(btns_layout)

        # NOTA: Ya no llamamos a add_condition_row() aquí. Inicia vacío.

    def has_conditions(self):
        """Devuelve True si hay al menos una fila de condición."""
        for i in range(self.rows_layout.count()):
            w = self.rows_layout.itemAt(i).widget()
            if isinstance(w, ConditionRow):
                return True
        return False

    def add_condition_row(self):
        """
        Agrega una condición. Si ya hay condiciones, inserta un conector antes.
        Retorna (condition_widget, connector_widget_o_None).
        """
        connector = None
        
        # Si ya hay condiciones, insertamos primero un conector
        if self.has_conditions():
            connector = ConnectorRow()
            # Insertamos antes del stretch (count-1)
            self.rows_layout.insertWidget(self.rows_layout.count() - 1, connector)
        
        # Agregamos la nueva condición
        condition = ConditionRow(self.factor_list)
        self.rows_layout.insertWidget(self.rows_layout.count() - 1, condition)
        
        return condition, connector

    def remove_last_row(self):
        """Elimina la última condición y su conector asociado (si existe)."""
        # Buscar el último widget real (ignorando el spacer del final)
        count = self.rows_layout.count()
        if count <= 1: return # Solo queda el spacer
        
        # 1. Remover Condición
        item_cond = self.rows_layout.itemAt(count - 2) # -1 es spacer, -2 es widget
        w_cond = item_cond.widget()
        if isinstance(w_cond, ConditionRow):
            w_cond.deleteLater()
            self.rows_layout.removeItem(item_cond)
        
        # 2. Verificar si quedó un conector "colgando" al final
        count = self.rows_layout.count()
        if count > 1:
            item_conn = self.rows_layout.itemAt(count - 2)
            w_conn = item_conn.widget()
            if isinstance(w_conn, ConnectorRow):
                w_conn.deleteLater()
                self.rows_layout.removeItem(item_conn)

    def clear_all_rows(self):
        # Eliminar todo excepto el spacer final
        while self.rows_layout.count() > 1:
            item = self.rows_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def get_cell_rules(self):
        """
        Devuelve lista MIXTA de reglas y conectores.
        Ej: [{'op1':...}, "AND", {'op1':...}]
        """
        data = []
        for i in range(self.rows_layout.count()):
            item = self.rows_layout.itemAt(i)
            if not item.widget(): continue
            
            w = item.widget()
            if isinstance(w, ConditionRow):
                data.append(w.get_data())
            elif isinstance(w, ConnectorRow):
                data.append(w.get_connector())
        return data
    
    def get_meta_values(self):
        try: int_val = float(self.combo_int.currentText().replace('%', '')) / 100.0
        except: int_val = 1.0
        try: prob_val = float(self.combo_prob.currentText().replace('%', '')) / 100.0
        except: prob_val = 1.0
        return int_val, prob_val

    def set_meta_values(self, int_val, prob_val):
        i_str = f"{int(int_val*100)}%"
        p_str = f"{int(prob_val*100)}%"
        self.combo_int.setCurrentText(i_str)
        self.combo_prob.setCurrentText(p_str)

    def setEnabled(self, enabled):
        super().setEnabled(enabled)
        self.setProperty("disabled", not enabled)
        self.btn_add.setVisible(enabled) 
        self.btn_del.setVisible(enabled)
        self.style().unpolish(self)
        self.style().polish(self)


class AutoreforzanteCellWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("MatrixCell")
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        lbl = QLabel("PROPIEDAD\nAUTOREFORZANTE")
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setWordWrap(True)
        lbl.setStyleSheet("color: #64748b; font-weight: bold; font-size: 10px;")
        layout.addWidget(lbl)


class FactorCardFrame(QFrame):
    doubleClicked = pyqtSignal(str) 
    def __init__(self, factor_text: str, parent=None):
        super().__init__(parent)
        self.factor_text = factor_text
        self.setObjectName("FactorCard")
        self.setFrameShape(QFrame.StyledPanel)
        card_layout = QVBoxLayout(self)
        self.label = QLabel(factor_text)
        self.label.setWordWrap(True)
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setObjectName("FactorLabel")
        card_layout.addWidget(self.label)
        self.setMinimumHeight(60)
        self.setMinimumWidth(100)

    def mouseDoubleClickEvent(self, event):
        self.doubleClicked.emit(self.factor_text)
        event.accept()
    def set_text(self, new_text):
        self.factor_text = new_text
        self.label.setText(new_text)

class CoefficientCellWidget(QWidget):
    def __init__(self, label_text, parent=None):
        super().__init__(parent)
        self.setObjectName("MatrixCell") 
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(5)
        
        self.lbl_title = QLabel(label_text)
        self.lbl_title.setStyleSheet("color: #94a3b8; font-size: 12px; font-weight: bold;")
        self.lbl_title.setAlignment(Qt.AlignCenter)
        self.lbl_title.setWordWrap(True)
        
        self.spin_value = QDoubleSpinBox()
        self.spin_value.setRange(0.0, 100.0)
        self.spin_value.setSingleStep(0.1)
        self.spin_value.setValue(1.0) 
        self.spin_value.setAlignment(Qt.AlignCenter)
        self.spin_value.setStyleSheet("""
            QDoubleSpinBox { 
                background: #0f172a; 
                color: #38bdf8; 
                font-weight: bold; 
                border: 1px solid #38bdf8;
            }
        """)
        layout.addWidget(self.lbl_title)
        layout.addWidget(self.spin_value)

    def get_value(self):
        return self.spin_value.value()

    def set_value(self, val):
        try: self.spin_value.setValue(float(val))
        except: self.spin_value.setValue(1.0)


class RulesFrameWindow(QMainWindow):
    closed = pyqtSignal()
    
    _session_cache = None

    def __init__(self, parent=None):
        super().__init__(parent)
        
        self.setWindowTitle("Editor de Reglas y Combinaciones")
        self.setWindowState(Qt.WindowMaximized)
        
        self.current_file_path = None
        
        self.factores = load_factores()
        if not self.factores:
             self.factores = [
                "1 - TRAZADO", "2 - PARCELARIO", "3 - DENSIDAD EDILICIA", "4 - TIPOLOGÍA EDILICIA", 
                "5 - AREAS ESPECIALES", "6 - INFRAEST. URBANA PROD.", "7 - VERDE URBANO", 
                "8 - CORREDORES VERDES", "9 - ESPACIOS VERDES", "10 - INFRAESTRUCTURA DE", 
                "11 - SERVICIOS", "12 - ESPACIO PÚBLICO", "13 - MEDIO NATURAL", 
                "14 - SERVICIOS URBANOS", "15 - FLUJO VEHICULAR", "16 - NORMATIVA", "17 - ARTE URBANO", 
                "18 - POBLACION/DENSIDAD", "19 - POBLACION/NSE", "20 - APOB/AMBIENTE SOCIAL", 
                "21 - ACTIV. EN EL ESPACIO PUB.", "22 - EQUIPAMIENTO", "23 - COMERCIO", "24 - USO DEL SUELO", 
                "25 - FLUJO PEATONAL", "26 - FLUJO PEATONAL ESTAC.", "27 - SIMBOLISMO ESPACIO PÚB.", 
                "28 - SIMBOLISMO ACTIVIDADES", "29 - SIMBOLISMO EDIFICIOS", "30 - CONFORT AMBIENTAL", 
                "31 - ACCESIBILIDAD", "32 - VALOR DEL SUELO"
            ]

        self.matriz_factors = ["Masa Critica", "Orden", "Calidad", "Entropía", "Diversidad"]
        self.all_combinations_data = {} 
        self.matriz_widgets = {} 
        self.factores_visibles = False
        self.factores_widgets = []
        self.delete_mode = False
        
        self._init_ui()
        self._apply_styles()
        self._set_icon()
        
        self.current_f1_text = self.combo_f1.currentText()
        self.current_f2_text = self.combo_f2.currentText()
        
        self.combo_f1.currentIndexChanged.connect(self._on_combo_changed)
        self.combo_f2.currentIndexChanged.connect(self._on_combo_changed)
        
        self._try_autoload_state()
        self._load_current_grid_from_memory()
        self.last_saved_state = self._get_current_state_string()

    def _init_ui(self):
        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)
        window_layout = QVBoxLayout(central_widget)
        window_layout.setContentsMargins(0, 0, 0, 0)
        window_layout.setSpacing(0)

        self._crear_menu()

        self.global_scroll = QScrollArea()
        self.global_scroll.setWidgetResizable(True)
        self.global_scroll.setObjectName("GlobalScrollArea")
        self.scroll_content_widget = QWidget()
        self.global_scroll.setWidget(self.scroll_content_widget)
        
        content_layout = QVBoxLayout(self.scroll_content_widget)
        content_layout.setContentsMargins(15, 15, 15, 15)
        content_layout.setSpacing(20)
        window_layout.addWidget(self.global_scroll)

        # 1. Factores
        factores_container_widget = QWidget()
        factores_layout = QVBoxLayout(factores_container_widget)
        factores_layout.setContentsMargins(0, 0, 0, 0)
        factores_layout.setSpacing(10)

        btn_layout = QHBoxLayout()
        self.btn_agregar_factor = QPushButton("Agregar Factor")
        self.btn_agregar_factor.setObjectName("Ghost")
        self.btn_agregar_factor.clicked.connect(self._agregar_factor)
        btn_layout.addWidget(self.btn_agregar_factor)

        self.btn_eliminar_factor = QPushButton("Eliminar Factor")
        self.btn_eliminar_factor.setObjectName("Ghost")
        self.btn_eliminar_factor.clicked.connect(self._toggle_delete_mode)
        btn_layout.addWidget(self.btn_eliminar_factor)
        btn_layout.addStretch() 
        self.btn_ver_mas = QPushButton("Ver más (6/32)")
        self.btn_ver_mas.setObjectName("Ghost")
        self.btn_ver_mas.clicked.connect(self._toggle_factores) 
        btn_layout.addWidget(self.btn_ver_mas)
        
        factores_layout.addLayout(btn_layout)
        self.factores_grid_widget = QFrame()
        self.factores_grid_widget.setObjectName("Card")
        self.factores_grid_widget.setFrameShape(QFrame.StyledPanel)
        self.factores_grid_layout = QGridLayout(self.factores_grid_widget)
        self.factores_grid_layout.setSpacing(10)
        factores_layout.addWidget(self.factores_grid_widget)
        content_layout.addWidget(factores_container_widget)

        self._poblar_grid_factores()
        self._toggle_factores(inicial=True)

        # 2. Combinaciones
        combo_layout = QHBoxLayout()
        combo_layout.setSpacing(10)
        self.combo_f1 = QComboBox()
        self.combo_f1.addItems(self.factores)
        self.combo_f1.setObjectName("FactorCombo")
        lbl_combina = QLabel("COMBINADO CON")
        lbl_combina.setAlignment(Qt.AlignCenter)
        self.combo_f2 = QComboBox()
        self.combo_f2.addItems(self.factores)
        self.combo_f2.setObjectName("FactorCombo")
        self.btn_prev = QPushButton("Prev")
        self.btn_next = QPushButton("Next")
        self.btn_prev.setObjectName("Primary")
        self.btn_next.setObjectName("Primary")
        self.btn_prev.clicked.connect(self._navegar_prev)
        self.btn_next.clicked.connect(self._navegar_next)

        combo_layout.addWidget(self.combo_f1, 2)
        combo_layout.addWidget(lbl_combina, 1)
        combo_layout.addWidget(self.combo_f2, 2)
        combo_layout.addStretch(1)
        combo_layout.addWidget(self.btn_prev)
        combo_layout.addWidget(self.btn_next)
        content_layout.addLayout(combo_layout)

        # 3. Matriz
        self.matriz_container = QFrame()
        self.matriz_container.setObjectName("MatrixGridContainer") 
        self.matriz_container.setFrameShape(QFrame.StyledPanel)
        self.matriz_container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.matriz_container.setMinimumHeight(600) 
        
        self.matriz_layout = QGridLayout(self.matriz_container) 
        self.matriz_layout.setSpacing(5) 
        self.matriz_layout.setContentsMargins(10, 10, 10, 10) 

        for i, factor in enumerate(self.matriz_factors):
            col_header = QLabel(factor)
            col_header.setObjectName("MatrixHeader")
            col_header.setAlignment(Qt.AlignCenter)
            col_header.setWordWrap(True)
            self.matriz_layout.addWidget(col_header, 0, i + 1)
            
            row_header = QLabel(factor)
            row_header.setObjectName("MatrixHeader")
            row_header.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            row_header.setStyleSheet("padding-right: 10px;") 
            self.matriz_layout.addWidget(row_header, i + 1, 0)
        
        spacer_widget = QFrame()
        spacer_widget.setObjectName("MatrixCornerSpacer") 
        self.matriz_layout.addWidget(spacer_widget, 0, 0)

        for k in range(5):
            self.matriz_layout.setColumnStretch(k + 1, 1)
            self.matriz_layout.setRowStretch(k + 1, 1)
        self.matriz_layout.setColumnStretch(0, 0)
        self.matriz_layout.setRowStretch(0, 0)
        
        f1 = self.combo_f1.currentText()
        f2 = self.combo_f2.currentText()
        self._populate_matrix(f1 == f2)
        
        content_layout.addWidget(self.matriz_container)

    def _populate_matrix(self, same_factor):
        for i in range(5):
            for j in range(5):
                if (i, j) in self.matriz_widgets:
                    w = self.matriz_widgets[(i, j)]
                    self.matriz_layout.removeWidget(w)
                    w.deleteLater()
                    del self.matriz_widgets[(i, j)]

        for i in range(5):
            for j in range(5):
                cell_widget = None
                
                if same_factor:
                    if i == 0 and j == 0: cell_widget = CoefficientCellWidget("Coef.\nCrecimiento")
                    elif i == 1 and j == 1: cell_widget = AutoreforzanteCellWidget()
                    elif i == 2 and j == 2: cell_widget = CoefficientCellWidget("Coef.\nMantenimiento")
                    elif i == 3 and j == 3: cell_widget = AutoreforzanteCellWidget()
                    elif i == 4 and j == 4: cell_widget = AutoreforzanteCellWidget()
                
                if cell_widget is None:
                    cell_widget = MatrixCellWidget(self.matriz_factors)
                
                self.matriz_widgets[(i, j)] = cell_widget
                self.matriz_layout.addWidget(cell_widget, i + 1, j + 1)


    def _crear_menu(self):
        menu_bar = self.menuBar()
        menu_bar.setObjectName("MenuBar")
        opciones_menu = menu_bar.addMenu("&Opciones")
        abrir_action = QAction(QIcon(), "Abrir archivo de reglas...", self)
        abrir_action.triggered.connect(self._abrir_archivo)
        opciones_menu.addAction(abrir_action)
        opciones_menu.addSeparator()
        guardar_action = QAction(QIcon(), "Guardar", self)
        guardar_action.triggered.connect(self._guardar_archivo)
        opciones_menu.addAction(guardar_action)
        guardar_como_action = QAction(QIcon(), "Guardar como...", self)
        guardar_como_action.triggered.connect(self._guardar_como)
        opciones_menu.addAction(guardar_como_action)

    def _set_icon(self):
        icon_path = os.path.join(PROJECT_ROOT, "logo_interfases.ico")
        if os.path.exists(icon_path): self.setWindowIcon(QIcon(icon_path))
             
    # ... (MÉTODOS DE FACTORES IGUAL QUE ANTES) ...
    def _poblar_grid_factores(self):
        for w in self.factores_widgets: w.deleteLater()
        self.factores_widgets = []
        for factor_texto in self.factores:
            card = FactorCardFrame(factor_texto) 
            card.doubleClicked.connect(self._on_factor_double_clicked)
            self.factores_widgets.append(card)

    def _toggle_factores(self, inicial=False, refresh_only=False):
        if not inicial and not refresh_only:
            self.factores_visibles = not self.factores_visibles
        COLUMNAS_GRID = 6
        total_factores = len(self.factores_widgets)
        for i in reversed(range(self.factores_grid_layout.count())): 
            widget = self.factores_grid_layout.itemAt(i).widget()
            if widget: widget.setParent(None)
        if self.factores_visibles:
            self.btn_ver_mas.setText(f"Ver menos ({total_factores}/{total_factores})")
            widgets_a_mostrar = self.factores_widgets
        else:
            self.btn_ver_mas.setText(f"Ver más (6/{total_factores})")
            widgets_a_mostrar = self.factores_widgets[:6]
        for idx, widget in enumerate(widgets_a_mostrar):
            row = idx // COLUMNAS_GRID
            col = idx % COLUMNAS_GRID
            self.factores_grid_layout.addWidget(widget, row, col)

    def _toggle_delete_mode(self):
        self.delete_mode = not self.delete_mode
        if self.delete_mode:
            if not self.factores_visibles:
                self.factores_visibles = True
                self._toggle_factores(refresh_only=True) 
            self.btn_eliminar_factor.setText("Cancelar Eliminación")
            self.btn_eliminar_factor.setObjectName("Danger")
            self._show_styled_info("Modo Eliminar", "Haz doble clic en un factor para eliminarlo.")
        else:
            self.btn_eliminar_factor.setText("Eliminar Factor")
            self.btn_eliminar_factor.setObjectName("Ghost")
        self._refresh_widget_style(self.btn_eliminar_factor)

    def _on_factor_double_clicked(self, factor_text_to_delete):
        if not self.delete_mode: return 
        reply = self._show_styled_question("Confirmar Eliminación", f"¿Eliminar '{factor_text_to_delete}'?")
        if reply == QMessageBox.No: return
        try:
            idx_to_delete = self.factores.index(factor_text_to_delete)
            self.factores.pop(idx_to_delete)
            widget_to_delete = self.factores_widgets.pop(idx_to_delete)
            widget_to_delete.setParent(None) 
            widget_to_delete.deleteLater() 
            for i in range(idx_to_delete, len(self.factores)):
                name_part = self.factores[i].split(' - ', 1)[-1]
                new_num = i + 1 
                new_text = f"  {new_num} - {name_part}"
                self.factores[i] = new_text
                self.factores_widgets[i].set_text(new_text)
            self.combo_f1.clear()
            self.combo_f2.clear()
            self.combo_f1.addItems(self.factores)
            self.combo_f2.addItems(self.factores)
            self._toggle_factores(refresh_only=True)
            self._toggle_delete_mode()
            self._show_styled_info("Éxito", "Factor eliminado.")
        except Exception as e:
            self._show_styled_info("Error", f"Ocurrió un error: {e}", icon=QMessageBox.Critical)
            if self.delete_mode: self._toggle_delete_mode()

    def _refresh_widget_style(self, widget):
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    def _agregar_factor(self):
        text, ok = self._show_styled_input("Agregar Factor", "Nombre del nuevo factor:")
        if ok and text:
            factor_limpio = text.strip().upper()
            if not factor_limpio: return
            factores_existentes = [f.split(' - ')[-1] for f in self.factores]
            if factor_limpio in factores_existentes:
                self._show_styled_info("Duplicado", "Ya existe.", icon=QMessageBox.Warning)
                return
            new_num = len(self.factores) + 1
            new_factor_string = f"{new_num} - {factor_limpio}"
            self.factores.append(new_factor_string)
            self.combo_f1.addItem(new_factor_string)
            self.combo_f2.addItem(new_factor_string)
            new_card = FactorCardFrame(new_factor_string)
            new_card.doubleClicked.connect(self._on_factor_double_clicked)
            self.factores_widgets.append(new_card)
            self._toggle_factores(refresh_only=True)
            
    # --- COMBOS ---
    def _on_combo_changed(self):
        self._save_current_grid_to_memory()
        self.current_f1_text = self.combo_f1.currentText()
        self.current_f2_text = self.combo_f2.currentText()
        new_is_same = (self.current_f1_text == self.current_f2_text)
        widget_00 = self.matriz_widgets.get((0,0))
        current_is_coefficient = isinstance(widget_00, CoefficientCellWidget)
        if new_is_same != current_is_coefficient:
            self._populate_matrix(new_is_same)
        self._load_current_grid_from_memory()
        
    def _navegar_prev(self):
        count = self.combo_f1.count()
        if count == 0: return
        idx1, idx2 = self.combo_f1.currentIndex(), self.combo_f2.currentIndex()
        idx2 -= 1
        if idx2 < 0:
            idx2 = count - 1
            idx1 -= 1
            if idx1 < 0: idx1 = count - 1
        self.combo_f1.setCurrentIndex(idx1)
        self.combo_f2.setCurrentIndex(idx2)

    def _navegar_next(self):
        count = self.combo_f1.count()
        if count == 0: return
        idx1, idx2 = self.combo_f1.currentIndex(), self.combo_f2.currentIndex()
        idx2 += 1
        if idx2 >= count:
            idx2 = 0
            idx1 += 1
            if idx1 >= count: idx1 = 0
        self.combo_f1.setCurrentIndex(idx1)
        self.combo_f2.setCurrentIndex(idx2)


    # --- DATA MODEL ---
    def _create_empty_df(self):
        data = [[[] for _ in range(5)] for _ in range(5)]
        df = pd.DataFrame(data, index=[1,2,3,4,5], columns=[1,2,3,4,5])
        return df
    
    def _ui_to_df(self):
        """
        Guarda las reglas y CONECTORES.
        Formato de data: [ {rule}, "AND", {rule}, "OR", ... ]
        """
        rows_data = {1: {}, 2: {}, 3: {}, 4: {}, 5: {}}
        
        for (r, c), widget in self.matriz_widgets.items():
            row_idx = r + 1
            col_idx = c + 1
            
            if isinstance(widget, CoefficientCellWidget):
                val = widget.get_value()
                rows_data[row_idx][col_idx] = val
            
            elif isinstance(widget, AutoreforzanteCellWidget):
                rows_data[row_idx][col_idx] = {"type": "autoreforzante"}

            elif isinstance(widget, MatrixCellWidget):
                cell_items_ui = widget.get_cell_rules() # Lista MIXTA
                
                cell_data_processed = []
                for item in cell_items_ui:
                    if isinstance(item, dict): # Es una regla
                        try:
                            op1 = OP_MAP.get(item["op1"], 0)
                            target = MATRIZ_MAP.get(item["target"], 1)
                            op2 = OP_MAP.get(item["op2"], 0)
                            cell_data_processed.append([op1, target, op2])
                        except: continue
                    elif isinstance(item, str): # Es un conector
                        cell_data_processed.append(item)
                
                cell_data = {
                    "type": "rules_v2", # Versión 2 con conectores
                    "data": cell_data_processed,
                    "int": widget.get_meta_values()[0],
                    "prob": widget.get_meta_values()[1]
                }
                rows_data[row_idx][col_idx] = cell_data
            
        df = pd.DataFrame.from_dict(rows_data, orient='index')
        df = df[[1, 2, 3, 4, 5]].sort_index()
        return df

    def _df_to_ui(self, df):
            for r in range(5):
                for c in range(5):
                    row_idx = r + 1
                    col_idx = c + 1
                    widget = self.matriz_widgets[(r, c)]
                    
                    try: data_val = df.at[row_idx, col_idx]
                    except: data_val = []
                    
                    if isinstance(widget, CoefficientCellWidget):
                        widget.set_value(data_val)
                    elif isinstance(widget, AutoreforzanteCellWidget):
                        pass
                    elif isinstance(widget, MatrixCellWidget):
                        widget.clear_all_rows()
                        
                        items_list = []
                        int_val = 1.0
                        prob_val = 1.0
                        
                        # Detección de versiones
                        if isinstance(data_val, list):
                            items_list = data_val # Legacy simple
                        elif isinstance(data_val, dict):
                            if data_val.get("type") == "rules":
                                items_list = data_val.get("data", []) # V1 (solo reglas)
                            elif data_val.get("type") == "rules_v2":
                                items_list = data_val.get("data", []) # V2 (mixto)
                            int_val = data_val.get("int", 1.0)
                            prob_val = data_val.get("prob", 1.0)
                        
                        widget.set_meta_values(int_val, prob_val)
                        
                        # Reconstrucción del flujo UI
                        # items_list puede ser: [[...], "AND", [...]]
                        pending_connector = None
                        
                        for item in items_list:
                            if isinstance(item, list) and len(item) == 3:
                                # Es una Regla -> Agregamos fila
                                cond_widget, conn_widget = widget.add_condition_row()
                                
                                # Si había un conector pendiente, lo seteamos en el conector creado
                                if conn_widget and pending_connector:
                                    conn_widget.set_connector(pending_connector)
                                    pending_connector = None
                                
                                # Seteamos datos de la regla
                                op1 = OP_MAP_INV.get(item[0], "=")
                                target = MATRIZ_MAP_INV.get(item[1], "Masa Critica")
                                op2 = OP_MAP_INV.get(item[2], "=")
                                cond_widget.set_data({"op1": op1, "target": target, "op2": op2})
                                
                            elif isinstance(item, str):
                                # Es un conector -> Guardamos para aplicar en la siguiente inserción
                                pending_connector = item


    def _get_combination_key(self, f1, f2):
        return f"{f1}|{f2}"

    def _save_current_grid_to_memory(self):
        key = self._get_combination_key(self.current_f1_text, self.current_f2_text)
        df = self._ui_to_df()
        self.all_combinations_data[key] = df

    def _load_current_grid_from_memory(self):
        f1 = self.combo_f1.currentText()
        f2 = self.combo_f2.currentText()
        key = self._get_combination_key(f1, f2)
        df = self.all_combinations_data.get(key)
        if df is None: df = self._create_empty_df()
        self._df_to_ui(df)
        
    # ... (MÉTODOS DE ARCHIVO IGUALES QUE ANTES) ...
    def _recopilar_datos_archivo(self):
            self._save_current_grid_to_memory()
            import numpy as np
            def clean_data(obj):
                if isinstance(obj, (np.integer, int)): return int(obj)
                elif isinstance(obj, (np.floating, float)): return float(obj)
                elif isinstance(obj, list): return [clean_data(x) for x in obj]
                elif isinstance(obj, dict): return {k: clean_data(v) for k, v in obj.items()}
                return obj
            serializable_rules = {}
            for k, df in self.all_combinations_data.items():
                raw_dict = df.to_dict(orient='index')
                serializable_rules[k] = clean_data(raw_dict)
            return {"factores": self.factores, "reglas": serializable_rules}

    def _cargar_datos_archivo(self, data):
            self.combo_f1.blockSignals(True)
            self.combo_f2.blockSignals(True)
            try:
                loaded_factors = data.get("factores", [])
                if loaded_factors:
                    self.factores = loaded_factors
                    self._poblar_grid_factores()
                    self._toggle_factores(inicial=True)
                    self.combo_f1.clear(); self.combo_f1.addItems(self.factores)
                    self.combo_f2.clear(); self.combo_f2.addItems(self.factores)

                raw_rules = data.get("reglas", {})
                self.all_combinations_data = {}
                for k, raw_dict in raw_rules.items():
                    df = pd.DataFrame.from_dict(raw_dict, orient='index')
                    if not df.empty:
                        df.index = df.index.astype(int)
                        df.columns = df.columns.astype(int)
                        df = df.sort_index().sort_index(axis=1)
                    self.all_combinations_data[k] = df
                    
                if self.combo_f1.count() > 0:
                    self.combo_f1.setCurrentIndex(0)
                    self.combo_f2.setCurrentIndex(0)
                    self.current_f1_text = self.combo_f1.currentText()
                    self.current_f2_text = self.combo_f2.currentText()
                    is_same = (self.current_f1_text == self.current_f2_text)
                    self._populate_matrix(is_same)
                    self._load_current_grid_from_memory()
            finally:
                self.combo_f1.blockSignals(False)
                self.combo_f2.blockSignals(False)
                
    def _cargar_json_nativo(self, path):
        try:
            with open(path, 'r', encoding='utf-8') as f: return json.load(f)
        except Exception as e: print(f"Error JSON: {e}"); return None
        
    def _guardar_json_nativo(self, path, data):
        try:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
            self._update_last_rules_path(path)  #Actualiza la ruta del último archivo guardado de reglas
            return True
        except Exception as e:
            print(f"Error escribiendo JSON: {e}")
            return False
        
    def _guardar_archivo(self):
        if not self.current_file_path:
            self._guardar_como()
            return
        try:
            data = self._recopilar_datos_archivo()
            success = self._guardar_json_nativo(self.current_file_path, data)
            if success:
                self._show_styled_info("Guardado", "Archivo guardado exitosamente.")
                self.last_saved_state = self._get_current_state_string()
            else:
                self._show_styled_info("Error", "No se pudo escribir el archivo.", QMessageBox.Critical)
        except Exception as e:
            self._show_styled_info("Error", f"Ocurrió un error: {e}", QMessageBox.Critical)
    
    def _guardar_como(self):
        path, _ = QFileDialog.getSaveFileName(self, "Guardar Reglas", "", "Archivos JSON (*.json)")
        if path:
            self.current_file_path = path
            try:
                data = self._recopilar_datos_archivo()
                if self._guardar_json_nativo(path, data):
                    self._show_styled_info("Guardado", f"Archivo guardado en:\n{path}")
                    self.setWindowTitle(f"Editor de Reglas - {os.path.basename(path)}")
                else: self._show_styled_info("Error", "No se pudo escribir.", QMessageBox.Critical)
            except Exception as e: self._show_styled_info("Error", f"{str(e)}", QMessageBox.Critical)

    def _abrir_archivo(self):
        path, _ = QFileDialog.getOpenFileName(self, "Abrir Reglas", "", "Archivos JSON (*.json)")
        if not path: return
        data = self._cargar_json_nativo(path)
        if data:
            self.current_file_path = path
            try:
                self._cargar_datos_archivo(data)
                self._update_last_rules_path(path)
                self.setWindowTitle(f"Editor de Reglas - {os.path.basename(path)}")
                self.last_saved_state = self._get_current_state_string()
                self._show_styled_info("Cargado", "Reglas cargadas correctamente.")
            except Exception as e: self._show_styled_info("Error", f"Datos incompatibles:\n{e}", QMessageBox.Critical)
        else: self._show_styled_info("Error", "Archivo corrupto.", QMessageBox.Critical)
            
            
    def _update_last_rules_path(self, path):
        """Guarda la ruta RELATIVA del archivo en la configuración."""
        try:
            # Obtenemos la carpeta donde se está ejecutando el script (root del proyecto)
            cwd = os.getcwd()
            # Calculamos la ruta relativa (ej: "data/reglas.json")
            rel_path = os.path.relpath(path, cwd)
            
            settings = QSettings("ProyectoSimulacion", "AppConfig")
            settings.setValue("last_rules_path", rel_path)
            print(f"Ruta guardada (relativa): {rel_path}")
        except Exception as e:
            print(f"No se pudo convertir a ruta relativa: {e}")


    def _get_current_state_string(self):
        """
        Genera una representación en texto (JSON string) de todos los datos actuales.
        Sirve para comparar si algo cambió.
        """
        # Aseguramos que lo visual pase a memoria antes de la foto
        self._save_current_grid_to_memory()
        data = self._recopilar_datos_archivo()
        # sort_keys=True es vital para que el orden no afecte la comparación
        return json.dumps(data, sort_keys=True, ensure_ascii=False)

    def _has_valid_rules(self):
        """
        Verifica si existe al menos UNA regla real cargada en el sistema.
        """
        # Actualizamos memoria
        self._save_current_grid_to_memory()
        data = self._recopilar_datos_archivo()
        reglas = data.get("reglas", {})
        
        if not reglas:
            return False
            
        # Recorremos todas las interacciones
        for key, matrix_data in reglas.items():
            # matrix_data es un dict de filas
            for r_key, r_val in matrix_data.items():
                if isinstance(r_val, dict):
                    for c_key, cell_data in r_val.items():
                        # Verificamos si la celda tiene contenido
                        # cell_data puede ser lista (legacy) o dict (v2)
                        
                        # Caso 1: Estructura nueva (dict)
                        if isinstance(cell_data, dict):
                            # Si es coeficiente y cambió del default (1.0) cuenta como regla
                            if "growth" in cell_data and cell_data["growth"] != 1.0: return True
                            if "maintenance" in cell_data and cell_data["maintenance"] != 1.0: return True
                            
                            # Si tiene reglas de interacción
                            rules_data = cell_data.get("data", [])
                            if rules_data: return True
                            
                        # Caso 2: Estructura vieja (lista)
                        elif isinstance(cell_data, list) and len(cell_data) > 0:
                            return True
                            
        return False
    
    def closeEvent(self, event):
        """
        Maneja el cierre de la ventana de forma segura e inteligente:
        1. Bloquea la salida si no hay reglas mínimas.
        2. Detecta cambios sin guardar.
        3. Guarda la posición visual (combos) para la próxima vez.
        """
        
        # ---------------------------------------------------------
        # 1. VERIFICAR REGLAS MÍNIMAS (Seguridad Crítica)
        # ---------------------------------------------------------
        """if not self._has_valid_rules():
            self._show_styled_info(
                "Imposible cerrar", 
                "El sistema necesita reglas para funcionar.\n"
                "Por favor, carga un archivo o crea al menos una regla.",
                icon=QMessageBox.Warning
            )
            event.ignore()
            return"""

        # ---------------------------------------------------------
        # 2. VERIFICAR CAMBIOS SIN GUARDAR
        # ---------------------------------------------------------
        current_state = self._get_current_state_string()
        should_close = False
        
        if current_state != self.last_saved_state:
            # Preparar diálogo de confirmación
            reply = QMessageBox(self)
            reply.setWindowTitle("Cambios sin guardar")
            reply.setText("Hay cambios no guardados en las reglas.\n¿Desea guardarlos antes de salir?")
            reply.setIcon(QMessageBox.Question)
            
            # Estilos
            reply.setStyle(QStyleFactory.create("Fusion"))
            reply.setStyleSheet(self._get_messagebox_qss())
            
            btn_save = reply.addButton("Guardar", QMessageBox.AcceptRole)
            btn_discard = reply.addButton("No guardar", QMessageBox.DestructiveRole)
            btn_cancel = reply.addButton("Cancelar", QMessageBox.RejectRole)
            
            btn_save.setStyleSheet(self._get_messagebox_button_qss(danger=False))
            btn_discard.setStyleSheet(self._get_messagebox_button_qss(danger=True))
            btn_cancel.setStyleSheet(self._get_messagebox_button_qss(danger=False))
            
            reply.exec_()
            
            if reply.clickedButton() == btn_save:
                # Intentamos guardar
                self._guardar_archivo()
                # Verificamos si el guardado fue exitoso (el estado se igualó)
                if self._get_current_state_string() == self.last_saved_state:
                    should_close = True
            
            elif reply.clickedButton() == btn_discard:
                should_close = True
                
            else: # Cancelar
                should_close = False
        else:
            # No hay cambios, cerramos directo
            should_close = True

        # ---------------------------------------------------------
        # 3. FINALIZAR CIERRE Y GUARDAR ESTADO VISUAL
        # ---------------------------------------------------------
        if should_close: 
            
            self._save_current_grid_to_memory() # Asegurar actualización
            
            RulesFrameWindow._session_cache = {
                "data": self._recopilar_datos_archivo(), # Todos los datos
                "path": self.current_file_path,          # La ruta actual
                "f1_idx": self.combo_f1.currentIndex(),  # Combo 1
                "f2_idx": self.combo_f2.currentIndex()   # Combo 2
            }
            # ------------------------------

            self.closed.emit()
            event.accept()
        else:
            event.ignore()
            
    def _try_autoload_state(self):
        """
        Intenta restaurar el estado desde la memoria de sesión (RAM).
        - Si cerraste el programa: _session_cache es None -> Inicia VACÍO.
        - Si solo cerraste la ventana: _session_cache tiene datos -> Restaura TODO.
        """
        cache = RulesFrameWindow._session_cache
        
        if cache:
            try:
                # 1. Recuperar datos y ruta guardados
                data = cache.get("data")
                path = cache.get("path")
                
                # Cargar la matriz
                if data:
                    self._cargar_datos_archivo(data)
                
                # Restaurar ruta y título de ventana
                self.current_file_path = path
                if path:
                    self.setWindowTitle(f"Editor de Reglas - {os.path.basename(path)}")
                
                # 2. Restaurar posición visual exacta (qué estabas mirando)
                idx1 = cache.get("f1_idx", 0)
                idx2 = cache.get("f2_idx", 0)
                
                # Validamos índices por seguridad
                if idx1 < self.combo_f1.count(): self.combo_f1.setCurrentIndex(idx1)
                if idx2 < self.combo_f2.count(): self.combo_f2.setCurrentIndex(idx2)
                
                # Actualizamos el snapshot para que no detecte "cambios sin guardar" falsos al abrir
                self.last_saved_state = self._get_current_state_string()
                
            except Exception as e:
                print(f"Error restaurando sesión: {e}")
        else:
            print("Inicio limpio (sin sesión previa en memoria).")

            
    def _restore_from_session(self):
        """Restaura el estado desde la memoria temporal (RAM)."""
        cache = RulesFrameWindow._session_cache
        if not cache: return

        try:
            # 1. Recuperar datos y ruta
            data = cache.get("data")
            path = cache.get("path")
            
            if data:
                self._cargar_datos_archivo(data)
                self.current_file_path = path
                if path:
                    self.setWindowTitle(f"Editor de Reglas - {os.path.basename(path)}")

            # 2. Restaurar posición visual (combos)
            idx1 = cache.get("f1_idx", 0)
            idx2 = cache.get("f2_idx", 0)
            
            if idx1 < self.combo_f1.count(): self.combo_f1.setCurrentIndex(idx1)
            if idx2 < self.combo_f2.count(): self.combo_f2.setCurrentIndex(idx2)
            
            print("Sesión restaurada desde memoria.")
            
        except Exception as e:
            print(f"Error restaurando sesión: {e}")
            
                        
    # --- DIÁLOGOS Y ESTILOS ---
    def _show_styled_info(self, title, text, icon=QMessageBox.Information):
        msg = QMessageBox(self); msg.setIcon(icon); msg.setWindowTitle(title); msg.setText(text)
        msg.setStyle(QStyleFactory.create("Fusion")); msg.setStyleSheet(self._get_messagebox_qss())
        msg.addButton(QMessageBox.Ok).setStyleSheet(self._get_messagebox_button_qss())
        msg.exec_()

    def _show_styled_question(self, title, text):
        msg = QMessageBox(self); msg.setIcon(QMessageBox.Question); msg.setWindowTitle(title); msg.setText(text)
        msg.setStyle(QStyleFactory.create("Fusion")); msg.setStyleSheet(self._get_messagebox_qss())
        yes = msg.addButton(QMessageBox.Yes); yes.setStyleSheet(self._get_messagebox_button_qss(danger=True))
        msg.addButton(QMessageBox.No).setStyleSheet(self._get_messagebox_button_qss())
        msg.setDefaultButton(msg.buttons()[1]); msg.exec_()
        return QMessageBox.Yes if msg.clickedButton() == yes else QMessageBox.No

    def _show_styled_input(self, title, label):
        dlg = QInputDialog(self); dlg.setWindowTitle(title); dlg.setLabelText(label)
        dlg.setStyle(QStyleFactory.create("Fusion")); dlg.setStyleSheet(self._get_inputdialog_qss())
        ok = dlg.exec_(); return dlg.textValue(), ok

    def _get_messagebox_qss(self): return "QMessageBox { background-color: #0f172a; } QLabel { color: #e2e8f0; font-size: 14px; }"
    def _get_inputdialog_qss(self): return """
            QDialog { background-color: #0f172a; } QLabel { color: #e2e8f0; font-size: 14px; }
            QLineEdit { background: #111827; color: #e5e7eb; border: 1px solid #334155; border-radius: 10px; padding: 6px; }
            QPushButton { border-radius: 10px; padding: 6px 12px; font-weight: 600; background: #2563eb; color: white; border: 1px solid #1d4ed8; }
            QPushButton:hover { background: #1d4ed8; }
        """
    def _get_messagebox_button_qss(self, danger=False):
        color, hover, border = ("#dc2626", "#b91c1c", "#b91c1c") if danger else ("#2563eb", "#1d4ed8", "#1d4ed8")
        return f"QPushButton {{ background-color: {color}; color: white; border: 1px solid {border}; border-radius: 10px; padding: 6px 12px; font-weight: 600; min-width: 60px; }} QPushButton:hover {{ background-color: {hover}; }}"

    def _apply_styles(self):
        self.setStyle(QStyleFactory.create("Fusion"))
        self.setStyleSheet("""
            QMainWindow { background: #0f172a; }
            QMenuBar { background-color: #0f172a; color: #e2e8f0; border-bottom: 1px solid #334155; }
            QMenuBar::item:selected { background-color: #1e293b; }
            QMenu { background-color: #1e293b; color: #e2e8f0; border: 1px solid #334155; }
            QMenu::item:selected { background-color: #2563eb; color: white; }
            QWidget { background: #0f172a; }
            QLabel { color: #e2e8f0; font-size: 14px; }
            QLabel#Title { font-size: 20px; font-weight: 700; }
            QLabel#Subtitle { color: #94a3b8; font-size: 16px; font-style: italic; }
            QLineEdit, QComboBox, QDoubleSpinBox { background: #111827; color: #e5e7eb; border: 1px solid #334155; border-radius: 10px; padding: 6px 10px; }
            QComboBox::drop-down { border: 0px; padding-right: 10px; }
            QComboBox QAbstractItemView { background: #1e293b; color: #e5e7eb; border: 1px solid #334155; selection-background-color: #2563eb; }
            QPushButton { border-radius: 10px; padding: 8px 14px; font-weight: 600; font-size: 14px; }
            QPushButton#Primary { background: #2563eb; color: white; border: 1px solid #1d4ed8; }
            QPushButton#Primary:hover { background: #1d4ed8; }
            QPushButton#Ghost { background: transparent; color: #93c5fd; border: 1px solid #334155; }
            QPushButton#Ghost:hover { background: #1e293b; color: #dbeafe; border-color: #475569; }
            QPushButton#Danger { background: #dc2626; color: white; border: 1px solid #b91c1c; }
            QPushButton#Danger:hover { background: #b91c1c; }
            QToolTip { background: #111827; color: #e5e7eb; border: 1px solid #374151; }
            QFrame#Card { background: #0b1220; border: 1px solid #1f2937; border-radius: 16px; }
            QFrame#FactorCard { background: #1e293b; border: 1px solid #334155; border-radius: 8px; }
            QFrame#FactorCard:hover { background: #334155; }
            QLabel#FactorLabel { font-size: 11px; color: #cbd5e1; font-weight: 500; }
            QScrollArea#GlobalScrollArea { border: none; background: transparent; }
            QFrame#MatrixGridContainer { background: #111827; border: 1px solid #334155; border-radius: 16px; padding: 10px; }
            QLabel#MatrixHeader, QFrame#MatrixCornerSpacer { background-color: #1e293b; color: #e2e8f0; border: 1px solid #334155; border-radius: 8px; padding: 5px; font-weight: 600; font-size: 13px; }
            QWidget#MatrixCell { background: #1e293b; border: 1px solid #334155; border-radius: 8px; }
            QScrollArea#CellScrollArea { border: none; background: transparent; }
            QWidget#CellScrollContent { background: transparent; }
            QPushButton#MiniAddButton {
                background: #0f766e; color: #e2e8f0; border: none; border-radius: 4px; padding: 4px 8px;
                font-size: 11px; font-weight: bold; margin: 1px;
            }
            QPushButton#MiniAddButton:hover { background: #115e59; }

            QPushButton#MiniDelButton {
                background: #991b1b; color: #e2e8f0; border: none; border-radius: 4px; 
                padding: 4px 8px; /* Padding define el tamaño */ font-size: 11px; 
                font-weight: bold; margin: 1px;
            }
            QPushButton#MiniDelButton:hover { background: #7f1d1d; }

            /* Combos pequeños */
            QWidget#ConditionRow QComboBox { background: #0f172a; color: #e2e8f0; 
                border: 1px solid #475569; border-radius: 4px; padding: 2px 4px; /* Un poco más de aire */ 
                font-size: 12px; min-height: 20px; /* Altura mínima segura */
            }
            QLabel#SiLabel { font-size: 11px; font-style: italic; color: #94a3b8; }
            QScrollBar:vertical { border: none; background: #0f172a; width: 8px; margin: 0; border-radius: 4px; }
            QScrollBar::handle:vertical { background: #475569; min-height: 20px; border-radius: 4px; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
        """)

    
if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = RulesFrameWindow() 
    window.show()
    sys.exit(app.exec_())