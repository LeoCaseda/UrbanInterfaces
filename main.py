from PyQt5.QtWidgets import QApplication
import sys
from ui.login_frame import Login_Frame  # ajustá el import real

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)  # <-- importante para reabrir el login
    login = Login_Frame(habilitada=False) # o True según tu lógica inicial
    login.show()
    sys.exit(app.exec_())

