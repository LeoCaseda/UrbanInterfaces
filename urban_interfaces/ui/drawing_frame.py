import os
import json
import math
from copy import deepcopy

from PyQt5.QtCore import QSettings, Qt, QUrl, QTimer, pyqtSignal
from PyQt5.QtGui import QDesktopServices, QIcon
from PyQt5.QtWidgets import (
    QAction,
    QActionGroup,
    QCheckBox,
    QComboBox,
    QDockWidget,
    QDoubleSpinBox,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QMenu,
    QPushButton,
    QSlider,
    QSpinBox,
    QStyleFactory,
    QToolBar,
    QUndoStack,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
    QScrollArea,
    QFrame,
    QSizePolicy,
    QToolButton,
    QHBoxLayout,
    QStackedWidget,
    QGraphicsView,
)

from .dialogs.custom_file_dialog import CustomFileSelector as QFileDialog
from .dialogs.factor_dialog import FactorDialog
from .guided_tour import launch_guided_tour, offer_tour_once
from ..core.graphics.drawing_view import DrawingView
from ..core.commands.edit_project_commands import (
    EditFactorDataCommand,
    ChangeSmoothingCommand,
)

from ..utils.paths import calculators_index_path, resource_path, projects_dir
from ..persistence.project_repository import ProjectRepository, ProjectRepositoryError
from ..application.project_session import ProjectSession
from ..application.services.rule_requirement_service import RuleRequirementService


class CollapsibleSection(QWidget):
    """
    Sección plegable compacta y alineada al resto de controles del panel.

    Encabezado:
        [ flecha + título                           ⓘ ]

    El header tiene altura fija para que el ícono de información quede
    alineado verticalmente con los otros íconos del panel.
    """
    def __init__(
        self,
        title: str,
        content: QWidget,
        expanded: bool = True,
        info_title: str | None = None,
        info_text: str | None = None,
        parent=None
    ):
        super().__init__(parent)

        self.content = content
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        # ------------------------------------------------------------
        # Header completo
        # ------------------------------------------------------------
        self.header = QWidget()
        self.header.setObjectName("SectionHeader")
        self.header.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.header.setFixedHeight(32)

        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(8, 0, 0, 0)
        header_layout.setSpacing(0)
        header_layout.setAlignment(Qt.AlignVCenter)

        # ------------------------------------------------------------
        # Botón desplegable
        # ------------------------------------------------------------
        self.toggle_button = QToolButton()
        self.toggle_button.setText(title)
        self.toggle_button.setCheckable(True)
        self.toggle_button.setChecked(expanded)
        self.toggle_button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.toggle_button.setArrowType(Qt.DownArrow if expanded else Qt.RightArrow)
        self.toggle_button.setObjectName("SectionToggle")
        self.toggle_button.setAutoRaise(True)
        self.toggle_button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.toggle_button.setFixedHeight(28)
        self.toggle_button.clicked.connect(self._on_toggled)

        header_layout.addWidget(self.toggle_button, 1, Qt.AlignVCenter)

        # ------------------------------------------------------------
        # Botón de información
        # ------------------------------------------------------------
        self.info_button = None

        if info_text:
            self.info_button = QToolButton()
            self.info_button.setText("ⓘ")
            self.info_button.setAutoRaise(True)
            self.info_button.setCursor(Qt.PointingHandCursor)
            self.info_button.setToolTip(info_text)
            self.info_button.setObjectName("InfoButton")
            self.info_button.setFixedSize(22, 30)

            self.info_button.clicked.connect(
                lambda: QMessageBox.information(
                    self,
                    info_title or title,
                    info_text
                )
            )

            header_layout.addWidget(self.info_button, 0, Qt.AlignRight | Qt.AlignVCenter)

        # ------------------------------------------------------------
        # Layout general
        # ------------------------------------------------------------
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self.header)
        layout.addWidget(self.content)

        self.content.setVisible(expanded)

    def _on_toggled(self, checked: bool):
        self.content.setVisible(bool(checked))
        self.toggle_button.setArrowType(
            Qt.DownArrow if checked else Qt.RightArrow
        )

    def setExpanded(self, expanded: bool):
        self.toggle_button.setChecked(bool(expanded))
        self._on_toggled(bool(expanded))

    def isExpanded(self) -> bool:
        return self.toggle_button.isChecked()


