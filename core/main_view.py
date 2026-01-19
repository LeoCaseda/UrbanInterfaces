import os
from PyQt5.QtWidgets import QGraphicsView, QGraphicsScene, QGraphicsPixmapItem, QGraphicsPathItem, QGraphicsItem
from PyQt5.QtGui import QPainter, QPixmap, QColor, QPen
from PyQt5.QtCore import Qt, QPointF, pyqtSignal

# Importamos tu clase de figura
try:
    from core.editable_path_item_2 import EditablePathItem
except ImportError:
    from PyQt5.QtWidgets import QGraphicsPathItem as EditablePathItem

class MainView(QGraphicsView):
    """
    Vista de visualización para la ventana principal.
    Usa la misma lógica de carga que DrawingView pero en modo Solo Lectura.
    """
    shapeSelected = pyqtSignal(dict)
    def __init__(self, parent=None):
        super().__init__(parent)
        
        # Escena
        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)
        
        # Selección   
        self.scene.selectionChanged.connect(self._on_selection_changed)
        
        # Configuración visual
        self.setRenderHint(QPainter.Antialiasing)
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorUnderMouse)
        
        # Variables
        self.background_item = None
        self.shapes = []
        
        # Ocultar barras
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

    def _on_selection_changed(self):
        """Detecta qué se seleccionó y envía los datos."""
        selected_items = self.scene.selectedItems()
        
        if not selected_items:
            # Si no hay nada seleccionado, enviamos diccionario vacío
            self.shapeSelected.emit({})
            return

        # Tomamos el primer ítem seleccionado (asumimos selección única)
        item = selected_items[0]
        
        # Si el ítem tiene el método para obtener propiedades, las enviamos
        if hasattr(item, 'get_properties'):
            props = item.get_properties()
            self.shapeSelected.emit(props)

    def load_background_image(self, path):
        """Carga una imagen de fondo desde una ruta de archivo."""
        # Limpieza segura del fondo anterior
        if self.background_item:
            if self.background_item.scene() == self.scene:
                self.scene.removeItem(self.background_item)
            self.background_item = None

        if not os.path.exists(path):
            print(f"Aviso: La imagen no existe en {path}")
            return

        pixmap = QPixmap(path)
        if not pixmap.isNull():
            self.background_item = QGraphicsPixmapItem(pixmap)
            self.background_item.setZValue(-1000) # Al fondo
            self.scene.addItem(self.background_item)
            # Resetear la vista para ver la imagen completa
            # self.fitInView(self.background_item, Qt.KeepAspectRatio) # Descomentar si quieres zoom automático
        else:
            print(f"Error: No se pudo cargar la imagen desde {path}")

    def load_project_data(self, project_data):
        """
        Recibe el diccionario del JSON y reconstruye la escena.
        (Basado en tu código funcional de DrawingView)
        """
        # 1. Limpiar todo (Igual que en DrawingView)
        self.scene.clear()
        self.shapes.clear()
        self.background_item = None 
        
        # 2. Cargar Imagen de Fondo (si viene en el JSON)
        bg_path = project_data.get("background_image")
        if bg_path and isinstance(bg_path, str):
            self.load_background_image(bg_path)

        # 3. Reconstruir figuras
        items_list = project_data.get("items", [])
        
        for item_dict in items_list:
            points = item_dict.get("points", [])
            if not points: continue

            # A. Preparar datos básicos
            first_pt = QPointF(points[0][0], points[0][1])
            color = QColor(item_dict.get("pen_color", "#000000"))
            width = item_dict.get("pen_width", 2.0)
            pen = QPen(color, width)
            shape_type = item_dict.get("shape_type", "Freehand")

            try:
                # B. Instanciar
                new_item = EditablePathItem(pen, first_pt, shape_type)

                # C. Reconstruir geometría
                qpoints = [QPointF(p[0], p[1]) for p in points]
                if hasattr(new_item, 'rebuild_from_points'):
                    new_item.rebuild_from_points(qpoints, pen)

                # D. Cerrar y Propiedades
                if item_dict.get("closed", False) and hasattr(new_item, 'close'):
                    new_item.close(pen)
                
                # Cargar datos (Masa critica, etc)
                props = item_dict.get("properties", {})
                if hasattr(new_item, 'set_properties'):
                    new_item.set_properties(props)

                # E. MODO SOLO LECTURA (La diferencia clave con DrawingView)
                if hasattr(new_item, 'setEditable'):
                    new_item.setEditable(False)
                new_item.setFlag(QGraphicsItem.ItemIsSelectable, True)
                new_item.setAcceptHoverEvents(True) 
                
                # F. Agregar a escena
                self.scene.addItem(new_item)
                self.shapes.append(new_item)
                
                # Restaurar Z
                if "z_value" in item_dict:
                    new_item.setZValue(item_dict["z_value"])
                    
            except Exception as e:
                print(f"Error cargando item: {e}")

    # Zoom con rueda del mouse
    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            factor = 1.1 if event.angleDelta().y() > 0 else 0.9
            self.scale(factor, factor)
            event.accept()
        else:
            super().wheelEvent(event)
            
    def filter_by_component(self, component_name):
        """
        Muestra solo las figuras cuyo 'componente' coincida con el nombre dado.
        Si el nombre es el valor por defecto, muestra todo.
        """
        # Valor que usas por defecto en el ComboBox
        DEFAULT_OPTION = "Seleccione un factor" 

        for item in self.shapes:
            # 1. Por defecto visible
            should_show = True
            
            # 2. Si hay un filtro específico seleccionado...
            if component_name and component_name != DEFAULT_OPTION:
                # Obtenemos las propiedades del item
                props = {}
                if hasattr(item, 'get_properties'):
                    props = item.get_properties()
                
                # Obtenemos el componente guardado en la figura (ej: "1 - TRAZADO")
                item_component = props.get("componente", "")
                
                # 3. Comparamos. Si no coinciden, ocultamos.
                # Usamos str() para asegurar comparación de texto
                if str(item_component) != str(component_name):
                    should_show = False
            
            # 4. Aplicar visibilidad
            item.setVisible(should_show)