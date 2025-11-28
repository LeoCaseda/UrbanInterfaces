import sys
import os
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QMenuBar, QAction, QComboBox, QLabel, QPushButton, QFrame, 
    QGridLayout, QSpacerItem, QSizePolicy, QStyleFactory,
    QInputDialog, QMessageBox
)
from PyQt5.QtCore import pyqtSignal, Qt
from PyQt5.QtGui import QIcon

# --- Lógica de Path (Igual que en login_frame) ---
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


class MatrixCellWidget(QWidget):

    def __init__(self, factor_list, parent=None):
        super().__init__(parent)
        
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        
        self.setObjectName("MatrixCell")
        
        layout = QHBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(5)

        self.combo1 = QComboBox()
        self.combo1.addItems([">", "<", "="])
        
        self.lbl_si = QLabel("si")
        self.lbl_si.setObjectName("SiLabel")
        self.lbl_si.setAlignment(Qt.AlignCenter)
        
        self.combo2 = QComboBox()
        self.combo2.addItems(factor_list)
        
        self.combo3 = QComboBox()
        self.combo3.addItems([">", "<", "="])

        self.combo1.setFixedWidth(50)
        self.lbl_si.setFixedWidth(20)
        self.combo3.setFixedWidth(50)

        layout.addWidget(self.combo1)
        layout.addWidget(self.lbl_si)
        layout.addWidget(self.combo2, 1)
        layout.addWidget(self.combo3)

    def setEnabled(self, enabled):
        """Sobrescribe setEnabled para cambiar el estilo visual."""
        super().setEnabled(enabled)
        if enabled:
            self.setProperty("disabled", False)
        else:
            self.setProperty("disabled", True)
        
        self.style().unpolish(self)
        self.style().polish(self)


class FactorCardFrame(QFrame):
    """
    Un "recuadro" de factor personalizado que emite una señal
    en el doble clic.
    """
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
        """Sobrescribe el evento de doble clic."""
        self.doubleClicked.emit(self.factor_text)
        event.accept()
        
    def set_text(self, new_text):
        """Helper para actualizar el texto después de renumerar."""
        self.factor_text = new_text
        self.label.setText(new_text)


