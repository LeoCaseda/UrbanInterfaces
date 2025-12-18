import sys
import os
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QMenuBar, QAction, QComboBox, QLabel, QPushButton, QFrame, 
    QGridLayout, QSpacerItem, QSizePolicy, QStyleFactory,
    QInputDialog, QMessageBox, QScrollArea, QFileDialog
)
from PyQt5.QtCore import pyqtSignal, Qt
from PyQt5.QtGui import QIcon

# Importar las funciones de gestión de datos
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


class ConditionRow(QWidget):
    """
    Representa UNA fila de condición:
    [Combo Operador] [Label "si"] [Combo Factor] [Combo Operador]
    """
    def __init__(self, factor_list, parent=None):
        super().__init__(parent)
        self.setObjectName("ConditionRow")
        
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        self.combo_op1 = QComboBox()
        self.combo_op1.addItems([">", "<", "="])
        self.combo_op1.setFixedWidth(40) 
        
        self.lbl_si = QLabel("si")
        self.lbl_si.setObjectName("SiLabel")
        self.lbl_si.setAlignment(Qt.AlignCenter)
        self.lbl_si.setFixedWidth(15)
        
        self.combo_factor = QComboBox()
        self.combo_factor.addItems(factor_list)
        self.combo_factor.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        
        self.combo_op2 = QComboBox()
        self.combo_op2.addItems([">", "<", "="])
        self.combo_op2.setFixedWidth(40)

        layout.addWidget(self.combo_op1)
        layout.addWidget(self.lbl_si)
        layout.addWidget(self.combo_factor)
        layout.addWidget(self.combo_op2)

    def get_data(self):
        """Retorna un diccionario con los valores seleccionados."""
        return {
            "op1": self.combo_op1.currentText(),
            "target": self.combo_factor.currentText(),
            "op2": self.combo_op2.currentText()
        }

    def set_data(self, data):
        """Establece los valores en los combos."""
        self.combo_op1.setCurrentText(data.get("op1", ">"))
        self.combo_factor.setCurrentText(data.get("target", ""))
        self.combo_op2.setCurrentText(data.get("op2", ">"))


class MatrixCellWidget(QWidget):
    """
    Celda contenedora. Tiene un área de scroll y botones para agregar/eliminar filas.
    """
    def __init__(self, factor_list, parent=None):
        super().__init__(parent)
        self.factor_list = factor_list
        self.setObjectName("MatrixCell")
        
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(2, 2, 2, 2)
        main_layout.setSpacing(2)

        # 1. Área de Scroll (Aquí van las filas)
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
        
        # 2. Botonera (Agregar / Eliminar)
        btns_layout = QHBoxLayout()
        btns_layout.setSpacing(2)
        
        self.btn_add = QPushButton("Ag.")
        self.btn_add.setObjectName("MiniAddButton")
        self.btn_add.setToolTip("Agregar condición")
        self.btn_add.setCursor(Qt.PointingHandCursor)
        self.btn_add.clicked.connect(self.add_condition_row)

        self.btn_del = QPushButton("El.")
        self.btn_del.setObjectName("MiniDelButton")
        self.btn_del.setToolTip("Eliminar última condición")
        self.btn_del.setCursor(Qt.PointingHandCursor)
        self.btn_del.clicked.connect(self.remove_last_row)

        btns_layout.addWidget(self.btn_add)
        btns_layout.addWidget(self.btn_del)

        main_layout.addWidget(self.scroll_area)
        main_layout.addLayout(btns_layout)

        # Por defecto iniciamos con una fila vacía
        self.add_condition_row()

    def add_condition_row(self):
        row = ConditionRow(self.factor_list)
        count = self.rows_layout.count()
        # Insertamos antes del stretch
        self.rows_layout.insertWidget(count - 1, row)
        
        # Devolver la fila creada por si necesitamos setearle datos
        return row 

    def remove_last_row(self):
        count = self.rows_layout.count()
        if count > 1:
            item = self.rows_layout.takeAt(count - 2)
            if item.widget():
                item.widget().deleteLater()

    def clear_all_rows(self):
        """Elimina todas las filas de condición (para cargar archivo nuevo)."""
        # Eliminar todo menos el stretch del final
        while self.rows_layout.count() > 1:
            item = self.rows_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def get_cell_data(self):
        """Recorre todas las filas y devuelve una lista de diccionarios."""
        data = []
        # Iterar sobre los widgets (menos el stretch)
        for i in range(self.rows_layout.count() - 1):
            widget = self.rows_layout.itemAt(i).widget()
            if isinstance(widget, ConditionRow):
                data.append(widget.get_data())
        return data

    def setEnabled(self, enabled):
        super().setEnabled(enabled)
        self.setProperty("disabled", not enabled)
        self.btn_add.setVisible(enabled) 
        self.btn_del.setVisible(enabled)
        self.style().unpolish(self)
        self.style().polish(self)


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


