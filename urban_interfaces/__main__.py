from __future__ import annotations

import sys

from PyQt5.QtWidgets import QApplication, QStyleFactory

from .ui.login_frame import Login_Frame
from .ui.styles import GLOBAL_STYLESHEET


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle(QStyleFactory.create("Fusion"))
    app.setStyleSheet(GLOBAL_STYLESHEET)

    # Se conserva el comportamiento actual del flujo de navegación.
    # La coordinación definitiva mediante ProjectSession corresponde a 3.6.
    window = Login_Frame(habilitada=False)
    window.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
