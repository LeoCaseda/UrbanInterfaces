import json
import os
from copy import deepcopy

from PyQt5.QtWidgets import (
    QWidget,
    QDialog,
    QVBoxLayout,
    QPushButton,
    QLabel,
    QMessageBox,
    QApplication,
    QStyleFactory,
    QHBoxLayout, QFrame, QScrollArea, QSizePolicy,
    QStyle, QStyleOptionButton, QStylePainter,
)
from PyQt5.QtCore import Qt, pyqtSignal, QTimer, QEvent, QPointF, QRectF
from PyQt5.QtGui import QIcon, QPixmap, QPainter, QPen, QColor, QPainterPath, QLinearGradient

from .main_frame import Main_Frame
from .drawing_frame import Drawing_Frame
from .rules_frame import RulesFrameWindow
from .dialogs.custom_file_dialog import CustomFileSelector as QFileDialog
from ..application.project_session import ProjectSession
from ..application.services.rule_requirement_service import RuleRequirementService
from ..persistence.project_repository import ProjectRepository, ProjectRepositoryError
from ..utils.paths import resource_path
from .guided_tour import (
    FirstRunWelcomeDialog, launch_guided_tour, tutorial_settings
)


def _home_label(text, name):
    label = QLabel(text)
    label.setObjectName(name)
    label.setTextFormat(Qt.PlainText)
    return label