class RulesFrameWindow(QMainWindow):
    closed = pyqtSignal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Editor de Reglas y Combinaciones")
        self.setWindowState(Qt.WindowMaximized)
        
        # Estado actual del archivo
        self.current_file_path = None

        # Datos iniciales
        self.factores = load_factores()
        
        # Si load_factores falla o devuelve vacío, ponemos los default para que no crashee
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
        
        # Estructura para guardar referencias a las celdas
        self.matriz_widgets = {} # Clave: (fila, columna) -> Valor: MatrixCellWidget
        
        self.factores_visibles = False
        self.factores_widgets = []
        self.delete_mode = False
        
        self._init_ui()
        self._apply_styles()
        self._set_icon()

    def _init_ui(self):
        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)
        
        window_layout = QVBoxLayout(central_widget)
        window_layout.setContentsMargins(0, 0, 0, 0)
        window_layout.setSpacing(0)

        self._crear_menu()

        # --- SCROLL GLOBAL ---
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

        # 2. Combinaciones (Combos)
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
        
        matriz_layout = QGridLayout(self.matriz_container)
        matriz_layout.setSpacing(5) 
        matriz_layout.setContentsMargins(10, 10, 10, 10) 

        # Headers
        for i, factor in enumerate(self.matriz_factors):
            col_header = QLabel(factor)
            col_header.setObjectName("MatrixHeader")
            col_header.setAlignment(Qt.AlignCenter)
            col_header.setWordWrap(True)
            matriz_layout.addWidget(col_header, 0, i + 1)
            
            row_header = QLabel(factor)
            row_header.setObjectName("MatrixHeader")
            row_header.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            row_header.setStyleSheet("padding-right: 10px;") 
            matriz_layout.addWidget(row_header, i + 1, 0)
        
        spacer_widget = QFrame()
        spacer_widget.setObjectName("MatrixCornerSpacer") 
        matriz_layout.addWidget(spacer_widget, 0, 0)

        # Celdas
        for i in range(5):
            for j in range(5):
                # --- !! AQUÍ ESTABA EL ERROR !! ---
                # Pasamos self.matriz_factors en lugar de self.factores
                cell_widget = MatrixCellWidget(self.matriz_factors) 
                
                self.matriz_widgets[(i, j)] = cell_widget
                matriz_layout.addWidget(cell_widget, i + 1, j + 1)
        
        for k in range(5):
            matriz_layout.setColumnStretch(k + 1, 1)
            matriz_layout.setRowStretch(k + 1, 1)
        matriz_layout.setColumnStretch(0, 0)
        matriz_layout.setRowStretch(0, 0)
        
        content_layout.addWidget(self.matriz_container)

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

    # --- Funciones de Guardado y Carga ---

    def _recopilar_datos_matriz(self):
        """
        Recorre toda la matriz y genera un diccionario con la estructura JSON.
        """
        matrix_data = {}
        for (row, col), widget in self.matriz_widgets.items():
            cell_data = widget.get_cell_data()
            key = f"{row}_{col}" # Ej: "0_0", "2_4"
            matrix_data[key] = cell_data
        
        full_data = {
            "factores": self.factores,
            "matriz_reglas": matrix_data
        }
        return full_data

    def _cargar_datos_en_ui(self, data):
        """
        Toma el diccionario cargado del JSON y actualiza la UI.
        """
        # 1. Actualizar Factores
        loaded_factors = data.get("factores", [])
        if loaded_factors:
            self.factores = loaded_factors
            self._poblar_grid_factores()
            self._toggle_factores(inicial=True)
            
            # Actualizar combos superiores
            self.combo_f1.clear()
            self.combo_f1.addItems(self.factores)
            self.combo_f2.clear()
            self.combo_f2.addItems(self.factores)

        # 2. Actualizar Matriz
        matrix_rules = data.get("matriz_reglas", {})
        
        for (row, col), widget in self.matriz_widgets.items():
            key = f"{row}_{col}"
            rules_list = matrix_rules.get(key, [])
            
            # Limpiar celda actual
            widget.clear_all_rows()
            
            # --- !! CORRECCIÓN EN LA CARGA TAMBIÉN !! ---
            # Aseguramos que la lista sea los 5 factores, no los 32
            widget.factor_list = self.matriz_factors
            
            if not rules_list:
                widget.add_condition_row()
            else:
                for rule in rules_list:
                    new_row = widget.add_condition_row()
                    new_row.set_data(rule)

    def _guardar_archivo(self):
        if not self.current_file_path:
            self._guardar_como()
            return
        
        data = self._recopilar_datos_matriz()
        if save_rules_file(self.current_file_path, data):
            self._show_styled_info("Guardado", "Archivo guardado exitosamente.")
        else:
            self._show_styled_info("Error", "No se pudo guardar el archivo.", QMessageBox.Critical)

    def _guardar_como(self):
        path, _ = QFileDialog.getSaveFileName(self, "Guardar Reglas", "", "Archivos JSON (*.json)")
        if path:
            self.current_file_path = path
            data = self._recopilar_datos_matriz()
            if save_rules_file(path, data):
                self._show_styled_info("Guardado", f"Archivo guardado en:\n{path}")
                self.setWindowTitle(f"Editor de Reglas - {os.path.basename(path)}")
            else:
                self._show_styled_info("Error", "No se pudo guardar el archivo.", QMessageBox.Critical)

    def _abrir_archivo(self):
        path, _ = QFileDialog.getOpenFileName(self, "Abrir Reglas", "", "Archivos JSON (*.json)")
        if path:
            data = load_rules_file(path)
            if data:
                self.current_file_path = path
                self._cargar_datos_en_ui(data)
                self.setWindowTitle(f"Editor de Reglas - {os.path.basename(path)}")
                self._show_styled_info("Cargado", "Reglas cargadas correctamente.")
            else:
                self._show_styled_info("Error", "El archivo está corrupto o no es válido.", QMessageBox.Critical)

    # --- Helpers Visuales y Lógica existente ---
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
            new_factor_string = f"  {new_num} - {factor_limpio}"
            self.factores.append(new_factor_string)
            
            self.combo_f1.addItem(new_factor_string)
            self.combo_f2.addItem(new_factor_string)

            new_card = FactorCardFrame(new_factor_string)
            new_card.doubleClicked.connect(self._on_factor_double_clicked)
            self.factores_widgets.append(new_card)

            self._toggle_factores(refresh_only=True)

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

    def _set_icon(self):
        icon_path = os.path.join(PROJECT_ROOT, "logo_interfases.ico")
        if os.path.exists(icon_path): self.setWindowIcon(QIcon(icon_path))

    # --- Diálogos ---
    def _show_styled_info(self, title, text, icon=QMessageBox.Information):
        msg = QMessageBox(self)
        msg.setIcon(icon)
        msg.setWindowTitle(title)
        msg.setText(text)
        msg.setStyle(QStyleFactory.create("Fusion"))
        msg.setStyleSheet(self._get_messagebox_qss())
        msg.addButton(QMessageBox.Ok).setStyleSheet(self._get_messagebox_button_qss())
        msg.exec_()

    def _show_styled_question(self, title, text):
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Question)
        msg.setWindowTitle(title)
        msg.setText(text)
        msg.setStyle(QStyleFactory.create("Fusion"))
        msg.setStyleSheet(self._get_messagebox_qss())
        yes = msg.addButton(QMessageBox.Yes)
        yes.setStyleSheet(self._get_messagebox_button_qss(danger=True))
        msg.addButton(QMessageBox.No).setStyleSheet(self._get_messagebox_button_qss())
        msg.setDefaultButton(msg.buttons()[1])
        msg.exec_()
        return QMessageBox.Yes if msg.clickedButton() == yes else QMessageBox.No

    def _show_styled_input(self, title, label):
        dlg = QInputDialog(self)
        dlg.setWindowTitle(title)
        dlg.setLabelText(label)
        dlg.setStyle(QStyleFactory.create("Fusion"))
        dlg.setStyleSheet(self._get_inputdialog_qss())
        ok = dlg.exec_()
        return dlg.textValue(), ok

    def _get_messagebox_qss(self):
        return "QMessageBox { background-color: #0f172a; } QLabel { color: #e2e8f0; font-size: 14px; }"

    def _get_inputdialog_qss(self):
        return """
            QDialog { background-color: #0f172a; }
            QLabel { color: #e2e8f0; font-size: 14px; }
            QLineEdit { background: #111827; color: #e5e7eb; border: 1px solid #334155; border-radius: 10px; padding: 6px; }
            QPushButton { border-radius: 10px; padding: 6px 12px; font-weight: 600; background: #2563eb; color: white; border: 1px solid #1d4ed8; }
            QPushButton:hover { background: #1d4ed8; }
        """

    def _get_messagebox_button_qss(self, danger=False):
        color, hover, border = ("#dc2626", "#b91c1c", "#b91c1c") if danger else ("#2563eb", "#1d4ed8", "#1d4ed8")
        return f"""
            QPushButton {{ background-color: {color}; color: white; border: 1px solid {border}; border-radius: 10px; padding: 6px 12px; font-weight: 600; min-width: 60px; }}
            QPushButton:hover {{ background-color: {hover}; }}
        """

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

            QLineEdit, QComboBox, QDoubleSpinBox {
                background: #111827; color: #e5e7eb; border: 1px solid #334155; border-radius: 10px; padding: 6px 10px;
            }
            QComboBox::drop-down { border: 0px; padding-right: 10px; }
            QComboBox QAbstractItemView {
                background: #1e293b; color: #e5e7eb; border: 1px solid #334155; selection-background-color: #2563eb;
            }
            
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

            /* --- ESTILOS MATRIZ ACTUALIZADOS PARA SCROLL --- */
            /* El scroll global */
            QScrollArea#GlobalScrollArea {
                border: none;
                background: transparent;
            }

            QFrame#MatrixGridContainer {
                background: #111827; 
                border: 1px solid #334155; 
                border-radius: 16px; 
                padding: 10px;
            }
            QLabel#MatrixHeader, QFrame#MatrixCornerSpacer {
                background-color: #1e293b; color: #e2e8f0; 
                border: 1px solid #334155; border-radius: 8px; padding: 5px;
                font-weight: 600; font-size: 13px;
            }
            
            /* La Celda (MatrixCell) ahora contiene el ScrollArea */
            QWidget#MatrixCell {
                background: #1e293b; 
                border: 1px solid #334155; 
                border-radius: 8px;
            }
            
            /* El ScrollArea dentro de la celda */
            QScrollArea#CellScrollArea {
                border: none;
                background: transparent;
            }
            /* El widget interno del scroll */
            QWidget#CellScrollContent {
                background: transparent;
            }
            
            /* Botones pequeños "Ag." y "El." */
            QPushButton#MiniAddButton {
                background: #0f766e; /* Verde oscuro */
                color: #e2e8f0; border: none;
                border-radius: 4px; padding: 2px; font-size: 10px;
                min-height: 15px; margin: 1px;
            }
            QPushButton#MiniAddButton:hover { background: #115e59; }

            QPushButton#MiniDelButton {
                background: #991b1b; /* Rojo oscuro */
                color: #e2e8f0; border: none;
                border-radius: 4px; padding: 2px; font-size: 10px;
                min-height: 15px; margin: 1px;
            }
            QPushButton#MiniDelButton:hover { background: #7f1d1d; }

            /* Estilos para los combos pequeños de la fila de condición */
            QWidget#ConditionRow QComboBox {
                background: #0f172a; color: #e2e8f0;
                border: 1px solid #475569; border-radius: 4px;
                padding: 1px 4px; font-size: 11px; min-height: 18px;
            }
            QLabel#SiLabel {
                font-size: 11px; font-style: italic; color: #94a3b8;
            }
            
            /* Scrollbars finas y oscuras */
            QScrollBar:vertical {
                border: none; background: #0f172a; width: 8px; margin: 0; border-radius: 4px;
            }
            QScrollBar::handle:vertical {
                background: #475569; min-height: 20px; border-radius: 4px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
        """)

    def closeEvent(self, event):
        self.closed.emit()
        event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = RulesFrameWindow() 
    window.show()
    sys.exit(app.exec_())