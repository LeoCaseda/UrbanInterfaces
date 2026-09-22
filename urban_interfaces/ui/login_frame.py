import json
import os
from copy import deepcopy

from PyQt5.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QPushButton,
    QLabel,
    QMessageBox,
    QApplication,
    QStyleFactory,
)
from PyQt5.QtCore import Qt, pyqtSignal, QTimer
from PyQt5.QtGui import QIcon

from .main_frame import Main_Frame
from .drawing_frame import Drawing_Frame
from .rules_frame import RulesFrameWindow
from .dialogs.custom_file_dialog import CustomFileSelector as QFileDialog
from ..application.project_session import ProjectSession
from ..application.services.rule_requirement_service import RuleRequirementService
from ..persistence.project_repository import ProjectRepository, ProjectRepositoryError
from ..utils.paths import resource_path


class Login_Frame(QWidget):
    loggedIn = pyqtSignal()

    def __init__(self, habilitada: bool = False):
        super().__init__()
        self.setObjectName("LoginFrame")
        self.setWindowTitle("Inicio del Proyecto de Simulación")
        self.setFixedSize(440, 400)

        # Se conserva por compatibilidad con main.py. El flujo real depende de
        # ProjectSession, no de este flag heredado.
        self.habilitada = bool(habilitada)

        self.rules = {}
        self.session = ProjectSession()
        self.rule_requirement_service = RuleRequirementService()
        self.project_repository = ProjectRepository()
        self._child_windows = set()

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setContentsMargins(30, 30, 30, 30)

        lbl_titulo = QLabel("Proyecto de Simulación Ambiental")
        lbl_titulo.setAlignment(Qt.AlignCenter)
        lbl_titulo.setObjectName("Title")

        icon_path = resource_path("images", "logo_interfases.ico")
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        # Flujo de construcción: proyecto -> reglas -> simulación.
        # Flujo de reutilización: abrir proyecto completo -> simular.
        self.btn_crear = QPushButton("Crear / Editar Proyecto")
        self.btn_crear.setObjectName("PrimaryLarge")

        self.btn_abrir = QPushButton("Abrir Proyecto Existente")
        self.btn_abrir.setObjectName("PrimaryLarge")

        self.btn_cargar = QPushButton("Cargar / Configurar Reglas")
        self.btn_cargar.setObjectName("PrimaryLarge")

        self.btn_simular = QPushButton("Simular Proyecto")
        self.btn_simular.setObjectName("PrimaryLarge")

        layout.addWidget(lbl_titulo)
        layout.addSpacing(24)
        layout.addWidget(self.btn_crear)
        layout.addSpacing(8)
        layout.addWidget(self.btn_abrir)
        layout.addSpacing(8)
        layout.addWidget(self.btn_cargar)
        layout.addSpacing(8)
        layout.addWidget(self.btn_simular)

        self.btn_crear.clicked.connect(self.crear_proyecto)
        self.btn_abrir.clicked.connect(self.abrir_proyecto_existente)
        self.btn_cargar.clicked.connect(self.cargar_reglas)
        self.btn_simular.clicked.connect(self.simular_proyecto)

        self.actualizar_disponibilidad_modulos()

    # ------------------------------------------------------------------
    # Estado / disponibilidad del flujo
    # ------------------------------------------------------------------
    def actualizar_disponibilidad_modulos(self):
        self.btn_crear.setEnabled(True)
        self.btn_abrir.setEnabled(True)
        self.btn_cargar.setEnabled(self.session.can_edit_rules())
        self.btn_simular.setEnabled(self.session.can_open_simulator())

        if not self.session.project_valid:
            self.btn_cargar.setToolTip(
                "Primero cree, guarde o abra un proyecto válido."
            )
            self.btn_simular.setToolTip(
                "Primero cree o abra un proyecto válido."
            )
            return

        if not self.session.has_factors:
            self.btn_cargar.setToolTip(
                "El proyecto debe contener al menos un factor."
            )
            self.btn_simular.setToolTip(
                "El proyecto no contiene factores para simular."
            )
            return

        if not self.session.rule_scope_known:
            self.btn_cargar.setToolTip(
                "El proyecto es anterior al alcance de cobertura 3.6. "
                "Ábralo en Crear / Editar Proyecto y vuelva a guardarlo."
            )
            self.btn_simular.setToolTip(
                "Debe recalcularse el alcance de reglas antes de simular."
            )
            return

        self.btn_cargar.setToolTip(
            "Configure únicamente las relaciones requeridas por el proyecto activo."
        )

        if self.session.missing_rules:
            self.btn_simular.setToolTip(
                "Faltan reglas internas obligatorias o relaciones requeridas por resolver."
            )
        elif self.session.rules_complete:
            self.btn_simular.setToolTip(
                "Proyecto completo: puede abrirse directamente en simulación."
            )
        else:
            self.btn_simular.setToolTip(
                "Configure las reglas antes de abrir la simulación."
            )

    def _revalidate_rule_coverage(self):
        required = set(self.session.required_rules or ())
        missing = self.rule_requirement_service.missing_rule_keys(
            required,
            self.rules,
        )
        self.session.update_rule_coverage(
            required,
            missing,
            scope_known=self.session.rule_scope_known,
        )
        self.actualizar_disponibilidad_modulos()

    # ------------------------------------------------------------------
    # Proyecto nuevo / edición
    # ------------------------------------------------------------------
    def crear_proyecto(self):
        self.hide()

        try:
            win = Drawing_Frame(
                self.rules,
                session=self.session,
                parent=None,
            )
            win.setAttribute(Qt.WA_DeleteOnClose, True)
            win.closed.connect(self._on_child_closed)
            self._child_windows.add(win)
            win.show()
            win.raise_()
            win.activateWindow()
        except Exception as e:
            self._show_styled_message_box(
                "Error",
                f"No se pudo abrir Drawing_Frame:\n{e}",
                QMessageBox.Critical,
            )
            self.show()

    # ------------------------------------------------------------------
    # Apertura rápida de un proyecto existente
    # ------------------------------------------------------------------
    def abrir_proyecto_existente(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Abrir proyecto existente",
            "",
            "Proyecto (*.json)",
        )
        if not path:
            return

        try:
            project_data = self.project_repository.load(path)
        except ProjectRepositoryError as exc:
            self._show_styled_message_box(
                "Error",
                f"No se pudo abrir el proyecto:\n{exc}",
                QMessageBox.Critical,
            )
            return

        factors = project_data.get("factors", [])
        if not isinstance(factors, list):
            factors = []

        snapshot = project_data.get("rules", {})
        self.rules = deepcopy(snapshot) if isinstance(snapshot, dict) else {}

        self.session.update_project_state(
            path,
            factors=factors,
            valid=True,
        )

        raw_required = project_data.get("required_rules")
        scope_known = isinstance(raw_required, list) and all(
            isinstance(x, str) for x in raw_required
        )

        if scope_known:
            required = {str(x).strip() for x in raw_required if str(x).strip()}
        else:
            # Para un único componente, el alcance completo se conoce sin
            # reconstruir geometría: solo puede existir su relación interna.
            internal = self.rule_requirement_service.required_internal_keys_from_project_data(
                project_data
            )
            if len(internal) == 1:
                required = internal
                scope_known = True
            else:
                required = internal
                scope_known = False

        missing = self.rule_requirement_service.missing_rule_keys(
            required,
            self.rules,
        )
        self.session.update_rule_coverage(
            required,
            missing,
            scope_known=scope_known,
        )
        self.actualizar_disponibilidad_modulos()

        if not factors:
            msg = (
                "Proyecto cargado correctamente, pero no contiene factores.\n\n"
                "Puede abrirlo desde Crear / Editar Proyecto para completarlo."
            )
        elif not scope_known:
            msg = (
                "Proyecto cargado correctamente.\n\n"
                "Este archivo no contiene todavía la metadata de alcance de reglas "
                "incorporada en la integración 3.6. Para evitar asumir relaciones "
                "incorrectas, abra el proyecto desde Crear / Editar Proyecto y "
                "guárdelo una vez. Luego podrá reutilizarlo directamente."
            )
        elif self.session.can_open_simulator():
            msg = (
                "Proyecto cargado y listo para simular.\n\n"
                "Puede ingresar directamente a Simular Proyecto."
            )
        else:
            msg = (
                "Proyecto cargado correctamente.\n\n"
                "La cobertura de reglas está incompleta. Complete las relaciones "
                "requeridas desde Cargar / Configurar Reglas."
            )

        self._show_styled_message_box("Proyecto activo", msg)

    # ------------------------------------------------------------------
    # Editor de reglas
    # ------------------------------------------------------------------
    def cargar_reglas(self):
        if not self.session.can_edit_rules():
            self._show_styled_message_box(
                "Proyecto requerido",
                "Primero cree o abra un proyecto con un alcance de reglas válido.",
                QMessageBox.Warning,
            )
            return

        try:
            self.hide()

            win = RulesFrameWindow(parent=None)
            win.setAttribute(Qt.WA_DeleteOnClose, True)

            # Primero restauramos el snapshot del proyecto y después limitamos
            # la navegación al alcance requerido.
            if hasattr(win, "load_project_rules"):
                win.load_project_rules(deepcopy(self.rules))

            if hasattr(win, "set_required_rules"):
                win.set_required_rules(set(self.session.required_rules))

            if hasattr(win, "projectRulesCommitted"):
                win.projectRulesCommitted.connect(self._on_project_rules_committed)

            win.closed.connect(self._on_child_closed)
            self._child_windows.add(win)
            win.show()
            win.raise_()
            win.activateWindow()

        except Exception as e:
            print(f"Error abriendo editor de reglas: {e}")
            self._show_styled_message_box(
                "Error",
                f"No se pudo abrir el editor de reglas.\n{e}",
                QMessageBox.Critical,
            )
            self.show()

    def _persist_active_rules(self):
        path = self.session.current_project_path
        if not path:
            return False

        try:
            self.project_repository.update_rules_snapshot(
                path,
                self.rules,
                required_rules=self.session.required_rules,
            )
            return True
        except ProjectRepositoryError as exc:
            self._show_styled_message_box(
                "Error",
                f"Las reglas se actualizaron en memoria, pero no pudieron "
                f"guardarse dentro del proyecto:\n{exc}",
                QMessageBox.Critical,
            )
            return False

    def _on_project_rules_committed(self, data):
        if not isinstance(data, dict) or not isinstance(data.get("reglas"), dict):
            return

        self.rules = deepcopy(data)
        self._persist_active_rules()
        self._revalidate_rule_coverage()

    def _read_rules_from_rules_window(self, win) -> bool:
        if hasattr(win, "get_project_rules"):
            try:
                data = win.get_project_rules()
                if isinstance(data, dict) and isinstance(data.get("reglas"), dict):
                    self.rules = deepcopy(data)
                    return True
            except Exception as exc:
                print(f"No se pudieron obtener reglas desde RulesFrame: {exc}")

        # Compatibilidad con el editor fuera del modo proyecto.
        path = getattr(win, "current_file_path", None)
        if not path:
            return False

        try:
            path = os.path.abspath(str(path))
            if not os.path.exists(path):
                return False

            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)

            if not isinstance(data, dict) or not isinstance(data.get("reglas"), dict):
                return False

            self.rules = data
            return True
        except Exception as exc:
            print(f"No se pudieron recuperar las reglas guardadas: {exc}")
            return False

    # ------------------------------------------------------------------
    # Simulación
    # ------------------------------------------------------------------
    def simular_proyecto(self):
        if not self.session.can_open_simulator():
            faltantes = sorted(self.session.missing_rules)
            detalle = ""
            if faltantes:
                muestra = "\n".join(f"• {key}" for key in faltantes[:8])
                extra = "" if len(faltantes) <= 8 else f"\n… y {len(faltantes) - 8} más."
                detalle = f"\n\nRelaciones pendientes:\n{muestra}{extra}"

            self._show_styled_message_box(
                "Simulación no disponible",
                "El proyecto todavía no cumple las condiciones para simular."
                + detalle,
                QMessageBox.Warning,
            )
            return

        self.hide()

        try:
            win = Main_Frame(
                self.rules,
                project_path=self.session.current_project_path,
                parent=None,
            )
            win.setAttribute(Qt.WA_DeleteOnClose, True)
            win.closed.connect(self._on_child_closed)
            self._child_windows.add(win)
            win.show()
            win.raise_()
            win.activateWindow()
        except Exception as e:
            self._show_styled_message_box(
                "Error",
                f"No se pudo abrir Main_Frame:\n{e}",
                QMessageBox.Critical,
            )
            self.show()

    # ------------------------------------------------------------------
    # Cierre de ventanas hijas
    # ------------------------------------------------------------------
    def _on_child_closed(self):
        sender = self.sender()

        try:
            if isinstance(sender, Drawing_Frame):
                sender_rules = getattr(sender, "rules", None)
                if isinstance(sender_rules, dict):
                    self.rules = deepcopy(sender_rules)

                # Drawing_Frame recalcula factores, interfases y alcance antes
                # de actualizar ProjectSession.
                self._revalidate_rule_coverage()

            elif isinstance(sender, RulesFrameWindow):
                if self._read_rules_from_rules_window(sender):
                    self._persist_active_rules()
                self._revalidate_rule_coverage()

            if sender in self._child_windows:
                self._child_windows.discard(sender)

            QTimer.singleShot(0, self._check_and_show)

        except RuntimeError:
            self._child_windows.discard(sender)
            self.actualizar_disponibilidad_modulos()
            QTimer.singleShot(0, self._check_and_show)

    def _check_and_show(self):
        if not self._child_windows:
            self.actualizar_disponibilidad_modulos()
            self.show()
            self.raise_()
            self.activateWindow()

    def closeEvent(self, event):
        QApplication.quit()
        event.accept()

    def _show_styled_message_box(
        self,
        title: str,
        text: str,
        icon: QMessageBox.Icon = QMessageBox.Information,
    ):
        msg = QMessageBox(self)
        msg.setIcon(icon)
        msg.setWindowTitle(title)
        msg.setText(text)
        msg.setStyle(QStyleFactory.create("Fusion"))
        msg.addButton(QMessageBox.Ok)
        msg.exec_()