class Drawing_Frame(QMainWindow):

    closed = pyqtSignal()

    def __init__(self, rules=None, session=None, parent=None):
        super().__init__(parent)

        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setStyle(QStyleFactory.create("Fusion"))
        self.setObjectName("DrawingFrame")

        self.rules = deepcopy(rules) if isinstance(rules, dict) else {}
        self.project_repository = ProjectRepository()
        self.rule_requirement_service = RuleRequirementService()
        self.session = session if isinstance(session, ProjectSession) else None
        self.current_project_path = None
        # Snapshot lógico del último estado persistido/aceptado. Se utiliza
        # para detectar cambios reales al cerrar o reemplazar el proyecto.
        self._clean_project_snapshot = None

        # Factores disponibles según el archivo de reglas cargado.
        lista_factores = self.rules.get("factores", [])

        # Mapa de categorías con claves enteras.
        meta_raw = self.rules.get("metadata_categorias", {})
        mapa_categorias = {int(k): v for k, v in meta_raw.items()}

        self.view = DrawingView(
            parent=self,
            enable_drawing=True,
            current_factors=lista_factores,
            categories_map=mapa_categorias
        )

        # Referencia UI a la figura seleccionada.
        # Se usa para mostrar resumen y editar datos del factor.
        self._current_selected_shape = None

        self._tutorial_selection_serial = 0
        self._tutorial_zoom_serial = 0
        self.view.selectedShapeChanged.connect(self._on_selected_shape_changed)
        self.view.zoomChanged.connect(self._count_tutorial_zoom)
        self.view.copyBufferChanged.connect(self._update_copy_paste_actions)

        # Área central conmutable: edición 2D y visualización 3D OpenGL.
        # DrawingView sigue siendo siempre la fuente de verdad del proyecto.
        self.central_stack = QStackedWidget(self)
        self.central_stack.addWidget(self.view)
        self.stacked_view = None
        self.setCentralWidget(self.central_stack)

        self.undo_stack = QUndoStack(self)
        # Pila preparada para futuras acciones de deshacer/rehacer.
        if hasattr(self.view, "set_undo_stack"):
            self.view.set_undo_stack(self.undo_stack)

        # Estado persistente de ventana.
        self.settings = QSettings("ProyectoSimulacion", "DrawingApp")
        icon_path = resource_path("images", "logo_interfases.ico")
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        # Interfaz principal.
        self.create_options_menu()
        self.create_toolbars()
        self.create_docks()
        self.create_statusbar()
        self.create_input_box()

        # El valor mostrado en el panel es la fuente de verdad al iniciar una
        # figura nueva. DrawingView conserva su estado interno como fallback.
        try:
            self.view.set_edge_value_provider(self._get_current_edge_value_from_input)
        except Exception:
            pass

        # Herramienta inicial.
        self._apply_tool("Selección", source="init")

        self.setWindowTitle("Editor de Proyecto")
        self.resize(1200, 900)
        self._restore_window_state()

        # El plano base se carga únicamente por acción explícita del usuario.
        # Esto evita abrir un selector de archivos automáticamente al entrar al editor
        # y mantiene separadas las acciones "abrir editor" y "cargar plano base".
        self.statusBar().showMessage(
            "Editor listo. Use Opciones > Cargar plano base... para seleccionar una imagen de referencia.",
            7000
        )

        # Primero se marca el documento vacío como limpio; si existe un
        # proyecto activo, se recupera luego desde ProjectSession. La
        # restauración vuelve a establecer su propio snapshot limpio.
        self._capture_clean_project_snapshot()
        self._update_window_title()
        self._restore_active_project_on_startup()

        offer_tour_once(
            self,
            "drawing",
            "¿Querés conocer el editor de factores?",
            "Aprendé creando factores: cargar un plano, dibujar con Polilínea y Forma libre, "
            "seleccionar, mover, editar y guardar. Podés practicar con un ejemplo independiente.",
            self.start_guided_tour,
        )


    def _load_background_with_centering(self):
        """Carga un plano nuevo y asegura su encuadre tras terminar el dialogo.

        No afecta la apertura de proyectos guardados ni la posicion de sus
        factores; cambia solo la camara de QGraphicsView.
        """
        previous_item = getattr(self.view, "_background_item", None)
        self.view.load_background_image()
        current_item = getattr(self.view, "_background_item", None)
        # Si se cancelo el selector, no cambiar el zoom ni la posicion.
        if current_item is None or current_item is previous_item:
            return

        # Permitir que Qt actualice scrollbars/layout antes de centrar.
        QTimer.singleShot(0, self._center_recently_loaded_background)
        QTimer.singleShot(180, self._center_recently_loaded_background)

    def _center_recently_loaded_background(self):
        """Ajusta y centra el pixmap en coordenadas de escena (sin moverlo)."""
        if self.central_stack.currentWidget() is not self.view:
            return
        item = getattr(self.view, "_background_item", None)
        if item is None:
            return

        try:
            scene = self.view.scene
            if callable(scene):
                scene = scene()
            if item.scene() is not scene:
                return
            if self.view.viewport().width() < 50 or self.view.viewport().height() < 50:
                return

            old_anchor = self.view.transformationAnchor()
            old_resize_anchor = self.view.resizeAnchor()
            try:
                self.view.setTransformationAnchor(QGraphicsView.AnchorViewCenter)
                self.view.setResizeAnchor(QGraphicsView.AnchorViewCenter)
                # Cambiar el encuadre NO altera el item, su geometria ni su origen.
                self.view.resetTransform()
                scene.setSceneRect(item.sceneBoundingRect())
                self.view.fitInView(item, Qt.KeepAspectRatio)
                self.view.centerOn(item)
                if hasattr(self.view, "_pending_background_fit"):
                    self.view._pending_background_fit = False
                if hasattr(self.view, "zoomChanged") and hasattr(self.view, "get_zoom_percent"):
                    self.view.zoomChanged.emit(self.view.get_zoom_percent())
            finally:
                self.view.setTransformationAnchor(old_anchor)
                self.view.setResizeAnchor(old_resize_anchor)
        except RuntimeError:
            # La ventana podria haberse cerrado durante el ajuste diferido.
            return

    def _count_tutorial_zoom(self, _value):
        self._tutorial_zoom_serial += 1

    def _practice_shape_ids(self):
        return {
            int(shape.get_id()) for shape in self.view.shapes
            if hasattr(shape, "get_id") and shape.get_id() is not None
        }

    def _practice_shape_positions(self):
        result = {}
        for shape in self.view.shapes:
            try:
                pos = shape.pos()
                result[int(shape.get_id())] = (round(pos.x(), 3), round(pos.y(), 3))
            except (RuntimeError, ValueError, AttributeError):
                continue
        return result

    def _practice_shape_points(self):
        result = {}
        for shape in self.view.shapes:
            try:
                result[int(shape.get_id())] = tuple(
                    (round(p.x(), 3), round(p.y(), 3)) for p in shape.current_points()
                )
            except (RuntimeError, ValueError, AttributeError):
                continue
        return result

    def _practice_document_factors(self):
        try:
            return json.dumps(
                self.view.get_scene_data().get("factors", []),
                sort_keys=True, ensure_ascii=False
            )
        except Exception:
            return "[]"

    def _practice_edge_values(self):
        result = {}
        try:
            for item in self.view.get_scene_data().get("items", []):
                result[item.get("id")] = tuple(item.get("edge_values", []))
        except Exception:
            pass
        return result

    def _load_practice_example(self):
        """Abre una COPIA EN MEMORIA del ejemplo. Nunca escribe el original."""
        sample = resource_path("tutorial", "proyecto_practica.json")
        if not sample.is_file():
            self._show_styled_message_box("Tutorial", "No se encontró el proyecto didáctico.", QMessageBox.Warning)
            return False
        if self.current_project_path or self.view.shapes or getattr(self.view, "file_path", None):
            answer = QMessageBox.question(
                self, "Abrir práctica independiente",
                "Se reemplazará la escena que está abierta en esta ventana. "
                "El ejemplo se cargará como proyecto NUEVO y no se sobrescribirá ningún archivo. "
                "¿Querés continuar?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return False
        if not self._confirm_pending_changes():
            return False
        try:
            data = self.project_repository.load(sample)
            background = self.project_repository.resolve_background_path(sample, data)
            if background is None or not background.is_file():
                raise ProjectRepositoryError("No se encontró el plano del ejemplo Pedro Vittori.")
            self._set_view_mode("2d")
            # El ejemplo tiene sus propias nueve matrices: no heredar reglas ni plano.
            self._apply_rules_snapshot(data.get("rules", {}))
            self.view.reset_layer_visibility(sync=False)
            self.view.file_path = None
            self.view.load_scene_from_data(data, project_base_dir=str(sample.parent))
            self._restore_canvas_dimensions_from_project(data)
            # Al sustituir la escena, limpiar también la referencia del panel.
            # El objeto previo ya no pertenece al QGraphicsScene actual.
            self._on_selected_shape_changed(None)
            self.current_project_path = None  # nunca asociar la escena al original
            if self.session is not None:
                self.session.clear_project_state()
            self.undo_stack.clear()
            self._capture_clean_project_snapshot()
            self._update_window_title()
            self._apply_tool("Selección", source="internal")
            self.statusBar().showMessage(
                "Ejemplo Pedro Vittori (20 %) cargado. Usá Guardar como para conservar tu copia.",
                12000,
            )
            return True
        except Exception as exc:
            self._show_styled_message_box(
                "Error", f"No se pudo abrir el ejemplo: {exc}", QMessageBox.Critical
            )
            return False

    def start_guided_tour(self):
        """Permite practicar en una escena real o en una copia del ejemplo."""
        question = QMessageBox(self)
        question.setWindowTitle("Aprender a usar el editor")
        # UI-FIX-01: opciones completas, sin etiquetas recortadas.
        question.setMinimumWidth(620)
        question.setIcon(QMessageBox.Information)
        question.setText("¿Cómo querés realizar tu primera práctica?")
        question.setInformativeText(
            "Podés utilizar tu escena actual o abrir el caso Pedro Vittori, con plano y tres factores. "
            "Las actividades se validan cuando las realizás; podés saltar cada una."
        )
        own = question.addButton("Mi proyecto actual", QMessageBox.AcceptRole)
        demo = question.addButton("Proyecto de ejemplo", QMessageBox.ActionRole)
        cancel = question.addButton("Cancelar", QMessageBox.RejectRole)
        for boton in (own, demo, cancel):
            boton.setMinimumWidth(165)
            boton.setMinimumHeight(34)
        question.setDefaultButton(demo)
        question.exec_()
        selected = question.clickedButton()
        if selected is demo:
            if not self._load_practice_example():
                return
        elif selected is not own:
            return
        self._set_view_mode("2d")
        self._start_first_project_practice()

    def _start_first_project_practice(self):
        """Pasos validados con el estado verdadero de DrawingView, sin simulaciones."""
        view = self.view
        has_new_type = lambda ids, name: any(
            int(shape.get_id()) not in (ids or set()) and
            getattr(shape, "_shape_type", "") == name
            for shape in view.shapes if shape.get_id() is not None
        )
        steps = [
            {
                "title": "Tu primer proyecto en Interfases",
                "description": (
                    "En este recorrido vas a practicar sobre el lienzo real: cargar un plano, "
                    "dibujar factores, seleccionarlos, moverlos y editar sus propiedades. "
                    "El ejemplo representa el corredor Pedro Vittori entre Domingo Silva y Pedro Ferré: "
                    "Uso1 (uso del suelo), Simbol1 (simbolismo) y Flujo1 (flujo vehicular). "
                    "Podés editar tu copia sin alterar el recurso original."
                ),
                "target": self.view,
                "instruction": "Pulsá Siguiente para comenzar. Cada ejercicio también se puede saltar.",
            },
            {
                "title": "1. Cargar un plano base",
                "description": (
                    "Abrí Opciones → Cargar plano base... y seleccioná una imagen PNG o JPG. "
                    "El plano se usa como referencia, no como un factor. "
                    "El caso Pedro Vittori ya incluye su plano original. Para conservar la "
                    "correspondencia con las figuras, continuá sin reemplazarlo."
                ),
                "target": self.menuBar(),
                "instruction": "Cargá la imagen; cuando esté visible se habilitará Siguiente.",
                "capture": lambda: getattr(view, "file_path", None),
                "check": lambda old: bool(getattr(view, "file_path", None)),
            },
            {
                "title": "2. Navegar por el plano",
                "description": (
                    "Probá la rueda o el control Zoom +. Para desplazarte, seleccioná Mano/Pan (H) "
                    "y arrastrá sobre el lienzo. Después regresá a Selección (V)."
                ),
                "target": self.tb_zoom,
                "instruction": "Cambiá el zoom una vez para completar este ejercicio.",
                "capture": lambda: self._tutorial_zoom_serial,
                "check": lambda old: self._tutorial_zoom_serial > (old or 0),
            },
            {
                "title": "3. Dibujar un factor con polilínea",
                "description": (
                    "Seleccioná Polilínea (P), marcá al menos tres puntos con el clic izquierdo "
                    "y presioná Enter. Cuando se abra la ficha del factor, completá los datos "
                    "y pulsá Guardar. Si cancelás la ficha, la figura no se crea."
                ),
                "target": view,
                "instruction": "Creá y guardá una nueva polilínea para habilitar Siguiente.",
                "capture": self._practice_shape_ids,
                "check": lambda old: has_new_type(old, "Polyline"),
            },
            {
                "title": "4. Dibujar a mano alzada",
                "description": (
                    "Seleccioná Forma libre (F). Mantené presionado el clic izquierdo "
                    "y trazá un contorno cerrado. Al soltar se abre el formulario: "
                    "completalo y guardá el segundo factor."
                ),
                "target": view,
                "instruction": "Creá y guardá un nuevo factor de forma libre.",
                "capture": self._practice_shape_ids,
                "check": lambda old: has_new_type(old, "Freehand"),
            },
            {
                "title": "5. Seleccionar un factor",
                "description": (
                    "Activá Selección (V) y hacé clic en una figura. Sus nodos se "
                    "mostrarán en el lienzo y los datos aparecerán en el panel Propiedades. "
                    "En zonas superpuestas podés elegir entre los factores coincidentes."
                ),
                "target": view,
                "instruction": "Seleccioná un factor mediante un clic en el lienzo.",
                "capture": lambda: self._tutorial_selection_serial,
                "check": lambda old: (
                    self._tutorial_selection_serial > (old or 0)
                    and self._current_selected_shape is not None
                ),
            },
            {
                "title": "6. Mover una figura",
                "description": (
                    "En modo Selección, arrastrá un factor desde su interior. "
                    "No hace falta tocar un vértice: se traslada la figura completa "
                    "y sus propiedades se conservan. Podés deshacer con Ctrl+Z."
                ),
                "target": view,
                "instruction": "Mové una figura y soltá el clic para confirmar el desplazamiento.",
                "capture": self._practice_shape_positions,
                "check": lambda old: any(
                    fid in (old or {}) and pos != old[fid]
                    for fid, pos in self._practice_shape_positions().items()
                ),
            },
            {
                "title": "7. Editar la geometría",
                "description": (
                    "Seleccioná un factor y arrastrá uno de sus nodos para cambiar "
                    "el contorno sin mover toda la figura. La posición de los vértices "
                    "define dónde se generan las interfases con otros factores."
                ),
                "target": view,
                "instruction": "Mové al menos un vértice de un factor existente.",
                "capture": self._practice_shape_points,
                "check": lambda old: any(
                    fid in (old or {}) and points != old[fid]
                    for fid, points in self._practice_shape_points().items()
                ),
            },
            {
                "title": "8. Editar las propiedades",
                "description": (
                    "Seleccioná un factor, abrí Editar datos del factor en el panel "
                    "de Propiedades, cambiá por ejemplo su nombre o un indicador "
                    "y guardá. El NIA se calcula a partir de las cinco propiedades."
                ),
                "target": self.props_dock,
                "instruction": "Guardá un cambio en los datos de un factor para continuar.",
                "capture": self._practice_document_factors,
                "check": lambda old: self._practice_document_factors() != old,
            },
            {
                "title": "9. Aplicar un valor de borde",
                "description": (
                    "En modo Selección elegí un factor, ingresá un valor distinto "
                    "de cero en Valor numérico borde y pulsá Aplicar a figura seleccionada. "
                    "Positivo: rojo; negativo: azul; cero: cian."
                ),
                "target": self.text_dock,
                "instruction": "Aplicá un nuevo valor de borde a una figura.",
                "capture": self._practice_edge_values,
                "check": lambda old: self._practice_edge_values() != old,
            },
            {
                "title": "10. Organizar los factores en capas",
                "description": (
                    "Las capas se crean según el componente. Usá Capas para ocultar "
                    "temporalmente algún componente y volverlo a mostrar. "
                    "Ocultar no borra las figuras ni cambia sus propiedades."
                ),
                "target": self.layers_button,
                "instruction": "Probá los controles de visibilidad de capas y continuá.",
            },
            {
                "title": "11. Inspeccionar la vista 3D",
                "description": (
                    "Usá el botón 3D para recorrer los factores apilados. "
                    "Con touchpad: arrastrar para Pan, Shift + arrastrar para orbitar "
                    "y dos dedos para zoom. El 3D es de solo lectura."
                ),
                "target": self.tb_view_mode,
                "instruction": "Entrá en 3D para completar este paso. Luego podés regresar a 2D.",
                "check": lambda _: self.central_stack.currentWidget() is not self.view,
            },
            {
                "title": "12. Guardar el proyecto",
                "description": (
                    "Volvé a 2D y guardá con Ctrl+S u Opciones → Guardar. "
                    "Si estás trabajando con el ejemplo, elegí un nombre nuevo: "
                    "nunca se sobrescribirá el proyecto de demostración."
                ),
                "target": self.menuBar(),
                "instruction": "Guardá el proyecto para finalizar, o saltá el ejercicio.",
                "check": lambda _: bool(self.current_project_path) and not self._has_unsaved_changes(),
            },
        ]
        launch_guided_tour(self, "drawing_practice_v45", steps)


    def create_options_menu(self):
        menubar = self.menuBar()

        # Edición: Undo/Redo respaldados por QUndoStack.
        edit_menu = menubar.addMenu("Editar")
        self.act_undo = self.undo_stack.createUndoAction(self, "Deshacer")
        self.act_redo = self.undo_stack.createRedoAction(self, "Rehacer")
        self.act_undo.setShortcut("Ctrl+Z")
        self.act_redo.setShortcut("Ctrl+Y")
        edit_menu.addAction(self.act_undo)
        edit_menu.addAction(self.act_redo)

        edit_menu.addSeparator()

        self.act_copy_factor = edit_menu.addAction("Copiar factor")
        self.act_copy_factor.setShortcut("Ctrl+C")
        self.act_copy_factor.setToolTip("Copiar la figura seleccionada y sus datos de factor.")
        self.act_copy_factor.triggered.connect(self._copy_selected_factor)

        paste_menu = edit_menu.addMenu("Pegar factor")

        self.act_paste_same = paste_menu.addAction("En el mismo lugar")
        self.act_paste_same.setShortcut("Ctrl+V")
        self.act_paste_same.setToolTip(
            "Crear una copia exactamente superpuesta al factor original."
        )
        self.act_paste_same.triggered.connect(self._paste_factor_same_place)

        self.act_paste_point = paste_menu.addAction("En un punto...")
        self.act_paste_point.setShortcut("Ctrl+Shift+V")
        self.act_paste_point.setToolTip(
            "Elegir con un clic el punto donde se ubicará el centro de la copia."
        )
        self.act_paste_point.triggered.connect(self._paste_factor_at_point)

        # Hasta copiar un factor no hay nada que pegar.
        self.act_copy_factor.setEnabled(False)
        self.act_paste_same.setEnabled(False)
        self.act_paste_point.setEnabled(False)

        view_menu = menubar.addMenu("Ver")
        self.act_view_2d_menu = view_menu.addAction("Vista 2D")
        self.act_view_2d_menu.setShortcut("Ctrl+Alt+2")
        self.act_view_2d_menu.triggered.connect(lambda: self._set_view_mode("2d"))

        self.act_stacked_view = view_menu.addAction("Vista 3D")
        self.act_stacked_view.setShortcut("Ctrl+Alt+3")
        self.act_stacked_view.setToolTip(
            "Visualizar los factores en tres dimensiones. La vista 3D es de solo lectura."
        )
        self.act_stacked_view.setStatusTip("Alternar entre el editor 2D y la vista 3D.")
        self.act_stacked_view.triggered.connect(lambda: self._set_view_mode("stacked"))

        menu = menubar.addMenu("Opciones")

        act_show_props = menu.addAction("Mostrar Propiedades")
        act_show_props.triggered.connect(self._show_properties_dock)

        act_show_layers = menu.addAction("Administrar capas")
        act_show_layers.triggered.connect(self._show_layers_dock)

        act_show_edge_value = menu.addAction("Mostrar Valor numérico borde")
        act_show_edge_value.triggered.connect(self._show_edge_value_dock)

        menu.addSeparator()

        act_open_bg = menu.addAction("Cargar plano base...")
        act_open_bg.triggered.connect(self._load_background_with_centering)

        menu.addSeparator()

        self.act_new_project = menu.addAction("Nuevo proyecto...")
        self.act_new_project.setShortcut("Ctrl+N")
        self.act_new_project.setToolTip("Iniciar un proyecto vacío sin modificar el proyecto guardado.")
        self.act_new_project.triggered.connect(self._new_project)

        self.act_save_project = menu.addAction("Guardar")
        self.act_save_project.setShortcut("Ctrl+S")
        self.act_save_project.triggered.connect(self._save_current_project)

        self.act_save_project_as = menu.addAction("Guardar como...")
        self.act_save_project_as.setShortcut("Ctrl+Shift+S")
        self.act_save_project_as.triggered.connect(self._save_project_as_dialog)

        act_open = menu.addAction("Abrir proyecto...")
        act_open.setShortcut("Ctrl+O")
        act_open.triggered.connect(self._open_project_dialog)

        # Herramienta auxiliar global: las calculadoras se mantienen abiertas
        # en paralelo mientras el especialista dibuja y carga datos de factores.
        self.act_calculators = menubar.addAction("Calculadoras")
        self.act_calculators.setShortcut("Ctrl+K")
        self.act_calculators.setToolTip(
            "Abrir las calculadoras del Modelo de Interfases para estimar propiedades."
        )
        self.act_calculators.setStatusTip(
            "Abrir las calculadoras del Modelo de Interfases en el navegador predeterminado."
        )
        self.act_calculators.triggered.connect(self._open_calculators)

        help_menu = menubar.addMenu("Ayuda")
        self.act_guided_tour = help_menu.addAction("Recorrido guiado del editor")
        self.act_guided_tour.setToolTip("Practicar paso a paso: plano, dibujo, selección, movimiento y edición.")
        self.act_guided_tour.triggered.connect(self.start_guided_tour)

    def _ensure_stacked_view(self):
        """Crea perezosamente el viewport OpenGL para no exigir la dependencia al abrir el editor."""
        if self.stacked_view is not None:
            return self.stacked_view

        try:
            from .stacked_view_widget import StackedViewWidget
            self.stacked_view = StackedViewWidget(self.view, parent=self.central_stack)
            self.central_stack.addWidget(self.stacked_view)
            self._sync_stacked_toolbar_to_view()
            return self.stacked_view
        except Exception as e:
            print(f"[stacked view] Error: {e}")
            self._show_styled_message_box(
                "Vista 3D",
                "No se pudo inicializar la vista 3D OpenGL.\n\n"
                f"{e}\n\n"
                "Si faltan dependencias, instale en el entorno virtual:\n"
                "pip install pyqtgraph PyOpenGL",
                QMessageBox.Critical,
            )
            return None

    def _set_view_mode(self, mode: str):
        """Alterna el viewport central entre el editor 2D y la visualización 3D OpenGL."""
        mode = str(mode or "2d").strip().lower()

        if mode == "stacked":
            stacked = self._ensure_stacked_view()
            if stacked is None:
                self._set_view_mode("2d")
                return

            # Primero hacemos visible el QOpenGLWidget. De esta forma Qt deja
            # preparado su contexto antes de reconstruir mallas/shaders. El
            # refresco se difiere un ciclo del event loop para evitar inicializar
            # recursos OpenGL mientras el widget todavía está oculto.
            self.central_stack.setCurrentWidget(stacked)

            def _refresh_visible_stacked():
                try:
                    if self.central_stack.currentWidget() is stacked:
                        stacked.refresh_from_model(preserve_camera=True)
                except Exception as e:
                    print(f"[stacked view] No se pudo refrescar: {e}")

            QTimer.singleShot(0, _refresh_visible_stacked)

            if hasattr(self, "tb_stacked"):
                self.tb_stacked.setVisible(True)

            # Herramientas de edición/zoom 2D no deben actuar sobre el viewport 3D.
            for tb_name in ("tb_tools", "tb_zoom"):
                tb = getattr(self, tb_name, None)
                if tb is not None:
                    tb.setVisible(False)

            for action_name in ("act_select", "act_poly", "act_free", "act_brush", "act_hand",
                                "act_zoom_in", "act_zoom_out", "act_zoom_fit"):
                action = getattr(self, action_name, None)
                if action is not None:
                    action.setEnabled(False)
            for action_name in ("act_stack_zoom_in", "act_stack_zoom_out", "act_stack_fit"):
                action = getattr(self, action_name, None)
                if action is not None:
                    action.setEnabled(True)

            if hasattr(self, "act_view_3d"):
                self.act_view_3d.setChecked(True)
            self.statusBar().showMessage(
                "Vista 3D: rueda/dos dedos = zoom · botón central = desplazar · Shift + central o Shift + izquierdo = orbitar",
                6000,
            )
            return

        self.central_stack.setCurrentWidget(self.view)
        if hasattr(self, "tb_stacked"):
            self.tb_stacked.setVisible(False)
        for tb_name in ("tb_tools", "tb_zoom"):
            tb = getattr(self, tb_name, None)
            if tb is not None:
                tb.setVisible(True)
        for action_name in ("act_select", "act_poly", "act_free", "act_brush", "act_hand",
                            "act_zoom_in", "act_zoom_out", "act_zoom_fit"):
            action = getattr(self, action_name, None)
            if action is not None:
                action.setEnabled(True)
        for action_name in ("act_stack_zoom_in", "act_stack_zoom_out", "act_stack_fit"):
            action = getattr(self, action_name, None)
            if action is not None:
                action.setEnabled(False)
        if hasattr(self, "act_view_2d"):
            self.act_view_2d.setChecked(True)
        self.view.setFocus()

    def _sync_stacked_toolbar_to_view(self):
        """Aplica a la vista recién creada el estado actual de la toolbar 3D."""
        view = getattr(self, "stacked_view", None)
        if view is None:
            return
        try:
            if hasattr(self, "stack_group_combo"):
                view.setGroupingMode(self.stack_group_combo.currentData() or "component")
            if hasattr(self, "stack_projection_combo"):
                view.setProjectionMode(self.stack_projection_combo.currentData() or "ortho")
            if hasattr(self, "stack_sep_slider"):
                view.setSeparationPercent(self.stack_sep_slider.value())
            if hasattr(self, "stack_labels_check"):
                view.setShowLabels(self.stack_labels_check.isChecked())
            if hasattr(self, "stack_grid_check"):
                view.setShowGrid(self.stack_grid_check.isChecked())
            if hasattr(self, "stack_hidden_check"):
                view.setIncludeHidden(self.stack_hidden_check.isChecked())
        except Exception as e:
            print(f"[stacked view] No se pudo sincronizar toolbar: {e}")

    def _stacked_call(self, method_name: str, *args):
        view = self._ensure_stacked_view()
        if view is None:
            return
        try:
            getattr(view, method_name)(*args)
        except Exception as e:
            print(f"[stacked view] {method_name}: {e}")

    # ------------------------------------------------------------------
    # Copiar / pegar factores
    # ------------------------------------------------------------------
    def _update_copy_paste_actions(self):
        """Sincroniza el estado habilitado de las acciones de copiar/pegar."""
        has_selection = getattr(self, "_current_selected_shape", None) is not None

        try:
            has_buffer = bool(self.view.has_factor_copy_buffer())
        except Exception:
            has_buffer = False

        if hasattr(self, "act_copy_factor"):
            self.act_copy_factor.setEnabled(has_selection)
        if hasattr(self, "act_paste_same"):
            self.act_paste_same.setEnabled(has_buffer)
        if hasattr(self, "act_paste_point"):
            self.act_paste_point.setEnabled(has_buffer)

    def _copy_selected_factor(self):
        """Copia el factor seleccionado al portapapeles interno del editor."""
        try:
            info = self.view.copy_selected_factor()
        except Exception as e:
            print(f"[copy factor] Error: {e}")
            info = None

        if not info:
            self._show_styled_message_box(
                "Copiar factor",
                "Seleccione primero un factor válido para copiarlo.",
                QMessageBox.Warning,
            )
            self._update_copy_paste_actions()
            return

        self._update_copy_paste_actions()

        nombre = str(info.get("name", "") or "").strip()
        fid = info.get("source_id", "")
        detail = f"ID {fid}"
        if nombre:
            detail += f" · {nombre}"

        try:
            self.statusBar().showMessage(
                f"Factor copiado: {detail}. Use Ctrl+V o Editar > Pegar factor.",
                4500,
            )
        except Exception:
            pass

    def _prepare_selection_tool_for_paste(self):
        """Evita que el pegado compita con Polilínea, Freehand, Pincel o Pan."""
        try:
            self._apply_tool("Selección", source="internal")
        except Exception:
            try:
                self.view.set_pan_mode(False)
                self.view.set_segment_paint_mode(False)
                self.view.set_draw_mode("Select")
            except Exception:
                pass

    def _paste_factor_same_place(self):
        """Pega una copia exactamente en la posición del factor copiado."""
        if not self.view.has_factor_copy_buffer():
            self._show_styled_message_box(
                "Pegar factor",
                "Primero copie un factor con Ctrl+C.",
                QMessageBox.Warning,
            )
            return

        self._prepare_selection_tool_for_paste()

        try:
            pasted = self.view.paste_copied_factor(target_scene_pos=None)
        except Exception as e:
            print(f"[paste factor] Error: {e}")
            pasted = None

        if pasted is not None:
            try:
                self.statusBar().showMessage(
                    "Factor pegado en el mismo lugar. Se creó un nuevo ID.",
                    3500,
                )
            except Exception:
                pass

        self._update_copy_paste_actions()

    def _paste_factor_at_point(self):
        """Activa el modo de un clic para ubicar la copia en otro punto."""
        if not self.view.has_factor_copy_buffer():
            self._show_styled_message_box(
                "Pegar factor",
                "Primero copie un factor con Ctrl+C.",
                QMessageBox.Warning,
            )
            return

        self._prepare_selection_tool_for_paste()

        try:
            ok = self.view.begin_paste_at_point()
        except Exception as e:
            print(f"[paste factor point] Error: {e}")
            ok = False

        if not ok:
            return

        try:
            self.statusBar().showMessage(
                "Pegar en un punto: haga clic donde desea ubicar el centro de la copia. Esc o clic derecho cancela.",
            )
        except Exception:
            pass

    def _open_calculators(self):
        """
        Abre el menú local de calculadoras del Modelo de Interfases.

        Se usa el navegador predeterminado para conservar los HTML/JavaScript
        originales y permitir que la herramienta permanezca abierta en paralelo
        con DrawingFrame, sin sumar QtWebEngine a la distribución de Nuitka.
        """
        index_path = calculators_index_path()

        if not index_path.exists():
            self._show_styled_message_box(
                "Calculadoras no disponibles",
                "No se encontró el menú de calculadoras dentro de los recursos "
                "de la aplicación.",
                QMessageBox.Warning
            )
            return

        opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(index_path)))

        if not opened:
            self._show_styled_message_box(
                "No se pudieron abrir las calculadoras",
                "No fue posible abrir el navegador predeterminado del sistema.",
                QMessageBox.Warning
            )
            return

        try:
            self.statusBar().showMessage(
                "Calculadoras abiertas en el navegador predeterminado.",
                3500
            )
        except Exception:
            pass


    def create_input_box(self):
        """Crea el panel lateral para definir y aplicar valores de borde."""
        self.text_dock = QDockWidget("Valor numérico borde", self)
        self.text_dock.setFeatures(
            QDockWidget.DockWidgetMovable |
            QDockWidget.DockWidgetFloatable |
            QDockWidget.DockWidgetClosable
        )
        self.text_dock.setAllowedAreas(
            Qt.LeftDockWidgetArea |
            Qt.RightDockWidgetArea |
            Qt.BottomDockWidgetArea
        )
        self.text_dock.setObjectName("DockValorBorde")

        container = QWidget()
        container.setObjectName("DockContainer")
        
        layout = QVBoxLayout(container)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(5)

        self.input_value = QLineEdit()
        self.input_value.setPlaceholderText("Ingrese un número")
        self.input_value.setFixedWidth(120)
        self.input_value.textChanged.connect(self.save_value)

        self.lbl_edge_preview = QLabel("Próximo tramo: cian | valor: 0")
        self.lbl_edge_preview.setWordWrap(True)

        self.btn_apply_edge_to_shape = QPushButton("Aplicar a figura seleccionada")
        self.btn_apply_edge_to_shape.setObjectName("Ghost")
        self.btn_apply_edge_to_shape.clicked.connect(
            self._apply_edge_value_to_selected_shape
        )

        self.lbl_segment_paint_hint = QLabel(
            "Pincel: clic o arrastre sobre segmentos base para aplicar el valor actual."
        )
        self.lbl_segment_paint_hint.setWordWrap(True)
        self.lbl_segment_paint_hint.setObjectName("Subtitle")
        self.lbl_segment_paint_hint.setVisible(False)

        layout.addWidget(self.input_value, alignment=Qt.AlignTop)
        layout.addWidget(self.lbl_edge_preview)
        layout.addWidget(self.btn_apply_edge_to_shape)
        layout.addWidget(self.lbl_segment_paint_hint)

        self.text_dock.setWidget(container)
        self.addDockWidget(Qt.RightDockWidgetArea, self.text_dock)

        container.setMaximumHeight(150)
        self.text_dock.setMinimumHeight(120)
        self.text_dock.setMaximumHeight(170)

        try:
            self.resizeDocks([self.text_dock], [145], Qt.Vertical)
        except Exception:
            pass

        # Valor inicial coherente con el color por defecto: cian -> borde 0.
        self.input_value.setText("0")

    def save_value(self):
        text = self.input_value.text().strip()

        if not text:
            return

        try:
            valor_numerico = float(text)

            self.view.set_edge_value(valor_numerico)
            self._update_edge_preview(valor_numerico)

            # Sincronizar combo Color con el valor numérico.
            if hasattr(self, "cmb_color"):
                self.cmb_color.blockSignals(True)
                self.cmb_color.setCurrentText(
                    "Rojo" if valor_numerico > 0 else ("Azul" if valor_numerico < 0 else "Cian")
                )
                self.cmb_color.blockSignals(False)

            if hasattr(self, "act_brush") and self.act_brush.isChecked():
                self.view.set_edge_value(valor_numerico)

        except ValueError:
            if hasattr(self, "lbl_edge_preview"):
                self.lbl_edge_preview.setText("Valor inválido")

    # ------------------------------------------------------------------
    # Toolbars y navegación
    # ------------------------------------------------------------------
    def create_toolbars(self):
        # ------------------------------------------------------------
        # Selector de viewport central (estilo CAD)
        # ------------------------------------------------------------
        self.tb_view_mode = QToolBar("Vista", self)
        self.tb_view_mode.setMovable(True)
        self.tb_view_mode.setObjectName("ToolbarVista")
        self.addToolBar(Qt.TopToolBarArea, self.tb_view_mode)

        self.view_mode_group = QActionGroup(self)
        self.view_mode_group.setExclusive(True)
        self.act_view_2d = QAction("2D", self, checkable=True)
        self.act_view_3d = QAction("3D", self, checkable=True)
        self.act_view_3d.setToolTip(
            "Mostrar los factores en 3D. En notebooks: Shift + arrastrar con clic izquierdo para orbitar."
        )
        self.act_view_3d.setStatusTip("Alternar entre el editor 2D y la vista 3D.")
        self.view_mode_group.addAction(self.act_view_2d)
        self.view_mode_group.addAction(self.act_view_3d)
        self.tb_view_mode.addAction(self.act_view_2d)
        self.tb_view_mode.addAction(self.act_view_3d)
        self.act_view_2d.setChecked(True)
        self.act_view_2d.triggered.connect(lambda checked: checked and self._set_view_mode("2d"))
        self.act_view_3d.triggered.connect(lambda checked: checked and self._set_view_mode("stacked"))

        # ------------------------------------------------------------
        # Toolbar propia del viewport 3D OpenGL
        # ------------------------------------------------------------
        self.tb_stacked = QToolBar("Herramientas de vista 3D", self)
        self.tb_stacked.setMovable(True)
        self.tb_stacked.setObjectName("ToolbarVistaApilada")
        self.addToolBar(Qt.TopToolBarArea, self.tb_stacked)

        self.tb_stacked.addWidget(QLabel("Organizar por:"))
        self.stack_group_combo = QComboBox()
        self.stack_group_combo.addItem("Componente", "component")
        self.stack_group_combo.addItem("Factor", "factor")
        self.stack_group_combo.currentIndexChanged.connect(
            lambda: self._stacked_call("setGroupingMode", self.stack_group_combo.currentData())
        )
        self.tb_stacked.addWidget(self.stack_group_combo)

        self.tb_stacked.addWidget(QLabel("Proyección:"))
        self.stack_projection_combo = QComboBox()
        self.stack_projection_combo.addItem("Ortográfica", "ortho")
        self.stack_projection_combo.addItem("Perspectiva", "persp")
        self.stack_projection_combo.currentIndexChanged.connect(
            lambda: self._stacked_call("setProjectionMode", self.stack_projection_combo.currentData())
        )
        self.tb_stacked.addWidget(self.stack_projection_combo)

        act_iso = self.tb_stacked.addAction("Iso")
        act_top = self.tb_stacked.addAction("Superior")
        act_front = self.tb_stacked.addAction("Frontal")
        act_iso.triggered.connect(lambda: self._stacked_call("set_isometric"))
        act_top.triggered.connect(lambda: self._stacked_call("set_top"))
        act_front.triggered.connect(lambda: self._stacked_call("set_front"))

        self.tb_stacked.addSeparator()
        self.act_stack_zoom_in = self.tb_stacked.addAction("Zoom +")
        self.act_stack_zoom_out = self.tb_stacked.addAction("Zoom -")
        self.act_stack_fit = self.tb_stacked.addAction("Encuadrar")
        self.act_stack_refresh = self.tb_stacked.addAction("Actualizar")
        self.act_stack_zoom_in.triggered.connect(lambda: self._stacked_call("zoom_in"))
        self.act_stack_zoom_out.triggered.connect(lambda: self._stacked_call("zoom_out"))
        self.act_stack_fit.triggered.connect(lambda: self._stacked_call("fit_all"))
        self.act_stack_refresh.triggered.connect(lambda: self._stacked_call("refresh_from_model", True))
        self.act_stack_zoom_in.setShortcut("Ctrl++")
        self.act_stack_zoom_out.setShortcut("Ctrl+-")
        self.act_stack_fit.setShortcut("Ctrl+0")
        self.act_stack_zoom_in.setEnabled(False)
        self.act_stack_zoom_out.setEnabled(False)
        self.act_stack_fit.setEnabled(False)

        self.tb_stacked.addSeparator()
        self.tb_stacked.addWidget(QLabel("Separación vertical:"))
        self.stack_sep_slider = QSlider(Qt.Horizontal)
        self.stack_sep_slider.setRange(0, 100)
        self.stack_sep_slider.setValue(35)
        self.stack_sep_slider.setFixedWidth(120)
        self.stack_sep_slider.setToolTip("Ajustar la separación vertical entre los niveles representados.")
        self.stack_sep_slider.valueChanged.connect(
            lambda value: self._stacked_call("setSeparationPercent", value)
        )
        self.tb_stacked.addWidget(self.stack_sep_slider)

        self.stack_labels_check = QCheckBox("Etiquetas")
        self.stack_labels_check.setChecked(True)
        self.stack_labels_check.toggled.connect(
            lambda checked: self._stacked_call("setShowLabels", checked)
        )
        self.tb_stacked.addWidget(self.stack_labels_check)

        self.stack_grid_check = QCheckBox("Grilla")
        self.stack_grid_check.setChecked(True)
        self.stack_grid_check.toggled.connect(
            lambda checked: self._stacked_call("setShowGrid", checked)
        )
        self.tb_stacked.addWidget(self.stack_grid_check)

        self.stack_hidden_check = QCheckBox("Capas ocultas")
        self.stack_hidden_check.setChecked(False)
        self.stack_hidden_check.toggled.connect(
            lambda checked: self._stacked_call("setIncludeHidden", checked)
        )
        self.tb_stacked.addWidget(self.stack_hidden_check)
        self.tb_stacked.setVisible(False)

        # Tools toolbar
        self.tb_tools = QToolBar("Herramientas", self)
        self.tb_tools.setMovable(True)
        self.tb_tools.setObjectName("ToolbarHerramientas")
        self.addToolBar(Qt.TopToolBarArea, self.tb_tools)
        tb_tools = self.tb_tools

        self.tools_group = QActionGroup(self)
        self.tools_group.setExclusive(True)

        self.act_select = QAction(QIcon(), "Selección (V)", self, checkable=True)
        self.act_poly   = QAction(QIcon(), "Polilínea (P)", self, checkable=True)
        self.act_free   = QAction(QIcon(), "Forma libre (F)", self, checkable=True)
        self.act_brush  = QAction(QIcon(), "Pincel borde (B)", self, checkable=True)
        self.act_hand   = QAction(QIcon(), "Mano/Pan (H)", self, checkable=True)

        for a in (
            self.act_select,
            self.act_poly,
            self.act_free,
            self.act_brush,
            self.act_hand,
        ):
            self.tools_group.addAction(a)
            tb_tools.addAction(a)

        self.act_select.setChecked(True)

        for action, name in (
            (self.act_select, "Selección"),
            (self.act_poly,   "Polilínea"),
            (self.act_free,   "Forma libre"),
            (self.act_brush,  "Pincel borde"),
            (self.act_hand,   "Mano/Pan"),
        ):
            action.triggered.connect(
                lambda checked, n=name: checked and self._apply_tool(n, source="toolbar")
            )

        # Zoom toolbar
        self.tb_zoom = QToolBar("Zoom", self)
        self.tb_zoom.setMovable(True)
        self.tb_zoom.setObjectName("ToolbarZoom")
        self.addToolBar(Qt.TopToolBarArea, self.tb_zoom)
        tb_zoom = self.tb_zoom

        self.act_zoom_in   = QAction("Zoom +", self)
        self.act_zoom_out  = QAction("Zoom -", self)
        self.act_zoom_fit  = QAction("100%", self)

        tb_zoom.addAction(self.act_zoom_out)
        tb_zoom.addAction(self.act_zoom_in)
        tb_zoom.addAction(self.act_zoom_fit)

        # Conexiones de Zoom (usando las señales/slots de DrawingView si existen, o lambdas seguros)
        self.act_zoom_in.triggered.connect(lambda: self._safe_view_zoom("zoom_in_at_cursor"))
        self.act_zoom_out.triggered.connect(lambda: self._safe_view_zoom("zoom_out_at_cursor"))
        self.act_zoom_fit.triggered.connect(lambda: self._safe_view_zoom("zoom_to_percent_at", 100))

        # Edit toolbar
        self.tb_edit = QToolBar("Edición", self)
        self.tb_edit.setMovable(True)
        self.tb_edit.setObjectName("ToolbarEdicion")
        self.addToolBar(Qt.TopToolBarArea, self.tb_edit)
        tb_edit = self.tb_edit

        if hasattr(self, "act_undo") and hasattr(self, "act_redo"):
            tb_edit.addAction(self.act_undo)
            tb_edit.addAction(self.act_redo)

        # Capas: control compacto inspirado en CAD. La lógica de capas sigue
        # viviendo en DrawingView; aquí solo cambiamos su presentación.
        self._create_layers_toolbar()

        # Shortcuts
        self.act_select.setShortcut("V")
        self.act_poly.setShortcut("P")
        self.act_free.setShortcut("F")
        self.act_brush.setShortcut("B")
        self.act_hand.setShortcut("H")
        self.act_zoom_in.setShortcut("Ctrl++")
        self.act_zoom_out.setShortcut("Ctrl+-")
        self.act_zoom_fit.setShortcut("Ctrl+1")

    def _safe_view_zoom(self, method_name, *args):
        """Helper para llamar métodos de zoom y actualizar etiqueta de forma segura."""
        if hasattr(self.view, method_name):
            getattr(self.view, method_name)(*args)
            if hasattr(self.view, "get_zoom_percent"):
                self._update_zoom_label(self.view.get_zoom_percent())

    # ------------------------------------------------------------------
    # Panel de propiedades
    # ------------------------------------------------------------------
    def create_docks(self):
        self.props_dock = QDockWidget("Propiedades", self)
        self.props_dock.setObjectName("DockPropiedades")
        self.props_dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)

        # Contenedor principal del dock
        container = QWidget()
        container.setObjectName("DockContainer")
        self.dock_layout = QVBoxLayout(container)
        self.dock_layout.setContentsMargins(10, 10, 10, 10)
        self.dock_layout.setSpacing(15)

        # 1. Grupo Herramienta (Siempre Visible)
        lbl_tool = QLabel("Herramienta:")
        self.cmb_tool = QComboBox()
        self.cmb_tool.addItems(["Selección", "Polilínea", "Forma libre", "Pincel borde", "Mano/Pan"])
        self.cmb_tool.currentIndexChanged.connect(lambda: self._apply_tool(self.cmb_tool.currentText(), "combo"))

        self.dock_layout.addWidget(lbl_tool)
        self.dock_layout.addWidget(self.cmb_tool)

        # 2. Grupo Apariencia (Color/Grosor) - Contenedor para mostrar/ocultar
        self.group_appearance = QWidget()
        lay_app = QVBoxLayout(self.group_appearance)
        lay_app.setContentsMargins(0, 0, 0, 0)
        lay_app.setSpacing(8)

        self.cmb_color = QComboBox()
        self.cmb_color.addItems(["Cian", "Azul", "Rojo"])
        self.cmb_color.currentIndexChanged.connect(self._on_color_changed)

        self.sp_width = QDoubleSpinBox()
        self.sp_width.setRange(3.0, 20.0)
        self.sp_width.setSingleStep(0.5)
        self.sp_width.setValue(3.0)
        self.sp_width.valueChanged.connect(self.view.set_pen_width)

        COLOR_INFO = (
            "El color se deriva automáticamente del valor de borde:\n\n"
            "• Valor de borde > 0: rojo.\n"
            "• Valor de borde = 0: cian.\n"
            "• Valor de borde < 0: azul.\n\n"
            "Este selector es un atajo (Rojo = +1, Cian = 0, Azul = -1). "
            "Para valores distintos, use el campo numérico de borde."
        )

        lay_app.addLayout(
            self._label_with_info(
                "Color del próximo tramo:",
                "Color del tramo",
                COLOR_INFO
            )
        )

        FREEHAND_INFO = (
            "Se recomienda ajustar primero la forma del contorno y después editar "
            "los valores de borde.\n\n"
            "Si modifica el detalle del contorno, la distancia mínima o RDP luego "
            "de pintar segmentos, algunos valores de borde pueden reiniciarse."
        )

        lay_app.addWidget(self.cmb_color)

        lay_app.addWidget(QLabel("Grosor:"))
        lay_app.addWidget(self.sp_width)

        self.dock_layout.addWidget(self.group_appearance)

        # 3. Grupo Opciones Freehand (Controles avanzados)
        freehand_content = self._create_freehand_controls()
        self.group_freehand = CollapsibleSection(
            "Parámetros de forma libre",
            freehand_content,
            expanded=False,
            info_title="Parámetros de forma libre",
            info_text=FREEHAND_INFO
        )
        self.dock_layout.addWidget(self.group_freehand)

        self.group_factor_summary = self._create_factor_summary_panel()
        self.dock_layout.addWidget(self.group_factor_summary)

        self.dock_layout.addStretch() # Empuja todo hacia arriba

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(container)

        self.props_dock.setWidget(scroll)
        self.addDockWidget(Qt.RightDockWidgetArea, self.props_dock)

    # ------------------------------------------------------------------
    # Capas: control compacto de barra + menú desplegable
    # ------------------------------------------------------------------
    def _create_layers_toolbar(self):
        """
        Crea un control compacto de capas en la barra superior.

        Las capas siguen siendo automáticas y derivadas del componente; este
        control reemplaza al dock lateral para no quitar espacio al lienzo.
        """
        self.tb_layers = QToolBar("Capas", self)
        self.tb_layers.setMovable(True)
        self.tb_layers.setObjectName("ToolbarCapas")
        self.addToolBar(Qt.TopToolBarArea, self.tb_layers)

        self.layers_menu = QMenu(self)
        self.layers_menu.setObjectName("LayersMenu")

        self.layers_button = QToolButton(self)
        self.layers_button.setObjectName("LayersButton")
        self.layers_button.setText("Capas")
        self.layers_button.setToolTip("Administrar visibilidad de capas por componente")
        self.layers_button.setPopupMode(QToolButton.InstantPopup)
        self.layers_button.setMenu(self.layers_menu)
        self.layers_button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.layers_button.setMinimumWidth(92)
        self.tb_layers.addWidget(self.layers_button)

        self.layers_quick_toggle = QToolButton(self)
        self.layers_quick_toggle.setObjectName("LayersQuickToggle")
        self.layers_quick_toggle.setText("◉")
        self.layers_quick_toggle.setFixedWidth(34)
        self.layers_quick_toggle.setToolTip("Todas las capas visibles")
        self.layers_quick_toggle.clicked.connect(self._toggle_all_layers_quick)
        self.tb_layers.addWidget(self.layers_quick_toggle)

        try:
            self.view.layersChanged.connect(self._on_layers_changed)
        except Exception:
            pass

        self._refresh_layers_menu()

    def _clear_layout(self, layout):
        """Elimina widgets/layouts hijos de un layout creado dinámicamente."""
        if layout is None:
            return
        while layout.count():
            child = layout.takeAt(0)
            widget = child.widget()
            if widget is not None:
                widget.deleteLater()
            sublayout = child.layout()
            if sublayout is not None:
                self._clear_layout(sublayout)

    def _on_layers_changed(self):
        """
        Mantiene sincronizado el control de capas sin reconstruir un QMenu que
        ya está abierto.

        Vaciar/recrear acciones durante aboutToShow o mientras el popup está
        visible puede provocar que Qt cierre el menú inmediatamente. Cuando el
        menú está abierto, los propios controles ya reflejan la interacción;
        solo actualizamos el resumen de la barra. Al estar cerrado se puede
        reconstruir con seguridad.
        """
        try:
            layers = list(self.view.get_layers())
        except Exception:
            layers = []

        try:
            if hasattr(self, "layers_menu") and self.layers_menu.isVisible():
                # El popup ya está abierto: no lo destruimos/recreamos porque
                # Qt podría cerrarlo. Sincronizamos sus controles in-place.
                self._sync_open_layers_popup(layers)
                self._update_layers_toolbar_status(layers)
                return
        except Exception:
            pass

        self._refresh_layers_menu()

    def _refresh_layers_menu(self):
        """Reconstruye el popup compacto a partir del estado real de capas."""
        if not hasattr(self, "layers_menu"):
            return

        try:
            layers = list(self.view.get_layers())
        except Exception:
            layers = []

        self.layers_menu.clear()

        # Referencias a los controles del popup abierto. Permiten refrescar
        # checks/resumen sin reconstruir el QMenu mientras está visible.
        self._layers_popup_checkboxes = {}
        self._layers_popup_summary = None

        # Un único QWidgetAction permite un panel compacto con scroll y botones.
        panel_action = QWidgetAction(self.layers_menu)
        panel = QWidget()
        panel.setObjectName("LayersPopupPanel")
        panel.setMinimumWidth(390)
        panel.setMaximumWidth(460)

        outer = QVBoxLayout(panel)
        outer.setContentsMargins(10, 9, 10, 9)
        outer.setSpacing(7)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        title = QLabel("Capas del proyecto")
        title.setStyleSheet("font-weight: 700;")
        header.addWidget(title, 1)

        total = len(layers)
        visible_count = sum(1 for layer in layers if bool(layer.get("visible", True)))
        summary = QLabel(f"{visible_count}/{total} visibles" if total else "Sin capas")
        summary.setObjectName("Subtitle")
        self._layers_popup_summary = summary
        header.addWidget(summary, 0, Qt.AlignRight | Qt.AlignVCenter)
        outer.addLayout(header)

        if layers:
            rows_widget = QWidget()
            rows_layout = QVBoxLayout(rows_widget)
            rows_layout.setContentsMargins(0, 0, 0, 0)
            rows_layout.setSpacing(3)

            for layer in layers:
                key = str(layer.get("key", ""))
                label_text = str(layer.get("label", "Sin componente"))
                count = int(layer.get("count", 0) or 0)
                visible = bool(layer.get("visible", True))
                special = bool(layer.get("special", False))

                row = QWidget()
                row.setObjectName("LayerRow")
                row_layout = QHBoxLayout(row)
                row_layout.setContentsMargins(4, 3, 4, 3)
                row_layout.setSpacing(7)

                chk = QCheckBox()
                chk.setChecked(visible)
                chk.setToolTip(
                    "Mostrar u ocultar esta capa. Ocultarla no elimina factores ni altera la simulación."
                )
                chk.stateChanged.connect(
                    lambda state, k=key: self.view.set_layer_visible(
                        k, state == Qt.Checked
                    )
                )
                self._layers_popup_checkboxes[key] = chk

                lbl = QLabel(label_text)
                lbl.setToolTip(
                    "Capa derivada de interfases. Su visibilidad es independiente de las capas de factores."
                    if special else label_text
                )
                if special:
                    lbl.setStyleSheet("font-weight: 700;")
                lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

                count_lbl = QLabel(str(count))
                count_lbl.setAlignment(Qt.AlignCenter)
                count_lbl.setMinimumWidth(24)
                count_lbl.setToolTip(f"{count} factor(es) en esta capa")

                btn_delete = QToolButton()
                btn_delete.setText("✕")
                btn_delete.setAutoRaise(True)
                btn_delete.setToolTip("Eliminar esta capa y todos sus factores")
                btn_delete.setVisible(not special)
                if not special:
                    btn_delete.clicked.connect(
                        lambda checked=False, k=key, name=label_text, n=count:
                            self._delete_layer_requested(k, name, n)
                    )

                row_layout.addWidget(chk, 0, Qt.AlignVCenter)
                row_layout.addWidget(lbl, 1, Qt.AlignVCenter)
                row_layout.addWidget(count_lbl, 0, Qt.AlignVCenter)
                row_layout.addWidget(btn_delete, 0, Qt.AlignVCenter)
                rows_layout.addWidget(row)

            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            scroll.setFrameShape(QFrame.NoFrame)
            scroll.setWidget(rows_widget)
            # Hasta 7 capas sin crecer indefinidamente; luego aparece scroll.
            scroll.setFixedHeight(min(252, max(44, len(layers) * 35 + 4)))
            outer.addWidget(scroll)
        else:
            empty = QLabel("No hay capas. Se crearán automáticamente al guardar el primer factor.")
            empty.setWordWrap(True)
            empty.setObjectName("Subtitle")
            outer.addWidget(empty)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 2, 0, 0)
        buttons.setSpacing(6)

        btn_show = QPushButton("Mostrar todas")
        btn_hide = QPushButton("Ocultar todas")
        btn_only_inter = QPushButton("Solo interfases")
        btn_show.setObjectName("Ghost")
        btn_hide.setObjectName("Ghost")
        btn_only_inter.setObjectName("Ghost")
        btn_show.setEnabled(bool(layers))
        btn_hide.setEnabled(bool(layers))
        btn_only_inter.setEnabled(True)
        btn_show.clicked.connect(lambda: self.view.set_all_layers_visible(True))
        btn_hide.clicked.connect(lambda: self.view.set_all_layers_visible(False))
        btn_only_inter.clicked.connect(self.view.show_only_intersections)
        buttons.addWidget(btn_show)
        buttons.addWidget(btn_hide)
        buttons.addWidget(btn_only_inter)
        outer.addLayout(buttons)

        hint = QLabel("Interfases: celeste → azul según cantidad de factores superpuestos")
        hint.setObjectName("Subtitle")
        hint.setWordWrap(True)
        outer.addWidget(hint)

        panel_action.setDefaultWidget(panel)
        self.layers_menu.addAction(panel_action)

        self._update_layers_toolbar_status(layers)

    def _sync_open_layers_popup(self, layers=None):
        """
        Sincroniza el contenido de un popup de capas que ya está abierto.

        No reconstruye el QMenu: solo actualiza checks y resumen, evitando el
        cierre instantáneo que puede provocar clear()/addAction() en caliente.
        """
        if layers is None:
            try:
                layers = list(self.view.get_layers())
            except Exception:
                layers = []

        state_by_key = {
            str(layer.get("key", "")): bool(layer.get("visible", True))
            for layer in layers
        }

        checks = getattr(self, "_layers_popup_checkboxes", {}) or {}
        for key, chk in list(checks.items()):
            if chk is None or key not in state_by_key:
                continue
            wanted = state_by_key[key]
            try:
                if chk.isChecked() != wanted:
                    chk.blockSignals(True)
                    chk.setChecked(wanted)
                    chk.blockSignals(False)
            except RuntimeError:
                pass
            except Exception:
                try:
                    chk.blockSignals(False)
                except Exception:
                    pass

        summary = getattr(self, "_layers_popup_summary", None)
        if summary is not None:
            total = len(layers)
            visible_count = sum(
                1 for layer in layers if bool(layer.get("visible", True))
            )
            try:
                summary.setText(
                    f"{visible_count}/{total} visibles" if total else "Sin capas"
                )
            except RuntimeError:
                pass

    def _update_layers_toolbar_status(self, layers=None):
        if layers is None:
            try:
                layers = list(self.view.get_layers())
            except Exception:
                layers = []

        total = len(layers)
        visible_count = sum(1 for layer in layers if bool(layer.get("visible", True)))

        if total == 0:
            symbol = "○"
            tooltip = "No hay capas en el proyecto"
            label = "Capas"
        elif visible_count == total:
            symbol = "◉"
            tooltip = f"Todas las capas visibles ({total}/{total})"
            label = f"Capas ({total})"
        elif visible_count == 0:
            symbol = "○"
            tooltip = f"Todas las capas ocultas (0/{total})"
            label = f"Capas ({total})"
        else:
            symbol = "◐"
            tooltip = f"{visible_count} de {total} capas visibles"
            label = f"Capas ({visible_count}/{total})"

        if hasattr(self, "layers_quick_toggle"):
            self.layers_quick_toggle.setText(symbol)
            self.layers_quick_toggle.setToolTip(
                tooltip + ". Clic: " +
                ("ocultar todas" if total and visible_count == total else "mostrar todas")
            )
            self.layers_quick_toggle.setEnabled(bool(total))

        if hasattr(self, "layers_button"):
            self.layers_button.setText(label)
            self.layers_button.setToolTip(tooltip + ". Abra para administrar capas.")

    def _toggle_all_layers_quick(self):
        try:
            layers = list(self.view.get_layers())
        except Exception:
            layers = []

        if not layers:
            return

        all_visible = all(bool(layer.get("visible", True)) for layer in layers)
        self.view.set_all_layers_visible(not all_visible)

    def _delete_layer_requested(self, layer_key, layer_name, factor_count):
        # Cerrar el popup antes del diálogo modal evita superposición visual.
        try:
            self.layers_menu.close()
        except Exception:
            pass

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Warning)
        msg.setWindowTitle("Eliminar capa")
        msg.setText(f"¿Eliminar la capa ‘{layer_name}’?")
        msg.setInformativeText(
            f"Se eliminarán también sus {factor_count} factor(es). "
            "Esta operación puede deshacerse con Ctrl+Z."
        )
        msg.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        msg.setDefaultButton(QMessageBox.No)

        if msg.exec_() != QMessageBox.Yes:
            return

        removed = self.view.delete_layer(layer_key)

        if removed:
            try:
                self.statusBar().showMessage(
                    f"Capa eliminada: {layer_name} ({removed} factor(es)).",
                    4000,
                )
            except Exception:
                pass

    def _create_freehand_controls(self):
        """Crea el panel de opciones específicas para Forma libre."""
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # ------------------------------------------------------------
        # 1) Control simple para usuarios no técnicos
        # ------------------------------------------------------------
        DETAIL_INFO = (
            "Define cuántos puntos conserva la figura Freehand.\n\n"
            "Muy fiel: mantiene más detalle.\n"
            "Equilibrado: reduce puntos sin deformar demasiado.\n"
            "Simplificado: genera un contorno más limpio y simple."
        )

        layout.addLayout(
            self._label_with_info(
                "Detalle del contorno:",
                "Detalle del contorno",
                DETAIL_INFO
            )
        )
        
        self.cmb_freehand_preset = QComboBox()
        self.cmb_freehand_preset.addItems([
            "Muy fiel",
            "Equilibrado",
            "Simplificado",
            "Personalizado"
        ])
        self.cmb_freehand_preset.setCurrentText("Equilibrado")
        self.cmb_freehand_preset.setToolTip(
            "Define cuántos detalles conserva la figura dibujada a mano alzada."
        )
        self.cmb_freehand_preset.currentTextChanged.connect(
            self._on_freehand_preset_changed
        )

        layout.addWidget(self.cmb_freehand_preset)

        # ------------------------------------------------------------
        # 2) Suavizado, suficientemente simple para dejarlo visible
        # ------------------------------------------------------------
        self.spin_chaikin = QSpinBox()
        self.spin_chaikin.setRange(0, 3)
        self.spin_chaikin.setValue(0)
        self.spin_chaikin.setToolTip(
            "0 = sin suavizado. 3 = suavizado más alto."
        )
        self.spin_chaikin.valueChanged.connect(
            lambda v: self._set_freehand_attr("chaikin", v)
        )

        CHAIKIN_INFO = (
            "El suavizado de borde aplica una curva visual sobre la figura Freehand.\n\n"
            "No agrega handles editables nuevos: los puntos editables siguen siendo "
            "los puntos base de la figura."
        )

        layout.addLayout(
            self._label_with_info(
                "Suavizado de borde:",
                "Suavizado de borde",
                CHAIKIN_INFO
            )
        )
        
        layout.addWidget(self.spin_chaikin)

        # ------------------------------------------------------------
        # 3) Modo avanzado: parámetros técnicos
        # ------------------------------------------------------------
        self.chk_freehand_advanced = QCheckBox("Mostrar parámetros técnicos")
        self.chk_freehand_advanced.setChecked(False)
        self.chk_freehand_advanced.toggled.connect(
            self._set_freehand_advanced_visible
        )
        layout.addWidget(self.chk_freehand_advanced)

        self.advanced_freehand_widgets = []

        def add_advanced_param(label, widget):
            lbl = QLabel(label)
            layout.addWidget(lbl)
            layout.addWidget(widget)
            self.advanced_freehand_widgets.append(lbl)
            self.advanced_freehand_widgets.append(widget)

        # Distancia mínima
        self.spin_min = QDoubleSpinBox()
        self.spin_min.setRange(0.1, 50.0)
        self.spin_min.setValue(2.0)
        self.spin_min.setSingleStep(0.5)
        self.spin_min.setToolTip(
            "Elimina puntos demasiado cercanos entre sí. "
            "Valores más altos simplifican más el trazo."
        )
        self.spin_min.valueChanged.connect(
            lambda v: self._set_freehand_attr("min_step", v)
        )
        add_advanced_param("Distancia mínima entre puntos (px):", self.spin_min)

        # RDP epsilon
        self.spin_rdp = QDoubleSpinBox()
        self.spin_rdp.setRange(0.1, 50.0)
        self.spin_rdp.setValue(3.0)
        self.spin_rdp.setSingleStep(0.5)
        self.spin_rdp.setToolTip(
            "Controla cuánto se simplifica la figura. "
            "Valores más altos reducen más puntos."
        )
        self.spin_rdp.valueChanged.connect(
            lambda v: self._set_freehand_attr("rdp_eps", v)
        )
        add_advanced_param("Simplificación RDP (epsilon, px):", self.spin_rdp)

        # Ocultar técnicos por defecto
        self._set_freehand_advanced_visible(False)

        return container


    def _freehand_presets(self):
        """
        Presets simples para usuarios no técnicos.

        min_step:
            distancia mínima entre puntos capturados.

        rdp_eps:
            nivel de simplificación geométrica.
        """
        return {
            "Muy fiel": {
                "min_step": 1.0,
                "rdp_eps": 1.5,
            },
            "Equilibrado": {
                "min_step": 2.0,
                "rdp_eps": 3.0,
            },
            "Simplificado": {
                "min_step": 4.0,
                "rdp_eps": 6.0,
            },
        }


    def _set_freehand_advanced_visible(self, visible: bool):
        """
        Muestra u oculta los parámetros técnicos de Freehand.
        """
        for w in getattr(self, "advanced_freehand_widgets", []):
            try:
                w.setVisible(bool(visible))
            except Exception:
                pass


    def _on_freehand_preset_changed(self, preset_name: str):
        """
        Aplica un preset visual de simplificación.

        Si el usuario elige 'Personalizado', no se toca nada.
        """
        if preset_name == "Personalizado":
            return

        presets = self._freehand_presets()
        preset = presets.get(preset_name)

        if not preset:
            return

        item = self._current_freehand_item()

        if item is not None:
            if not self._confirm_freehand_simplification_change(item):
                self._restore_freehand_controls_from_item(item)
                return
            self.view.begin_undo_transaction(
                "Modificar forma libre",
                ChangeSmoothingCommand
            )

        min_step = float(preset["min_step"])
        rdp_eps = float(preset["rdp_eps"])

        self.spin_min.blockSignals(True)
        self.spin_rdp.blockSignals(True)

        try:
            self.spin_min.setValue(min_step)
            self.spin_rdp.setValue(rdp_eps)
        finally:
            self.spin_min.blockSignals(False)
            self.spin_rdp.blockSignals(False)

        # Para evitar dos confirmaciones, aplicamos directo luego de haber confirmado.
        self._set_freehand_attr_without_confirmation("min_step", min_step)
        self._set_freehand_attr_without_confirmation("rdp_eps", rdp_eps)

        try:
            self._sync_preset_combo_from_values()
        except Exception:
            pass

        if item is not None:
            self.view.commit_undo_transaction(
                "Modificar forma libre",
                ChangeSmoothingCommand
            )


    def _sync_preset_combo_from_values(self):
        """
        Sincroniza el combo de preset según los valores actuales.
        Si no coinciden exactamente con un preset, muestra 'Personalizado'.
        """
        if not hasattr(self, "cmb_freehand_preset"):
            return

        min_step = round(float(self.spin_min.value()), 3)
        rdp_eps = round(float(self.spin_rdp.value()), 3)

        selected = "Personalizado"

        for name, values in self._freehand_presets().items():
            p_min = round(float(values["min_step"]), 3)
            p_rdp = round(float(values["rdp_eps"]), 3)

            if min_step == p_min and rdp_eps == p_rdp:
                selected = name
                break

        self.cmb_freehand_preset.blockSignals(True)
        try:
            self.cmb_freehand_preset.setCurrentText(selected)
        finally:
            self.cmb_freehand_preset.blockSignals(False)


    def _on_selected_shape_changed(self, item):
        """
        Se ejecuta cuando DrawingView selecciona o deselecciona una figura.
        Actualiza controles Freehand, resumen del factor y visibilidad del dock.
        """

        # Guardar selección actual para la interfaz.
        self._current_selected_shape = item
        if item is not None:
            self._tutorial_selection_serial += 1

        try:
            self._update_copy_paste_actions()
        except Exception:
            pass

        # ------------------------------------------------------------
        # Si no hay figura seleccionada
        # ------------------------------------------------------------
        if item is None:
            try:
                self._refresh_factor_summary(None)
            except Exception:
                pass

            # Si estamos en modo de creación Freehand, el panel ya no debe
            # representar los parámetros de la figura previamente seleccionada,
            # sino los valores por defecto con los que nacerá la próxima figura.
            try:
                if self.cmb_tool.currentText() == "Forma libre":
                    self._restore_freehand_controls_from_defaults()
            except Exception:
                pass

            try:
                self._update_dock_visibility(self.cmb_tool.currentText())
            except Exception:
                pass

            return

        # ------------------------------------------------------------
        # Cargar parámetros Freehand si corresponde
        # ------------------------------------------------------------
        try:
            if getattr(item, "_shape_type", "") == "Freehand":
                self._restore_freehand_controls_from_item(item)
                self._sync_preset_combo_from_values()
        except Exception:
            pass

        # ------------------------------------------------------------
        # Actualizar resumen de factor
        # ------------------------------------------------------------
        try:
            self._refresh_factor_summary(item)
        except Exception as e:
            print(f"[DrawingFrame] Error actualizando resumen del factor: {e}")

        # ------------------------------------------------------------
        # Actualizar visibilidad del panel
        # ------------------------------------------------------------
        try:
            self._update_dock_visibility(self.cmb_tool.currentText())
        except Exception as e:
            print(f"[DrawingFrame] Error actualizando visibilidad del dock: {e}")


    def _selected_shape_is_freehand(self) -> bool:
        """
        Devuelve True si la figura actualmente seleccionada es de tipo Freehand.
        """
        item = getattr(self.view, "_selected_shape", None)

        if item is None:
            return False

        return getattr(item, "_shape_type", "") == "Freehand"

    def _set_freehand_attr(self, attr_name, value):
        v = self.view

        # 1) Primero: figura seleccionada
        item = getattr(v, "_selected_shape", None)

        # 2) Si no hay seleccionada: item activo mientras se está dibujando
        if item is None:
            item = getattr(v, "editable_item", None)

        # Si hay figura, modificamos esa figura
        if item is not None:

            self.view.begin_undo_transaction("Modificar forma libre", ChangeSmoothingCommand)

             # Aviso PREVENTIVO:
            # RDP y distancia mínima reconstruyen handles base.
            # Si la figura ya tiene bordes personalizados, pedimos confirmación antes.
            if attr_name in ("min_step", "rdp_eps"):
                if not self._confirm_freehand_simplification_change(item):
                    self.view.cancel_undo_transaction()
                    self._restore_freehand_controls_from_item(item)
                    return

            if attr_name == "min_step":
                if hasattr(item, "set_min_step"):
                    item.set_min_step(float(value))
                else:
                    item.min_step = float(value)

            elif attr_name == "rdp_eps":
                if hasattr(item, "set_rdp_eps"):
                    item.set_rdp_eps(float(value))
                else:
                    item.rdp_eps = float(value)

            elif attr_name == "chaikin":
                if hasattr(item, "set_chaikin"):
                    item.set_chaikin(int(value))
                else:
                    item.chaikin = int(value)

            try:
                self.view.show_intersections()
            except Exception:
                pass

            self._sync_preset_combo_from_values()
            self.view.commit_undo_transaction("Modificar forma libre", ChangeSmoothingCommand)
            return

        # Si NO hay figura seleccionada ni activa, recién ahí cambiamos defaults
        if attr_name == "min_step":
            v.set_freehand_min_step(float(value))
        elif attr_name == "rdp_eps":
            v.set_freehand_rdp(float(value))
        elif attr_name == "chaikin":
            v.set_freehand_chaikin(int(value))

        self._sync_preset_combo_from_values()


    def _on_editable_toggled(self, checked):
        """Actualiza texto del botón y llama a la lógica."""
        self.btn_editable.setText(f"Modo editable: {'ON' if checked else 'OFF'}")

        # Intentamos llamar a setEditableMode en el view o set_editable en el tool
        if hasattr(self.view, 'setEditableMode'):
            self.view.setEditableMode(checked)
        elif hasattr(self.view, 'freehand') and hasattr(self.view.freehand, 'set_editable'):
            self.view.freehand.set_editable(checked)


    def _call_freehand_method(self, method_name, *args):
        """Intenta llamar un método en el objeto freehand del view."""
        tool = None
        if hasattr(self.view, 'freehand'): tool = self.view.freehand
        elif hasattr(self.view, 'freehand_tool'): tool = self.view.freehand_tool

        if tool and hasattr(tool, method_name):
            getattr(tool, method_name)(*args)

    # ---------------------------- Status bar ----------------------------
    def create_statusbar(self):
        sb = self.statusBar()
        self.lbl_coords = QLabel("x: — , y: —")
        self.lbl_zoom = QLabel("100%")
        self.slider_zoom = QSlider(Qt.Horizontal)
        self.slider_zoom.setMinimum(10)
        self.slider_zoom.setMaximum(400)
        self.slider_zoom.setSingleStep(5)
        self.slider_zoom.setValue(100)
        self.slider_zoom.setFixedWidth(160)
        self.slider_zoom.valueChanged.connect(lambda v: (self.view.zoom_to_percent_at(v), self._update_zoom_label(v)))

        sb.addPermanentWidget(self.lbl_coords)
        sb.addPermanentWidget(self.lbl_zoom)
        sb.addPermanentWidget(self.slider_zoom)
        self._update_zoom_label(self.view.get_zoom_percent())

        # Conectar señales con chequeo seguro
        if hasattr(self.view, 'cursorMoved'):
            self.view.cursorMoved.connect(self._update_coords)
        if hasattr(self.view, 'zoomChanged'):
            self.view.zoomChanged.connect(self._update_zoom_label)

    def _update_coords(self, x: float, y: float):
        self.lbl_coords.setText(f"x: {x:.1f} , y: {y:.1f}")

    def _update_zoom_label(self, percent: float):
        self.lbl_zoom.setText(f"{int(percent)}%")
        val = int(percent)
        if abs(self.slider_zoom.value() - val) >= 1:
            self.slider_zoom.blockSignals(True)
            self.slider_zoom.setValue(val)
            self.slider_zoom.blockSignals(False)

    def _apply_tool(self, tool_name: str, source: str = "combo"):
        """
        Aplica la herramienta seleccionada y sincroniza:
        - combo de herramientas;
        - acciones de toolbar;
        - modo de dibujo de DrawingView;
        - modo pincel de segmentos.
        """
        # Si el usuario estaba esperando elegir un punto de pegado y cambia de
        # herramienta, la operación pendiente se cancela para evitar que el
        # siguiente clic se interprete como un pegado inesperado.
        try:
            if getattr(self.view, "_paste_point_mode", False):
                self.view.cancel_paste_at_point()
        except Exception:
            pass

        # ------------------------------------------------------------
        # 1. Validación previa para Pincel borde
        # ------------------------------------------------------------
        is_brush = tool_name == "Pincel borde"

        if is_brush:
            value = self._get_current_edge_value_from_input()

            if value is None:
                QMessageBox.warning(
                    self,
                    "Valor de borde inválido",
                    "Ingrese un valor numérico de borde antes de activar el pincel."
                )

                # Volver a Selección si no hay valor válido.
                self._apply_tool("Selección", source="internal")
                return

            try:
                self.view.set_edge_value(value)
            except Exception:
                pass

        # ------------------------------------------------------------
        # 2. Sincronizar combo
        # ------------------------------------------------------------
        if source != "combo":
            idx = self.cmb_tool.findText(tool_name)
            if idx >= 0:
                self.cmb_tool.blockSignals(True)
                self.cmb_tool.setCurrentIndex(idx)
                self.cmb_tool.blockSignals(False)

        # ------------------------------------------------------------
        # 3. Sincronizar toolbar
        # ------------------------------------------------------------
        actions = {
            "Selección": self.act_select,
            "Polilínea": self.act_poly,
            "Forma libre": self.act_free,
            "Pincel borde": self.act_brush,
            "Mano/Pan": self.act_hand,
        }

        if tool_name in actions:
            actions[tool_name].setChecked(True)

        # ------------------------------------------------------------
        # 4. Configurar vista
        # ------------------------------------------------------------
        is_pan = tool_name == "Mano/Pan"

        self.view.set_pan_mode(is_pan)

        # El pincel no dibuja una figura nueva.
        # Usa su propio flag segment_paint_mode y conserva la figura editable.
        try:
            self.view.set_segment_paint_mode(is_brush)
        except Exception:
            pass

        if hasattr(self, "lbl_segment_paint_hint"):
            self.lbl_segment_paint_hint.setVisible(is_brush)

        if hasattr(self.view, "setFreehandMode"):
            self.view.setFreehandMode(tool_name == "Forma libre")

        mode_map = {
            "Selección": "Select",
            "Polilínea": "Polyline",
            "Forma libre": "Freehand",
            # El pincel no crea figuras nuevas.
            # Usa Select como modo base y se activa mediante segment_paint_mode.
            "Pincel borde": "Select",
            "Mano/Pan": "Pan",
        }

        target_mode = mode_map.get(tool_name, "Select")
        self.view.set_draw_mode(target_mode)

        # La herramienta Forma libre crea figuras nuevas. Por lo tanto, al
        # entrar en este modo el panel debe mostrar los defaults de creación
        # (min_step, RDP y Chaikin), no los valores de la figura que estaba
        # seleccionada previamente.
        if tool_name == "Forma libre":
            try:
                self._restore_freehand_controls_from_defaults()
            except Exception:
                pass

        # ------------------------------------------------------------
        # 5. Actualizar visibilidad del panel derecho
        # ------------------------------------------------------------
        self._update_dock_visibility(tool_name)

        # ------------------------------------------------------------
        # 6. Mensaje de estado
        # ------------------------------------------------------------
        try:
            if is_brush:
                self.statusBar().showMessage(
                    "Pincel borde activo: clic o arrastre sobre segmentos base para aplicar el valor de borde.",
                    4000
                )
            else:
                self.statusBar().clearMessage()
        except Exception:
            pass

    def _update_dock_visibility(self, tool_name):
        """
        Muestra u oculta controles del panel de propiedades según:
        - herramienta activa;
        - figura seleccionada;
        - tipo de figura seleccionada.
        """
        self.group_appearance.hide()
        self.group_freehand.hide()

        if hasattr(self, "group_factor_summary"):
            self.group_factor_summary.hide()

        selected_item = getattr(self.view, "_selected_shape", None)
        selected_freehand = (
            selected_item is not None
            and getattr(selected_item, "_shape_type", "") == "Freehand"
        )

        # Apariencia / bordes
        if tool_name in ("Polilínea", "Forma libre", "Pincel borde"):
            self.group_appearance.show()

        elif tool_name == "Selección" and selected_item is not None:
            self.group_appearance.show()

        # Parámetros Freehand
        if tool_name == "Forma libre":
            self.group_freehand.show()

            # Cuando estoy creando una figura Freehand nueva, conviene mostrar controles.
            if hasattr(self.group_freehand, "setExpanded"):
                self.group_freehand.setExpanded(True)


        elif tool_name == "Selección" and selected_freehand:
            self.group_freehand.show()

            # Cuando selecciono una Freehand existente, el resumen del factor es más importante.
            # Por eso los parámetros aparecen disponibles, pero plegados.
            if hasattr(self.group_freehand, "setExpanded"):
                self.group_freehand.setExpanded(False)

        # Resumen del factor
        if tool_name == "Selección" and selected_item is not None:
            if hasattr(self, "group_factor_summary"):
                self.group_factor_summary.show()

        try:
            self._update_freehand_help_text()
        except Exception:
            pass

    def _on_tool_changed(self, idx: int):
        txt = self.cmb_tool.currentText()
        self._apply_tool(txt, source="combo")

    def _on_color_changed(self, idx: int):
        """
        El combo de color funciona como atajo del valor de borde:

        - Cian -> valor 0
        - Azul -> valor -1
        - Rojo -> valor 1

        El color real siempre se deriva del valor de borde.
        """
        txt = self.cmb_color.currentText()

        value = 1.0 if txt == "Rojo" else (-1.0 if txt == "Azul" else 0.0)

        # Actualizar campo numérico sin generar inconsistencias.
        if hasattr(self, "input_value"):
            self.input_value.blockSignals(True)
            self.input_value.setText(str(int(value)))
            self.input_value.blockSignals(False)

        try:
            self.view.set_edge_value(value)
        except Exception:
            pass

        try:
            self._update_edge_preview(value)
        except Exception:
            pass

    def _create_factor_summary_panel(self):
        """
        Panel de lectura rápida del FactorModel asociado a la figura seleccionada.
        No guarda datos propios: solo muestra lo que vive en FactorRegistry.
        """
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        title = QLabel("Factor seleccionado")
        title.setObjectName("Title")

        self.lbl_factor_id_tipo = QLabel("ID: — · Tipo: —")
        self.lbl_factor_nombre = QLabel("Nombre: —")
        self.lbl_factor_componente = QLabel("Componente: —")

        self.lbl_factor_props_1 = QLabel("MC: — · DI: — · OR: —")
        self.lbl_factor_props_2 = QLabel("EN: — · CA: —")
        self.lbl_factor_nia = QLabel("NIA: —")
        self.lbl_factor_nia.setObjectName("NIA_Label")
        self.lbl_factor_nia.setAlignment(Qt.AlignCenter)
        self.lbl_factor_nia.setToolTip(
            "Nivel de Inteligencia Ambiental: promedio de MC, DI, OR, EN y CA."
        )

        self.btn_edit_factor_data = QPushButton("Editar datos del factor")
        self.btn_edit_factor_data.setObjectName("Ghost")
        self.btn_edit_factor_data.clicked.connect(self._edit_selected_factor_data)

        layout.addWidget(title)
        layout.addWidget(self.lbl_factor_id_tipo)
        layout.addWidget(self.lbl_factor_nombre)
        layout.addWidget(self.lbl_factor_componente)
        layout.addWidget(self.lbl_factor_props_1)
        layout.addWidget(self.lbl_factor_props_2)
        layout.addWidget(self.lbl_factor_nia)
        layout.addWidget(self.btn_edit_factor_data)

        container.hide()
        return container
    
    def _refresh_factor_summary(self, item):
        """
        Actualiza el panel resumen a partir del FactorRegistry.
        """
        if not hasattr(self, "group_factor_summary"):
            return

        if item is None:
            self.lbl_factor_id_tipo.setText("ID: — · Tipo: —")
            self.lbl_factor_nombre.setText("Nombre: —")
            self.lbl_factor_componente.setText("Componente: —")
            self.lbl_factor_props_1.setText("MC: — · DI: — · OR: —")
            self.lbl_factor_props_2.setText("EN: — · CA: —")
            self.lbl_factor_nia.setText("NIA: —")
            return

        try:
            model = self.view.get_factor_model_for_item(item)
        except Exception:
            model = None

        if model is None:
            self.lbl_factor_id_tipo.setText("ID: — · Tipo: —")
            self.lbl_factor_nombre.setText("Nombre: —")
            self.lbl_factor_componente.setText("Componente: —")
            self.lbl_factor_props_1.setText("MC: — · DI: — · OR: —")
            self.lbl_factor_props_2.setText("EN: — · CA: —")
            self.lbl_factor_nia.setText("NIA: —")
            return

        props = getattr(model, "prev_props", None) or getattr(model, "props", {}) or {}

        self.lbl_factor_id_tipo.setText(
            f"ID: {model.factor_id} · Tipo: {model.tipo_factor}"
        )

        self.lbl_factor_nombre.setText(
            f"Nombre: {model.nombre}"
        )

        self.lbl_factor_componente.setText(
            f"Componente: {model.componente}"
        )

        self.lbl_factor_props_1.setText(
            "MC: {mc:.2f} · DI: {di:.2f} · OR: {or_:.2f}".format(
                mc=float(props.get("masa_critica", 0.0)),
                di=float(props.get("diversidad", 0.0)),
                or_=float(props.get("orden", 0.0)),
            )
        )

        self.lbl_factor_props_2.setText(
            "EN: {en:.2f} · CA: {ca:.2f}".format(
                en=float(props.get("entropia", 0.0)),
                ca=float(props.get("calidad", 0.0)),
            )
        )

        nia_values = [
            float(props.get("masa_critica", 0.0)),
            float(props.get("diversidad", 0.0)),
            float(props.get("orden", 0.0)),
            float(props.get("entropia", 0.0)),
            float(props.get("calidad", 0.0)),
        ]
        nia = sum(nia_values) / len(nia_values)
        self.lbl_factor_nia.setText(f"NIA: {nia:.2f}")

    def _edit_selected_factor_data(self):
        """
        Abre el formulario de edición del factor asociado a la figura seleccionada.

        La figura no guarda propiedades urbanas.
        Solo conserva su ID.

        Los datos reales se leen y se actualizan desde FactorRegistry.
        """
        item = getattr(self, "_current_selected_shape", None)

        if item is None:
            self._show_styled_message_box(
                "Editar factor",
                "No hay ninguna figura seleccionada.",
                QMessageBox.Warning
            )
            return

        # ------------------------------------------------------------
        # 1. Buscar FactorModel asociado a la figura
        # ------------------------------------------------------------
        model = self.view.get_factor_model_for_item(item)

        if model is None:
            self._show_styled_message_box(
                "Editar factor",
                "La figura seleccionada no tiene datos de factor asociados.",
                QMessageBox.Warning
            )
            return

        # ------------------------------------------------------------
        # 2. Convertir FactorModel a datos compatibles con FactorDialog
        # ------------------------------------------------------------
        initial_data = self.view.factor_model_to_dialog_data(model)

        factor_id = getattr(model, "factor_id", "")
        nombre_actual = getattr(model, "nombre", "")

        # ------------------------------------------------------------
        # 3. Datos auxiliares para combos del formulario
        # ------------------------------------------------------------
        allowed_factors = getattr(self.view, "current_factors", None)

        if not allowed_factors:
            allowed_factors = []

        categories_map = getattr(self.view, "categories_map", None)

        if not categories_map:
            categories_map = {}

        # ------------------------------------------------------------
        # 4. Callback de guardado
        # ------------------------------------------------------------
        def save_callback(new_data):
            """
            Guarda los cambios del formulario en FactorRegistry.

            No guarda datos urbanos en el item.
            El item solo conserva su ID.
            """
            updated_model = self.view.upsert_factor_for_item(item, new_data)

            if updated_model is None:
                self._show_styled_message_box(
                    "Editar factor",
                    "No se pudieron guardar los cambios del factor.",
                    QMessageBox.Warning
                )
                return

            # Mantener referencia a la figura seleccionada.
            self._current_selected_shape = item

            # Actualizar resumen lateral.
            try:
                self._refresh_factor_summary(item)
            except Exception as e:
                print(f"[edit factor] No se pudo refrescar resumen: {e}")

            # Actualizar tooltip de la figura.
            try:
                item.setToolTip(
                    f"{updated_model.nombre} ({updated_model.componente})"
                )
            except Exception:
                pass

            # Recalcular intersecciones porque puede haber cambiado el nombre,
            # componente o datos usados por el modelo.
            try:
                self.view.refresh_intersections(immediate=True, reason="edit_factor")
            except Exception as e:
                print(f"[edit factor] No se pudieron recalcular intersecciones: {e}")

            # Forzar refresco visual.
            try:
                self.view.scene.update()
                self.view.viewport().update()
            except Exception:
                pass

        # ------------------------------------------------------------
        # 5. Crear y abrir diálogo
        # ------------------------------------------------------------
        dlg = FactorDialog(
            on_save_callback=save_callback,
            parent=self,
            allowed_factors=allowed_factors,
            categories_map=categories_map,
            initial_data=initial_data,
            edit_mode=True
        )

        self.view.begin_undo_transaction("Editar datos del factor", EditFactorDataCommand)

        try:
            dlg.setWindowTitle(f"Editar factor {factor_id} - {nombre_actual}")
        except Exception:
            pass

        result = dlg.exec_()
        if result:
            self.view.commit_undo_transaction("Editar datos del factor", EditFactorDataCommand)
        else:
            self.view.cancel_undo_transaction()

    def _make_info_button(self, title: str, message: str) -> QToolButton:
        """
        Crea un botón de información compacto.
        """
        btn = QToolButton()
        btn.setText("ⓘ")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setAutoRaise(True)
        btn.setToolTip(message)
        btn.setObjectName("InfoButton")
        btn.setFixedSize(22, 22)

        btn.clicked.connect(
            lambda: QMessageBox.information(self, title, message)
        )

        return btn

    def _label_with_info(self, label_text: str, info_title: str, info_message: str):
        """
        Crea una fila compacta:
            Texto del parámetro                         ⓘ
        """
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.setAlignment(Qt.AlignVCenter)

        lbl = QLabel(label_text)
        lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        btn = self._make_info_button(info_title, info_message)
        btn.setFixedSize(22, 22)

        row.addWidget(lbl, 1, Qt.AlignVCenter)
        row.addWidget(btn, 0, Qt.AlignVCenter)

        return row

    # ---------------------------- Settings save/restore ----------------------------
    def _restore_window_state(self):
        geom = self.settings.value("geometry")
        state = self.settings.value("state")
        if geom is not None: self.restoreGeometry(geom)
        if state is not None: self.restoreState(state)

        # QMainWindow.restoreState() también restaura la VISIBILIDAD de las
        # toolbars. Si la sesión anterior terminó en 3D, Qt vuelve a mostrar
        # la barra 3D y oculta las herramientas 2D, aunque el QStackedWidget
        # de esta nueva ventana se inicializa siempre con DrawingView (2D).
        #
        # La geometría, docks y posiciones recuperadas se conservan, pero los
        # controles dependientes del viewport deben sincronizarse DESPUÉS de
        # restoreState(), tomando la vista real como fuente de verdad.
        self._set_view_mode("2d")

    def _show_properties_dock(self):
        self.props_dock.show()
        self.props_dock.raise_()

    def _show_layers_dock(self):
        """Compatibilidad del menú Opciones: abre el administrador compacto."""
        if hasattr(self, "layers_button") and self.layers_button is not None:
            self._refresh_layers_menu()
            self.layers_button.showMenu()

    def _show_edge_value_dock(self):
        """
        Muestra nuevamente el dock de valor numérico de borde si fue cerrado.
        """
        if hasattr(self, "text_dock") and self.text_dock is not None:
            self.text_dock.show()
            self.text_dock.raise_()

