from PyQt5.QtWidgets import QWidget, QVBoxLayout, QPushButton, QLabel, QMessageBox, QApplication
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QIcon
from .main_frame import Main_Frame
from .drawing_frame import Drawing_Frame
from core.rules_loader import load_rules
import os

class Login_Frame(QWidget):
    loggedIn = pyqtSignal()

    def __init__(self, habilitada: bool):
        super().__init__()
        self.setWindowTitle("Inicio del Proyecto de Simulación")
        self.setFixedSize(420, 320)
        self.rules = None
        self.habilitada = habilitada
        self._child_windows = set()  # <-- por si abrís más de una a la vez

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)

        lbl_titulo = QLabel("Proyecto de Simulación Ambiental")
        icon_path = os.path.join(os.path.dirname(__file__), "..", "logo_interfases.ico")
        icon_path = os.path.abspath(icon_path)
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        lbl_titulo.setAlignment(Qt.AlignCenter)
        lbl_titulo.setStyleSheet("font-size:18px; font-weight:bold; color:#1f4e9d;")

        self.btn_cargar = QPushButton("Cargar Reglas")
        self.btn_crear = QPushButton("Crear / Editar Proyecto")
        self.btn_simular = QPushButton("Simular Proyecto")

        self.btn_crear.setEnabled(self.habilitada)
        self.btn_simular.setEnabled(self.habilitada)

        layout.addWidget(lbl_titulo)
        layout.addSpacing(30)
        layout.addWidget(self.btn_cargar)
        layout.addWidget(self.btn_crear)
        layout.addWidget(self.btn_simular)

        self.btn_cargar.clicked.connect(self.cargar_reglas)
        self.btn_crear.clicked.connect(self.crear_proyecto)
        self.btn_simular.clicked.connect(self.simular_proyecto)

    def cargar_reglas(self):
        self.rules = load_rules()
        QMessageBox.information(self, "Reglas cargadas", "Las reglas se cargaron correctamente.")
        self.btn_crear.setEnabled(True)
        self.btn_simular.setEnabled(True)

    def _on_child_closed(self):
        # El que se cerró nos llama; verificamos si quedan otros abiertos
        sender = self.sender()
        if sender in self._child_windows:
            self._child_windows.remove(sender)
        # Si no queda ninguno abierto, re-mostramos el login
        if not self._child_windows:
            self.show()

    def crear_proyecto(self):
        self.hide()
        win = Drawing_Frame(self.rules, parent=None)
        win.closed.connect(self._on_child_closed)
        self._child_windows.add(win)
        win.show()

    def simular_proyecto(self):
        self.hide()
        win = Main_Frame(self.rules, parent=None)
        win.closed.connect(self._on_child_closed)
        self._child_windows.add(win)
        win.show()
    
    def closeEvent(self, event):
        # Si el usuario cierra el Login (pantalla inicial), salimos de la app
        QApplication.quit()
        event.accept()
