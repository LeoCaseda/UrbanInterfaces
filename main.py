from PyQt5.QtWidgets import QApplication, QStyleFactory
from PyQt5.QtCore import Qt
import sys
import os
from ui.login_frame import Login_Frame  # ajustá el import real
from ui.styles import GLOBAL_STYLESHEET

if __name__ == "__main__":
    #Se agrega esto para compatibilidad con todas las pantallas y sistemas operativos
    if hasattr(Qt, 'AA_EnableHighDpiScaling'):
        QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    if hasattr(Qt, 'AA_UseHighDpiPixmaps'):
        QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    
    app = QApplication(sys.argv)
    
    # Configurar manejo de excepciones
    sys.excepthook = lambda t, v, tb: print(f"Error no capturado: {t.__name__}: {v}")
    
    app.setStyle(QStyleFactory.create("Fusion"))
    app.setStyleSheet(GLOBAL_STYLESHEET)
    
    login = Login_Frame(habilitada=False)
    login.show()
    
    exit_code = app.exec_()
    
    # Limpieza final
    import gc
    gc.collect()
    
    sys.exit(exit_code)
