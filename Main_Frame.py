from PyQt5.QtWidgets import QApplication, QAction, QMainWindow
from DrawingView import DrawingView as DrawingView
import sys

class MainFrame(QMainWindow):
    def __init__(self):
        super().__init__()

        self.view = DrawingView()
        self.setCentralWidget(self.view)
        self.create_menu()
        self.resize(1200, 900)

    def create_menu(self):
        menubar = self.menuBar()
        draw_menu = menubar.addMenu("Dibujar")

        poly_action = QAction("Polilínea", self)
        poly_action.triggered.connect(lambda: self.view.set_draw_mode("Polyline"))
        draw_menu.addAction(poly_action)

        free_action = QAction("Forma libre", self)
        free_action.triggered.connect(lambda: self.view.set_draw_mode("Freehand"))
        draw_menu.addAction(free_action)
        
        free_action = QAction("Seleccion", self)
        free_action.triggered.connect(lambda: self.view.set_draw_mode("Select"))
        draw_menu.addAction(free_action)

        
if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainFrame()
    window.setWindowTitle("Shape App")
    window.show()
    sys.exit(app.exec_())