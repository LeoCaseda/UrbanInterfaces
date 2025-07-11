from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QAction, QDockWidget,
    QWidget, QVBoxLayout, QLineEdit, QPushButton, QMenuBar
)
from PyQt5.QtCore import Qt
from DrawingController import DrawingController
from DrawingView import DrawingView
import sys

class MainFrame(QMainWindow):
    def __init__(self):
        super().__init__()

        # Crear controlador y vista usando patrón MVC
        self.controller = DrawingController()
        self.view = DrawingView(self.controller)
        self.controller.set_view(self.view)
        
        # Establecer la vista como widget central
        self.setCentralWidget(self.view)

        self.create_menu()
        self.create_input_box()

        self.setWindowTitle("Shape App")
        self.resize(1200, 900)

    def create_menu(self):
        menubar = self.menuBar()
        draw_menu = menubar.addMenu("Dibujar")
        color_menu = menubar.addMenu("Color")

        poly_action = QAction("Polilínea", self)
        poly_action.triggered.connect(lambda: self.controller.set_draw_mode("Polyline"))
        draw_menu.addAction(poly_action)

        free_action = QAction("Forma libre", self)
        free_action.triggered.connect(lambda: self.controller.set_draw_mode("Freehand"))
        draw_menu.addAction(free_action)

        select_action = QAction("Selección", self)
        select_action.triggered.connect(lambda: self.controller.set_draw_mode("Select"))
        draw_menu.addAction(select_action)

        color_red = QAction("Rojo", self)
        color_red.triggered.connect(lambda: self.controller.set_draw_color("Red"))
        color_menu.addAction(color_red)

        color_black = QAction("Negro", self)
        color_black.triggered.connect(lambda: self.controller.set_draw_color("Black"))
        color_menu.addAction(color_black)

    def create_input_box(self):
        self.text_dock = QDockWidget("Valor numérico borde", self)
        self.text_dock.setFeatures(QDockWidget.NoDockWidgetFeatures)

        container = QWidget()
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(5)

        self.input_value = QLineEdit()
        self.input_value.setPlaceholderText("Ingrese un número")
        self.input_value.setFixedWidth(120)

        # Cada vez que cambia el texto, se llama a save_value
        self.input_value.textChanged.connect(self.save_value)

        layout.addWidget(self.input_value, alignment=Qt.AlignTop)
        container.setLayout(layout)

        self.text_dock.setWidget(container)
        self.addDockWidget(Qt.RightDockWidgetArea, self.text_dock)
     
    def save_value(self):
        try:
            valor = self.input_value.text()
            if valor:  # Solo procesar si hay texto
                valor_numerico = float(valor)
                self.controller.set_edge_value(valor_numerico)
        except ValueError:
            # Ignorar valores no numéricos
            pass

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainFrame()
    window.show()
    sys.exit(app.exec_())