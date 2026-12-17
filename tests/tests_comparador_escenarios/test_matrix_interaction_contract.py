"""Pruebas estáticas del contrato de interacción de la matriz de reglas.

La ejecución gráfica requiere PyQt5 y se valida manualmente en Windows/Linux.
"""
import ast
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
RULES_FRAME_PATH = PROJECT_ROOT / "urban_interfaces" / "ui" / "rules_frame.py"
STYLES_PATH = PROJECT_ROOT / "urban_interfaces" / "ui" / "styles.py"


class MatrixInteractionContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules_source = RULES_FRAME_PATH.read_text(encoding="utf-8")
        cls.styles_source = STYLES_PATH.read_text(encoding="utf-8")
        cls.tree = ast.parse(cls.rules_source)
        cls.matrix_cell = next(
            node for node in cls.tree.body
            if isinstance(node, ast.ClassDef) and node.name == "MatrixCellWidget"
        )
        cls.matrix_methods = {
            node.name: node for node in cls.matrix_cell.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }

    def test_cell_supports_click_and_double_click(self):
        self.assertIn("mousePressEvent", self.matrix_methods)
        self.assertIn("mouseDoubleClickEvent", self.matrix_methods)
        self.assertIn("eventFilter", self.matrix_methods)

    def test_double_click_excludes_interactive_controls(self):
        self.assertIn("_is_interactive_target", self.matrix_methods)
        event_filter = ast.get_source_segment(
            self.rules_source, self.matrix_methods["eventFilter"]
        )
        self.assertIn("QEvent.MouseButtonDblClick", event_filter)
        self.assertIn("self.open_expanded_editor()", event_filter)
        self.assertIn("not self._is_interactive_target(watched)", event_filter)

    def test_dynamic_condition_rows_receive_event_filters(self):
        add_condition = ast.get_source_segment(
            self.rules_source, self.matrix_methods["add_condition_row"]
        )
        self.assertIn("_install_matrix_interaction_filters(condition)", add_condition)
        self.assertIn("_install_matrix_interaction_filters(connector)", add_condition)

    def test_hover_preview_and_context_label_are_removed(self):
        for obsolete in (
            "hoverEntered", "hoverLeft", "_hover_matrix_coordinate",
            "lbl_matrix_active", "MatrixGuideActive",
        ):
            self.assertNotIn(obsolete, self.rules_source)
            self.assertNotIn(obsolete, self.styles_source)
        self.assertNotIn('[hovered="true"]', self.styles_source)

    def test_persistent_row_column_and_intersection_styles_remain(self):
        self.assertIn('QWidget#MatrixCell[rowActive="true"]', self.styles_source)
        self.assertIn('QWidget#MatrixCell[columnActive="true"]', self.styles_source)
        self.assertIn('QWidget#MatrixCell[activeCell="true"]', self.styles_source)


if __name__ == "__main__":
    unittest.main()
