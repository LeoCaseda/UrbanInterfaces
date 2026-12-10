import sys
import os
import pandas as pd  
import json
import copy
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QMenuBar, QAction, QComboBox, QLabel, QPushButton, QFrame, 
    QGridLayout, QSizePolicy, QStyleFactory, QInputDialog, 
    QMessageBox, QScrollArea, QFileDialog, QDoubleSpinBox,
    QDialog, QDialogButtonBox, QToolButton, QAbstractButton,
    QAbstractItemView, QAbstractSpinBox, QLineEdit, QScrollBar
)
from PyQt5.QtCore import pyqtSignal, Qt, QSettings, QEvent
from PyQt5.QtGui import QIcon
from .dialogs.custom_file_dialog import CustomFileSelector as QFileDialog

# Importar funciones de gestión de datos
from ..utils.component_catalog import (
    get_default_factors_dict,
    get_default_factors_strings
)

from ..utils.paths import project_root, resource_path, rules_dir
from ..application.services.rule_requirement_service import RuleRequirementService
from .guided_tour import launch_guided_tour, offer_tour_once

PROJECT_ROOT = str(project_root())

# --- MAPEOS NUMÉRICOS ---
OP_MAP = {">": 1, "<": -1, "=": 0}
OP_MAP_INV = {1: ">", -1: "<", 0: "="}

# Mapeo de los 5 factores de la matriz a índices 1-5
MATRIZ_MAP = {
    "Masa Critica": 1, 
    "Orden": 2, 
    "Calidad": 3, 
    "entropia": 4, 
    "Diversidad": 5
}
MATRIZ_MAP_INV = {v: k for k, v in MATRIZ_MAP.items()}


class ConnectorRow(QWidget):
    """Fila que contiene solo el conector lógico (AND, OR, XOR)."""
    connectorChanged = pyqtSignal()
    def __init__(self, parent=None, expanded=False):
        super().__init__(parent)
        self.expanded = bool(expanded)
        self.setObjectName("ConnectorRow")
        layout = QHBoxLayout(self)
        # En la matriz compacta el conector ocupa una franja baja para que
        # entren dos condiciones completas en el área visible de cada celda.
        if self.expanded:
            layout.setContentsMargins(0, 2, 0, 2)
        else:
            layout.setContentsMargins(0, 0, 0, 0)
        layout.setAlignment(Qt.AlignCenter)
        
        self.combo = QComboBox()
        self.combo.addItems(["AND", "OR", "XOR"])
        self.combo.setFixedWidth(82 if self.expanded else 70)
        self.combo.setMinimumHeight(29 if self.expanded else 20)
        self.combo.setObjectName("ConnectorCombo")
        self.combo.setToolTip("Conector lógico entre condiciones")
        self.combo.setAccessibleName("Conector lógico")
        self.combo.currentTextChanged.connect(lambda: self.connectorChanged.emit())
        layout.addWidget(self.combo)

    def get_connector(self):
        return self.combo.currentText()

    def set_connector(self, text):
        self.combo.setCurrentText(str(text))


class ConditionRow(QWidget):
    """Fila individual de una regla: [efecto] si [propiedad] [tendencia]."""
    op1Changed = pyqtSignal()
    changed = pyqtSignal()

    def __init__(self, factor_list, parent=None, expanded=False):
        super().__init__(parent)
        self.expanded = bool(expanded)
        self.setObjectName("ConditionRow")

        layout = QHBoxLayout(self)
        if self.expanded:
            layout.setContentsMargins(2, 2, 2, 2)
        else:
            layout.setContentsMargins(1, 0, 1, 0)
        layout.setSpacing(8 if self.expanded else 3)

        combo_height = 30 if self.expanded else 20
        operator_width = 58 if self.expanded else 46

        self.combo_op1 = QComboBox()
        self.combo_op1.addItems([">", "<", "="])
        self.combo_op1.setMinimumWidth(operator_width)
        self.combo_op1.setMinimumHeight(combo_height)
        self.combo_op1.setToolTip("Efecto que produce la propiedad de la fila")
        self.combo_op1.setAccessibleName("Efecto de la condición")
        self.combo_op1.currentTextChanged.connect(lambda: self.op1Changed.emit())
        self.combo_op1.currentTextChanged.connect(lambda: self.changed.emit())

        self.lbl_si = QLabel("si")
        self.lbl_si.setObjectName("SiLabel")
        self.lbl_si.setAlignment(Qt.AlignCenter)
        self.lbl_si.setMinimumWidth(24 if self.expanded else 20)

        self.combo_factor = QComboBox()
        self.combo_factor.addItems(factor_list)
        self.combo_factor.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.combo_factor.setMinimumWidth(145 if self.expanded else 82)
        self.combo_factor.setMinimumHeight(combo_height)
        self.combo_factor.setToolTip("Propiedad del primer componente que se evalúa")
        self.combo_factor.setAccessibleName("Propiedad evaluada")
        self.combo_factor.currentTextChanged.connect(lambda: self.changed.emit())

        self.combo_op2 = QComboBox()
        self.combo_op2.addItems([">", "<", "="])
        self.combo_op2.setMinimumWidth(operator_width)
        self.combo_op2.setMinimumHeight(combo_height)
        self.combo_op2.setToolTip("Tendencia que debe presentar la propiedad")
        self.combo_op2.setAccessibleName("Tendencia de la condición")
        self.combo_op2.currentTextChanged.connect(lambda: self.changed.emit())

        layout.addWidget(self.combo_op1)
        layout.addWidget(self.lbl_si)
        layout.addWidget(self.combo_factor, 1)
        layout.addWidget(self.combo_op2)

    def get_data(self):
        """Retorna un diccionario con los valores de texto de la condición."""
        return {
            "op1": self.combo_op1.currentText(),
            "target": self.combo_factor.currentText(),
            "op2": self.combo_op2.currentText()
        }

    def set_data(self, data):
        """Establece los valores de una condición, admitiendo formatos históricos."""
        op1 = data.get("op1")
        target = data.get("target")
        op2 = data.get("op2")

        op1 = OP_MAP_INV.get(op1, op1)
        target = MATRIZ_MAP_INV.get(target, target)
        op2 = OP_MAP_INV.get(op2, op2)

        if op1 not in (">", "<", "="):
            op1 = "="
        if target not in self.combo_factor_items():
            target = "Masa Critica"
        if op2 not in (">", "<", "="):
            op2 = "="

        self.combo_op1.setCurrentText(str(op1))
        self.combo_factor.setCurrentText(str(target))
        self.combo_op2.setCurrentText(str(op2))

    def combo_factor_items(self):
        return [self.combo_factor.itemText(i) for i in range(self.combo_factor.count())]


