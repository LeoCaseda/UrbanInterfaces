from PyQt5.QtWidgets import QApplication
import sys
from ui.login_frame import Login_Frame  # ajustá el import real

if __name__ == "__main__":
    app = QApplication(sys.argv)
    
    # Configurar manejo de excepciones
    sys.excepthook = lambda t, v, tb: print(f"Error no capturado: {t.__name__}: {v}")
    
    login = Login_Frame(habilitada=False)
    login.show()
    
    exit_code = app.exec_()
    
    # Limpieza final
    import gc
    gc.collect()
    
    sys.exit(exit_code)

