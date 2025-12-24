from PyQt5.QtWidgets import QUndoCommand

class AddItemCommand(QUndoCommand):
    def __init__(self, scene, item, shapes_list, description="Agregar forma"):
        super().__init__(description)
        self.scene = scene
        self.item = item
        self.shapes_list = shapes_list

    def undo(self):
        if self.item.scene() == self.scene:
            self.scene.removeItem(self.item)
        if self.shapes_list is not None and self.item in self.shapes_list:
            self.shapes_list.remove(self.item)

    def redo(self):
        if self.item.scene() != self.scene:
            self.scene.addItem(self.item)
        if self.shapes_list is not None and self.item not in self.shapes_list:
            self.shapes_list.append(self.item)

class DeleteItemCommand(QUndoCommand):
    def __init__(self, scene, item, shapes_list, description="Eliminar forma"):
        super().__init__(description)
        self.scene = scene
        self.item = item
        self.shapes_list = shapes_list

    def undo(self):
        if self.item.scene() != self.scene:
            self.scene.addItem(self.item)
        if self.shapes_list is not None and self.item not in self.shapes_list:
            self.shapes_list.append(self.item)

    def redo(self):
        if self.item.scene() == self.scene:
            self.scene.removeItem(self.item)
        if self.shapes_list is not None and self.item in self.shapes_list:
            self.shapes_list.remove(self.item)