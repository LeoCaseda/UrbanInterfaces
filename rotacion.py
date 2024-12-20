import tkinter as tk
from shapely.geometry import Polygon
import math

class ShapeApp:
    def __init__(self, root):
        self.root = root
        self.canvas = tk.Canvas(root, width=800, height=600, bg="white")
        self.canvas.pack()

        self.shapes = []  # Lista para almacenar las formas (coordenadas originales y rotadas)
        self.current_shape = []  # Coordenadas de la forma actual
        self.start_x, self.start_y = None, None

        # Enlazar eventos de dibujo
        self.canvas.bind("<Button-1>", self.start_drawing)
        self.canvas.bind("<B1-Motion>", self.drawing)
        self.canvas.bind("<ButtonRelease-1>", self.end_drawing)

        # Enlazar eventos de rotación
        self.rotation_angle = 0  # Ángulo de rotación actual en grados
        self.root.bind("<Left>", self.rotate_left)
        self.root.bind("<Right>", self.rotate_right)

    def start_drawing(self, event):
        self.start_x, self.start_y = event.x, event.y
        self.current_shape = [(self.start_x, self.start_y)]  # Iniciar la lista de puntos

    def drawing(self, event):
        self.current_shape.append((event.x, event.y))
        self.canvas.create_line(self.current_shape[-2], self.current_shape[-1], fill="black", width=2)

    def end_drawing(self, event):
        if len(self.current_shape) > 2:
            # Cerrar la forma
            self.current_shape.append(self.current_shape[0])
            self.canvas.create_polygon(self.current_shape, outline="black", width=2)
            shape_polygon = Polygon(self.current_shape)
            self.shapes.append({
                "original_coords": self.current_shape[:],  # Guardar las coordenadas originales
                "current_coords": self.current_shape[:],   # Las coordenadas actuales que rotan
                "polygon": shape_polygon,
                "rotation_angle": 0  # Guardar el ángulo de rotación inicial
            })
    
    def rotate_left(self, event):
        self.rotate_shape(-10)

    def rotate_right(self, event):
        self.rotate_shape(10)

    def rotate_shape(self, delta_angle):
        if not self.shapes:
            return

        # Obtener la última forma añadida
        shape = self.shapes[-1]
        shape["rotation_angle"] += delta_angle  # Actualizar el ángulo total de rotación

        # Rotar la forma con respecto a las coordenadas originales
        original_coords = shape["original_coords"]
        rotation_angle = shape["rotation_angle"]
        cx, cy = self.get_center(original_coords)  # Centro de rotación

        rotated_coords = []
        for x, y in original_coords:
            # Calcular las nuevas coordenadas después de aplicar la rotación
            new_x = cx + (x - cx) * math.cos(math.radians(rotation_angle)) - (y - cy) * math.sin(math.radians(rotation_angle))
            new_y = cy + (x - cx) * math.sin(math.radians(rotation_angle)) + (y - cy) * math.cos(math.radians(rotation_angle))
            rotated_coords.append((new_x, new_y))

        # Actualizar el canvas con la figura rotada
        self.canvas.delete("all")  # Limpiar el canvas
        self.canvas.create_polygon(rotated_coords, outline="black", width=2)
        shape["current_coords"] = rotated_coords  # Actualizar las coordenadas rotadas

    def get_center(self, coords):
        # Calcular el centroide de la figura (punto medio)
        x_coords = [x for x, y in coords]
        y_coords = [y for x, y in coords]
        cx = sum(x_coords) / len(x_coords)
        cy = sum(y_coords) / len(y_coords)
        return cx, cy


if __name__ == "__main__":
    root = tk.Tk()
    app = ShapeApp(root)
    root.mainloop()
