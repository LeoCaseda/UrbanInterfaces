from PyQt5.QtWidgets import QUndoCommand

class AddItemCommand(QUndoCommand):
    # Agregamos 'view' como primer parámetro
    def __init__(self, view, scene, item, shapes_list, description="Agregar forma"):
        super().__init__(description)
        self.view = view  # Guardamos la referencia a la vista
        self.scene = scene
        self.item = item
        self.shapes_list = shapes_list

    def undo(self):
        if self.item.scene() == self.scene:
            self.scene.removeItem(self.item)
        if self.shapes_list is not None and self.item in self.shapes_list:
            self.shapes_list.remove(self.item)
        
        # ACTUALIZAR INTERSECCIONES
        if self.view:
            self.view.show_intersections()

    def redo(self):
        # Nota: QUndoStack llama a redo() automáticamente al hacer push().
        # Si la figura ya está en la escena (recién dibujada), no hace falta añadirla de nuevo,
        # pero tu lógica actual maneja bien si scene != scene.
        if self.item.scene() != self.scene:
            self.scene.addItem(self.item)
        if self.shapes_list is not None and self.item not in self.shapes_list:
            self.shapes_list.append(self.item)
            
        # ACTUALIZAR INTERSECCIONES
        if self.view:
            self.view.show_intersections()

class DeleteItemCommand(QUndoCommand):
    # Agregamos 'view' como primer parámetro
    def __init__(self, view, scene, item, shapes_list, description="Eliminar forma"):
        super().__init__(description)
        self.view = view  # Guardamos la referencia
        self.scene = scene
        self.item = item
        self.shapes_list = shapes_list

    def undo(self):
        if self.item.scene() != self.scene:
            self.scene.addItem(self.item)
        if self.shapes_list is not None and self.item not in self.shapes_list:
            self.shapes_list.append(self.item)
            
        # ACTUALIZAR INTERSECCIONES
        if self.view:
            self.view.show_intersections()

    def redo(self):
        if self.item.scene() == self.scene:
            self.scene.removeItem(self.item)
        if self.shapes_list is not None and self.item in self.shapes_list:
            self.shapes_list.remove(self.item)
            
        # ACTUALIZAR INTERSECCIONES
        if self.view:
            self.view.show_intersections()