class MatrixCellWidget(QWidget):
    """Celda editable: un clic selecciona y un doble clic abre el editor ampliado."""
    rulesChanged = pyqtSignal()

    def __init__(
        self,
        factor_list,
        parent=None,
        cell_title="Celda de la matriz",
        expanded=False,
        show_expand_button=True,
    ):
        super().__init__(parent)
        self.factor_list = list(factor_list)
        self.cell_title = str(cell_title or "Celda de la matriz")
        self.expanded = bool(expanded)
        self._loading = False
        self.setObjectName("MatrixCell")
        # La selección se realiza explícitamente con clic; no depende del hover.
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        # La vista compacta reserva espacio para dos condiciones y su conector
        # lógico. Las celdas con más reglas conservan el desplazamiento interno.
        self.setMinimumHeight(300 if self.expanded else 168)

        main_layout = QVBoxLayout(self)
        if self.expanded:
            main_layout.setContentsMargins(7, 6, 7, 6)
        else:
            main_layout.setContentsMargins(4, 4, 4, 4)
        main_layout.setSpacing(7 if self.expanded else 3)

        # Parámetros de la relación. En la matriz se mantienen abreviados para
        # no reducir el espacio de las celdas; el editor ampliado usa los nombres completos.
        header_layout = QHBoxLayout()
        header_layout.setSpacing(7 if self.expanded else 4)

        self.lbl_int = QLabel("Intensidad" if self.expanded else "Int.")
        self.lbl_int.setObjectName("MatrixControlLabel")
        self.lbl_int.setToolTip("Intensidad de la influencia")
        self.combo_int = QComboBox()
        self.combo_int.addItems(["20%", "40%", "60%", "80%", "100%"])
        self.combo_int.setCurrentText("100%")
        self.combo_int.setMinimumWidth(96 if self.expanded else 62)
        self.combo_int.setMinimumHeight(30 if self.expanded else 23)
        self.combo_int.setAccessibleName("Intensidad de la relación")
        self.combo_int.currentTextChanged.connect(self._emit_rules_changed)

        self.lbl_prob = QLabel("Probabilidad" if self.expanded else "Prob.")
        self.lbl_prob.setObjectName("MatrixControlLabel")
        self.lbl_prob.setToolTip("Probabilidad de que se active la influencia")
        self.combo_prob = QComboBox()
        self.combo_prob.addItems(["25%", "50%", "75%", "100%"])
        self.combo_prob.setCurrentText("100%")
        self.combo_prob.setMinimumWidth(96 if self.expanded else 62)
        self.combo_prob.setMinimumHeight(30 if self.expanded else 23)
        self.combo_prob.setAccessibleName("Probabilidad de la relación")
        self.combo_prob.currentTextChanged.connect(self._emit_rules_changed)

        header_layout.addWidget(self.lbl_int)
        header_layout.addWidget(self.combo_int)
        header_layout.addWidget(self.lbl_prob)
        header_layout.addWidget(self.combo_prob)

        self.btn_expand = None
        if show_expand_button and not self.expanded:
            self.btn_expand = QToolButton(self)
            self.btn_expand.setObjectName("MatrixExpandButton")
            self.btn_expand.setText("↗")
            self.btn_expand.setToolTip("Abrir el editor ampliado de esta celda")
            self.btn_expand.setAccessibleName("Ampliar editor de celda")
            self.btn_expand.setFixedSize(27, 27)
            self.btn_expand.clicked.connect(self.open_expanded_editor)
            header_layout.addWidget(self.btn_expand)

        main_layout.addLayout(header_layout)

        # Área de condiciones. El estado vacío deja explícito que la celda no
        # tiene reglas, en lugar de presentar un espacio aparentemente roto.
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setObjectName("CellScrollArea")
        self.scroll_area.setMinimumHeight(220 if self.expanded else 84)

        self.scroll_content = QWidget()
        self.scroll_content.setObjectName("CellScrollContent")
        self.rows_layout = QVBoxLayout(self.scroll_content)
        if self.expanded:
            self.rows_layout.setContentsMargins(2, 2, 2, 2)
        else:
            self.rows_layout.setContentsMargins(1, 1, 1, 1)
        self.rows_layout.setSpacing(6 if self.expanded else 2)

        self.empty_label = QLabel("Sin condiciones configuradas")
        self.empty_label.setObjectName("MatrixEmptyState")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.setWordWrap(True)
        self.rows_layout.addWidget(self.empty_label)
        self.rows_layout.addStretch(1)
        self.scroll_area.setWidget(self.scroll_content)

        # Acciones con etiquetas comprensibles, también en la vista compacta.
        btns_layout = QHBoxLayout()
        btns_layout.setSpacing(6)

        self.btn_add = QPushButton("＋ Agregar condición" if self.expanded else "+ Agregar")
        self.btn_add.setObjectName("MatrixAddButton")
        self.btn_add.setToolTip("Agregar una condición a esta celda")
        self.btn_add.setAccessibleName("Agregar condición")
        self.btn_add.clicked.connect(self.add_condition_row)

        self.btn_del = QPushButton("− Quitar última" if self.expanded else "− Quitar")
        self.btn_del.setObjectName("MatrixRemoveButton")
        self.btn_del.setToolTip("Eliminar la última condición y su conector asociado")
        self.btn_del.setAccessibleName("Quitar última condición")
        self.btn_del.clicked.connect(self.remove_last_row)

        btns_layout.addWidget(self.btn_add)
        btns_layout.addWidget(self.btn_del)
        main_layout.addWidget(self.scroll_area, 1)
        main_layout.addLayout(btns_layout)

        # Los controles hijos reciben sus propios eventos de mouse. Se instala
        # un filtro para que cualquier clic dentro de la celda la seleccione,
        # sin interceptar la interacción normal con combos y botones.
        self._install_matrix_interaction_filters()

    def _install_matrix_interaction_filters(self, root=None):
        """Instala el filtro en la celda y en sus descendientes actuales."""
        root = self if root is None else root
        if root is not self:
            root.installEventFilter(self)
        for child in root.findChildren(QWidget):
            child.installEventFilter(self)

    @staticmethod
    def _is_interactive_target(watched):
        """Los controles mantienen su uso normal y no abren el editor por doble clic."""
        return isinstance(
            watched,
            (QComboBox, QAbstractButton, QAbstractItemView,
             QAbstractSpinBox, QLineEdit, QScrollBar),
        )

    def _notify_matrix_selection(self):
        """Informa al editor principal que esta celda fue seleccionada."""
        host_window = self.window()
        if hasattr(host_window, "_set_active_matrix_cell"):
            host_window._set_active_matrix_cell(self)

    def eventFilter(self, watched, event):
        """Selecciona ante clics en descendientes y abre al doble clic en áreas neutras."""
        if event.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
            if event.button() == Qt.LeftButton:
                self._notify_matrix_selection()
                if (
                    event.type() == QEvent.MouseButtonDblClick
                    and not self.expanded
                    and not self._is_interactive_target(watched)
                ):
                    self.open_expanded_editor()
                    return True
        return super().eventFilter(watched, event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._notify_matrix_selection()
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and not self.expanded:
            self._notify_matrix_selection()
            self.open_expanded_editor()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def _emit_rules_changed(self, *args):
        if not self._loading:
            self.rulesChanged.emit()

    def _refresh_empty_state(self):
        self.empty_label.setVisible(not self.has_conditions())

    def has_conditions(self):
        """Devuelve True si hay al menos una condición real en la celda."""
        for i in range(self.rows_layout.count()):
            w = self.rows_layout.itemAt(i).widget()
            if isinstance(w, ConditionRow):
                return True
        return False

    def add_condition_row(self):
        """Agrega una condición y, si corresponde, su conector lógico previo."""
        connector = None
        if self.has_conditions():
            connector = ConnectorRow(expanded=self.expanded)
            connector.connectorChanged.connect(self.enforce_or_logic)
            connector.connectorChanged.connect(self._emit_rules_changed)
            self.rows_layout.insertWidget(self.rows_layout.count() - 1, connector)

        condition = ConditionRow(self.factor_list, expanded=self.expanded)
        condition.op1Changed.connect(self.enforce_or_logic)
        condition.changed.connect(self._emit_rules_changed)
        self.rows_layout.insertWidget(self.rows_layout.count() - 1, condition)

        # Las filas se crean dinámicamente; también deben participar de la
        # selección por clic sin bloquear sus combos.
        if connector is not None:
            self._install_matrix_interaction_filters(connector)
        self._install_matrix_interaction_filters(condition)

        self._refresh_empty_state()
        self.enforce_or_logic()
        self._emit_rules_changed()
        return condition, connector

    def enforce_or_logic(self):
        """Mantiene el operador inicial común cuando dos condiciones usan AND."""
        widgets = []
        for i in range(self.rows_layout.count()):
            w = self.rows_layout.itemAt(i).widget()
            if isinstance(w, (ConditionRow, ConnectorRow)):
                widgets.append(w)

        current_enforced_op1 = None
        for i, w in enumerate(widgets):
            if isinstance(w, ConditionRow):
                if current_enforced_op1 is not None:
                    w.combo_op1.blockSignals(True)
                    w.combo_op1.setCurrentText(current_enforced_op1)
                    w.combo_op1.setEnabled(False)
                    w.combo_op1.blockSignals(False)
                else:
                    w.combo_op1.setEnabled(True)

                if i + 1 < len(widgets) and isinstance(widgets[i + 1], ConnectorRow):
                    if widgets[i + 1].get_connector() == "AND":
                        current_enforced_op1 = w.combo_op1.currentText()
                    else:
                        current_enforced_op1 = None

    def remove_last_row(self):
        """Elimina la última condición y su conector asociado, si existe."""
        last_condition_index = None
        for i in range(self.rows_layout.count() - 1, -1, -1):
            if isinstance(self.rows_layout.itemAt(i).widget(), ConditionRow):
                last_condition_index = i
                break

        if last_condition_index is None:
            return

        item = self.rows_layout.takeAt(last_condition_index)
        if item.widget():
            item.widget().deleteLater()

        # El conector que precedía a la última condición deja de ser necesario.
        if last_condition_index - 1 >= 0:
            previous = self.rows_layout.itemAt(last_condition_index - 1)
            if previous and isinstance(previous.widget(), ConnectorRow):
                removed = self.rows_layout.takeAt(last_condition_index - 1)
                if removed.widget():
                    removed.widget().deleteLater()

        self.enforce_or_logic()
        self._refresh_empty_state()
        self._emit_rules_changed()

    def clear_all_rows(self):
        """Elimina reglas y conectores, conservando el mensaje vacío y el stretch."""
        while self.rows_layout.count() > 2:
            item = self.rows_layout.takeAt(1)
            if item.widget():
                item.widget().deleteLater()
        self.empty_label.show()

    def get_cell_rules(self):
        """Devuelve la lista mixta de reglas y conectores en formato de interfaz."""
        data = []
        for i in range(self.rows_layout.count()):
            item = self.rows_layout.itemAt(i)
            widget = item.widget() if item else None
            if isinstance(widget, ConditionRow):
                data.append(widget.get_data())
            elif isinstance(widget, ConnectorRow):
                data.append(widget.get_connector())
        return data

    def get_meta_values(self):
        try:
            int_val = float(self.combo_int.currentText().replace('%', '')) / 100.0
        except (TypeError, ValueError):
            int_val = 1.0
        try:
            prob_val = float(self.combo_prob.currentText().replace('%', '')) / 100.0
        except (TypeError, ValueError):
            prob_val = 1.0
        return int_val, prob_val

    def set_meta_values(self, int_val, prob_val):
        i_str = f"{int(float(int_val) * 100)}%"
        p_str = f"{int(float(prob_val) * 100)}%"
        self.combo_int.setCurrentText(i_str)
        self.combo_prob.setCurrentText(p_str)

    def set_cell_rules(self, items, int_val=1.0, prob_val=1.0, *, emit=True):
        """Carga reglas históricas o v2 sin cambiar su estructura persistida."""
        self._loading = True
        try:
            self.clear_all_rows()
            self.set_meta_values(int_val, prob_val)
            pending_connector = None

            for item in items or []:
                condition_data = None
                if isinstance(item, dict):
                    condition_data = item
                elif isinstance(item, (list, tuple)) and len(item) == 3:
                    condition_data = {
                        "op1": item[0],
                        "target": item[1],
                        "op2": item[2],
                    }
                elif isinstance(item, str) and item.upper() in ("AND", "OR", "XOR"):
                    pending_connector = item.upper()
                    continue

                if condition_data is None:
                    continue

                condition, connector = self.add_condition_row()
                if connector is not None and pending_connector:
                    connector.set_connector(pending_connector)
                pending_connector = None
                condition.set_data(condition_data)

            self.enforce_or_logic()
        finally:
            self._loading = False

        self._refresh_empty_state()
        if emit:
            self.rulesChanged.emit()

    def setEnabled(self, enabled):
        super().setEnabled(enabled)
        self.setProperty("disabled", not enabled)
        self.btn_add.setVisible(enabled)
        self.btn_del.setVisible(enabled)
        if self.btn_expand is not None:
            self.btn_expand.setVisible(enabled)
        self.style().unpolish(self)
        self.style().polish(self)

    def open_expanded_editor(self):
        """Abre una copia ampliada y conserva seleccionada la relación al cerrar."""
        if not self.isEnabled() or self.expanded:
            return

        self._notify_matrix_selection()

        self.setProperty("editing", True)
        self.style().unpolish(self)
        self.style().polish(self)
        try:
            dialog = MatrixCellEditorDialog(
                factor_list=self.factor_list,
                cell_title=self.cell_title,
                cell_rules=self.get_cell_rules(),
                meta_values=self.get_meta_values(),
                parent=self.window(),
            )
            if dialog.exec_() == QDialog.Accepted:
                self.set_cell_rules(
                    dialog.editor.get_cell_rules(),
                    *dialog.editor.get_meta_values(),
                    emit=True,
                )
        finally:
            self.setProperty("editing", False)
            self.style().unpolish(self)
            self.style().polish(self)
            # La selección queda persistente al aplicar o cancelar el diálogo.


class MatrixCellEditorDialog(QDialog):
    """Editor de detalle de una celda; trabaja sobre una copia hasta aplicar."""

    def __init__(self, factor_list, cell_title, cell_rules, meta_values, parent=None):
        super().__init__(parent)
        self.setObjectName("MatrixCellEditorDialog")
        self.setWindowTitle(f"Editar celda · {cell_title}")
        self.setMinimumSize(780, 540)
        self.resize(900, 620)
        self.setSizeGripEnabled(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)

        title = QLabel(str(cell_title))
        title.setObjectName("MatrixEditorTitle")
        layout.addWidget(title)

        help_label = QLabel(
            "Configurá las condiciones de esta celda. La fila representa la propiedad "
            "que ejerce la influencia y la columna la propiedad que recibe el efecto. "
            "Los cambios se aplican a la matriz únicamente al confirmar."
        )
        help_label.setObjectName("MatrixEditorHelp")
        help_label.setWordWrap(True)
        layout.addWidget(help_label)

        self.editor = MatrixCellWidget(
            factor_list,
            cell_title=cell_title,
            expanded=True,
            show_expand_button=False,
        )
        self.editor.set_cell_rules(cell_rules, *meta_values, emit=False)
        layout.addWidget(self.editor, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Aplicar cambios")
        buttons.button(QDialogButtonBox.Save).setObjectName("Primary")
        buttons.button(QDialogButtonBox.Cancel).setText("Cancelar")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class AutoreforzanteCellWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("MatrixCell")
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        lbl = QLabel("PROPIEDAD\nAUTOREFORZANTE")
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setWordWrap(True)
        lbl.setObjectName("MatrixDiagText")
        layout.addWidget(lbl)


class FactorCardFrame(QFrame):
    doubleClicked = pyqtSignal(str) 
    def __init__(self, factor_text: str, parent=None):
        super().__init__(parent)
        self.factor_text = factor_text
        self.setObjectName("FactorCard")
        self.setFrameShape(QFrame.StyledPanel)
        card_layout = QVBoxLayout(self)
        self.label = QLabel(factor_text)
        self.label.setWordWrap(True)
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setObjectName("FactorLabel")
        card_layout.addWidget(self.label)
        self.setMinimumHeight(60)
        self.setMinimumWidth(100)

    def mouseDoubleClickEvent(self, event):
        self.doubleClicked.emit(self.factor_text)
        event.accept()
    def set_text(self, new_text):
        self.factor_text = new_text
        self.label.setText(new_text)

class CoefficientCellWidget(QWidget):
    def __init__(self, label_text, parent=None):
        super().__init__(parent)
        self.setObjectName("MatrixCell") 
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(5)
        
        self.lbl_title = QLabel(label_text)
        self.lbl_title.setObjectName("MatrixDiagText")
        self.lbl_title.setAlignment(Qt.AlignCenter)
        self.lbl_title.setWordWrap(True)
    
        layout.addWidget(self.lbl_title)

    def get_value(self):
        # Retorna 1.0 por defecto para que no explote el guardado del JSON de los archivos anteriores
        return 1.0

    def set_value(self, val):
        # No hacemos nada porque ya no hay interfaz para mostrar este número
        pass


class RulesFrameWindow(QMainWindow):
    closed = pyqtSignal()
    projectRulesCommitted = pyqtSignal(dict)
    
    _session_cache = None

    def __init__(self, parent=None):
        super().__init__(parent)
        
        self.setWindowTitle("Editor de Reglas y Combinaciones")
        # Evita que la matriz y sus controles se compriman al restaurar la ventana.
        self.setMinimumSize(1280, 720)
        self.setWindowState(Qt.WindowMaximized)
        
        self.current_file_path = None

        # Modo asociado a un proyecto (integración 3.6). En este modo solo se
        # navegan las relaciones requeridas por el alcance activo.
        self.project_scope_mode = False
        self.required_rule_keys = set()
        self._required_pairs = []
        self._required_pair_index = 0
        self._project_rules_result = None
        self.rule_requirement_service = RuleRequirementService()

        self.factores = get_default_factors_strings()
        self.factor_categories = get_default_factors_dict()

        self.matriz_factors = ["Masa Critica", "Orden", "Calidad", "entropia", "Diversidad"]
        self.all_combinations_data = {} 
        self.matriz_widgets = {} 
        self.matrix_row_headers = {}
        self.matrix_column_headers = {}
        # La selección permanece hasta que se elige otra celda o cambia la matriz.
        self._selected_matrix_cell = None
        self._selected_matrix_coordinate = None
        self.factores_visibles = False
        self.factores_widgets = []
        
        self._init_ui()
        self._set_icon()
        
        self.current_f1_text = self.combo_f1.currentText()
        self.current_f2_text = self.combo_f2.currentText()
        
        self.combo_f1.currentIndexChanged.connect(self._on_combo_changed)
        self.combo_f2.currentIndexChanged.connect(self._on_combo_changed)
        
        self._try_autoload_state()
        self._load_current_grid_from_memory()
        self.last_saved_state = self._get_current_state_string()
        self._refresh_rule_coverage_status()

        offer_tour_once(
            self,
            "rules",
            "¿Querés conocer el editor de reglas?",
            "Este recorrido explica cómo elegir componentes, recorrer sus combinaciones "
            "y configurar las relaciones en la matriz.",
            self.start_guided_tour,
        )

    def _tutorial_rule_cell(self):
        """La celda Masa Crítica / Orden admite condiciones en ambos tipos de relación."""
        widget = self.matriz_widgets.get((0, 1))
        return widget if isinstance(widget, MatrixCellWidget) else None

    def _capture_tutorial_condition(self):
        """Captura solo la celda de práctica; no altera otras reglas del usuario."""
        cell = self._tutorial_rule_cell()
        if cell is None:
            return None
        key = self._get_combination_key(self.combo_f1.currentText(), self.combo_f2.currentText())
        snapshot = {
            "key": key,
            "value": copy.deepcopy(self._ui_to_df().at[1, 2]),
            "rows": sum(isinstance(cell.rows_layout.itemAt(i).widget(), ConditionRow)
                        for i in range(cell.rows_layout.count())),
        }
        self._tutorial_condition_practice_active = True
        return snapshot

    def _check_tutorial_condition(self, snapshot):
        if not isinstance(snapshot, dict):
            return False
        key = self._get_combination_key(self.combo_f1.currentText(), self.combo_f2.currentText())
        if key != snapshot["key"]:
            return False
        cell = self._tutorial_rule_cell()
        if cell is None:
            return False
        current_rows = sum(isinstance(cell.rows_layout.itemAt(i).widget(), ConditionRow)
                           for i in range(cell.rows_layout.count()))
        return current_rows > snapshot["rows"]

    def _restore_tutorial_condition(self, snapshot):
        """Al dejar la práctica, deshace SOLO su celda, incluso al omitir el tutorial.

        Preserva el resto de las reglas y cualquier cambio previo sin guardar.
        """
        self._tutorial_condition_practice_active = False
        if not isinstance(snapshot, dict):
            return
        key = snapshot["key"]
        current_key = self._get_combination_key(self.combo_f1.currentText(), self.combo_f2.currentText())
        if key == current_key:
            # Capturar el resto de la matriz como está ahora; restaurar SOLO (MC, Orden).
            data = self._ui_to_df()
            data.at[1, 2] = copy.deepcopy(snapshot["value"])
            self._df_to_ui(data)
            self.all_combinations_data[key] = data.copy(deep=True)
        else:
            # Si se cambió de par, la matriz vieja pudo volcarse a memoria.
            stored = self.all_combinations_data.get(key)
            if stored is not None:
                stored.at[1, 2] = copy.deepcopy(snapshot["value"])

    def start_guided_tour(self):
        """Recorrido práctico; las modificaciones de entrenamiento se deshacen."""
        steps = [
            {
                "title": "Conocer el catálogo",
                "description": (
                    "La aplicación utiliza 32 componentes fijos. El catálogo te ayuda a "
                    "identificar el componente que participa en cada relación."
                ),
                "target": self.btn_ver_mas,
                "instruction": "Hacé clic en Ver más para observar el catálogo completo.",
            },
        ]
        if self.project_scope_mode:
            steps.append({
                "title": "Relaciones requeridas por el proyecto",
                "description": (
                    "Este editor está asociado a un proyecto y solo muestra combinaciones "
                    "necesarias. Por eso los dos selectores están bloqueados: usá las flechas "
                    "Anterior y Siguiente para navegar entre ellas."
                ),
                "target": self.btn_next,
                "instruction": "Observá los componentes del par activo en la parte superior.",
            })
            if len(self._required_pairs) > 1:
                steps.append({
                    "title": "Practicar la navegación entre combinaciones",
                    "description": "Pulsá Siguiente (el del editor de reglas, no el del tutorial).",
                    "target": self.btn_next,
                    "capture": lambda: self._required_pair_index,
                    "check": lambda old: self._required_pair_index != old,
                    "instruction": "La flecha del editor cambia el par de componentes activo.",
                })
        else:
            steps.extend([
                {
                    "title": "Elegir el primer componente",
                    "description": "Elegí un componente distinto en el primer selector.",
                    "target": self.combo_f1,
                    "capture": lambda: self.combo_f1.currentIndex(),
                    "check": lambda old: self.combo_f1.currentIndex() != old,
                    "instruction": "Al cambiarlo, se actualiza la combinación y su matriz.",
                },
                {
                    "title": "Elegir el segundo componente",
                    "description": (
                        "Seleccioná otro componente en el segundo selector. Podés "
                        "trabajar con relaciones internas o entre componentes diferentes."
                    ),
                    "target": self.combo_f2,
                    "capture": lambda: self.combo_f2.currentIndex(),
                    "check": lambda old: self.combo_f2.currentIndex() != old,
                    "instruction": "La matriz inferior representa el par que elegiste.",
                },
            ])
        steps.extend([
            {
                "title": "Interpretar la matriz de relaciones",
                "description": (
                    "Las filas y columnas corresponden a Masa Crítica, Orden, Calidad, "
                    "Entropía y Diversidad. Cada celda representa una relación: podés abrir "
                    "su editor ampliado con ↗, dejarla vacía si no corresponde una condición "
                    "o completar reglas cuando la relación lo requiera."
                ),
                "target": self.matriz_container,
                "before": lambda: self.global_scroll.ensureWidgetVisible(self.matriz_container, 16, 16),
                "instruction": "Los coeficientes y las propiedades autorreforzantes usan otras celdas especiales.",
            },
            {
                "title": "Agregar una condición de prueba",
                "description": (
                    "En la celda Masa Crítica → Orden, pulsá Ag. para crear una condición. "
                    "La práctica es temporal: al continuar, retroceder u omitir el recorrido "
                    "se restaurará ESTA celda, sin guardar cambios."
                ),
                "target": lambda: (self._tutorial_rule_cell().btn_add
                                   if self._tutorial_rule_cell() is not None else self.matriz_container),
                "before": lambda: self.global_scroll.ensureWidgetVisible(
                    self._tutorial_rule_cell().btn_add, 16, 16
                ) if self._tutorial_rule_cell() is not None else None,
                "capture": self._capture_tutorial_condition,
                "check": self._check_tutorial_condition,
                "cleanup": self._restore_tutorial_condition,
                "instruction": "Hacé clic en Ag. de la celda resaltada. Siguiente se habilita al agregar la fila.",
            },
            {
                "title": "Conectores y parámetros",
                "description": (
                    "Si una celda tiene varias condiciones, aparecen conectores AND, OR y XOR. "
                    "Int. y Prob. controlan la intensidad y probabilidad de la relación. "
                    "En Pedro Vittori, la matriz interna de Flujo vehicular contiene una influencia "
                    "negativa Entropía → Masa Crítica (si Entropía asciende), de intensidad 20 % "
                    "y probabilidad 100 %. Inspeccionala sin modificarla si usás el ejemplo. "
                    "En las relaciones internas suele esperarse al menos una condición; "
                    "en las externas puede no haber impacto. La condición temporal anterior "
                    "ya fue retirada automáticamente."
                ),
                "target": self.matriz_container,
                "instruction": "Podés inspeccionar los controles sin modificar las reglas actuales.",
            },
            {
                "title": "Guardar una configuración real",
                "description": (
                    "Usá Opciones → Guardar o Guardar como para persistir reglas reales. "
                    "La práctica del tutorial no queda almacenada en el archivo."
                ),
                "target": self.menuBar(),
                "instruction": "Guardá únicamente cuando quieras conservar las reglas de tu proyecto.",
            },
        ])
        launch_guided_tour(self, "rules", steps)

    def _init_ui(self):
        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)
        window_layout = QVBoxLayout(central_widget)
        window_layout.setContentsMargins(0, 0, 0, 0)
        window_layout.setSpacing(0)

        self._crear_menu()

        self.global_scroll = QScrollArea()
        self.global_scroll.setWidgetResizable(True)
        self.global_scroll.setObjectName("GlobalScrollArea")
        self.scroll_content_widget = QWidget()
        self.global_scroll.setWidget(self.scroll_content_widget)
        
        content_layout = QVBoxLayout(self.scroll_content_widget)
        content_layout.setContentsMargins(15, 15, 15, 15)
        content_layout.setSpacing(20)
        window_layout.addWidget(self.global_scroll)

        # 1. Factores
        factores_container_widget = QWidget()
        factores_layout = QVBoxLayout(factores_container_widget)
        factores_layout.setContentsMargins(0, 0, 0, 0)
        factores_layout.setSpacing(10)

        btn_layout = QHBoxLayout()
        lbl_catalogo = QLabel("CATÁLOGO DE COMPONENTES · 32 COMPONENTES FIJOS")
        lbl_catalogo.setObjectName("SectionLabel")
        btn_layout.addWidget(lbl_catalogo)
        btn_layout.addStretch()
        self.btn_ver_mas = QPushButton("Ver más (6/32)")
        self.btn_ver_mas.setObjectName("Ghost")
        self.btn_ver_mas.clicked.connect(self._toggle_factores) 
        btn_layout.addWidget(self.btn_ver_mas)
        
        factores_layout.addLayout(btn_layout)
        self.factores_grid_widget = QFrame()
        self.factores_grid_widget.setObjectName("Card")
        self.factores_grid_widget.setFrameShape(QFrame.StyledPanel)
        self.factores_grid_layout = QGridLayout(self.factores_grid_widget)
        self.factores_grid_layout.setSpacing(10)
        factores_layout.addWidget(self.factores_grid_widget)
        content_layout.addWidget(factores_container_widget)

        self._poblar_grid_factores()
        self._toggle_factores(inicial=True)

        # 2. Combinaciones
        combo_layout = QHBoxLayout()
        combo_layout.setSpacing(10)
        self.combo_f1 = QComboBox()
        self.combo_f1.addItems(self.factores)
        self.combo_f1.setObjectName("FactorCombo")
        lbl_combina = QLabel("COMBINADO CON")
        lbl_combina.setAlignment(Qt.AlignCenter)
        self.combo_f2 = QComboBox()
        self.combo_f2.addItems(self.factores)
        self.combo_f2.setObjectName("FactorCombo")
        self.btn_prev = QPushButton("Prev")
        self.btn_next = QPushButton("Next")
        self.btn_prev.setObjectName("Primary")
        self.btn_next.setObjectName("Primary")
        self.btn_prev.clicked.connect(self._navegar_prev)
        self.btn_next.clicked.connect(self._navegar_next)

        combo_layout.addWidget(self.combo_f1, 2)
        combo_layout.addWidget(lbl_combina, 1)
        combo_layout.addWidget(self.combo_f2, 2)
        self.lbl_scope_status = QLabel("")
        self.lbl_scope_status.setObjectName("Subtitle")
        combo_layout.addWidget(self.lbl_scope_status)
        combo_layout.addStretch(1)
        combo_layout.addWidget(self.btn_prev)
        combo_layout.addWidget(self.btn_next)
        content_layout.addLayout(combo_layout)

        # 3. Orientación y matriz de condiciones.
        matrix_guide = QFrame()
        matrix_guide.setObjectName("MatrixGuide")
        guide_layout = QHBoxLayout(matrix_guide)
        guide_layout.setContentsMargins(14, 8, 14, 8)
        guide_layout.setSpacing(14)

        self.lbl_matrix_explanation = QLabel(
            "La fila indica qué propiedad influye; la columna, cuál recibe el efecto."
        )
        self.lbl_matrix_explanation.setObjectName("MatrixGuideTitle")
        self.lbl_matrix_explanation.setWordWrap(True)
        self.lbl_matrix_explanation.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        guide_layout.addWidget(self.lbl_matrix_explanation, 1)

        content_layout.addWidget(matrix_guide)

        self.matriz_container = QFrame()
        self.matriz_container.setObjectName("MatrixGridContainer")
        self.matriz_container.setFrameShape(QFrame.StyledPanel)
        self.matriz_container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.matriz_container.setMinimumHeight(650)

        self.matriz_layout = QGridLayout(self.matriz_container)
        self.matriz_layout.setSpacing(8)
        self.matriz_layout.setContentsMargins(14, 14, 14, 14)

        matrix_display_names = ["Masa Crítica", "Orden", "Calidad", "Entropía", "Diversidad"]
        self.matrix_row_headers.clear()
        self.matrix_column_headers.clear()
        for i, factor in enumerate(matrix_display_names):
            col_header = QLabel(factor)
            col_header.setObjectName("MatrixHeader")
            col_header.setProperty("axis", "column")
            col_header.setProperty("active", False)
            col_header.setAlignment(Qt.AlignCenter)
            col_header.setWordWrap(True)
            col_header.setFixedHeight(52)
            col_header.setToolTip("Propiedad del segundo componente que recibe el efecto")
            self.matriz_layout.addWidget(col_header, 0, i + 1)
            self.matrix_column_headers[i] = col_header

            row_header = QLabel(factor)
            row_header.setObjectName("MatrixHeader")
            row_header.setProperty("axis", "row")
            row_header.setProperty("active", False)
            row_header.setAlignment(Qt.AlignCenter)
            row_header.setMinimumWidth(118)
            row_header.setMaximumWidth(126)
            # El encabezado ocupa toda la altura disponible de su fila para delimitar
            # visualmente el inicio y el final de cada propiedad.
            row_header.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
            row_header.setWordWrap(True)
            row_header.setToolTip("Propiedad del primer componente que ejerce la influencia")
            self.matriz_layout.addWidget(row_header, i + 1, 0)
            self.matrix_row_headers[i] = row_header

        spacer_widget = QFrame()
        spacer_widget.setObjectName("MatrixCornerSpacer")
        spacer_widget.setFixedHeight(52)
        self.matriz_layout.addWidget(spacer_widget, 0, 0)

        for k in range(5):
            self.matriz_layout.setColumnStretch(k + 1, 1)
            self.matriz_layout.setRowStretch(k + 1, 1)
        self.matriz_layout.setColumnStretch(0, 0)
        self.matriz_layout.setRowStretch(0, 0)

        f1 = self.combo_f1.currentText()
        f2 = self.combo_f2.currentText()
        self._populate_matrix(f1 == f2)
        content_layout.addWidget(self.matriz_container)

    def _populate_matrix(self, same_factor):
        self._clear_active_matrix_cell()
        for i in range(5):
            for j in range(5):
                if (i, j) in self.matriz_widgets:
                    w = self.matriz_widgets[(i, j)]
                    self.matriz_layout.removeWidget(w)
                    w.deleteLater()
                    del self.matriz_widgets[(i, j)]

        for i in range(5):
            for j in range(5):
                cell_widget = None
                
                if same_factor:
                    if i == 0 and j == 0: cell_widget = CoefficientCellWidget("Coef.\nCrecimiento")
                    elif i == 1 and j == 1: cell_widget = AutoreforzanteCellWidget()
                    elif i == 2 and j == 2: cell_widget = CoefficientCellWidget("Coef.\nMantenimiento")
                    elif i == 3 and j == 3: cell_widget = AutoreforzanteCellWidget()
                    elif i == 4 and j == 4: cell_widget = AutoreforzanteCellWidget()
                
                if cell_widget is None:
                    display_names = ["Masa Crítica", "Orden", "Calidad", "Entropía", "Diversidad"]
                    cell_widget = MatrixCellWidget(
                        self.matriz_factors,
                        cell_title=f"{display_names[i]} → {display_names[j]}",
                    )
                    cell_widget.rulesChanged.connect(self._refresh_rule_coverage_status)

                # Propiedades dinámicas para destacar los ejes de la relación activa.
                cell_widget.setProperty("rowActive", False)
                cell_widget.setProperty("columnActive", False)
                cell_widget.setProperty("activeCell", False)
                self.matriz_widgets[(i, j)] = cell_widget
                self.matriz_layout.addWidget(cell_widget, i + 1, j + 1)

    @staticmethod
    def _repolish_widget(widget):
        """Fuerza la reevaluación de los selectores QSS basados en propiedades."""
        if widget is None:
            return
        style = widget.style()
        style.unpolish(widget)
        style.polish(widget)
        widget.update()

    def _matrix_coordinate_for_widget(self, cell_widget):
        """Obtiene la coordenada (fila, columna) asociada a una celda."""
        return next(
            (key for key, widget in self.matriz_widgets.items() if widget is cell_widget),
            None,
        )

    def _set_active_matrix_cell(self, cell_widget):
        """Fija la selección y destaca los encabezados, la fila y la columna."""
        coordinate = self._matrix_coordinate_for_widget(cell_widget)
        if coordinate is None:
            return

        self._selected_matrix_cell = cell_widget
        self._selected_matrix_coordinate = coordinate
        self._refresh_matrix_highlight()

    def _refresh_matrix_highlight(self):
        """Sincroniza el sombreado persistente de la fila, columna e intersección."""
        selected_coordinate = self._selected_matrix_coordinate
        selected_row = selected_coordinate[0] if selected_coordinate is not None else None
        selected_column = selected_coordinate[1] if selected_coordinate is not None else None

        for index, header in self.matrix_row_headers.items():
            header.setProperty("active", index == selected_row)
            self._repolish_widget(header)

        for index, header in self.matrix_column_headers.items():
            header.setProperty("active", index == selected_column)
            self._repolish_widget(header)

        for (i, j), widget in self.matriz_widgets.items():
            widget.setProperty("rowActive", i == selected_row)
            widget.setProperty("columnActive", j == selected_column)
            widget.setProperty("activeCell", (i, j) == selected_coordinate)
            self._repolish_widget(widget)

    def _clear_active_matrix_cell(self, cell_widget=None):
        """Limpia la selección al cambiar de combinación o reconstruir la matriz."""
        if cell_widget is not None and self._selected_matrix_cell is not cell_widget:
            return

        self._selected_matrix_cell = None
        self._selected_matrix_coordinate = None
        self._refresh_matrix_highlight()

    def _crear_menu(self):
        menu_bar = self.menuBar()
        menu_bar.setObjectName("MenuBar")
        opciones_menu = menu_bar.addMenu("&Opciones")
        abrir_action = QAction(QIcon(), "Abrir archivo de reglas...", self)
        abrir_action.triggered.connect(self._abrir_archivo)
        opciones_menu.addAction(abrir_action)
        opciones_menu.addSeparator()
        guardar_action = QAction(QIcon(), "Guardar", self)
        guardar_action.triggered.connect(self._guardar_archivo)
        opciones_menu.addAction(guardar_action)
        guardar_como_action = QAction(QIcon(), "Guardar como...", self)
        guardar_como_action.triggered.connect(self._guardar_como)
        opciones_menu.addAction(guardar_como_action)

        ayuda_menu = menu_bar.addMenu("Ayuda")
        self.act_guided_tour = ayuda_menu.addAction("Recorrido guiado de reglas")
        self.act_guided_tour.setToolTip("Conocer la configuración de combinaciones y relaciones.")
        self.act_guided_tour.triggered.connect(self.start_guided_tour)

    def _set_icon(self):
        icon_path = resource_path("images", "logo_interfases.ico")
        if icon_path.exists(): self.setWindowIcon(QIcon(str(icon_path)))
             
    def _poblar_grid_factores(self):
        for w in self.factores_widgets: w.deleteLater()
        self.factores_widgets = []
        for factor_texto in self.factores:
            card = FactorCardFrame(factor_texto) 
            self.factores_widgets.append(card)

    def _toggle_factores(self, inicial=False, refresh_only=False):
        if not inicial and not refresh_only:
            self.factores_visibles = not self.factores_visibles
        COLUMNAS_GRID = 6
        total_factores = len(self.factores_widgets)
        for i in reversed(range(self.factores_grid_layout.count())): 
            widget = self.factores_grid_layout.itemAt(i).widget()
            if widget: widget.setParent(None)
        if self.factores_visibles:
            self.btn_ver_mas.setText(f"Ver menos ({total_factores}/{total_factores})")
            widgets_a_mostrar = self.factores_widgets
        else:
            self.btn_ver_mas.setText(f"Ver más (6/{total_factores})")
            widgets_a_mostrar = self.factores_widgets[:6]
        for idx, widget in enumerate(widgets_a_mostrar):
            row = idx // COLUMNAS_GRID
            col = idx % COLUMNAS_GRID
            self.factores_grid_layout.addWidget(widget, row, col)

    # El catálogo de componentes es fijo para esta versión del sistema.
    # La ventana de reglas lo consulta, pero no permite agregar, eliminar
    # ni renumerar componentes. Esto preserva la consistencia entre
    # factores, reglas, interfases, filtros y escenarios.

    # ------------------------------------------------------------------
    # Integración 3.6: alcance de reglas asociado al proyecto
    # ------------------------------------------------------------------
    def _factor_sort_index(self, factor_text):
        try:
            return self.factores.index(factor_text)
        except ValueError:
            return len(self.factores) + 1

    def load_project_rules(self, data):
        """Precarga el snapshot de reglas almacenado dentro del proyecto."""
        if not isinstance(data, dict):
            data = {}

        # Un snapshot vacío sigue siendo válido: representa un proyecto cuyas
        # reglas todavía no fueron configuradas.
        payload = {
            "factores": data.get("factores", get_default_factors_strings()),
            "reglas": data.get("reglas", {}) if isinstance(data.get("reglas", {}), dict) else {},
            "metadata_categorias": data.get("metadata_categorias", get_default_factors_dict()),
        }

        self._cargar_datos_archivo(payload)
        self.current_file_path = None
        self._project_rules_result = None
        self.last_saved_state = self._get_current_state_string()

    def set_required_rules(self, required_keys):
        """Activa el modo proyecto y limita la navegación al alcance requerido."""
        # Guardar cualquier combinación visible antes de cambiar el alcance.
        try:
            self._save_current_grid_to_memory()
        except Exception:
            pass

        valid_factors = set(self.factores)
        normalized = set()
        for raw in required_keys or ():
            parts = str(raw).split("|", 1)
            if len(parts) != 2:
                continue
            a, b = parts[0].strip(), parts[1].strip()
            if a in valid_factors and b in valid_factors:
                normalized.add(f"{a}|{b}")

        pairs = [tuple(key.split("|", 1)) for key in normalized]
        pairs.sort(key=lambda p: (self._factor_sort_index(p[0]), self._factor_sort_index(p[1])))

        self.required_rule_keys = set(normalized)
        self._required_pairs = pairs
        self._required_pair_index = 0
        self.project_scope_mode = bool(pairs)

        # Snapshot base ANTES de crear placeholders. De este modo una relación
        # requerida que aún no existía queda correctamente detectada como cambio
        # pendiente y el usuario puede decidir guardarla o descartarla.
        baseline_rules = {}
        for key in self.required_rule_keys:
            if key in self.all_combinations_data:
                baseline_rules[key] = self.all_combinations_data[key]

        baseline_data = self._serialize_selected_rules(baseline_rules)

        # Toda relación requerida debe existir explícitamente en el snapshot.
        # En relaciones externas una matriz vacía significa "sin impacto".
        for key in self.required_rule_keys:
            if key not in self.all_combinations_data:
                self.all_combinations_data[key] = self._create_empty_df()

        if not self.project_scope_mode:
            self.combo_f1.setEnabled(False)
            self.combo_f2.setEnabled(False)
            self.btn_prev.setEnabled(False)
            self.btn_next.setEnabled(False)
            self.lbl_scope_status.setText("Sin relaciones requeridas")
            return

        self.combo_f1.setEnabled(False)
        self.combo_f2.setEnabled(False)
        self.btn_prev.setEnabled(len(self._required_pairs) > 1)
        self.btn_next.setEnabled(len(self._required_pairs) > 1)

        self._show_required_pair(0, save_current=False)

        # Comparación de cambios limitada al alcance del proyecto.
        self.last_saved_state = json.dumps(
            baseline_data,
            sort_keys=True,
            ensure_ascii=False,
        )

    def _serialize_selected_rules(self, selected):
        """Serializa un subconjunto {clave: DataFrame} con formato de archivo."""
        import numpy as np

        def clean_data(obj):
            if isinstance(obj, (np.integer, int)):
                return int(obj)
            if isinstance(obj, (np.floating, float)):
                return float(obj)
            if isinstance(obj, list):
                return [clean_data(x) for x in obj]
            if isinstance(obj, dict):
                return {k: clean_data(v) for k, v in obj.items()}
            return obj

        serializable_rules = {}
        for key, df in selected.items():
            if df is None:
                continue
            serializable_rules[key] = clean_data(df.to_dict(orient="index"))

        return {
            "factores": list(self.factores),
            "reglas": serializable_rules,
            "metadata_categorias": dict(self.factor_categories),
        }

    def _collect_project_scoped_data(self):
        """Devuelve únicamente las relaciones que el proyecto actual necesita."""
        self._save_current_grid_to_memory()

        selected = {}
        for key in self.required_rule_keys:
            df = self.all_combinations_data.get(key)
            if df is None:
                df = self._create_empty_df()
                self.all_combinations_data[key] = df
            selected[key] = df

        return self._serialize_selected_rules(selected)

    def get_project_rules(self):
        """API pública usada por Login_Frame al volver del editor."""
        if isinstance(self._project_rules_result, dict):
            return json.loads(json.dumps(self._project_rules_result))

        if self.project_scope_mode:
            return self._collect_project_scoped_data()

        return self._recopilar_datos_archivo()

    def _show_required_pair(self, index, *, save_current=True):
        if not self._required_pairs:
            return

        if save_current:
            try:
                self._save_current_grid_to_memory()
            except Exception:
                pass

        # Cada relación requerida pertenece a una combinación distinta: no
        # trasladar el resaltado de una relación a la siguiente.
        self._clear_active_matrix_cell()

        index = int(index) % len(self._required_pairs)
        self._required_pair_index = index
        f1, f2 = self._required_pairs[index]

        self.combo_f1.blockSignals(True)
        self.combo_f2.blockSignals(True)
        try:
            self.combo_f1.clear()
            self.combo_f1.addItem(f1)
            self.combo_f2.clear()
            self.combo_f2.addItem(f2)
        finally:
            self.combo_f1.blockSignals(False)
            self.combo_f2.blockSignals(False)

        self.current_f1_text = f1
        self.current_f2_text = f2

        same = f1 == f2
        widget_00 = self.matriz_widgets.get((0, 0))
        current_is_coefficient = isinstance(widget_00, CoefficientCellWidget)
        if same != current_is_coefficient:
            self._populate_matrix(same)

        self._load_current_grid_from_memory()

        tipo = "interna obligatoria" if same else "externa · puede quedar sin impacto"
        self.lbl_scope_status.setText(
            f"Relación {index + 1}/{len(self._required_pairs)} · {tipo}"
        )
        self._refresh_rule_coverage_status()

    def _refresh_rule_coverage_status(self, *args):
        """Actualiza la cobertura de relaciones sin alterar reglas ni persistencia."""
        label = getattr(self, "lbl_coverage_status", None)
        if label is None:
            return

        if not self.project_scope_mode or not self.required_rule_keys:
            label.setText(
                "Recordatorio: las relaciones internas requieren al menos una condición; "
                "las externas pueden quedar vacías (sin impacto)."
            )
            return

        data = self._collect_project_scoped_data()
        internal_keys = {
            key for key in self.required_rule_keys
            if self.rule_requirement_service.is_internal_key(key)
        }
        missing_internal = self.rule_requirement_service.missing_internal_rule_keys(
            self.required_rule_keys,
            data,
        )
        completed = len(internal_keys) - len(missing_internal)

        f1 = self.combo_f1.currentText()
        f2 = self.combo_f2.currentText()
        current_key = self._get_combination_key(f1, f2)
        current_has_rules = any(
            isinstance(widget, MatrixCellWidget) and widget.has_conditions()
            for widget in self.matriz_widgets.values()
        )

        if f1 == f2:
            current_state = "completa" if current_key not in missing_internal else "pendiente"
        else:
            current_state = "configurada" if current_has_rules else "sin impacto (válida)"

        external_total = len(self.required_rule_keys) - len(internal_keys)
        label.setText(
            f"Relaciones internas obligatorias: {completed}/{len(internal_keys)} completas "
            f"· Relación actual: {current_state} · Relaciones externas: {external_total} "
            "(pueden quedar vacías si no hay impacto)."
        )

    def _missing_required_internal_keys(self, data=None):
        if data is None:
            data = self._collect_project_scoped_data()
        return self.rule_requirement_service.missing_internal_rule_keys(
            self.required_rule_keys,
            data,
        )

    # --- COMBOS ---
    def _on_combo_changed(self):
        if self.project_scope_mode:
            return

        # La selección pertenece a una combinación concreta de componentes.
        # Al navegar a otra combinación se limpia para evitar referencias obsoletas.
        self._clear_active_matrix_cell()
        self._save_current_grid_to_memory()
        self.current_f1_text = self.combo_f1.currentText()
        self.current_f2_text = self.combo_f2.currentText()
        new_is_same = (self.current_f1_text == self.current_f2_text)
        widget_00 = self.matriz_widgets.get((0,0))
        current_is_coefficient = isinstance(widget_00, CoefficientCellWidget)
        if new_is_same != current_is_coefficient:
            self._populate_matrix(new_is_same)
        self._load_current_grid_from_memory()
        self._refresh_rule_coverage_status()
        
    def _navegar_prev(self):
        if self.project_scope_mode:
            if self._required_pairs:
                self._show_required_pair(self._required_pair_index - 1)
            return

        count = self.combo_f1.count()
        if count == 0: return
        idx1, idx2 = self.combo_f1.currentIndex(), self.combo_f2.currentIndex()
        idx2 -= 1
        if idx2 < 0:
            idx2 = count - 1
            idx1 -= 1
            if idx1 < 0: idx1 = count - 1
        self.combo_f1.setCurrentIndex(idx1)
        self.combo_f2.setCurrentIndex(idx2)

    def _navegar_next(self):
        if self.project_scope_mode:
            if self._required_pairs:
                self._show_required_pair(self._required_pair_index + 1)
            return

        count = self.combo_f1.count()
        if count == 0: return
        idx1, idx2 = self.combo_f1.currentIndex(), self.combo_f2.currentIndex()
        idx2 += 1
        if idx2 >= count:
            idx2 = 0
            idx1 += 1
            if idx1 >= count: idx1 = 0
        self.combo_f1.setCurrentIndex(idx1)
        self.combo_f2.setCurrentIndex(idx2)


    # --- DATA MODEL ---
    def _create_empty_df(self):
        data = [[[] for _ in range(5)] for _ in range(5)]
        df = pd.DataFrame(data, index=[1,2,3,4,5], columns=[1,2,3,4,5])
        return df
    
    def _ui_to_df(self):
        """
        Guarda las reglas y CONECTORES.
        Formato de data: [ {rule}, "AND", {rule}, "OR", ... ]
        """
        rows_data = {1: {}, 2: {}, 3: {}, 4: {}, 5: {}}
        
        for (r, c), widget in self.matriz_widgets.items():
            row_idx = r + 1
            col_idx = c + 1
            
            if isinstance(widget, CoefficientCellWidget):
                val = widget.get_value()
                rows_data[row_idx][col_idx] = val
            
            elif isinstance(widget, AutoreforzanteCellWidget):
                rows_data[row_idx][col_idx] = {"type": "autoreforzante"}

            elif isinstance(widget, MatrixCellWidget):
                cell_items_ui = widget.get_cell_rules() # Lista MIXTA
                
                cell_data_processed = []
                for item in cell_items_ui:
                    if isinstance(item, dict): # Es una regla
                        try:
                            op1 = OP_MAP.get(item["op1"], 0)
                            target = MATRIZ_MAP.get(item["target"], 1)
                            op2 = OP_MAP.get(item["op2"], 0)
                            cell_data_processed.append([op1, target, op2])
                        except: continue
                    elif isinstance(item, str): # Es un conector
                        cell_data_processed.append(item)
                
                cell_data = {
                    "type": "rules_v2", # Versión 2 con conectores
                    "data": cell_data_processed,
                    "int": widget.get_meta_values()[0],
                    "prob": widget.get_meta_values()[1]
                }
                rows_data[row_idx][col_idx] = cell_data
            
        df = pd.DataFrame.from_dict(rows_data, orient='index')
        df = df[[1, 2, 3, 4, 5]].sort_index()
        return df

    def _df_to_ui(self, df):
            for r in range(5):
                for c in range(5):
                    row_idx = r + 1
                    col_idx = c + 1
                    widget = self.matriz_widgets[(r, c)]
                    
                    try: data_val = df.at[row_idx, col_idx]
                    except: data_val = []
                    
                    if isinstance(widget, CoefficientCellWidget):
                        widget.set_value(data_val)
                    elif isinstance(widget, AutoreforzanteCellWidget):
                        pass
                    elif isinstance(widget, MatrixCellWidget):
                        items_list = []
                        int_val = 1.0
                        prob_val = 1.0

                        # Se conservan los formatos históricos (lista simple, rules y rules_v2).
                        if isinstance(data_val, list):
                            items_list = data_val
                        elif isinstance(data_val, dict):
                            if data_val.get("type") in ("rules", "rules_v2"):
                                items_list = data_val.get("data", [])
                            int_val = data_val.get("int", 1.0)
                            prob_val = data_val.get("prob", 1.0)

                        widget.set_cell_rules(items_list, int_val, prob_val, emit=False)


    def _get_combination_key(self, f1, f2):
        return f"{f1}|{f2}"

    def _save_current_grid_to_memory(self):
        f1 = str(getattr(self, "current_f1_text", "") or "").strip()
        f2 = str(getattr(self, "current_f2_text", "") or "").strip()
        if not f1 or not f2:
            return
        key = self._get_combination_key(f1, f2)
        df = self._ui_to_df()
        self.all_combinations_data[key] = df

    def _load_current_grid_from_memory(self):
        f1 = self.combo_f1.currentText()
        f2 = self.combo_f2.currentText()
        key = self._get_combination_key(f1, f2)
        df = self.all_combinations_data.get(key)
        if df is None: df = self._create_empty_df()
        self._df_to_ui(df)
        
    # ... (MÉTODOS DE ARCHIVO IGUALES QUE ANTES) ...
    def _recopilar_datos_archivo(self):
        self._save_current_grid_to_memory()
        import numpy as np
        def clean_data(obj): # (tu función clean_data existente)
            if isinstance(obj, (np.integer, int)): return int(obj)
            elif isinstance(obj, (np.floating, float)): return float(obj)
            elif isinstance(obj, list): return [clean_data(x) for x in obj]
            elif isinstance(obj, dict): return {k: clean_data(v) for k, v in obj.items()}
            return obj

        serializable_rules = {}
        for k, df in self.all_combinations_data.items():
            raw_dict = df.to_dict(orient='index')
            serializable_rules[k] = clean_data(raw_dict)
            
        return {
            "factores": self.factores, 
            "reglas": serializable_rules,
            "metadata_categorias": self.factor_categories 
        }
                
    def _cargar_datos_archivo(self, data):
        """
        Carga una biblioteca de reglas respetando el catálogo fijo de 32
        componentes definido por el sistema.

        Los archivos antiguos que no incluyan la lista de componentes siguen
        siendo válidos. Si un archivo declara un catálogo distinto o contiene
        reglas para componentes ajenos al catálogo base, se rechaza para evitar
        inconsistencias silenciosas.
        """
        self.combo_f1.blockSignals(True)
        self.combo_f2.blockSignals(True)
        try:
            default_factors = get_default_factors_strings()
            default_categories = get_default_factors_dict()

            loaded_factors = data.get("factores")
            if loaded_factors is not None and loaded_factors != default_factors:
                raise ValueError(
                    "El archivo utiliza un catálogo de componentes distinto al "
                    "catálogo fijo de 32 componentes de esta versión."
                )

            loaded_cats = data.get("metadata_categorias")
            if loaded_cats:
                normalized_cats = {int(k): v for k, v in loaded_cats.items()}
                if normalized_cats != default_categories:
                    raise ValueError(
                        "La clasificación por categorías del archivo no coincide "
                        "con el catálogo base del sistema."
                    )

            # El catálogo siempre se reconstruye desde la fuente oficial.
            self.factores = list(default_factors)
            self.factor_categories = dict(default_categories)
            self._poblar_grid_factores()
            self._toggle_factores(inicial=True)

            self.combo_f1.clear()
            self.combo_f1.addItems(self.factores)
            self.combo_f2.clear()
            self.combo_f2.addItems(self.factores)

            raw_rules = data.get("reglas", {})

            # Verificar que todas las claves de combinación pertenezcan al
            # catálogo fijo antes de incorporarlas a memoria.
            valid_factors = set(self.factores)
            for key in raw_rules.keys():
                parts = key.split('|')
                if len(parts) != 2 or parts[0] not in valid_factors or parts[1] not in valid_factors:
                    raise ValueError(
                        f"La combinación '{key}' referencia un componente no válido "
                        "para el catálogo fijo actual."
                    )

            self.all_combinations_data.clear()

            import pandas as pd
            for key, grid_data in raw_rules.items():
                cleaned_grid = {}
                for row_k, cols_v in grid_data.items():
                    cleaned_cols = {int(col_k): val for col_k, val in cols_v.items()}
                    cleaned_grid[int(row_k)] = cleaned_cols

                df = pd.DataFrame.from_dict(cleaned_grid, orient='index')
                df = df.reindex(index=[1,2,3,4,5], columns=[1,2,3,4,5])
                self.all_combinations_data[key] = df

            # Volver a la primera combinación disponible y refrescar la matriz.
            if self.combo_f1.count() > 0:
                self.combo_f1.setCurrentIndex(0)
                self.combo_f2.setCurrentIndex(0)
                self.current_f1_text = self.combo_f1.currentText()
                self.current_f2_text = self.combo_f2.currentText()
                self._populate_matrix(True)

            self._load_current_grid_from_memory()

        finally:
            self.combo_f1.blockSignals(False)
            self.combo_f2.blockSignals(False)

    def _cargar_json_nativo(self, path):
        try:
            with open(path, 'r', encoding='utf-8') as f: return json.load(f)
        except Exception as e: print(f"Error JSON: {e}"); return None
        
    def _guardar_json_nativo(self, path, data):
        try:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
            self._update_last_rules_path(path)  #Actualiza la ruta del último archivo guardado de reglas
            return True
        except Exception as e:
            print(f"Error escribiendo JSON: {e}")
            return False
        
    def _guardar_archivo(self):
        if getattr(self, "_tutorial_condition_practice_active", False):
            QMessageBox.information(self, "Práctica en curso",
                                    "Terminá o salteá la práctica antes de guardar reglas.")
            return
        # En modo proyecto, Guardar confirma el snapshot asociado al proyecto.
        # Login_Frame escucha la señal y lo persiste dentro del JSON activo.
        if self.project_scope_mode:
            try:
                data = self._collect_project_scoped_data()
                self._project_rules_result = data
                self.last_saved_state = json.dumps(
                    data,
                    sort_keys=True,
                    ensure_ascii=False,
                )
                self.projectRulesCommitted.emit(data)

                missing_internal = self._missing_required_internal_keys(data)
                if missing_internal:
                    listado = "\n".join(
                        f"• {key}" for key in sorted(missing_internal)
                    )
                    self._show_styled_info(
                        "Reglas guardadas",
                        "Las reglas del proyecto fueron guardadas, pero faltan "
                        "relaciones internas obligatorias. La simulación seguirá "
                        "deshabilitada hasta completarlas.\n\n" + listado,
                        QMessageBox.Warning,
                    )
                else:
                    self._show_styled_info(
                        "Reglas guardadas",
                        "Las reglas del proyecto fueron actualizadas correctamente.\n\n"
                        "Las relaciones externas que quedaron vacías se interpretan "
                        "como relaciones sin impacto.",
                    )
                return
            except Exception as e:
                self._show_styled_info(
                    "Error",
                    f"No se pudieron preparar las reglas del proyecto: {e}",
                    QMessageBox.Critical,
                )
                return

        if not self.current_file_path:
            self._guardar_como()
            return
        try:
            data = self._recopilar_datos_archivo()
            success = self._guardar_json_nativo(self.current_file_path, data)
            if success:
                self._show_styled_info("Guardado", "Archivo guardado exitosamente.")
                self._update_last_rules_path(self.current_file_path)
                self.last_saved_state = self._get_current_state_string()
            else:
                self._show_styled_info("Error", "No se pudo escribir el archivo.", QMessageBox.Critical)
        except Exception as e:
            self._show_styled_info("Error", f"Ocurrió un error: {e}", QMessageBox.Critical)
    
    def _guardar_como(self):
        if getattr(self, "_tutorial_condition_practice_active", False):
            QMessageBox.information(self, "Práctica en curso",
                                    "Terminá o salteá la práctica antes de guardar reglas.")
            return
        # 1. Pedir el nombre usando tu propia función de Input estilizada
        nombre, ok = self._show_styled_input(
            "Guardar Reglas", 
            "Nombre del archivo de reglas:\n(Se guardará automáticamente en la carpeta rules)"
        )
        
        # Si el usuario cancela o deja vacío, no hacemos nada
        if not ok or not nombre.strip(): 
            return
            
        nombre = nombre.strip()
        
        # 2. Asegurarnos de que termine en .json
        if not nombre.lower().endswith('.json'):
            nombre += '.json'
            
        # 3. Forzar la ruta a la carpeta de reglas del usuario en la raíz operativa
        rules_path = rules_dir(create=True)
        path = str(rules_path / nombre)
        
        # 4. Confirmar si el archivo ya existe
        if os.path.exists(path):
            reply = self._show_styled_question(
                "Sobrescribir", 
                f"El archivo '{nombre}' ya existe.\n¿Desea sobrescribirlo?"
            )
            if reply != QMessageBox.Yes:
                return

        # 5. Guardar el archivo
        self.current_file_path = path
        try:
            data_to_save = (
                self._collect_project_scoped_data()
                if self.project_scope_mode
                else self._recopilar_datos_archivo()
            )
            if self._guardar_json_nativo(path, data_to_save):
                self._show_styled_info("Guardado", f"Archivo guardado exitosamente como:\n{nombre}")
                self.setWindowTitle(f"Editor de Reglas - {nombre}")
                self._update_last_rules_path(path)
                # El estado recién escrito pasa a ser el último estado persistido.
                # Esto evita que un Guardar como exitoso siga apareciendo como
                # "cambio sin guardar" al cerrar la ventana.
                self.last_saved_state = self._get_current_state_string()
            else: 
                self._show_styled_info("Error", "No se pudo escribir en el archivo.", QMessageBox.Critical)
        except Exception as e: 
            self._show_styled_info("Error", f"{str(e)}", QMessageBox.Critical)

    def _abrir_archivo(self):
        if getattr(self, "_tutorial_condition_practice_active", False):
            QMessageBox.information(self, "Práctica en curso",
                                    "Terminá o salteá la práctica antes de abrir otras reglas.")
            return
        start_dir = str(rules_dir(create=True))
        path, _ = QFileDialog.getOpenFileName(self, "Abrir Reglas", start_dir, "Archivos JSON (*.json)")
        if not path: return
        data = self._cargar_json_nativo(path)
        if data:
            self.current_file_path = path
            try:
                self._cargar_datos_archivo(data)
                if self.project_scope_mode and self.required_rule_keys:
                    # Mantener visible únicamente el alcance del proyecto.
                    required = set(self.required_rule_keys)
                    self.set_required_rules(required)
                self._update_last_rules_path(path)
                self.setWindowTitle(f"Editor de Reglas - {os.path.basename(path)}")
                self.last_saved_state = self._get_current_state_string()
                self._show_styled_info("Cargado", "Reglas cargadas correctamente.")
            except Exception as e: self._show_styled_info("Error", f"Datos incompatibles:\n{e}", QMessageBox.Critical)
        else: self._show_styled_info("Error", "Archivo corrupto.", QMessageBox.Critical)
            
            
    def _update_last_rules_path(self, path):
        """
        Guarda la ruta del último archivo de reglas.

        Si el archivo está dentro de la raíz operativa de la aplicación, se
        persiste como ruta relativa (por ejemplo ``rules/reglas.json``). Si el
        usuario abrió un archivo externo, se conserva su ruta absoluta.

        De este modo la configuración no depende del directorio de trabajo
        desde el que se haya iniciado el ejecutable.
        """
        try:
            root = os.path.abspath(str(project_root()))
            absolute_path = os.path.abspath(str(path))

            try:
                rel_path = os.path.relpath(absolute_path, root)
                # En Windows, relpath puede fallar entre unidades distintas;
                # además no conviene convertir rutas externas en cadenas con ../.
                if rel_path == os.pardir or rel_path.startswith(os.pardir + os.sep):
                    stored_path = absolute_path
                else:
                    stored_path = rel_path
            except ValueError:
                stored_path = absolute_path

            settings = QSettings("ProyectoSimulacion", "AppConfig")
            settings.setValue("last_rules_path", stored_path)
        except Exception as e:
            print(f"No se pudo guardar la ruta del último archivo de reglas: {e}")


    def _get_current_state_string(self):
        """Genera una representación estable del estado relevante."""
        self._save_current_grid_to_memory()
        if self.project_scope_mode:
            data = self._collect_project_scoped_data()
        else:
            data = self._recopilar_datos_archivo()
        return json.dumps(data, sort_keys=True, ensure_ascii=False)

    def _has_valid_rules(self):
        """
        Verifica si existe al menos UNA regla real cargada en el sistema.
        """
        # Actualizamos memoria
        self._save_current_grid_to_memory()
        data = self._recopilar_datos_archivo()
        reglas = data.get("reglas", {})
        
        if not reglas:
            return False
            
        # Recorremos todas las interacciones
        for key, matrix_data in reglas.items():
            # matrix_data es un dict de filas
            for r_key, r_val in matrix_data.items():
                if isinstance(r_val, dict):
                    for c_key, cell_data in r_val.items():
                        # Verificamos si la celda tiene contenido
                        # cell_data puede ser lista (legacy) o dict (v2)
                        
                        # Caso 1: Estructura nueva (dict)
                        if isinstance(cell_data, dict):
                            # Si es coeficiente y cambió del default (1.0) cuenta como regla
                            if "growth" in cell_data and cell_data["growth"] != 1.0: return True
                            if "maintenance" in cell_data and cell_data["maintenance"] != 1.0: return True
                            
                            # Si tiene reglas de interacción
                            rules_data = cell_data.get("data", [])
                            if rules_data: return True
                            
                        # Caso 2: Estructura vieja (lista)
                        elif isinstance(cell_data, list) and len(cell_data) > 0:
                            return True
                            
        return False
    
    def closeEvent(self, event):
        # No comparar ni persistir una condición temporal del tutorial.
        if getattr(self, "_tutorial_condition_practice_active", False):
            controller = getattr(self, "_guided_tour_controller", None)
            if controller is not None:
                controller.close()  # Revierte la celda antes de confirmar el cierre.
        """
        Maneja el cierre de la ventana de forma segura e inteligente:
        1. Bloquea la salida si no hay reglas mínimas.
        2. Detecta cambios sin guardar.
        3. Guarda la posición visual (combos) para la próxima vez.
        """
        
        # ---------------------------------------------------------
        # 1. VERIFICAR REGLAS MÍNIMAS (Seguridad Crítica)
        # ---------------------------------------------------------
        """if not self._has_valid_rules():
            self._show_styled_info(
                "Imposible cerrar", 
                "El sistema necesita reglas para funcionar.\n"
                "Por favor, carga un archivo o crea al menos una regla.",
                icon=QMessageBox.Warning
            )
            event.ignore()
            return"""

        # ---------------------------------------------------------
        # 2. VERIFICAR CAMBIOS SIN GUARDAR
        # ---------------------------------------------------------
        current_state = self._get_current_state_string()
        should_close = False
        discard_changes = False
        
        if current_state != self.last_saved_state:
            # Preparar diálogo de confirmación
            reply = QMessageBox(self)
            reply.setWindowTitle("Cambios sin guardar")
            reply.setText("Hay cambios no guardados en las reglas.\n¿Desea guardarlos antes de salir?")
            reply.setIcon(QMessageBox.Question)
            
            btn_save = reply.addButton("Guardar", QMessageBox.AcceptRole)
            btn_discard = reply.addButton("No guardar", QMessageBox.DestructiveRole)
            btn_cancel = reply.addButton("Cancelar", QMessageBox.RejectRole)
            
            # Le asignamos los nombres de tu styles.py para que tomen los colores automáticamente
            btn_discard.setObjectName("Danger") 
            btn_cancel.setObjectName("CancelButton")
            
            reply.exec_()
            
            if reply.clickedButton() == btn_save:
                # Intentamos guardar
                self._guardar_archivo()
                # Verificamos si el guardado fue exitoso (el estado se igualó)
                if self._get_current_state_string() == self.last_saved_state:
                    should_close = True
            
            elif reply.clickedButton() == btn_discard:
                # "No guardar" debe descartar los cambios también de la
                # memoria temporal de sesión. El archivo en disco ya quedaba
                # intacto; esta bandera evita que el estado modificado se copie
                # luego a _session_cache y reaparezca al abrir el editor.
                should_close = True
                discard_changes = True
                
            else: # Cancelar
                should_close = False
        else:
            # No hay cambios, cerramos directo
            should_close = True

        # ---------------------------------------------------------
        # 3. FINALIZAR CIERRE Y GUARDAR ESTADO VISUAL
        # ---------------------------------------------------------
        if should_close: 
            # Guardamos la posición visual independientemente de si el usuario
            # decidió guardar o descartar los cambios.
            f1_idx = self.combo_f1.currentIndex()
            f2_idx = self.combo_f2.currentIndex()

            if discard_changes:
                # Recuperar exactamente el último estado persistido/aceptado.
                # last_saved_state es el snapshot JSON que se actualiza al
                # abrir o guardar correctamente una biblioteca.
                try:
                    cached_data = json.loads(self.last_saved_state)
                except Exception:
                    cached_data = None

                # Si por cualquier motivo el snapshot no pudiera reconstruirse,
                # intentamos leer el archivo actual como respaldo.
                if cached_data is None and self.current_file_path:
                    cached_data = self._cargar_json_nativo(self.current_file_path)
            else:
                # Guardar/estado sin cambios: conservar el estado actual. En
                # modo proyecto se mantiene únicamente el alcance requerido.
                self._save_current_grid_to_memory()
                if self.project_scope_mode:
                    cached_data = self._collect_project_scoped_data()
                else:
                    cached_data = self._recopilar_datos_archivo()

            RulesFrameWindow._session_cache = {
                "data": cached_data,
                "path": self.current_file_path,
                "f1_idx": f1_idx,
                "f2_idx": f2_idx
            }

            # Login_Frame consulta esta copia al recibir ``closed``. En caso de
            # "No guardar", contiene exactamente el último estado aceptado; no
            # las modificaciones descartadas que aún puedan quedar en widgets.
            if self.project_scope_mode and isinstance(cached_data, dict):
                self._project_rules_result = json.loads(
                    json.dumps(cached_data, ensure_ascii=False)
                )

            self.closed.emit()
            event.accept()
        else:
            event.ignore()
            
    def _try_autoload_state(self):
        """
        Intenta restaurar el estado desde la memoria de sesión (RAM).
        - Si cerraste el programa: _session_cache es None -> Inicia VACÍO.
        - Si solo cerraste la ventana: _session_cache tiene datos -> Restaura TODO.
        """
        cache = RulesFrameWindow._session_cache
        
        if cache:
            try:
                # 1. Recuperar datos y ruta guardados
                data = cache.get("data")
                path = cache.get("path")
                
                # Cargar la matriz
                if data:
                    self._cargar_datos_archivo(data)
                
                # Restaurar ruta y título de ventana
                self.current_file_path = path
                if path:
                    self.setWindowTitle(f"Editor de Reglas - {os.path.basename(path)}")
                
                # 2. Restaurar posición visual exacta (qué estabas mirando)
                idx1 = cache.get("f1_idx", 0)
                idx2 = cache.get("f2_idx", 0)
                
                # Validamos índices por seguridad
                if idx1 < self.combo_f1.count(): self.combo_f1.setCurrentIndex(idx1)
                if idx2 < self.combo_f2.count(): self.combo_f2.setCurrentIndex(idx2)
                
                # Actualizamos el snapshot para que no detecte "cambios sin guardar" falsos al abrir
                self.last_saved_state = self._get_current_state_string()
                
            except Exception as e:
                print(f"Error restaurando sesión: {e}")
        else:
            print("Inicio limpio (sin sesión previa en memoria).")

            
    def _restore_from_session(self):
        """Restaura el estado desde la memoria temporal (RAM)."""
        cache = RulesFrameWindow._session_cache
        if not cache: return

        try:
            # 1. Recuperar datos y ruta
            data = cache.get("data")
            path = cache.get("path")
            
            if data:
                self._cargar_datos_archivo(data)
                self.current_file_path = path
                if path:
                    self.setWindowTitle(f"Editor de Reglas - {os.path.basename(path)}")

            # 2. Restaurar posición visual (combos)
            idx1 = cache.get("f1_idx", 0)
            idx2 = cache.get("f2_idx", 0)
            
            if idx1 < self.combo_f1.count(): self.combo_f1.setCurrentIndex(idx1)
            if idx2 < self.combo_f2.count(): self.combo_f2.setCurrentIndex(idx2)
            
            print("Sesión restaurada desde memoria.")
            
        except Exception as e:
            print(f"Error restaurando sesión: {e}")
            
                        
    # --- DIÁLOGOS Y ESTILOS ---
    def _show_styled_info(self, title, text, icon=QMessageBox.Information):
        msg = QMessageBox(self)
        msg.setIcon(icon)
        msg.setWindowTitle(title)
        msg.setText(text)
        msg.addButton(QMessageBox.Ok)
        msg.exec_()

    def _show_styled_question(self, title, text):
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Question)
        msg.setWindowTitle(title)
        msg.setText(text)
        
        yes = msg.addButton(QMessageBox.Yes)
        yes.setObjectName("Danger") # Lo seteamos rojo por ser una acción crítica (ej. Eliminar)
        no = msg.addButton(QMessageBox.No)
        
        msg.setDefaultButton(no)
        msg.exec_()
        return QMessageBox.Yes if msg.clickedButton() == yes else QMessageBox.No

    def _show_styled_input(self, title, label):
        dlg = QInputDialog(self); dlg.setWindowTitle(title); dlg.setLabelText(label)
        dlg.setStyle(QStyleFactory.create("Fusion"));
        ok = dlg.exec_(); return dlg.textValue(), ok



if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = RulesFrameWindow() 
    window.show()
    sys.exit(app.exec_())