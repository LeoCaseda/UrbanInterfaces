from PyQt5.QtGui import QPen, QColor, QPainterPath
from PyQt5.QtCore import Qt, QPointF


class DrawingModel:
    def __init__(self):
        # Configuración del dibujo
        self.draw_mode = "Freehand"
        self.edge_value = 0
        self.color = "Black"
        
        # Configuración de herramientas
        self.pen = QPen(Qt.black, 2)
        self.temp_pen = QPen(Qt.red, 2, Qt.DashLine)
        
        # Estado del dibujo
        self.is_drawing = False
        self.shape_id = 0
        self.point_list = []
        self.shape_path = []
        
        # Configuración de vista
        self.scale_factor = 1.15
        self.file_path = None
        
        # Estado de selección
        self.select_start = None
        self.editable_mode = False
        
        # Estado de paths temporales
        self.drawing_path = None
        self.drawing_temp_path = None
        self.current_coord = None
    
    def set_draw_mode(self, mode):
        """Establece el modo de dibujo"""
        self.draw_mode = mode
    
    def set_draw_color(self, color):
        """Establece el color de dibujo"""
        self.pen.setColor(QColor(color))
        self.color = color
    
    def set_edge_value(self, edge):
        """Establece el valor del borde y ajusta el color"""
        self.edge_value = edge
        self.pen.setColor(QColor("Black"))
        self.color = "Black"
        if edge >= 0:
            self.pen.setColor(QColor("Red"))
            self.color = "Red"
    
    def add_point(self, scene_pos):
        """Añade un punto a la lista de puntos"""
        self.point_list.append((scene_pos, self.color, self.edge_value))
    
    def create_new_path(self, start_pos):
        """Crea un nuevo path comenzando en la posición dada"""
        self.drawing_path = QPainterPath(start_pos)
        return self.drawing_path
    
    def add_line_to_path(self, pos):
        """Añade una línea al path actual"""
        if self.drawing_path:
            self.drawing_path.lineTo(pos)
    
    def create_temp_path(self, start_pos, end_pos):
        """Crea un path temporal para vista previa"""
        self.drawing_temp_path = QPainterPath(start_pos)
        self.drawing_temp_path.lineTo(end_pos)
        return self.drawing_temp_path
    
    def close_current_path(self):
        """Cierra el path actual"""
        if self.drawing_path:
            self.drawing_path.closeSubpath()
    
    def add_shape_to_collection(self, shape_item):
        """Añade una forma a la colección de formas"""
        self.shape_path.append(shape_item)
    
    def get_shapes_in_area(self, selection_rect):
        """Devuelve las formas que están dentro del área de selección"""
        selected_shapes = []
        for item in self.shape_path:
            if selection_rect.contains(item.sceneBoundingRect()):
                selected_shapes.append(item)
        return selected_shapes
    
    def set_editable_mode(self, editable):
        """Establece el modo editable"""
        self.editable_mode = editable
    
    def reset_drawing_state(self):
        """Reinicia el estado de dibujo"""
        self.is_drawing = False
        self.drawing_path = None
        self.drawing_temp_path = None
        self.current_coord = None
    
    def set_file_path(self, file_path):
        """Establece la ruta del archivo"""
        self.file_path = file_path
    
    def get_pen(self):
        """Devuelve el pen actual"""
        return self.pen
    
    def get_temp_pen(self):
        """Devuelve el pen temporal"""
        return self.temp_pen