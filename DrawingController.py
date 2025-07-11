from PyQt5.QtWidgets import QApplication, QGraphicsView
from PyQt5.QtGui import QColor
from PyQt5.QtCore import Qt, QRectF
from Editable_path_Item import EditablePathItem
from DrawingModel import DrawingModel
import sys


class DrawingController:
    def __init__(self):
        self.model = DrawingModel()
        self.view = None
    
    def set_view(self, view):
        """Establece la vista"""
        self.view = view
    
    def set_draw_mode(self, mode):
        """Establece el modo de dibujo"""
        self.model.set_draw_mode(mode)
    
    def set_draw_color(self, color):
        """Establece el color de dibujo"""
        self.model.set_draw_color(color)
    
    def set_edge_value(self, edge):
        """Establece el valor del borde"""
        self.model.set_edge_value(edge)
    
    def set_file_path(self, file_path):
        """Establece la ruta del archivo"""
        self.model.set_file_path(file_path)
    
    def handle_wheel_event(self, event):
        """Maneja el evento de scroll del mouse para zoom"""
        if QApplication.keyboardModifiers() == Qt.ControlModifier:
            if event.angleDelta().y() > 0:
                self.view.apply_zoom(self.model.scale_factor)
            elif event.angleDelta().y() < 0:
                self.view.apply_zoom(1 / self.model.scale_factor)
    
    def handle_mouse_press(self, event, scene_pos):
        """Maneja el evento de presionar el mouse"""
        if event.button() == Qt.LeftButton and not self.model.editable_mode:
            if self.model.draw_mode == "Freehand":
                self._handle_freehand_press(scene_pos)
            elif self.model.draw_mode == "Polyline":
                self._handle_polyline_press(scene_pos)
            elif self.model.draw_mode == "Select":
                self._handle_select_press(scene_pos)
        # Si está en modo editable, no hacer nada para permitir que los items EditablePathItem manejen los eventos
    
    def handle_mouse_release(self, event, scene_pos):
        """Maneja el evento de liberar el mouse"""
        if self.model.draw_mode == "Freehand" and self.model.is_drawing:
            self._handle_freehand_release()
        elif self.model.draw_mode == "Select" and self.model.select_start:
            self._handle_select_release(scene_pos)
    
    def handle_mouse_move(self, event, scene_pos):
        """Maneja el evento de mover el mouse"""
        # Solo manejar eventos si no está en modo editable
        if not self.model.editable_mode:
            if self.model.draw_mode == "Freehand" and self.model.is_drawing:
                self._handle_freehand_move(scene_pos)
            elif self.model.draw_mode == "Polyline" and self.model.current_coord:
                self._handle_polyline_move(scene_pos)
            elif self.model.draw_mode == "Select" and self.model.select_start:
                self._handle_select_move(scene_pos)
    
    def handle_key_press(self, event):
        """Maneja el evento de presionar una tecla"""
        if event.key() == Qt.Key_Return:
            return self._handle_return_key()
        elif event.key() == Qt.Key_E:
            return self._handle_edit_key()
        return False
    
    def _handle_freehand_press(self, scene_pos):
        """Maneja el press para modo freehand"""
        self.model.is_drawing = True
        self.model.add_point(scene_pos)
        
        drawing_path = self.model.create_new_path(scene_pos)
        self.view.create_path_item(drawing_path, self.model.get_pen())
    
    def _handle_freehand_move(self, scene_pos):
        """Maneja el move para modo freehand"""
        if self.model.drawing_path:
            self.model.add_line_to_path(scene_pos)
            self.view.update_path_item(self.model.drawing_path)
    
    def _handle_freehand_release(self):
        """Maneja el release para modo freehand"""
        self.model.is_drawing = False
        self.model.close_current_path()
        
        if self.model.drawing_path:
            self.view.update_path_item(self.model.drawing_path)
            editable_item = EditablePathItem(self.model.drawing_path, pen=self.model.get_pen())
            self.view.remove_path_item()
            self.view.add_editable_item(editable_item)
            self.model.add_shape_to_collection(editable_item)
    
    def _handle_polyline_press(self, scene_pos):
        """Maneja el press para modo polyline"""
        if not self.model.drawing_path:
            drawing_path = self.model.create_new_path(scene_pos)
            self.view.create_path_item(drawing_path, self.model.get_pen())
        else:
            self.view.remove_temp_path_item()
            self.model.add_line_to_path(scene_pos)
            self.view.update_path_item(self.model.drawing_path)
        
        self.model.current_coord = scene_pos
    
    def _handle_polyline_move(self, scene_pos):
        """Maneja el move para modo polyline"""
        temp_path = self.model.create_temp_path(self.model.current_coord, scene_pos)
        self.view.create_temp_path_item(temp_path, self.model.get_temp_pen())
    
    def _handle_select_press(self, scene_pos):
        """Maneja el press para modo select"""
        self.model.select_start = scene_pos
        self.view.remove_selection_rect()
    
    def _handle_select_move(self, scene_pos):
        """Maneja el move para modo select"""
        rect = QRectF(self.model.select_start, scene_pos).normalized()
        self.view.create_selection_rect(rect, self.model.get_temp_pen())
    
    def _handle_select_release(self, scene_pos):
        """Maneja el release para modo select"""
        selection_rect = QRectF(self.model.select_start, scene_pos).normalized()
        
        # Buscar formas dentro del rectángulo
        selected_shapes = self.model.get_shapes_in_area(selection_rect)
        for shape in selected_shapes:
            shape.pen.setColor(QColor(self.model.color))
            shape.setPen(shape.pen)
        
        # Limpiar estado de selección
        self.view.remove_selection_rect()
        self.model.select_start = None
    
    def _handle_return_key(self):
        """Maneja la tecla Return"""
        if self.model.draw_mode == "Polyline" and self.model.drawing_path:
            if self.model.drawing_path.elementCount() > 2:
                self.model.close_current_path()
                self.view.update_path_item(self.model.drawing_path)
                self.view.remove_temp_path_item()
                
                editable_item = EditablePathItem(self.model.drawing_path, pen=self.model.get_pen())
                self.view.remove_path_item()
                self.view.add_editable_item(editable_item)
                self.model.add_shape_to_collection(editable_item)
                
                self.model.reset_drawing_state()
                return True
        elif self.model.draw_mode == "Freehand":
            self.view.remove_path_item()
            return True
        return False
    
    def _handle_edit_key(self):
        """Maneja la tecla E para modo edición"""
        self.model.set_editable_mode(not self.model.editable_mode)
        
        # Actualizar todas las formas
        for path in self.model.shape_path:
            path.setEditable(self.model.editable_mode)
        
        # Cambiar modo de arrastre de la vista - CRÍTICO para la edición
        if self.model.editable_mode:
            self.view.set_drag_mode(QGraphicsView.NoDrag)
            # También deshabilitar el zoom para evitar interferencias
            self.view.setDragMode(QGraphicsView.NoDrag)
        else:
            self.view.set_drag_mode(QGraphicsView.ScrollHandDrag)
        
        return True


# Función para crear y ejecutar la aplicación
def main():
    app = QApplication(sys.argv)
    
    # Crear controlador
    controller = DrawingController()
    
    # Crear vista (importar aquí para evitar dependencias circulares)
    from DrawingView import DrawingView
    view = DrawingView(controller)
    controller.set_view(view)
    
    # Configurar y mostrar la aplicación
    view.setWindowTitle("Shape App")
    view.show()
    
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()