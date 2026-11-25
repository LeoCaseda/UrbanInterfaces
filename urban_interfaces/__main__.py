from __future__ import annotations

import sys

from PyQt5.QtCore import QCoreApplication, Qt
from PyQt5.QtWidgets import QApplication, QMessageBox, QStyleFactory

from .application.services.license_service import LicenseService, LicenseStatus
from .ui.styles import GLOBAL_STYLESHEET


def _license_error_message(status: LicenseStatus) -> tuple[str, str]:
    if status == LicenseStatus.EXPIRED:
        return (
            "Licencia vencida",
            "La versión de evaluación ha expirado.",
        )

    if status == LicenseStatus.CLOCK_ROLLBACK:
        return (
            "Fecha del sistema inconsistente",
            "Se detectó una inconsistencia en la fecha y hora del sistema.\n\n"
            "Verifique la configuración del equipo o contacte al desarrollador.",
        )

    if status == LicenseStatus.LICENSE_NOT_FOUND:
        return (
            "Licencia no encontrada",
            "No se encontró el archivo de licencia requerido para iniciar la aplicación.",
        )

    if status == LicenseStatus.INVALID_SIGNATURE:
        return (
            "Licencia no válida",
            "El archivo de licencia no es válido o fue modificado.",
        )

    if status == LicenseStatus.INVALID_PRODUCT:
        return (
            "Licencia incompatible",
            "La licencia encontrada no corresponde a este producto.",
        )

    if status == LicenseStatus.INVALID_TYPE:
        return (
            "Tipo de licencia no compatible",
            "El tipo de licencia encontrado no es compatible con esta versión.",
        )

    if status == LicenseStatus.INVALID_LOCAL_STATE:
        return (
            "No se pudo validar la licencia",
            "El estado local de la licencia no pudo verificarse correctamente.\n\n"
            "Contacte al desarrollador.",
        )

    if status == LicenseStatus.CRYPTO_UNAVAILABLE:
        return (
            "Componente de seguridad no disponible",
            "No se encuentra disponible el componente criptográfico requerido por la licencia.",
        )

    return (
        "Licencia no válida",
        "No se pudo validar el archivo de licencia de esta aplicación.",
    )


def _show_license_error(result) -> None:
    title, text = _license_error_message(result.status)
    msg = QMessageBox()
    msg.setIcon(QMessageBox.Critical)
    msg.setWindowTitle(title)
    msg.setText(text)
    msg.setStandardButtons(QMessageBox.Ok)
    msg.exec_()


def main() -> int:
    # Los visores 3D de DrawingFrame pueden recrearse dentro del mismo proceso.
    # PyQtGraph reutiliza recursos OpenGL que deben compartirse entre contextos.
    # Qt exige configurar este atributo ANTES de instanciar QApplication.
    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts, True)

    app = QApplication(sys.argv)
    app.setApplicationName("Simulación de Interfases Urbanas")
    app.setOrganizationName("UrbanInterfaces")
    app.setStyle(QStyleFactory.create("Fusion"))
    app.setStyleSheet(GLOBAL_STYLESHEET)

    # La licencia se valida antes de crear las ventanas funcionales del sistema.
    result = LicenseService().validate()
    if not result.is_valid:
        _show_license_error(result)
        return 2

    # Import diferido: la interfaz funcional se instancia únicamente después de
    # que la licencia haya sido autenticada y validada temporalmente.
    from .ui.login_frame import Login_Frame

    window = Login_Frame(habilitada=False, license_info=result.info)
    window.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