#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   PROYECTO: GUARDAR Y CARGAR (JSON)   ///////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////


    def _derive_required_rules(self):
        """Deriva el alcance real de reglas del proyecto actual.

        Las interfases se recalculan antes de obtener A|B / B|A. No se persisten
        objetos de interfase: solo se guarda la lista de relaciones requeridas
        como metadata para poder reabrir proyectos completos directamente.
        """
        try:
            self.view.refresh_intersections(
                immediate=True,
                reason="drawing_frame_required_rules"
            )
        except Exception:
            pass

        try:
            factors = list(self.view.factor_registry.all())
        except Exception:
            factors = []

        active_factor_ids = {
            int(model.factor_id)
            for model in factors
            if getattr(model, "factor_id", None) is not None
        }

        try:
            required = self.rule_requirement_service.required_rule_keys(
                self.view.factor_registry,
                self.view.intersection_registry,
                active_factor_ids,
            )
        except Exception as exc:
            print(f"[DrawingFrame] No se pudieron derivar reglas requeridas: {exc}")
            required = set()

        return factors, set(required)


    def _update_project_session(self):
        """Sincroniza el proyecto guardado/abierto con ProjectSession."""
        if self.session is None or not self.current_project_path:
            return

        factors, required = self._derive_required_rules()

        self.session.update_project_state(
            self.current_project_path,
            factors=factors,
            valid=True,
        )

        missing = self.rule_requirement_service.missing_rule_keys(
            required,
            self.rules,
        )

        self.session.update_rule_coverage(
            required,
            missing,
            scope_known=True,
        )


    def _normalize_scene_data_for_document_state(self, scene_data):
        """
        Devuelve una copia estable del contenido persistente de la escena.

        ``EditablePathItem.setEditable(True)`` eleva temporalmente el Z de la
        figura seleccionada para dibujarla por encima del resto. Ese cambio es
        puramente visual y no debe contarse como modificación del proyecto ni
        quedar persistido accidentalmente.
        """
        data = deepcopy(scene_data) if isinstance(scene_data, dict) else {}

        items = data.get("items", [])
        if isinstance(items, list):
            for item_data in items:
                if isinstance(item_data, dict):
                    # El Z actual puede cambiar solo por seleccionar/editar una
                    # figura. No forma parte del estado documental del proyecto.
                    item_data.pop("z_value", None)

        return data


    def _current_document_snapshot(self) -> str:
        """
        Devuelve una representación estable del contenido editable actual.

        Incluye:
        - geometría y datos de factores serializados por DrawingView;
        - referencia actual al plano base.

        No incluye estado puramente visual como zoom, selección, docks,
        herramienta activa ni elevación Z temporal de la figura seleccionada.
        """
        try:
            scene_data = self._normalize_scene_data_for_document_state(
                self.view.get_scene_data()
            )
        except Exception:
            scene_data = {}

        bg_path = getattr(self.view, "file_path", None)
        if bg_path:
            try:
                bg_path = os.path.normcase(os.path.abspath(str(bg_path)))
            except Exception:
                bg_path = str(bg_path)
        else:
            bg_path = None

        payload = {
            "scene": scene_data,
            "background_path": bg_path,
        }

        return json.dumps(
            payload,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            default=str,
        )


    def _capture_clean_project_snapshot(self):
        """Marca el estado actual como último estado persistido/aceptado."""
        self._clean_project_snapshot = self._current_document_snapshot()

        try:
            self.undo_stack.setClean()
        except Exception:
            pass


    def _has_unsaved_changes(self) -> bool:
        """Indica si el contenido actual difiere del último estado limpio."""
        if self._clean_project_snapshot is None:
            return True

        try:
            return self._current_document_snapshot() != self._clean_project_snapshot
        except Exception:
            # Ante una comparación imposible, es más seguro advertir al usuario.
            return True


    def _update_window_title(self):
        """Actualiza el título según el proyecto actualmente asociado."""
        if self.current_project_path:
            name = os.path.basename(self.current_project_path)
            self.setWindowTitle(f"Editor de Proyecto - {name}")
        else:
            self.setWindowTitle("Editor de Proyecto")


    def _save_project_to_path(self, final_path: str, *, show_success: bool = True) -> bool:
        """
        Persiste el proyecto actual en ``final_path``.

        Devuelve True únicamente si la persistencia terminó correctamente.
        Esta función concentra la lógica común de Guardar y Guardar como.
        """
        try:
            project_data = self._normalize_scene_data_for_document_state(
                self.view.get_scene_data()
            )

            # Guardamos únicamente el alcance derivado de cobertura, no las
            # interfases. Esto permite reconstruir el estado requerido al reabrir.
            _, required_rules = self._derive_required_rules()
            project_data["required_rules"] = sorted(required_rules)

            saved_data = self.project_repository.save(
                final_path,
                project_data,
                background_source=getattr(self.view, "file_path", None),
                rules=self.rules,
            )

            self.current_project_path = final_path

            # Trabajar sobre la copia autocontenida del plano evita depender
            # del archivo de origen seleccionado inicialmente.
            saved_bg = self.project_repository.resolve_background_path(
                final_path,
                saved_data,
            )
            if saved_bg is not None:
                self.view.file_path = str(saved_bg)

            # El proyecto pasa a ser el proyecto activo de la sesión únicamente
            # después de una persistencia válida.
            self._update_project_session()

            # Este estado es ahora la nueva línea base para detectar cambios.
            self._capture_clean_project_snapshot()
            self._update_window_title()

            if show_success:
                self._show_styled_message_box(
                    "Éxito",
                    f"Proyecto guardado correctamente en:\n{os.path.basename(final_path)}"
                )

            return True

        except ProjectRepositoryError as e:
            print(f"Error guardando: {e}")
            self._show_styled_message_box(
                "Error",
                f"No se pudo guardar:\n{e}",
                QMessageBox.Critical,
            )
            return False
        except Exception as e:
            print(f"Error guardando: {e}")
            import traceback
            traceback.print_exc()
            self._show_styled_message_box(
                "Error",
                f"No se pudo guardar:\n{e}",
                QMessageBox.Critical,
            )
            return False


    def _save_current_project(self) -> bool:
        """
        Guardar estándar (Ctrl+S).

        - Si el proyecto ya tiene ruta, sobrescribe ese archivo.
        - Si todavía es un proyecto nuevo, delega en Guardar como.
        """
        if not self.current_project_path:
            return self._save_project_as_dialog()

        return self._save_project_to_path(
            self.current_project_path,
            show_success=True,
        )


    def _save_project_as_dialog(self) -> bool:
        """Solicita un nuevo nombre y guarda el proyecto en /projects."""
        try:
            projects_dir_path = projects_dir(create=True)

            dialog = QInputDialog(self)
            dialog.setWindowTitle("Guardar proyecto como")
            dialog.setLabelText("Nombre del proyecto (se guardará en /projects):")
            dialog.setInputMode(QInputDialog.TextInput)

            if self.current_project_path:
                dialog.setTextValue(os.path.basename(self.current_project_path))

            ok = dialog.exec_()
            nombre = dialog.textValue().strip()

            if not ok or not nombre:
                return False

            if not nombre.lower().endswith(".json"):
                nombre += ".json"

            final_path = str(projects_dir_path / nombre)

            if os.path.exists(final_path):
                # Si Guardar como apunta exactamente al archivo actual, no hace
                # falta una confirmación adicional: equivale a Guardar.
                same_as_current = False
                if self.current_project_path:
                    try:
                        same_as_current = (
                            os.path.abspath(final_path)
                            == os.path.abspath(self.current_project_path)
                        )
                    except Exception:
                        same_as_current = False

                if not same_as_current:
                    reply = self._show_styled_question(
                        "Sobrescribir",
                        f"El proyecto '{nombre}' ya existe.\n¿Desea sobrescribirlo?"
                    )
                    if reply != QMessageBox.Yes:
                        return False

            return self._save_project_to_path(final_path, show_success=True)

        except Exception as e:
            print(f"Error en Guardar como: {e}")
            self._show_styled_message_box(
                "Error",
                f"No se pudo guardar el proyecto:\n{e}",
                QMessageBox.Critical,
            )
            return False


    # Alias temporal para llamadas antiguas internas, si quedara alguna.
    def _save_project_dialog(self):
        return self._save_project_as_dialog()


    def _confirm_pending_changes(self) -> bool:
        """
        Resuelve cambios pendientes antes de cerrar o reemplazar el proyecto.

        Devuelve True si la operación solicitada puede continuar y False si
        debe cancelarse.
        """
        if not self._has_unsaved_changes():
            return True

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Question)
        msg.setWindowTitle("Cambios sin guardar")
        msg.setText(
            "Hay cambios sin guardar en el proyecto.\n"
            "¿Desea guardarlos antes de continuar?"
        )

        btn_save = msg.addButton("Guardar", QMessageBox.AcceptRole)
        btn_discard = msg.addButton("No guardar", QMessageBox.DestructiveRole)
        btn_cancel = msg.addButton("Cancelar", QMessageBox.RejectRole)

        btn_discard.setObjectName("Danger")
        btn_cancel.setObjectName("CancelButton")
        msg.setDefaultButton(btn_save)
        msg.exec_()

        clicked = msg.clickedButton()

        if clicked == btn_save:
            # Si es nuevo se abrirá Guardar como. Si el usuario cancela dicho
            # diálogo o el guardado falla, también se cancela el cierre/apertura.
            return self._save_current_project()

        if clicked == btn_discard:
            return True

        return False


    def _apply_rules_snapshot(self, rules_snapshot):
        """Actualiza la biblioteca asociada al proyecto abierto.

        La integración global de reglas/cobertura se completa en 3.6; aquí solo
        se conserva y restaura el snapshot persistido por el proyecto.
        """
        if not isinstance(rules_snapshot, dict):
            return

        self.rules = deepcopy(rules_snapshot)

        try:
            self.view.current_factors = list(self.rules.get("factores", []) or [])
        except Exception:
            self.view.current_factors = []

        try:
            raw = self.rules.get("metadata_categorias", {}) or {}
            self.view.categories_map = {int(k): v for k, v in raw.items()}
        except Exception:
            self.view.categories_map = {}


    def _restore_active_project_on_startup(self):
        """Continúa el proyecto guardado activo en la sesión compartida.

        No se recuperan cambios descartados ni estados temporales de la cámara:
        el editor reconstruye el documento persistido desde el archivo JSON.
        """
        if self.session is None:
            return
        path = self.session.current_project_path
        if not path or not self.session.project_valid:
            return

        # El editor se crea en blanco; no debe ofrecer guardar antes de abrir
        # automáticamente el documento que ya validó la ventana de inicio.
        if not self._load_project_from_path(
            path, confirm_pending_changes=False, show_success=False
        ):
            # No mantener en la sesión la referencia a un archivo cuya
            # reconstrucción falló; el usuario puede seleccionar otro archivo.
            self.session.clear_project_state()

    def _restore_canvas_dimensions_from_project(self, project_data):
        """Conserva el rectangulo del lienzo declarado por un proyecto sin plano.

        QGraphicsScene calcula automaticamente sus limites a partir de los items
        cuando no se le asigna un sceneRect explicito. Esa extension depende de
        las figuras y no representa necesariamente el tamano del lienzo guardado.
        El ajuste es documental; no desplaza ni modifica geometria de factores.

        Con plano base, DrawingView mantiene su propia extension basada en la
        imagen, de modo que esta funcion no cambia el centrado ya validado.
        """
        if not isinstance(project_data, dict) or project_data.get("background_image"):
            return

        try:
            width = float(project_data["canvas_width"])
            height = float(project_data["canvas_height"])
        except (KeyError, TypeError, ValueError):
            return

        if not (math.isfinite(width) and math.isfinite(height)):
            return
        if width <= 0.0 or height <= 0.0:
            return

        # El esquema de proyecto guarda dimensiones, no origen del rectangulo.
        # Por convencion el origen documental del lienzo es (0, 0).
        self.view.scene.setSceneRect(0.0, 0.0, width, height)

    def _new_project(self):
        """Inicia un documento nuevo, separado del proyecto guardado activo."""
        if not self._confirm_pending_changes():
            return False

        try:
            self._set_view_mode("2d")
            self._apply_rules_snapshot({})
            self.view.reset_layer_visibility(sync=False)
            # load_scene_from_data no borra por sí solo file_path si el nuevo
            # escenario carece de plano: hay que quitarlo explícitamente.
            self.view.file_path = None
            self.view.load_scene_from_data({
                "version": "2.1", "canvas_width": 1200,
                "canvas_height": 900, "items": [], "factors": [],
            })
            self.view.file_path = None
            self.view.scene.setSceneRect(0.0, 0.0, 1200.0, 900.0)
            self._on_selected_shape_changed(None)
            self.current_project_path = None
            if self.session is not None:
                self.session.clear_project_state()
            self.undo_stack.clear()
            self._capture_clean_project_snapshot()
            self._update_window_title()
            self._apply_tool("Selección", source="internal")
            self.statusBar().showMessage("Nuevo proyecto listo para editar.", 6000)
            return True
        except Exception as exc:
            self._show_styled_message_box(
                "Error", f"No se pudo iniciar el proyecto nuevo:\n{exc}",
                QMessageBox.Critical,
            )
            return False

    def _load_project_from_path(
        self, path: str, *, confirm_pending_changes: bool = True,
        show_success: bool = True,
    ) -> bool:
        """Carga un JSON en DrawingFrame, desde Inicio o desde Opciones.

        En un documento activo, solo reemplaza el contenido tras la decisión
        explícita del usuario sobre posibles cambios sin guardar.
        """
        if not path:
            return False

        if confirm_pending_changes and not self._confirm_pending_changes():
            return False

        was_stacked = (
            self.stacked_view is not None
            and self.central_stack.currentWidget() is self.stacked_view
        )

        try:
            path = os.path.abspath(os.path.expanduser(str(path)))
            project_data = self.project_repository.load(path)

            if "rules" in project_data:
                self._apply_rules_snapshot(project_data.get("rules", {}))

            self.view.reset_layer_visibility(sync=False)
            # Una apertura SIN plano no debe heredar la referencia de la
            # imagen del proyecto anterior.
            self.view.file_path = None
            self.view.load_scene_from_data(
                project_data,
                project_base_dir=self.project_repository.project_base_dir(path),
            )
            # Restaurar las dimensiones almacenadas antes de establecer la
            # linea base limpia y antes de generar un nuevo guardado.
            self._restore_canvas_dimensions_from_project(project_data)
            self._on_selected_shape_changed(None)
            self.current_project_path = path

            try:
                self.undo_stack.clear()
            except Exception:
                pass

            self._update_project_session()
            self._capture_clean_project_snapshot()
            self._update_window_title()

            if show_success:
                self._show_styled_message_box(
                    "Proyecto", "Proyecto cargado correctamente."
                )

            if was_stacked and self.stacked_view is not None:
                def _refresh_loaded_project_3d():
                    try:
                        if (
                            self.stacked_view is not None
                            and self.central_stack.currentWidget() is self.stacked_view
                        ):
                            self.stacked_view.refresh_from_model(preserve_camera=False)
                    except Exception as exc:
                        print(f"[stacked view] No se pudo refrescar tras abrir proyecto: {exc}")

                QTimer.singleShot(0, _refresh_loaded_project_3d)

            return True

        except ProjectRepositoryError as exc:
            print(f"Error abriendo: {exc}")
            self._show_styled_message_box(
                "Error", f"No se pudo abrir:\n{exc}", QMessageBox.Critical
            )
        except Exception as exc:
            print(f"Error abriendo: {exc}")
            import traceback
            traceback.print_exc()
            self._show_styled_message_box(
                "Error", f"No se pudo abrir:\n{exc}", QMessageBox.Critical
            )
        return False

    def _open_project_dialog(self):
        """Permite seleccionar otro documento desde el editor."""
        path, _ = QFileDialog.getOpenFileName(
            self, "Abrir proyecto", "", "Proyecto (*.json)"
        )
        if path:
            return self._load_project_from_path(path)
        return False

    def _show_styled_message_box(self, title, text, icon=QMessageBox.Information):
        """
        Muestra un cartel de aviso/error usando el estilo global (styles.py)
        """
        msg = QMessageBox(self)
        msg.setIcon(icon)
        msg.setWindowTitle(title)
        msg.setText(text)
        # El estilo y los colores los toma automáticamente de tu styles.py
        msg.addButton(QMessageBox.Ok)
        msg.exec_()

    def _show_styled_question(self, title, text):
        """
        Muestra un diálogo de pregunta (Yes/No) con estilo oscuro.
        Devuelve QMessageBox.Yes o QMessageBox.No
        """
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Question)
        msg.setWindowTitle(title)
        msg.setText(text)

        # 1. Estilo Fusion necesario para QSS
        msg.setStyle(QStyleFactory.create("Fusion"))

        # 3. Botones
        yes_btn = msg.addButton(QMessageBox.Yes)
        # --- AQUÍ TAMBIÉN LE AGREGAMOS EL COLOR ROJO ---
        yes_btn.setObjectName("Danger")

        no_btn = msg.addButton(QMessageBox.No)

        msg.setDefaultButton(no_btn)
        msg.exec_()

        return QMessageBox.Yes if msg.clickedButton() == yes_btn else QMessageBox.No

    def closeEvent(self, event):
        # Antes de cerrar, proteger cualquier cambio real del documento.
        if not self._confirm_pending_changes():
            event.ignore()
            return

        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("state", self.saveState())

        self.closed.emit()
        event.accept()

    def _get_current_edge_value_from_input(self):
        """
        Lee el valor actual del campo de borde.
        Si el campo está vacío o es inválido, devuelve None.
        """
        text = self.input_value.text().strip()

        if not text:
            return None

        try:
            return float(text)
        except ValueError:
            return None


    def _update_edge_preview(self, value):
        """
        Actualiza el texto informativo del valor/color activo.
        """
        try:
            v = float(value)
        except Exception:
            v = 0.0

        color_name = "rojo" if v > 0 else ("azul" if v < 0 else "cian")

        if hasattr(self, "lbl_edge_preview"):
            self.lbl_edge_preview.setText(
                f"Próximo tramo: {color_name} | valor: {v:g}"
            )


    def _apply_edge_value_to_selected_shape(self):
        """
        Aplica el valor de borde actual a todos los segmentos de la figura seleccionada.
        """
        value = self._get_current_edge_value_from_input()

        if value is None:
            QMessageBox.warning(
                self,
                "Valor inválido",
                "Ingrese un valor numérico de borde antes de aplicarlo."
            )
            return

        try:
            width = float(self.sp_width.value())
        except Exception:
            width = 2.0

        ok = self.view.apply_edge_value_to_selected_shape(value, width=width)

        if not ok:
            QMessageBox.information(
                self,
                "Sin figura seleccionada",
                "Seleccione una figura antes de aplicar el valor de borde."
            )
            return

        self.statusBar().showMessage(
            "Valor de borde aplicado a toda la figura seleccionada.",
            3000
        )

    def _current_freehand_item(self):
        """
        Devuelve la figura Freehand actualmente seleccionada o activa.
        """
        item = getattr(self.view, "_selected_shape", None)

        if item is None:
            item = getattr(self.view, "editable_item", None)

        if item is None:
            return None

        if getattr(item, "_shape_type", None) != "Freehand":
            return None

        return item


    def _confirm_freehand_simplification_change(self, item) -> bool:
        """
        Confirma preventivamente cambios de simplificación en una Freehand
        que ya tiene valores de borde personalizados.

        Devuelve:
        - True  -> el usuario acepta continuar.
        - False -> el usuario cancela el cambio.
        """
        if item is None:
            return True

        if getattr(item, "_shape_type", None) != "Freehand":
            return True

        try:
            has_custom_edges = item.has_custom_edge_values()
        except Exception:
            has_custom_edges = False

        if not has_custom_edges:
            return True

        resp = QMessageBox.warning(
            self,
            "Cambio de simplificación",
            "Esta figura Freehand tiene valores de borde personalizados.\n\n"
            "Si modifica el detalle del contorno, la distancia mínima o RDP, "
            "los segmentos base pueden reconstruirse y algunos valores de borde "
            "editados pueden reiniciarse o redistribuirse.\n\n"
            "Se recomienda ajustar primero la forma y luego editar los valores de borde.\n\n"
            "¿Desea continuar igualmente?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        return resp == QMessageBox.Yes

    def _restore_freehand_controls_from_defaults(self):
        """
        Sincroniza el panel Freehand con los parámetros por defecto de creación.

        Se utiliza al pasar desde la edición/selección de una figura existente
        a la herramienta ``Forma libre``. De esta manera el panel representa
        exactamente los valores con los que se creará la próxima figura y no
        conserva visualmente parámetros pertenecientes a la selección anterior.
        """
        widgets = [
            getattr(self, "spin_min", None),
            getattr(self, "spin_rdp", None),
            getattr(self, "spin_chaikin", None),
            getattr(self, "cmb_freehand_preset", None),
        ]

        for w in widgets:
            if w is not None:
                try:
                    w.blockSignals(True)
                except Exception:
                    pass

        try:
            if hasattr(self, "spin_min"):
                self.spin_min.setValue(
                    float(getattr(self.view, "freehand_min_step_default", 2.0))
                )

            if hasattr(self, "spin_rdp"):
                self.spin_rdp.setValue(
                    float(getattr(self.view, "freehand_rdp_eps_default", 3.0))
                )

            if hasattr(self, "spin_chaikin"):
                self.spin_chaikin.setValue(
                    int(getattr(self.view, "freehand_chaikin_default", 0))
                )

        finally:
            for w in widgets:
                if w is not None:
                    try:
                        w.blockSignals(False)
                    except Exception:
                        pass

        try:
            self._sync_preset_combo_from_values()
        except Exception:
            pass


    def _restore_freehand_controls_from_item(self, item):
        """
        Restaura los controles del panel Freehand con los valores reales
        de la figura seleccionada, sin disparar señales.
        """
        if item is None:
            return

        widgets = [
            getattr(self, "spin_min", None),
            getattr(self, "spin_rdp", None),
            getattr(self, "spin_chaikin", None),
            getattr(self, "cmb_freehand_preset", None),
        ]

        for w in widgets:
            if w is not None:
                try:
                    w.blockSignals(True)
                except Exception:
                    pass

        try:
            if hasattr(self, "spin_min"):
                self.spin_min.setValue(float(getattr(item, "min_step", 2.0)))

            if hasattr(self, "spin_rdp"):
                self.spin_rdp.setValue(float(getattr(item, "rdp_eps", 3.0)))

            if hasattr(self, "spin_chaikin"):
                self.spin_chaikin.setValue(int(getattr(item, "chaikin", 0)))

        finally:
            for w in widgets:
                if w is not None:
                    try:
                        w.blockSignals(False)
                    except Exception:
                        pass

        try:
            self._sync_preset_combo_from_values()
        except Exception:
            pass

    def _set_freehand_attr_without_confirmation(self, attr_name: str, value):
        """
        Aplica un parámetro Freehand sin mostrar confirmación.
        Se usa cuando la confirmación ya fue realizada previamente,
        por ejemplo al aplicar un preset.
        """
        item = self._current_freehand_item()

        if item is None:
            if attr_name == "min_step":
                self.view.freehand_min_step_default = float(value)
            elif attr_name == "rdp_eps":
                self.view.freehand_rdp_eps_default = float(value)
            elif attr_name == "chaikin":
                self.view.freehand_chaikin_default = int(value)
            return

        if attr_name == "min_step":
            if hasattr(item, "set_min_step"):
                item.set_min_step(float(value))
            else:
                item.min_step = float(value)

        elif attr_name == "rdp_eps":
            if hasattr(item, "set_rdp_eps"):
                item.set_rdp_eps(float(value))
            else:
                item.rdp_eps = float(value)

        elif attr_name == "chaikin":
            if hasattr(item, "set_chaikin"):
                item.set_chaikin(int(value))
            else:
                item.chaikin = int(value)

        try:
            self.view.show_intersections()
        except Exception:
            pass

