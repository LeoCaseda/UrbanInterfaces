"""Recorridos guiados y ayuda contextual para la interfaz de Interfases.

El overlay es transparente a los eventos del mouse: el usuario puede probar
los controles resaltados mientras el recorrido permanece visible.
"""

from PyQt5.QtCore import Qt, QObject, QEvent, QPoint, QRect, QRectF, QTimer, QSettings
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import (
    QWidget, QFrame, QLabel, QPushButton, QHBoxLayout, QVBoxLayout,
    QDialog, QCheckBox, QMessageBox, QApplication, QScrollArea, QAbstractScrollArea,
    QSizePolicy
)


_SETTINGS_ORG = "UrbanInterfaces"
_SETTINGS_APP = "Interfases"


def tutorial_settings():
    """Configuración independiente para recordar recorridos y bienvenida."""
    return QSettings(_SETTINGS_ORG, _SETTINGS_APP)


class FirstRunWelcomeDialog(QDialog):
    """Bienvenida breve que ofrece iniciar el primer recorrido."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Bienvenido a Interfases")
        self.setModal(True)
        self.setMinimumWidth(470)
        self.setObjectName("FirstRunWelcome")
        self.setStyleSheet("""
            QDialog#FirstRunWelcome { background: #0f172a; color: #e2e8f0; }
            QLabel#WelcomeTitle { color: #f8fafc; font-size: 21px; font-weight: 700; }
            QLabel#WelcomeBody { color: #cbd5e1; font-size: 13px; }
            QLabel#WelcomeHint { color: #94a3b8; font-size: 11px; }
            QCheckBox { color: #cbd5e1; spacing: 8px; }
            QPushButton { min-height: 32px; padding: 5px 14px; border-radius: 6px; }
            QPushButton#WelcomeStart { background: #2563eb; color: white; border: 1px solid #3b82f6; font-weight: 600; }
            QPushButton#WelcomeLater { background: #1e293b; color: #cbd5e1; border: 1px solid #475569; }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)

        title = QLabel("Conocé el entorno de trabajo")
        title.setObjectName("WelcomeTitle")
        layout.addWidget(title)

        body = QLabel(
            "Interfases permite crear proyectos, dibujar y organizar factores, "
            "configurar reglas y analizar el modelo mediante una simulación.\n\n"
            "Este recorrido inicial te mostrará cómo se organiza el programa. "
            "Luego encontrarás recorridos específicos dentro de cada módulo."
        )
        body.setObjectName("WelcomeBody")
        body.setWordWrap(True)
        layout.addWidget(body)

        hint = QLabel("El recorrido no modifica tus proyectos ni ejecuta operaciones automáticamente.")
        hint.setObjectName("WelcomeHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.chk_no_show = QCheckBox("No volver a mostrar esta bienvenida automáticamente")
        layout.addWidget(self.chk_no_show)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.btn_later = QPushButton("Ahora no")
        self.btn_later.setObjectName("WelcomeLater")
        self.btn_start = QPushButton("Comenzar recorrido")
        self.btn_start.setObjectName("WelcomeStart")
        self.btn_start.setDefault(True)
        buttons.addWidget(self.btn_later)
        buttons.addWidget(self.btn_start)
        layout.addLayout(buttons)

        self.btn_start.clicked.connect(self.accept)
        self.btn_later.clicked.connect(self.reject)

    @property
    def dont_show_again(self):
        return self.chk_no_show.isChecked()


class _SpotlightOverlay(QWidget):
    """Oscurece la ventana dejando visible el control señalado."""

    def __init__(self, parent):
        super().__init__(parent)
        self._target = None
        self._target_rect = QRect()
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.NoFocus)
        self.hide()

    def set_target(self, target):
        self._target = target if target is not None and target.isVisible() else None
        self._target_rect = QRect()
        if self._target is not None:
            try:
                host = self.parentWidget()
                point = self._target.mapTo(host, QPoint(0, 0))
                visible = QRect(point, self._target.size())
                # Un QWidget dentro de QScrollArea puede estar por debajo del
                # viewport aunque isVisible() sea True. Recortamos el resaltado
                # a TODOS los ancestros visibles, incluyendo el viewport.
                ancestor = self._target.parentWidget()
                while ancestor is not None and ancestor is not host:
                    ancestor_rect = QRect(
                        ancestor.mapTo(host, QPoint(0, 0)), ancestor.size()
                    )
                    visible = visible.intersected(ancestor_rect)
                    if visible.isEmpty():
                        break
                    ancestor = ancestor.parentWidget()
                if not visible.isEmpty():
                    self._target_rect = visible.adjusted(-5, -5, 5, 5).intersected(self.rect())
            except RuntimeError:
                self._target = None
        self.update()

    def target_rect(self):
        return QRect(self._target_rect)

    def paintEvent(self, event):
        if not self.isVisible():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        dim = QColor(2, 6, 23, 172)

        if self._target is not None and not self._target_rect.isNull():
            mask = QPainterPath()
            mask.setFillRule(Qt.OddEvenFill)
            mask.addRect(QRectF(self.rect()))
            hole = QPainterPath()
            hole.addRoundedRect(QRectF(self._target_rect), 9, 9)
            mask.addPath(hole)
            painter.fillPath(mask, dim)
            painter.setPen(QPen(QColor("#38bdf8"), 2.5))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(QRectF(self._target_rect), 9, 9)
        else:
            painter.fillRect(self.rect(), dim)

        painter.end()


class _TourBubble(QFrame):
    """Tarjeta de ayuda con contenido adaptable y scroll solo si hace falta.

    La barra de acciones permanece siempre visible. Las descripciones largas
    nunca se recortan: si el espacio vertical es insuficiente, se desplazan
    dentro de la tarjeta, no debajo de los botones.
    """

    def __init__(self, parent, on_back, on_next, on_skip):
        super().__init__(parent)
        self.setObjectName("GuidedTourBubble")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setStyleSheet("""
            QFrame#GuidedTourBubble {
                background: #0f172a;
                border: 1px solid #38bdf8;
                border-radius: 11px;
            }
            QLabel#TourProgress { color: #7dd3fc; font-size: 11px; font-weight: 700; }
            QLabel#TourTitle { color: #f8fafc; font-size: 16px; font-weight: 700; }
            QLabel#TourDescription { color: #cbd5e1; font-size: 12px; }
            QLabel#TourInstruction { color: #93c5fd; font-size: 11px; }
            QScrollArea#TourDetailsScroll { background: transparent; border: none; }
            QScrollArea#TourDetailsScroll QWidget { background: transparent; }
            QScrollBar:vertical { background: #0f172a; width: 7px; }
            QScrollBar::handle:vertical { background: #475569; border-radius: 3px; }
            QPushButton { min-height: 29px; padding: 4px 10px; border-radius: 6px; }
            QPushButton#TourPrimary { background: #2563eb; color: white; border: 1px solid #3b82f6; font-weight: 600; }
            QPushButton#TourSecondary { background: #1e293b; color: #cbd5e1; border: 1px solid #475569; }
            QPushButton#TourSkip { background: transparent; color: #94a3b8; border: 1px solid transparent; }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 13)
        layout.setSpacing(9)

        self.lbl_progress = QLabel()
        self.lbl_progress.setObjectName("TourProgress")
        layout.addWidget(self.lbl_progress)

        self.details_scroll = QScrollArea()
        self.details_scroll.setObjectName("TourDetailsScroll")
        self.details_scroll.setWidgetResizable(True)
        self.details_scroll.setFrameShape(QFrame.NoFrame)
        self.details_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.details_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.details = QWidget()
        details_layout = QVBoxLayout(self.details)
        details_layout.setContentsMargins(0, 0, 2, 0)
        details_layout.setSpacing(7)

        self.lbl_title = QLabel()
        self.lbl_title.setObjectName("TourTitle")
        self.lbl_title.setWordWrap(True)
        details_layout.addWidget(self.lbl_title)

        self.lbl_description = QLabel()
        self.lbl_description.setObjectName("TourDescription")
        self.lbl_description.setWordWrap(True)
        details_layout.addWidget(self.lbl_description)

        self.lbl_instruction = QLabel()
        self.lbl_instruction.setObjectName("TourInstruction")
        self.lbl_instruction.setWordWrap(True)
        details_layout.addWidget(self.lbl_instruction)
        details_layout.addStretch(0)

        self.details_scroll.setWidget(self.details)
        layout.addWidget(self.details_scroll)

        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        self.btn_skip = QPushButton("Omitir")
        self.btn_skip.setObjectName("TourSkip")
        self.btn_back = QPushButton("Anterior")
        self.btn_back.setObjectName("TourSecondary")
        self.btn_next = QPushButton("Siguiente")
        self.btn_next.setObjectName("TourPrimary")
        buttons.addWidget(self.btn_skip)
        buttons.addStretch(1)
        buttons.addWidget(self.btn_back)
        buttons.addWidget(self.btn_next)
        layout.addLayout(buttons)

        self.btn_skip.clicked.connect(on_skip)
        self.btn_back.clicked.connect(on_back)
        self.btn_next.clicked.connect(on_next)

        # En las prácticas el botón Siguiente se habilita tras una acción real.
        # «Saltar ejercicio» permite continuar sin bloquear a un usuario nuevo.
        self.btn_skip_activity = QPushButton("Saltar ejercicio")
        self.btn_skip_activity.setObjectName("TourSecondary")
        layout.insertWidget(layout.count() - 1, self.btn_skip_activity)

    @staticmethod
    def _wrapped_label_height(label, content_width):
        if not label.text():
            return 0
        metrics = label.fontMetrics()
        box = metrics.boundingRect(
            QRect(0, 0, max(100, content_width), 10000),
            Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignTop,
            label.text(),
        )
        # El margen absorbe pequeñas diferencias de métricas por fuente/DPI.
        return max(metrics.height(), box.height()) + 10

    def fit_into(self, bounds):
        """Dimensiona textos/tarjeta en función del espacio real disponible."""
        width = min(420, max(250, bounds.width()))
        self.setFixedWidth(width)
        # 16 px a cada lado, 2 px extra y margen para barra de scroll.
        text_width = width - 16 * 2 - 18
        content_height = 0
        for label in (self.lbl_title, self.lbl_description, self.lbl_instruction):
            height = self._wrapped_label_height(label, text_width)
            label.setFixedHeight(height)
            if height:
                content_height += height
        content_height += 2 * 7 + 5

        progress_height = max(18, self.lbl_progress.sizeHint().height())
        footer_height = max(35, self.btn_next.sizeHint().height())
        activity_height = (self.btn_skip_activity.sizeHint().height() + 9) if self.btn_skip_activity.isVisible() else 0
        fixed_overhead = 14 + 13 + 2 * 9 + progress_height + footer_height + 6 + activity_height
        available_height = max(80, bounds.height() - fixed_overhead)
        self.details_scroll.setFixedHeight(min(content_height, available_height))
        self.setFixedHeight(fixed_overhead + self.details_scroll.height())
        self.details_scroll.verticalScrollBar().setValue(0)
        self.layout().activate()

    def set_step(self, index, total, step):
        self.lbl_progress.setText(f"RECORRIDO · PASO {index + 1} DE {total}")
        self.lbl_title.setText(step.get("title", "Recorrido guiado"))
        self.lbl_description.setText(step.get("description", ""))
        instruction = step.get("instruction") or (
            "Podés probar el control resaltado y después continuar."
            if step.get("target") is not None else
            "Usá Siguiente para continuar con el recorrido."
        )
        self.lbl_instruction.setText(instruction)
        self.btn_back.setEnabled(index > 0)
        self.btn_next.setText("Finalizar" if index >= total - 1 else "Siguiente")
        self.btn_skip_activity.setVisible(bool(step.get("check")))

    def mark_practice(self, complete):
        if complete:
            self.lbl_instruction.setText("✓ Actividad realizada. Podés continuar con Siguiente.")
        self.btn_next.setEnabled(bool(complete))


class GuidedTourController(QObject):
    """Controla un recorrido no modal con resaltado y navegación por pasos."""

    def __init__(self, window, tour_id, steps):
        super().__init__(window)
        self.window = window
        self.tour_id = str(tour_id)
        self.steps = list(steps or [])
        self.index = 0
        self._target = None
        self.overlay = _SpotlightOverlay(window)
        self.bubble = _TourBubble(
            window, self.previous_step, self.next_step, self.skip
        )
        self.window.installEventFilter(self)
        self._practice_snapshots = {}
        self._completed_steps = set()
        self._step_cleanup_in_progress = False
        self.bubble.btn_skip_activity.clicked.connect(self.skip_activity)
        self._practice_timer = QTimer(self)
        self._practice_timer.setInterval(350)
        self._practice_timer.timeout.connect(self._poll_practice)

    def start(self):
        if not self.steps:
            self.close()
            return
        self.overlay.setGeometry(self.window.rect())
        self.overlay.show()
        self.overlay.raise_()
        self.bubble.show()
        self._render_step()
        self._practice_timer.start()

    def _render_step(self):
        if self.index < 0 or self.index >= len(self.steps):
            self.finish()
            return
        step = self.steps[self.index]
        before = step.get("before")
        if callable(before):
            try:
                before()
                QApplication.processEvents()
            except Exception:
                pass
        target = step.get("target")
        if callable(target):
            try:
                target = target()
            except Exception:
                target = None

        if self._target is not None:
            try:
                self._target.removeEventFilter(self)
            except RuntimeError:
                pass
        self._target = target if isinstance(target, QWidget) else None
        if self._target is not None:
            self._ensure_target_visible(self._target)
            if not self._target.isVisible():
                self._target = None
            else:
                self._target.installEventFilter(self)

        self.overlay.setGeometry(self.window.rect())
        self.overlay.set_target(self._target)
        self.bubble.set_step(self.index, len(self.steps), step)
        if callable(step.get("check")):
            if self.index not in self._practice_snapshots:
                capture = step.get("capture")
                try:
                    self._practice_snapshots[self.index] = capture() if callable(capture) else None
                except Exception:
                    self._practice_snapshots[self.index] = None
            self._poll_practice()
        else:
            self.bubble.btn_next.setEnabled(True)
        self._position_bubble()
        self.overlay.raise_()
        self.bubble.raise_()

    def _ensure_target_visible(self, target):
        """Expande grupos plegados y trae al viewport el control explicado."""
        try:
            ancestor = target
            areas = []
            while ancestor is not None and ancestor is not self.window:
                # La v44 usa paneles plegables en simulación. El recorrido
                # abre temporalmente el panel si el control está dentro.
                if hasattr(ancestor, "set_expanded") and hasattr(ancestor, "is_expanded"):
                    if not ancestor.is_expanded():
                        ancestor.set_expanded(True)
                if isinstance(ancestor, QScrollArea):
                    areas.append(ancestor)
                ancestor = ancestor.parentWidget()
            for area in areas:
                area.ensureWidgetVisible(target, 18, 18)
                # Grupos más altos que el viewport se presentan desde su título.
                if target.height() >= area.viewport().height():
                    pos = target.mapTo(area.widget(), QPoint(0, 0))
                    area.verticalScrollBar().setValue(max(0, pos.y() - 16))
            QApplication.processEvents()
        except (RuntimeError, AttributeError, TypeError):
            pass

    def _position_bubble(self):
        bounds = self.window.rect().adjusted(12, 12, -12, -12)
        if bounds.width() < 120 or bounds.height() < 120:
            return
        self.bubble.fit_into(bounds)
        bw, bh = self.bubble.width(), self.bubble.height()
        target = self.overlay.target_rect()
        gap = 15

        def clamp_position(x, y):
            return QPoint(
                min(max(bounds.left(), int(x)), max(bounds.left(), bounds.right() - bw + 1)),
                min(max(bounds.top(), int(y)), max(bounds.top(), bounds.bottom() - bh + 1)),
            )

        if target.isNull():
            center = clamp_position(
                bounds.left() + (bounds.width() - bw) // 2,
                bounds.top() + (bounds.height() - bh) // 2,
            )
            self.bubble.move(center)
            return

        # Para paneles laterales se prioriza el lado opuesto al panel; no se
        # usa una esquina fija que tape justamente el control resaltado.
        aligned_y = min(target.top(), bounds.bottom() - bh + 1)
        candidates = [
            (target.left() - bw - gap, aligned_y, 0),
            (target.right() + gap, aligned_y, 0),
            (target.left() - bw - gap, target.bottom() - bh, 1),
            (target.right() + gap, target.bottom() - bh, 1),
            (target.left(), target.top() - bh - gap, 2),
            (target.left(), target.bottom() + gap, 2),
            (target.right() - bw, target.top() - bh - gap, 2),
            (target.right() - bw, target.bottom() + gap, 2),
            (bounds.left(), bounds.top(), 4),
            (bounds.right() - bw + 1, bounds.top(), 4),
            (bounds.left(), bounds.bottom() - bh + 1, 4),
            (bounds.right() - bw + 1, bounds.bottom() - bh + 1, 4),
        ]
        positions = []
        for x, y, bias in candidates:
            pos = clamp_position(x, y)
            rect = QRect(pos, self.bubble.size())
            intersection = rect.intersected(target)
            overlap = max(0, intersection.width()) * max(0, intersection.height())
            gap_x = max(0, target.left() - rect.right(), rect.left() - target.right())
            gap_y = max(0, target.top() - rect.bottom(), rect.top() - target.bottom())
            distance = gap_x + gap_y
            # El solapamiento con el resaltado pesa mucho más que la distancia.
            score = overlap * 1000 + distance + bias * 10
            # Si el control está a la derecha, preferimos llevar la explicación
            # al centro en vez de a otro control del mismo panel lateral.
            if target.center().x() > bounds.center().x() + bounds.width() // 6:
                if rect.right() < target.left():
                    score -= 8
            elif target.center().x() < bounds.center().x() - bounds.width() // 6:
                if rect.left() > target.right():
                    score -= 8
            positions.append((score, pos))
        positions.sort(key=lambda item: item[0])
        self.bubble.move(positions[0][1])

    def _poll_practice(self):
        if not self.steps or self.index >= len(self.steps):
            return
        step = self.steps[self.index]
        check = step.get("check")
        if not callable(check):
            return
        if self.index in self._completed_steps:
            self.bubble.mark_practice(True)
            return
        try:
            result = bool(check(self._practice_snapshots.get(self.index)))
        except (RuntimeError, AttributeError, TypeError, ValueError, KeyError):
            result = False
        if result:
            self._completed_steps.add(self.index)
        self.bubble.mark_practice(result)

    def _leave_practice_step(self):
        """Revierte una práctica aislada al abandonar el paso (también al omitir).

        Los pasos de información y las prácticas normales no llevan cleanup.
        La práctica de reglas aporta un callback que revierte SOLO su celda.
        """
        if self._step_cleanup_in_progress or self.index >= len(self.steps):
            return
        step = self.steps[self.index]
        cleanup = step.get("cleanup")
        if not callable(cleanup):
            return
        self._step_cleanup_in_progress = True
        try:
            if self.index in self._practice_snapshots:
                cleanup(self._practice_snapshots.pop(self.index))
            self._completed_steps.discard(self.index)
        except Exception as exc:
            print(f"[tour] No se pudo restaurar la práctica: {exc}")
        finally:
            self._step_cleanup_in_progress = False

    def skip_activity(self):
        # Sólo salta un ejercicio; Omitir cierra el recorrido completo.
        self._completed_steps.add(self.index)
        self.next_step()

    def next_step(self):
        step = self.steps[self.index] if self.index < len(self.steps) else {}
        if callable(step.get("check")) and self.index not in self._completed_steps:
            self._poll_practice()
            if self.index not in self._completed_steps:
                return
        self._leave_practice_step()
        if self.index >= len(self.steps) - 1:
            self.finish()
        else:
            self.index += 1
            self._render_step()

    def previous_step(self):
        if self.index > 0:
            self._leave_practice_step()
            self.index -= 1
            self._render_step()

    def skip(self):
        self.close()

    def finish(self):
        settings = tutorial_settings()
        settings.setValue(f"tutorials/completed/{self.tour_id}", True)
        settings.sync()
        self.close()

    def eventFilter(self, watched, event):
        if watched is self.window or watched is self._target:
            if event.type() in (QEvent.Resize, QEvent.Move, QEvent.Show, QEvent.Hide):
                QTimer.singleShot(0, self._refresh_positions)
        return False

    def _refresh_positions(self):
        try:
            if not self.overlay.isVisible():
                return
            self.overlay.setGeometry(self.window.rect())
            self.overlay.set_target(self._target)
            self._position_bubble()
            self.overlay.raise_()
            self.bubble.raise_()
        except RuntimeError:
            self.close()

    def close(self):
        self._practice_timer.stop()
        self._leave_practice_step()
        try:
            self.window.removeEventFilter(self)
        except RuntimeError:
            pass
        if self._target is not None:
            try:
                self._target.removeEventFilter(self)
            except RuntimeError:
                pass
        try:
            self.overlay.hide()
            self.bubble.hide()
            self.overlay.deleteLater()
            self.bubble.deleteLater()
        except RuntimeError:
            pass
        try:
            if getattr(self.window, "_guided_tour_controller", None) is self:
                self.window._guided_tour_controller = None
        except RuntimeError:
            pass
        self.deleteLater()


def launch_guided_tour(window, tour_id, steps):
    """Inicia un recorrido y reemplaza cualquier recorrido previo de la ventana."""
    current = getattr(window, "_guided_tour_controller", None)
    if current is not None:
        try:
            current.close()
        except Exception:
            pass
    controller = GuidedTourController(window, tour_id, steps)
    window._guided_tour_controller = controller
    controller.start()
    return controller


class _ModuleTourOffer(QObject):
    """Ofrece el tutorial solamente cuando la ventana está realmente visible.

    Se conserva como hijo de la ventana hasta mostrar la invitación. Si el
    usuario cambia de módulo antes de que venza el temporizador, la invitación
    se posterga hasta el siguiente Show, en lugar de perderse.
    """

    def __init__(self, window, tour_id, title, description, start_callback, delay_ms):
        super().__init__(window)
        self.window = window
        self.tour_id = str(tour_id)
        self.title = title
        self.description = description
        self.start_callback = start_callback
        self.delay_ms = max(0, int(delay_ms))
        self._scheduled = False
        self._finished = False
        window.installEventFilter(self)
        # Si el módulo ya estaba visible al registrarse, también se ofrece.
        QTimer.singleShot(0, self._schedule_when_visible)

    def eventFilter(self, watched, event):
        if watched is self.window and event.type() == QEvent.Show:
            QTimer.singleShot(0, self._schedule_when_visible)
        return False

    def _schedule_when_visible(self):
        if self._finished or self._scheduled:
            return
        try:
            if not self.window.isVisible():
                return
        except RuntimeError:
            self._finish()
            return
        self._scheduled = True
        QTimer.singleShot(self.delay_ms, self._show_offer)

    def _show_offer(self):
        self._scheduled = False
        if self._finished:
            return
        try:
            if not self.window.isVisible():
                # El módulo se ocultó antes de mostrar la invitación.
                # Se volverá a intentar cuando se muestre de nuevo.
                return

            settings = tutorial_settings()
            if (
                settings.value(f"tutorials/presented/{self.tour_id}", False, type=bool)
                or settings.value(f"tutorials/completed/{self.tour_id}", False, type=bool)
            ):
                self._finish()
                return

            message = QMessageBox(self.window)
            message.setIcon(QMessageBox.Information)
            message.setWindowTitle("Recorrido guiado")
            message.setText(self.title)
            message.setInformativeText(self.description)
            start = message.addButton("Iniciar recorrido", QMessageBox.AcceptRole)
            message.addButton("Ahora no", QMessageBox.RejectRole)
            message.setDefaultButton(start)
            message.exec_()
            accepted = message.clickedButton() == start

            # Se registra SOLO después de haber presentado realmente el diálogo.
            # El marcador de v40 `tutorials/offered` pudo quedar registrado
            # incluso cuando el cuadro nunca apareció; por eso la clave nueva
            # es `tutorials/presented`, que también recupera instalaciones v40.
            settings.setValue(f"tutorials/presented/{self.tour_id}", True)
            settings.setValue(f"tutorials/offered/{self.tour_id}", True)
            settings.sync()
            self._finish()
            if accepted:
                self.start_callback()
        except RuntimeError:
            self._finish()

    def _finish(self):
        if self._finished:
            return
        self._finished = True
        try:
            self.window.removeEventFilter(self)
            if getattr(self.window, "_pending_tour_offer", None) is self:
                self.window._pending_tour_offer = None
        except RuntimeError:
            pass
        self.deleteLater()


def offer_tour_once(window, tour_id, title, description, start_callback, delay_ms=900):
    """Ofrece el tutorial una vez, al mostrarse el módulo.

    `presented` es el indicador fiable: no se adelanta en el constructor.
    Se ignora el antiguo flag `offered` de v40 porque podía haberse guardado
    antes de que existiera una ventana visible. Los tutoriales ya completados
    no vuelven a ofrecerse automáticamente.
    """
    settings = tutorial_settings()
    if (
        settings.value(f"tutorials/presented/{tour_id}", False, type=bool)
        or settings.value(f"tutorials/completed/{tour_id}", False, type=bool)
    ):
        return

    pending = getattr(window, "_pending_tour_offer", None)
    if pending is not None:
        return

    pending = _ModuleTourOffer(
        window, tour_id, title, description, start_callback, delay_ms
    )
    window._pending_tour_offer = pending