# --- CLASE Y __init__ COMO SOLICITASTE ---
class RulesFrameWindow(QMainWindow):
    """
    Ventana para crear, ver y editar las reglas de combinación 
    entre los 32 factores del proyecto.
    """
    closed = pyqtSignal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        #self.rules = rules_data # <-- Tal como pediste
        
        self.setWindowTitle("Editor de Reglas y Combinaciones")
        self.setWindowState(Qt.WindowMaximized)
        
        # --- Datos: Los 32 Factores ---
        self.factores = [
            "1 - TRAZADO", "2 - PARCELARIO", "3 - DENSIDAD EDILICIA", 
            "4 - TIPOLOGÍA EDILICIA", "5 - AREAS ESPECIALES", 
            "6 - INFRAEST. URBANA PROD.", "7 - VERDE URBANO", 
            "8 - CORREDORES VERDES", "9 - ESPACIOS VERDES", 
            "10 - INFRAESTRUCTURA DE", "11 - SERVICIOS", 
            "12 - ESPACIO PÚBLICO", "13 - MEDIO NATURAL", 
            "14 - SERVICIOS URBANOS", "15 - FLUJO VEHICULAR", 
            "16 - NORMATIVA", "17 - ARTE URBANO", 
            "18 - POBLACION/DENSIDAD", "19 - POBLACION/NSE", 
            "20 - APOB/AMBIENTE SOCIAL", "21 - ACTIV. EN EL ESPACIO PUB.", 
            "22 - EQUIPAMIENTO", "23 - COMERCIO", "24 - USO DEL SUELO", 
            "25 - FLUJO PEATONAL", "26 - FLUJO PEATONAL ESTAC.", 
            "27 - SIMBOLISMO ESPACIO PÚB.", "28 - SIMBOLISMO ACTIVIDADES", 
            "29 - SIMBOLISMO EDIFICIOS", "30 - CONFORT AMBIENTAL", 
            "31 - ACCESIBILIDAD", "32 - VALOR DEL SUELO"
        ]
        
        self.matriz_factors = [
            "Masa Critica", "Orden", "Calidad", "Entropía", "Diversidad"
        ]
        
        self.matriz_widgets = {} 
        
        self.factores_visibles = False
        self.factores_widgets = []
        self.delete_mode = False
        
        # --- Inicializar UI ---
        self._init_ui()
        self._apply_styles()
        self._set_icon()

    def _init_ui(self):
        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)
        
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(15, 15, 15, 15)
        main_layout.setSpacing(20)

        # --- 1. Creación del Menú ---
        self._crear_menu()
        
        # --- 2. Sección de Factores ---
        factores_container_widget = QWidget()
        factores_layout = QVBoxLayout(factores_container_widget)
        factores_layout.setContentsMargins(0, 0, 0, 0)
        factores_layout.setSpacing(10)

        btn_layout = QHBoxLayout()
        
        self.btn_agregar_factor = QPushButton("Agregar Factor")
        self.btn_agregar_factor.setObjectName("Ghost")
        self.btn_agregar_factor.setToolTip("Añadir un nuevo factor a la lista")
        self.btn_agregar_factor.clicked.connect(self._agregar_factor)
        btn_layout.addWidget(self.btn_agregar_factor)

        self.btn_eliminar_factor = QPushButton("Eliminar Factor")
        self.btn_eliminar_factor.setObjectName("Ghost")
        self.btn_eliminar_factor.setToolTip("Activa el modo para eliminar un factor con doble clic")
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
        main_layout.addWidget(factores_container_widget)

        self._poblar_grid_factores()
        self._toggle_factores(inicial=True)

        # --- 3. Sección de Combinaciones ---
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
        
        main_layout.addLayout(combo_layout)

        # --- 4. Matriz de Combinaciones ---
        self.matriz_container = QFrame()
        self.matriz_container.setObjectName("MatrixGridContainer") 
        self.matriz_container.setFrameShape(QFrame.StyledPanel)
        self.matriz_container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        
        matriz_layout = QGridLayout(self.matriz_container)
        
        # --- !! CAMBIO: Espaciado para crear líneas más visibles !! ---
        matriz_layout.setSpacing(5) 
        matriz_layout.setContentsMargins(10, 10, 10, 10) # Padding general del contenedor

        # Añadir cabeceras (Headers)
        for i, factor in enumerate(self.matriz_factors):
            col_header = QLabel(factor)
            col_header.setObjectName("MatrixHeader")
            col_header.setAlignment(Qt.AlignCenter)
            col_header.setWordWrap(True)
            matriz_layout.addWidget(col_header, 0, i + 1)
            
            row_header = QLabel(factor)
            row_header.setObjectName("MatrixHeader")
            row_header.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            matriz_layout.addWidget(row_header, i + 1, 0)
        
        # Spacer en la esquina (0,0)
        spacer_widget = QFrame()
        spacer_widget.setObjectName("MatrixCornerSpacer") # ID para QSS específico
        matriz_layout.addWidget(spacer_widget, 0, 0)

        # Poblar la matriz 5x5 con celdas
        for i in range(5):
            for j in range(5):
                cell_widget = MatrixCellWidget(self.matriz_factors)
                # Todas las celdas habilitadas
                self.matriz_widgets[(i, j)] = cell_widget
                matriz_layout.addWidget(cell_widget, i + 1, j + 1)
        
        # Configurar estiramiento
        for k in range(5):
            matriz_layout.setColumnStretch(k + 1, 1)
            matriz_layout.setRowStretch(k + 1, 1)
        matriz_layout.setColumnStretch(0, 0)
        matriz_layout.setRowStretch(0, 0)
        
        main_layout.addWidget(self.matriz_container)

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

    # --- Funciones Helper para el Grid de Factores ---

    def _poblar_grid_factores(self):
        """Crea los widgets de factor y los guarda."""
        for w in self.factores_widgets:
            w.deleteLater()
            
        self.factores_widgets = []
        for factor_texto in self.factores:
            card = FactorCardFrame(factor_texto) 
            card.doubleClicked.connect(self._on_factor_double_clicked)
            self.factores_widgets.append(card)

    def _toggle_factores(self, inicial=False, refresh_only=False):
        """Muestra/Oculta los factores en el grid."""
        if not inicial and not refresh_only:
            self.factores_visibles = not self.factores_visibles
        
        COLUMNAS_GRID = 6
        total_factores = len(self.factores_widgets)
        
        for i in reversed(range(self.factores_grid_layout.count())): 
            widget = self.factores_grid_layout.itemAt(i).widget()
            if widget:
                widget.setParent(None)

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

    # --- Lógica de Botones (Agregar, Eliminar, Navegar) ---
    
    def _toggle_delete_mode(self):
        """Activa o desactiva el modo de eliminación."""
        self.delete_mode = not self.delete_mode
        
        if self.delete_mode:
            if not self.factores_visibles:
                self.factores_visibles = True
                self._toggle_factores(refresh_only=True) 
            
            self.btn_eliminar_factor.setText("Cancelar Eliminación")
            self.btn_eliminar_factor.setObjectName("Danger")
            
            self._show_styled_info("Modo Eliminar",
                "Modo de eliminación activado.\n\n"
                "Haz doble clic en un factor del panel superior para eliminarlo.")
        else:
            self.btn_eliminar_factor.setText("Eliminar Factor")
            self.btn_eliminar_factor.setObjectName("Ghost")
        
        self._refresh_widget_style(self.btn_eliminar_factor)

    def _on_factor_double_clicked(self, factor_text_to_delete):
        """Manejador para la señal de doble clic de un FactorCardFrame."""
        if not self.delete_mode:
            return 

        reply = self._show_styled_question("Confirmar Eliminación",
            f"¿Estás seguro de que quieres eliminar permanentemente el factor:\n\n"
            f"{factor_text_to_delete}\n\n"
            f"Esto renumerará todos los factores siguientes.")
        
        if reply == QMessageBox.No:
            return

        try:
            # Corrección de Eliminación (Arregla "hueco vacío")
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
            
            self._show_styled_info("Éxito", "Factor eliminado y lista renumerada.")
            
        except Exception as e:
            self._show_styled_info("Error", f"Ocurrió un error al eliminar: {e}", icon=QMessageBox.Critical)
            if self.delete_mode:
                self._toggle_delete_mode()

    def _refresh_widget_style(self, widget):
        """Helper para forzar la actualización del estilo QSS."""
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    def _agregar_factor(self):
        """
        Abre un QInputDialog para añadir un nuevo factor y
        actualiza la UI.
        """
        text, ok = self._show_styled_input("Agregar Factor", "Nombre del nuevo factor:")
        
        if ok and text:
            factor_limpio = text.strip().upper()
            if not factor_limpio:
                return
            
            factores_existentes = [f.split(' - ')[-1] for f in self.factores]
            if factor_limpio in factores_existentes:
                self._show_styled_info("Factor Duplicado",
                                       f"El factor '{factor_limpio}' ya existe.",
                                       icon=QMessageBox.Warning)
                return

            new_num = len(self.factores) + 1
            new_factor_string = f"  {new_num} - {factor_limpio}"

            self.factores.append(new_factor_string)
            self.combo_f1.addItem(new_factor_string)
            self.combo_f2.addItem(new_factor_string)

            # Corrección de "Agregar" (Arregla "no se puede eliminar")
            new_card = FactorCardFrame(new_factor_string)
            new_card.doubleClicked.connect(self._on_factor_double_clicked)
            self.factores_widgets.append(new_card)

            self._toggle_factores(refresh_only=True)
            print(f"Factor añadido: {new_factor_string}")

    def _abrir_archivo(self):
        print("Acción: Abrir archivo")

    def _guardar_archivo(selfall):
        print("Acción: Guardar archivo")

    def _guardar_como(self):
        print("Acción: Guardar como")

    def _navegar_prev(self):
        """Navega a la combinación anterior (F1, F2)."""
        count = self.combo_f1.count()
        if count == 0:
            return
            
        idx1 = self.combo_f1.currentIndex()
        idx2 = self.combo_f2.currentIndex()
        
        idx2 -= 1
        
        if idx2 < 0:
            idx2 = count - 1
            idx1 -= 1
            
            if idx1 < 0:
                idx1 = count - 1
                
        self.combo_f1.setCurrentIndex(idx1)
        self.combo_f2.setCurrentIndex(idx2)

    def _navegar_next(self):
        """Navega a la siguiente combinación (F1, F2)."""
        count = self.combo_f1.count()
        if count == 0:
            return
            
        idx1 = self.combo_f1.currentIndex()
        idx2 = self.combo_f2.currentIndex()
        
        idx2 += 1
        
        if idx2 >= count:
            idx2 = 0
            idx1 += 1
            
            if idx1 >= count:
                idx1 = 0
                
        self.combo_f1.setCurrentIndex(idx1)
        self.combo_f2.setCurrentIndex(idx2)

    # --- Icono y Estilos ---

    def _set_icon(self):
        icon_path = os.path.join(PROJECT_ROOT, "logo_interfases.ico")
        icon_path = os.path.abspath(icon_path)
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        else:
            print(f"Warning: No se encontró el icono en {icon_path}")

    # --- Helpers de Estilo para Diálogos (QMessageBox, QInputDialog) ---
    
    def _show_styled_info(self, title: str, text: str, icon: QMessageBox.Icon = QMessageBox.Information):
        """Muestra un QMessageBox (Info, Warning, Error) con el estilo oscuro."""
        msg = QMessageBox(self)
        msg.setIcon(icon)
        msg.setWindowTitle(title)
        msg.setText(text)
        msg.setStyle(QStyleFactory.create("Fusion"))
        msg.setStyleSheet(self._get_messagebox_qss())

        ok_btn = msg.addButton(QMessageBox.Ok)
        ok_btn.setStyleSheet(self._get_messagebox_button_qss())
        msg.exec_()

    def _show_styled_question(self, title: str, text: str) -> QMessageBox.StandardButton:
        """Muestra un QMessageBox (Question) con el estilo oscuro."""
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Question)
        msg.setWindowTitle(title)
        msg.setText(text)
        msg.setStyle(QStyleFactory.create("Fusion"))
        msg.setStyleSheet(self._get_messagebox_qss())

        yes_btn = msg.addButton(QMessageBox.Yes)
        yes_btn.setStyleSheet(self._get_messagebox_button_qss(danger=True))

        no_btn = msg.addButton(QMessageBox.No)
        no_btn.setStyleSheet(self._get_messagebox_button_qss())
        msg.setDefaultButton(no_btn)

        msg.exec_()
        clicked_button = msg.clickedButton()
        if clicked_button == yes_btn:
            return QMessageBox.Yes
        else:
            return QMessageBox.No

    def _show_styled_input(self, title: str, label: str) -> (str, bool):
        """Muestra un QInputDialog con el estilo oscuro."""
        dialog = QInputDialog(self)
        dialog.setWindowTitle(title)
        dialog.setLabelText(label)
        dialog.setStyle(QStyleFactory.create("Fusion"))
        dialog.setStyleSheet(self._get_inputdialog_qss())
        
        ok = dialog.exec_()
        text = dialog.textValue()
        return text, ok

    def _get_messagebox_qss(self) -> str:
        """Devuelve el QSS base para los diálogos."""
        return """
            QMessageBox {
                background-color: #0f172a; /* slate-900 */
            }
            QLabel {
                color: #e2e8f0;       /* slate-200 */
                font-size: 14px;
            }
        """

    def _get_inputdialog_qss(self) -> str:
        
        return """
            QDialog {
                background-color: #0f172a; /* slate-900 */
            }
            QLabel {
                color: #e2e8f0; /* slate-200 */
                font-size: 14px;
            }
            QLineEdit {
                background: #111827; color: #e5e7eb;
                border: 1px solid #334155;
                border-radius: 10px;
                padding: 6px 10px; font-size: 14px;
            }
            QPushButton {
                border-radius: 10px; padding: 8px 14px;
                font-weight: 600; font-size: 14px;
                background: #2563eb; color: white;
                border: 1px solid #1d4ed8;
                min-width: 60px;
            }
            QPushButton:hover { background: #1d4ed8; }
            /* Estilo para el botón Cancelar */
            QPushButton:default {
                background-color: #334155; /* slate-700 */
                border: 1px solid #475569;
            }
            QPushButton:default:hover {
                background-color: #475569; /* slate-600 */
            }
        """

    def _get_messagebox_button_qss(self, danger=False) -> str:
        
        if danger:
            return """
                QPushButton {
                    background-color: #dc2626; color: white;
                    border: 1px solid #b91c1c; border-radius: 10px;
                    padding: 8px 14px; font-weight: 600; min-width: 60px;
                }
                QPushButton:hover  { background-color: #b91c1c; }
            """
        else:
            return """
                QPushButton {
                    background-color: #2563eb; color: white;
                    border: 1px solid #1d4ed8; border-radius: 10px;
                    padding: 8px 14px; font-weight: 600; min-width: 60px;
                }
                QPushButton:hover  { background-color: #1d4ed8; }
            """

    def _apply_styles(self):
        """Aplica la hoja de estilos QSS a toda la ventana."""
        self.setStyle(QStyleFactory.create("Fusion"))
        
        self.setStyleSheet("""
            /* --- Estilos para QMainWindow y MenuBar --- */
            QMainWindow {
                background: #0f172a; /* slate-900 */
            }
            
            QMenuBar {
                background-color: #0f172a; /* slate-900 */
                color: #e2e8f0; /* slate-200 */
                border-bottom: 1px solid #334155; /* slate-700 */
                padding: 2px;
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
            
            /* --- Estilos Generales (de login_frame) --- */
            QWidget {
                background: #0f172a; /* slate-900 */
            }
            
            QLabel {
                color: #e2e8f0; /* slate-200 */
                font-size: 14px;
            }
            QLabel#Title {
                color: #e2e8f0; /* slate-200 */
                font-size: 20px;
                font-weight: 700;
            }
            QLabel#Subtitle {
                color: #94a3b8; /* slate-400 */
                font-size: 16px;
                font-style: italic;
            }

            /* Estilo para QLineEdit, QComboBox, QDoubleSpinBox */
            QLineEdit, QComboBox, QDoubleSpinBox {
                background: #111827; /* gray-900 */
                color: #e5e7eb; /* gray-200 */
                border: 1px solid #334155; /* slate-700 */
                border-radius: 10px;
                padding: 6px 10px;
                font-size: 14px;
            }
            QComboBox:hover, QLineEdit:hover, QDoubleSpinBox:hover {
                 border: 1px solid #475569; /* slate-600 */
            }
            
            /* Flecha del ComboBox */
            QComboBox::drop-down {
                border: 0px;
                padding-right: 10px;
            }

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
            
            /* Estilo general de botón */
            QPushButton {
                border-radius: 10px;
                padding: 8px 14px;
                font-weight: 600;
                font-size: 14px;
            }
            
            /* Botón Primario (azul) */
            QPushButton#Primary {
                background: #2563eb; /* blue-600 */
                color: white;
                border: 1px solid #1d4ed8; /* blue-700 */
            }
            QPushButton#Primary:hover {
                background: #1d4ed8;
            }

            /* Botón Fantasma (transparente) */
            QPushButton#Ghost {
                background: transparent;
                color: #93c5fd; /* blue-300 */
                border: 1px solid #334155; /* slate-700 */
            }
            QPushButton#Ghost:hover {
                background: #1e293b; /* slate-800 */
                color: #dbeafe; /* blue-100 */
                border-color: #475569; /* slate-600 */
            }

            /* Botón de Peligro (Rojo) */
            QPushButton#Danger {
                background: #dc2626; /* red-600 */
                color: white;
                border: 1px solid #b91c1c; /* red-700 */
            }
            QPushButton#Danger:hover {
                background: #b91c1c;
            }
            
            /* Tooltips */
            QToolTip {
                background: #111827;
                color: #e5e7eb;
                border: 1px solid #374151;
            }
            
            /* Estilo de Card (usado para el grid de factores) */
            QFrame#Card {
                background: #0b1220; /* más oscuro */
                border: 1px solid #1f2937; /* gray-800 */
                border-radius: 16px;
            }
            
            /* --- Estilos Específicos de esta Ventana --- */
            
            /* "Recuadro" de factor individual */
            QFrame#FactorCard {
                background: #1e293b; /* slate-800 */
                border: 1px solid #334155; /* slate-700 */
                border-radius: 8px;
            }
            QFrame#FactorCard:hover {
                 background: #334155; /* slate-700 */
            }
            
            /* Texto dentro del "recuadro" de factor */
            QLabel#FactorLabel {
                font-size: 11px;
                color: #cbd5e1; /* slate-300 */
                font-weight: 500;
            }
            
            /* --- !! ESTILOS MEJORADOS PARA LA MATRIZ (GRID) !! --- */

            /* Contenedor de la Matriz: el fondo que se verá como líneas */
            QFrame#MatrixGridContainer {
                background: #111827; /* gris-900, más oscuro que el fondo general */
                border: 1px solid #334155; /* slate-700 */
                border-radius: 16px;
                padding: 10px; /* Padding interior para que las cabeceras no toquen el borde */
            }

            /* Estilo de las cabeceras de fila y columna */
            QLabel#MatrixHeader {
                font-size: 13px;
                font-weight: 600;
                color: #e2e8f0; /* slate-200 */
                background-color: #1e293b; /* slate-800, más claro que el fondo del contenedor */
                border: 1px solid #334155; /* slate-700 */
                border-radius: 8px; /* Bordes suaves */
                padding: 8px; /* Más padding para que el texto respire */
                min-width: 60px; /* Asegura un ancho mínimo para las de columna */
                min-height: 40px; /* Asegura un alto mínimo para las de fila */
            }
            /* Spacer de la esquina superior izquierda */
            QFrame#MatrixCornerSpacer {
                 background-color: #1e293b; /* Mismo color que las cabeceras */
                 border: 1px solid #334155;
                 border-radius: 8px;
            }

            /* Estilo de las celdas individuales de la matriz */
            QWidget#MatrixCell {
                background: #1e293b; /* slate-800, mismo que las cabeceras */
                border: 1px solid #334155; /* slate-700 */
                border-radius: 8px; /* Bordes suaves */
            }
            
            /* Estilo de los QComboBox dentro de las celdas de la matriz */
            QWidget#MatrixCell QComboBox {
                background: #0f172a; /* Fondo más oscuro para los combos */
                color: #e2e8f0;
                border: 1px solid #475569; /* Borde más claro para los combos */
                border-radius: 8px;
                padding: 4px 8px;
            }
            QWidget#MatrixCell QComboBox:hover {
                border-color: #64748b; /* slate-500 al pasar el ratón */
            }
            
            /* Estilo de la etiqueta "si" dentro de la celda */
            QLabel#SiLabel {
                font-size: 12px;
                font-style: italic;
                font-weight: 600;
                color: #94a3b8; /* slate-400 */
            }
        """)

    def closeEvent(self, event):
        """Sobrescribe el evento de cierre (clic en la 'X')."""
        self.closed.emit()
        event.accept()


