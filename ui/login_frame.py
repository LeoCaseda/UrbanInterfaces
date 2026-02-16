import sys
import os 
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QPushButton, QLabel, QMessageBox, QApplication,
    QStyleFactory
)
from PyQt5.QtCore import Qt, pyqtSignal, QTimer
from PyQt5.QtGui import QIcon


#  Definir la raíz del proyecto
#    __file__ -> ruta de este archivo (login_frame.py)
#    os.path.dirname(__file__) -> la carpeta 'ui'
#    os.path.dirname(os.path.dirname(__file__)) -> la carpeta raíz (padre de 'ui')
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))

#  Añadir la raíz al path de búsqueda de Python
if PROJECT_ROOT not in sys.path:
    # Lo insertamos al inicio (0) para que tenga prioridad
    sys.path.insert(0, PROJECT_ROOT) 


try:
    from ui.main_frame import Main_Frame
    from ui.drawing_frame import Drawing_Frame
    from ui.rules_frame import RulesFrameWindow
    
    
except ImportError as e:

    print(f"Error Crítico: No se pudieron importar los módulos del proyecto: {e}")

    if 'Main_Frame' not in locals(): Main_Frame = QWidget
    if 'Drawing_Frame' not in locals(): Drawing_Frame = QWidget



class Login_Frame(QWidget):
    loggedIn = pyqtSignal()

    def __init__(self, habilitada: bool):
        super().__init__()
        self.setObjectName("LoginFrame") # <-- Para el estilo QSS
        self.setWindowTitle("Inicio del Proyecto de Simulación")
        self.setFixedSize(420, 320)
        self.rules = None
        self.habilitada = habilitada
        self._child_windows = set()

        # --- Aplicar el estilo oscuro ---
        self.setStyleSheet("""
            QWidget#LoginFrame {
                background: #0f172a;            /* slate-900 */
            }
            /* Títulos de Diálogos y Ventanas */
            QLabel#Title {
                color: #e2e8f0;                /* slate-200 */
                font-size: 20px;
                font-weight: 700;
                letter-spacing: 0.3px;
            }
            /* Subtítulos (si se usaran) */
            QLabel#Subtitle {
                color: #94a3b8;                /* slate-400 */
                font-size: 12.5px;
            }
            /* Texto general */
            QLabel {
                color: #e2e8f0;                /* slate-200 */
                font-size: 14px;
            }
            /* Estilo para QLineEdit, QComboBox, QDoubleSpinBox (copiado para consistencia) */
            QLineEdit, QComboBox, QDoubleSpinBox {
                background: #111827;            /* gray-900 */
                color: #e5e7eb;                /* gray-200 */
                border: 1px solid #334155;      /* slate-700 */
                border-radius: 10px;
                padding: 6px 8px;
            }
            QComboBox::drop-down {
                border: 0px;
            }
            /* Estilo general de botón */
            QPushButton {
                border-radius: 10px;
                padding: 8px 14px;
                font-weight: 600;
                font-size: 14px; /* Añadido para que coincida con labels */
            }
            /* Botón Primario (azul) */
            QPushButton#Primary {
                background: #2563eb;            /* blue-600 */
                color: white;
                border: 1px solid #1d4ed8;      /* blue-700 */
            }
            QPushButton#Primary:hover {
                background: #1d4ed8;
            }
            QPushButton#Primary:disabled {
                background-color: #1e293b;      /* slate-800 (gris oscuro) */
                color: #64748b;                 /* slate-500 (texto gris claro/apagado) */
                border: 1px solid #334155;      /* slate-700 (borde sutil) */
            }
            /* Botón Fantasma (transparente) */
            QPushButton#Ghost {
                background: transparent;
                color: #93c5fd;                /* blue-300 */
                border: 1px dashed #334155;
            }
            /* Tooltips */
            QToolTip {
                background: #111827;
                color: #e5e7eb;
                border: 1px solid #374151;
            }
            /* Estilos de Card (copiado para consistencia) */
            QFrame#Card {
                background: #0b1220;            /* oscurecido */
                border: 1px solid #1f2937;      /* gray-800 */
                border-radius: 16px;
            }
            QComboBox QAbstractItemView::item:disabled {
                color: #93a3b8;
                background: #0b1220;
            }
        """)
     

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setContentsMargins(30, 30, 30, 30) # Añadir margen

        lbl_titulo = QLabel("Proyecto de Simulación Ambiental")
        
        # --- Aplicar Icono ---
        icon_path = os.path.join(os.path.dirname(__file__), "..", "logo_interfases.ico")
        icon_path = os.path.abspath(icon_path)
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        
        lbl_titulo.setAlignment(Qt.AlignCenter)
        
        lbl_titulo.setObjectName("Title") 

        self.btn_cargar = QPushButton("Cargar Reglas")
        self.btn_cargar.setObjectName("Primary") 
        
        self.btn_crear = QPushButton("Crear / Editar Proyecto")
        self.btn_crear.setObjectName("Primary") 
        
        self.btn_simular = QPushButton("Simular Proyecto")
        self.btn_simular.setObjectName("Primary") 

        self.btn_crear.setEnabled(self.habilitada)
        self.btn_simular.setEnabled(self.habilitada)

        layout.addWidget(lbl_titulo)
        layout.addSpacing(30)
        layout.addWidget(self.btn_cargar)
        layout.addSpacing(10) # Espacio entre botones
        layout.addWidget(self.btn_crear)
        layout.addSpacing(10) # Espacio entre botones
        layout.addWidget(self.btn_simular)

        self.btn_cargar.clicked.connect(self.cargar_reglas)
        self.btn_crear.clicked.connect(self.crear_proyecto)
        self.btn_simular.clicked.connect(self.simular_proyecto)


    def cargar_reglas(self):
        """
        Abre directamente el Editor de Reglas sin pedir archivo previo.
        El usuario podrá crear desde cero o cargar adentro del editor.
        """
        try:
            # 1. Habilitamos los botones de Crear/Simular preventivamente.
            #    (Confiamos en que RulesFrameWindow no dejará salir sin reglas válidas)
            self.btn_crear.setEnabled(True)
            self.btn_simular.setEnabled(True)
            
            # 2. Ocultar login y abrir ventana de Reglas
            self.hide()
            
            win = RulesFrameWindow(parent=None)
            win.setAttribute(Qt.WA_DeleteOnClose, True)
            win.closed.connect(self._on_child_closed)
            self._child_windows.add(win)
            win.show()

        except Exception as e:
            print(f"Error abriendo editor de reglas: {e}")
            self._show_styled_message_box(
                "Error", 
                f"No se pudo abrir el editor de reglas.\n{e}",
                QMessageBox.Critical
            )
            self.show()
    
    def _on_child_closed(self):
        """Maneja el cierre de ventanas hijas de forma segura."""
        sender = self.sender()
        
        # Usar try-except para manejar casos donde el sender ya fue destruido
        try:
            if sender in self._child_windows:
                self._child_windows.discard(sender)  # discard() no lanza error si no existe
                
            # Programar la verificación para el próximo ciclo del event loop
            QTimer.singleShot(0, self._check_and_show)
        except RuntimeError:
            # El objeto C++ ya fue destruido
            self._child_windows.discard(sender)
            QTimer.singleShot(0, self._check_and_show)
            
    """Verifica si hay ventanas abiertas y muestra el login si es necesario."""
    def _check_and_show(self):
        if not self._child_windows:
            self.show()
            self.raise_()
            self.activateWindow()

    def crear_proyecto(self):
        self.hide()
        
        # --- NUEVO: Intentar recargar las reglas actualizadas desde el disco ---
        # Esto asegura que si agregaste un factor en RulesFrame, aparezca aquí.
        try:
            from PyQt5.QtCore import QSettings
            import json
            
            settings = QSettings("ProyectoSimulacion", "AppConfig")
            last_path = settings.value("last_rules_path")
            
            if last_path:
                # Si es relativa, la hacemos absoluta
                if not os.path.isabs(last_path):
                    last_path = os.path.abspath(os.path.join(os.getcwd(), last_path))
                
                if os.path.exists(last_path):
                    with open(last_path, 'r', encoding='utf-8') as f:
                        self.rules = json.load(f)
                    print(f"Reglas actualizadas cargadas desde: {last_path}")
        except Exception as e:
            print(f"No se pudieron recargar las reglas recientes: {e}")
            # Si falla, usa las self.rules que ya tenía en memoria (defaults)
        # ---------------------------------------------------------------------

        try:
            win = Drawing_Frame(self.rules, parent=None)
            win.setAttribute(Qt.WA_DeleteOnClose, True)
            win.closed.connect(self._on_child_closed)
            self._child_windows.add(win)
            win.show()
            win.raise_()
            win.activateWindow()
        except Exception as e:
            self._show_styled_message_box("Error", f"No se pudo abrir Drawing_Frame:\n{e}", QMessageBox.Critical)
            self.show()

    def simular_proyecto(self):
        self.hide()
        
        # --- NUEVO: Leer el último archivo de reglas antes de abrir el simulador ---
        try:
            from PyQt5.QtCore import QSettings
            import json
            import os
            
            settings = QSettings("ProyectoSimulacion", "AppConfig")
            last_path = settings.value("last_rules_path")
            
            if last_path:
                # Usar PROJECT_ROOT para que no haya errores de carpetas
                if not os.path.isabs(last_path):
                    last_path = os.path.abspath(os.path.join(PROJECT_ROOT, last_path))
                
                if os.path.exists(last_path):
                    with open(last_path, 'r', encoding='utf-8') as f:
                        self.rules = json.load(f)
                    print(f"Reglas actualizadas cargadas para Simulación desde: {last_path}")
        except Exception as e:
            print(f"No se pudieron recargar las reglas recientes: {e}")
        # --------------------------------------------------------------------------

        try:
            win = Main_Frame(self.rules, parent=None)
            win.setAttribute(Qt.WA_DeleteOnClose, True)  # IMPORTANTE
            win.closed.connect(self._on_child_closed)
            self._child_windows.add(win)
            win.show()
            win.raise_()
            win.activateWindow()
        except Exception as e:
            self._show_styled_message_box("Error", f"No se pudo abrir Main_Frame:\n{e}", QMessageBox.Critical)
            self.show()
    
    def closeEvent(self, event):
        # Si el usuario cierra el Login (pantalla inicial), salimos de la app
        QApplication.quit()
        event.accept()

    def _show_styled_message_box(self, title: str, text: str, icon: QMessageBox.Icon = QMessageBox.Information):
        """Muestra un QMessageBox con el estilo oscuro de la UI."""
        msg = QMessageBox(self)
        msg.setIcon(icon)
        msg.setWindowTitle(title)
        msg.setText(text)
        
        # 1. Aplicar el estilo de Fusion (esencial para que QSS funcione bien)
        msg.setStyle(QStyleFactory.create("Fusion"))

        # 2. Aplicar QSS al fondo del diálogo y al texto
        # (QSS específico para el QMessageBox)
        msg.setStyleSheet("""
            QMessageBox {
                background-color: #0f172a; /* slate-900 */
            }
            QLabel {
                color: #e2e8f0;            /* slate-200 */
                font-size: 14px;
            }
        """)

        # 3. Estilizar el botón "OK"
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