def _home_icon(kind, color, size=26):
    """Iconos vectoriales locales: no requieren fuentes ni paquetes extra."""
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(size / 24.0, size / 24.0)
    painter.setPen(QPen(QColor(color), 1.65, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    painter.setBrush(Qt.NoBrush)
    path = QPainterPath()
    if kind == "pencil":
        path.moveTo(3, 17)
        for x, y in [(3, 21), (7, 20), (21, 6), (17, 2), (3, 17)]:
            path.lineTo(x, y)
        path.moveTo(14, 5)
        path.lineTo(18, 9)
    elif kind == "folder":
        path.moveTo(2, 6)
        for x, y in [(9, 6), (11, 9), (22, 9), (22, 21), (2, 21), (2, 6)]:
            path.lineTo(x, y)
    elif kind == "rules":
        for y, x in [(5, 7), (12, 16), (19, 10)]:
            painter.drawLine(QPointF(2, y), QPointF(x - 3, y))
            painter.drawLine(QPointF(x + 3, y), QPointF(22, y))
            painter.drawEllipse(QPointF(x, y), 2.6, 2.6)
    elif kind == "play":
        path.moveTo(5, 2)
        path.lineTo(21, 12)
        path.lineTo(5, 22)
        path.closeSubpath()
    elif kind == "lock":
        painter.drawRoundedRect(QRectF(5, 10, 14, 11), 1, 1)
        path.moveTo(8, 10)
        path.lineTo(8, 7)
        path.cubicTo(8, 1, 16, 1, 16, 7)
        path.lineTo(16, 10)
    elif kind == "brand":
        painter.drawRect(QRectF(2, 2, 13, 13))
        painter.drawRect(QRectF(9, 9, 13, 13))
    else:
        path.moveTo(9, 6)
        path.lineTo(15, 12)
        path.lineTo(9, 18)
    painter.drawPath(path)
    painter.end()
    return pixmap


class _HomeActionButton(QPushButton):
    """QPushButton real; conserva text(), clicked y la navegación por teclado."""

    def __init__(self, title, description, icon, primary=False):
        super().__init__(title)
        self.setObjectName("HomeAction")
        self.setProperty("primary", primary)
        self.setAccessibleName(title)
        self.setAccessibleDescription(description)
        self.setFixedHeight(74)
        self.setFocusPolicy(Qt.StrongFocus)
        self._icon_kind = icon
        self._primary = primary

        row = QHBoxLayout(self)
        row.setContentsMargins(16, 9, 14, 9)
        row.setSpacing(14)
        self._icon_label = QLabel()
        self._icon_label.setFixedSize(26, 26)
        row.addWidget(self._icon_label)
        text_column = QVBoxLayout()
        text_column.setContentsMargins(0, 0, 0, 0)
        text_column.setSpacing(3)
        self._title_label = _home_label(title, "HomeActionTitle")
        self._description_label = _home_label(description, "HomeActionDescription")
        text_column.addWidget(self._title_label)
        text_column.addWidget(self._description_label)
        row.addLayout(text_column, 1)
        self._end_label = QLabel()
        self._end_label.setFixedSize(18, 18)
        row.addWidget(self._end_label)
        for label in self.findChildren(QLabel):
            label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._refresh_icons()

    def _refresh_icons(self):
        enabled = self.isEnabled()
        color = ("#ffffff" if self._primary else "#bfdbfe") if enabled else "#94a3b8"
        self._icon_label.setPixmap(_home_icon(self._icon_kind, color))
        self._end_label.setPixmap(_home_icon("arrow" if enabled else "lock", color, 18))
        self.setCursor(Qt.PointingHandCursor if enabled else Qt.ArrowCursor)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.EnabledChange and hasattr(self, "_end_label"):
            self._refresh_icons()

    def paintEvent(self, event):
        # QSS dibuja el botón; las etiquetas hijas dibujan título y descripción.
        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.text = ""
        option.icon = QIcon()
        painter = QStylePainter(self)
        painter.drawControl(QStyle.CE_PushButton, option)


class _HomeCadCanvas(QWidget):
    """Ilustración decorativa: no representa el proyecto ni una simulación real."""

    def __init__(self):
        super().__init__()
        self.setObjectName("HomeCadCanvas")
        self.setAccessibleName("Ilustración conceptual del modelo de interfases")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._background = QPixmap(str(resource_path("images", "login_cad_background.png")))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 26, 28, 22)
        layout.setSpacing(7)
        layout.addWidget(_home_label("MODELO DE INTERFASES", "HomeCanvasTitle"))
        layout.addWidget(_home_label("Territorio · Factores · Interacciones", "HomeCanvasSubtitle"))
        layout.addStretch(1)
        caption = _home_label("Esquema conceptual", "HomeCanvasCaption")
        caption.setAlignment(Qt.AlignRight)
        layout.addWidget(caption)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.fillRect(self.rect(), QColor("#0b1220"))
        if not self._background.isNull():
            # Mantener proporciones al redimensionar; nunca estirar la imagen.
            w, h = self.width(), self.height()
            iw, ih = self._background.width(), self._background.height()
            scale = max(w / iw, h / ih)
            sw, sh = w / scale, h / scale
            source = QRectF((iw - sw) / 2, (ih - sh) / 2, sw, sh)
            painter.drawPixmap(QRectF(self.rect()), self._background, source)
        else:
            # Respaldo sencillo si no se copió el recurso gráfico.
            painter.setPen(QPen(QColor("#1e293b"), 1))
            for x in range(0, self.width(), 24):
                painter.drawLine(x, 0, x, self.height())
            for y in range(0, self.height(), 24):
                painter.drawLine(0, y, self.width(), y)
            for dx, dy, color in [(0.15, 0.3, "#60a5fa"), (0.4, 0.45, "#2dd4bf"), (0.3, 0.65, "#fbbf24")]:
                fill = QColor(color)
                fill.setAlpha(20)
                painter.setBrush(fill)
                painter.setPen(QPen(QColor(color), 1.4))
                painter.drawRect(QRectF(self.width() * dx, self.height() * dy, self.width() * 0.34, self.height() * 0.2))
        top = QLinearGradient(0, 0, 0, 155)
        top.setColorAt(0, QColor(11, 18, 32, 235))
        top.setColorAt(1, QColor(11, 18, 32, 0))
        painter.fillRect(QRectF(0, 0, self.width(), 155), top)
        bottom = QLinearGradient(0, self.height() - 85, 0, self.height())
        bottom.setColorAt(0, QColor(11, 18, 32, 0))
        bottom.setColorAt(1, QColor(11, 18, 32, 225))
        painter.fillRect(QRectF(0, self.height() - 85, self.width(), 85), bottom)
        painter.setPen(QPen(QColor("#334155"), 1))
        painter.drawLine(0, 0, 0, self.height())



class Login_Frame(QWidget):
    loggedIn = pyqtSignal()

    def __init__(self, habilitada: bool = False, license_info=None):
        super().__init__()
        self.setObjectName("LoginFrame")
        self.setWindowTitle("Interfases | Proyecto de Simulación Ambiental")
        self.setMinimumSize(920, 580)

        screen = QApplication.primaryScreen()

        if screen is not None:
            available = screen.availableGeometry()

            # Hacemos que el tamaño normal/restaurado sea prácticamente
            # igual al área útil de la pantalla.
            self.resize(
                available.width(),
                available.height()
            )

            self.move(
                available.left(),
                available.top()
            )
        else:
            # Respaldo por si Qt no puede obtener la pantalla.
            self.resize(1200, 740)

        # Compatibilidad con main.py: el flujo real sigue en ProjectSession.
        self.habilitada = bool(habilitada)
        self.license_info = license_info
        self.rules = {}
        self.session = ProjectSession()
        self.rule_requirement_service = RuleRequirementService()
        self.project_repository = ProjectRepository()
        self._child_windows = set()

        icon_path = resource_path("images", "logo_interfases.ico")
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QFrame()
        header.setObjectName("HomeHeader")
        header.setFixedHeight(58)
        header_row = QHBoxLayout(header)
        header_row.setContentsMargins(24, 0, 24, 0)
        header_row.setSpacing(15)
        brand_icon = QLabel()
        brand_icon.setPixmap(_home_icon("brand", "#3b82f6", 27))
        header_row.addWidget(brand_icon)
        header_row.addWidget(_home_label("INTERFASES", "HomeBrand"))
        header_row.addWidget(_home_label("│", "HomeHeaderSeparator"))
        header_row.addWidget(_home_label("Simulación ambiental", "HomeHeaderSubtitle"))
        header_row.addStretch(1)
        self.btn_tutoriales = QPushButton("Tutoriales")
        self.btn_tutoriales.setObjectName("Ghost")
        self.btn_tutoriales.setFixedHeight(32)
        self.btn_tutoriales.setAccessibleName("Tutoriales y primeros pasos")
        self.btn_tutoriales.setToolTip("Abrir el recorrido guiado del inicio y conocer el flujo de trabajo.")
        self.btn_tutoriales.clicked.connect(self.start_guided_tour)
        header_row.addWidget(self.btn_tutoriales)
        header_row.addSpacing(12)
        header_row.addWidget(_home_label("INICIO", "HomeEyebrow"))
        root.addWidget(header)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        # El scroll conserva el acceso a las cuatro acciones con escalas altas.
        sidebar = QScrollArea()
        sidebar.setObjectName("HomeSidebar")
        sidebar.setFrameShape(QFrame.NoFrame)
        sidebar.setWidgetResizable(True)
        sidebar.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sidebar.setFixedWidth(452)
        panel = QFrame()
        panel.setObjectName("HomeActionsPanel")
        sidebar.setWidget(panel)
        column = QVBoxLayout(panel)
        column.setContentsMargins(28, 24, 28, 24)
        column.setSpacing(0)
        column.addWidget(_home_label("ESPACIO DE TRABAJO", "HomeEyebrow"))
        column.addSpacing(12)
        title = _home_label("Proyecto de\nSimulación Ambiental", "HomeTitle")
        column.addWidget(title)
        column.addSpacing(10)
        intro = _home_label("Creá un proyecto o continuá uno existente.", "HomeIntro")
        intro.setWordWrap(True)
        column.addWidget(intro)
        column.addSpacing(24)

        # Mismos nombres, textos, orden y conexiones que la versión actual.
        self.btn_crear = _HomeActionButton(
            "Crear / Editar Proyecto", "Dibujar y organizar el escenario", "pencil", True)
        self.btn_abrir = _HomeActionButton(
            "Abrir Proyecto Existente", "Continuar un proyecto guardado", "folder")
        self.btn_cargar = _HomeActionButton(
            "Cargar / Configurar Reglas", "Configurar las relaciones requeridas", "rules")
        self.btn_simular = _HomeActionButton(
            "Simular Proyecto", "Explorar la evolución del modelo", "play")
        buttons = [self.btn_crear, self.btn_abrir, self.btn_cargar, self.btn_simular]
        for index, button in enumerate(buttons):
            if index:
                column.addSpacing(10)
            column.addWidget(button)
        for first, second in zip(buttons, buttons[1:]):
            QWidget.setTabOrder(first, second)

        column.addSpacing(18)
        status = QFrame()
        status.setObjectName("HomeStatePanel")
        status_column = QVBoxLayout(status)
        status_column.setContentsMargins(0, 14, 0, 0)
        status_column.setSpacing(4)
        self.lbl_estado_inicio = _home_label("", "HomeStateTitle")
        self.lbl_ayuda_inicio = _home_label("", "HomeStateHelp")
        self.lbl_ayuda_inicio.setWordWrap(True)
        self.lbl_ayuda_inicio.setMinimumHeight(32)
        status_column.addWidget(self.lbl_estado_inicio)
        status_column.addWidget(self.lbl_ayuda_inicio)
        column.addWidget(status)
        column.addStretch(1)
        body.addWidget(sidebar)
        self.cad_canvas = _HomeCadCanvas()
        body.addWidget(self.cad_canvas, 1)
        root.addLayout(body, 1)

        footer = QFrame()
        footer.setObjectName("HomeFooter")
        footer.setFixedHeight(32)
        footer_row = QHBoxLayout(footer)
        footer_row.setContentsMargins(24, 0, 24, 0)
        footer_row.setSpacing(10)
        footer_row.addWidget(_home_label("●", "HomeStatusDot"))
        footer_row.addWidget(_home_label("Entorno de simulación ambiental", "HomeFooterLabel"))

        if self.license_info is not None:
            footer_row.addWidget(_home_label("·", "HomeFooterSeparator"))
            license_text = (
                f"Versión de evaluación · válida hasta "
                f"{self.license_info.expiration_display}"
            )
            self.lbl_licencia_inicio = _home_label(license_text, "HomeLicenseLabel")
            self.lbl_licencia_inicio.setToolTip(
                f"{self.license_info.product_name}\n"
                f"Tipo: Evaluación académica\n"
                f"Vencimiento: {self.license_info.expiration_time_display}"
            )
            footer_row.addWidget(self.lbl_licencia_inicio)

        footer_row.addStretch(1)
        self.lbl_proyecto_inicio = _home_label("Sin proyecto activo", "HomeFooterLabel")
        self.lbl_proyecto_inicio.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_proyecto_inicio.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        footer_row.addWidget(self.lbl_proyecto_inicio, 1)
        root.addWidget(footer)

        self.btn_crear.clicked.connect(self.crear_proyecto)
        self.btn_abrir.clicked.connect(self.abrir_proyecto_existente)
        self.btn_cargar.clicked.connect(self.cargar_reglas)
        self.btn_simular.clicked.connect(self.simular_proyecto)
        self.actualizar_disponibilidad_modulos()
        
        self.showMaximized()
        QTimer.singleShot(900, self._maybe_show_first_run_welcome)


    def _maybe_show_first_run_welcome(self):
        settings = tutorial_settings()
        if not settings.value("onboarding/auto_welcome", True, type=bool):
            return
        if settings.value("onboarding/welcome_handled", False, type=bool):
            return

        dialog = FirstRunWelcomeDialog(self)
        result = dialog.exec_()
        if result == QDialog.Accepted:
            settings.setValue("onboarding/welcome_handled", True)
            settings.setValue("onboarding/auto_welcome", False)
            settings.sync()
            self.start_guided_tour()
        elif dialog.dont_show_again:
            settings.setValue("onboarding/auto_welcome", False)
            settings.sync()

    def start_guided_tour(self):
        steps = [
            {
                "title": "Crear o editar un proyecto",
                "description": (
                    "Abre el editor de factores. Allí podés cargar un plano base, "
                    "dibujar factores, asignar sus propiedades y organizar el escenario. "
                    "Es el punto de partida habitual para construir un modelo."
                ),
                "target": self.btn_crear,
                "instruction": "Este botón abre el editor. No hace falta activarlo durante este recorrido.",
            },
            {
                "title": "Abrir un proyecto existente",
                "description": (
                    "Permite continuar un trabajo guardado previamente. Los proyectos "
                    "se conservan como archivos independientes y pueden volver a abrirse "
                    "desde este acceso."
                ),
                "target": self.btn_abrir,
                "instruction": "Elegí esta opción cuando quieras recuperar un proyecto guardado.",
            },
            {
                "title": "Configurar reglas",
                "description": (
                    "El editor de reglas permite definir las relaciones necesarias "
                    "entre componentes. Su disponibilidad depende de que exista un "
                    "proyecto válido con factores."
                ),
                "target": self.btn_cargar,
                "instruction": "La opción se habilita cuando el proyecto cumple sus requisitos.",
            },
            {
                "title": "Simular el proyecto",
                "description": (
                    "Abre el entorno de simulación para analizar la evolución del modelo. "
                    "Se habilita cuando el proyecto y las reglas requeridas están completos."
                ),
                "target": self.btn_simular,
                "instruction": "Primero se construye el proyecto y se configuran las reglas.",
            },
            {
                "title": "Estado y requisitos del proyecto",
                "description": (
                    "Este sector resume en qué estado se encuentra el proyecto y qué "
                    "acción falta para continuar: agregar factores, actualizar el proyecto "
                    "o completar relaciones requeridas."
                ),
                "target": self.lbl_estado_inicio,
                "instruction": "Consultá este resumen cuando algún módulo todavía no esté habilitado.",
            },
            {
                "title": "Ayuda disponible en cada módulo",
                "description": (
                    "El editor de factores, el editor de reglas y la simulación cuentan "
                    "con sus propios recorridos guiados. Podés volver a iniciarlos desde "
                    "Ayuda o desde el botón de tutoriales de cada módulo."
                ),
                "target": self.btn_tutoriales,
                "instruction": "Podés repetir este recorrido desde el botón Tutoriales del encabezado.",
            },
        ]
        launch_guided_tour(self, "home", steps)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_F11:
            if self.isFullScreen():
                self.showMaximized()
            else:
                self.showFullScreen()

        elif event.key() == Qt.Key_Escape:
            if self.isFullScreen():
                self.showMaximized()
            else:
                super().keyPressEvent(event)

        else:
            super().keyPressEvent(event)
            
    
    def _actualizar_resumen_inicio(self):
        """Solo presenta el estado; no altera reglas, sesión ni habilitaciones."""
        if not self.session.project_valid:
            title = "Sin proyecto activo"
            help_text = "Creá o abrí un proyecto para continuar."
        elif not self.session.has_factors:
            title = "Proyecto sin factores"
            help_text = "Agregá factores desde Crear / Editar Proyecto."
        elif not self.session.rule_scope_known:
            title = "Proyecto pendiente de actualizar"
            help_text = "Abrilo en Crear / Editar Proyecto y volvé a guardarlo."
        elif self.session.can_open_simulator():
            title = "Listo para simular"
            help_text = "El proyecto tiene las reglas requeridas completas."
        elif self.session.missing_rules:
            count = len(self.session.missing_rules)
            title = "Reglas pendientes"
            help_text = ("Falta 1 relación requerida. Completala en Reglas." if count == 1
                         else f"Faltan {count} relaciones requeridas. Completalas en Reglas.")
        else:
            title = "Proyecto preparado"
            help_text = "Configurá las reglas para habilitar la simulación."
        self.lbl_estado_inicio.setText(title)
        self.lbl_ayuda_inicio.setText(help_text)
        path = self.session.current_project_path
        self.lbl_proyecto_inicio.setText(os.path.basename(str(path)) if path else "Sin proyecto activo")
        self.lbl_proyecto_inicio.setToolTip(str(path) if path else "")


    # ------------------------------------------------------------------
    # Estado / disponibilidad del flujo
    # ------------------------------------------------------------------
    def actualizar_disponibilidad_modulos(self):
        self.btn_crear.setEnabled(True)
        self.btn_abrir.setEnabled(True)
        self.btn_cargar.setEnabled(self.session.can_edit_rules())
        self.btn_simular.setEnabled(self.session.can_open_simulator())
        self._actualizar_resumen_inicio()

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
            # La interfaz de simulación se abre maximizada.
            win.showMaximized()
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
