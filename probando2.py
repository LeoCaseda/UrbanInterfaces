import tkinter as tk
from PIL import Image, ImageTk
from shapely.geometry import Polygon, Point
from shapely.validation import explain_validity
import random
from math import sin, cos, radians

class ShapeApp:
    def __init__(self, root):
        self.root = root
        self.canvas = tk.Canvas(root, width=800, height=600, bg="white")
        self.canvas.pack()

        # Modos de dibujo
        self.current_mode = "pencil"  # Default: Dibujar formas irregulares
        self.start_x, self.start_y = None, None
        self.current_shape = []
        self.shapes = []  # Lista para almacenar las formas dibujadas (coordenadas, polígonos y propiedades)
        self.intersections = []  # Lista para almacenar las intersecciones y las shapes que las generan
        #Esto para mi es innecesario guardarlo.
        #Ya que deberíamos guardarnos las formas y calcular las intersecciones cada vez.


        # Menú para elegir formas
        self.create_menu()

        # Enlazar eventos
        self.canvas.bind("<Button-1>", self.start_drawing)
        self.canvas.bind("<B1-Motion>", self.drawing)
        self.canvas.bind("<ButtonRelease-1>", self.end_drawing)
        
        # Botón de retroceder
        self.undo_button = tk.Button(self.canvas, text="Retroceder", command=self.undo_last_shape)
        self.undo_button.place(x=700, y=0)

        # Rotación
        self.rotation_angle = 0
        self.root.bind("<Left>", self.rotate_left)
        self.root.bind("<Right>", self.rotate_right)

    def create_menu(self):
        menu = tk.Menu(self.root)
        self.root.config(menu=menu)
        draw_menu = tk.Menu(menu, tearoff=0)
        menu.add_cascade(label="Dibujar", menu=draw_menu)
        draw_menu.add_command(label="Lápiz", command=self.set_pencil_mode)
        draw_menu.add_command(label="Rectángulo", command=self.set_rectangle_mode)
        draw_menu.add_command(label="Círculo", command=self.set_circle_mode)
        draw_menu.add_command(label="Polilínea", command=self.set_polyline_mode)

    def set_pencil_mode(self):
        self.current_mode = "pencil"

    def set_rectangle_mode(self):
        self.current_mode = "rectangle"

    def set_circle_mode(self):
        self.current_mode = "circle"

    def set_polyline_mode(self):
        self.current_mode = "polyline"

    def start_drawing(self, event):
        self.start_x, self.start_y = event.x, event.y
        if self.current_mode == "pencil":
            self.current_shape = [(self.start_x, self.start_y)]  # Iniciar la lista de puntos

    def drawing(self, event):
        if self.current_mode == "pencil":
            # Agregar los puntos a la lista y dibujar una línea entre el último y el nuevo punto
            self.current_shape.append((event.x, event.y))
            self.canvas.create_line(self.current_shape[-2], self.current_shape[-1], fill="black", width=2)
        else:
            self.canvas.delete("preview_shape")
            self.current_shape = self.get_current_shape(event.x, event.y)
            if self.current_shape:
                self.canvas.create_polygon(self.current_shape, outline="black", width=2, tags="preview_shape")

    def end_drawing(self, event):
        if self.current_mode == "pencil":
            if len(self.current_shape) > 2:
                # Cerrar la forma si es de tipo "pencil"
                self.current_shape.append(self.current_shape[0])
                self.canvas.create_polygon(self.current_shape, outline="black", width=2)

            shape_properties = {
                "diversidad": random.randint(1, 10),
                "masa_critica": random.randint(1, 10),
                "orden": random.randint(1, 10),
            }
            shape_avg = (shape_properties["diversidad"] + shape_properties["masa_critica"] + shape_properties["orden"]) / 3
            
            shape_polygon = Polygon(self.current_shape)
            self.shapes.append({
                "coords": self.current_shape,
                "polygon": shape_polygon,
                "avg": shape_avg,
                "properties": shape_properties
            })
            self.check_intersections()
        else:
            self.canvas.delete("preview_shape")
            self.current_shape = self.get_current_shape(event.x, event.y)
            if self.current_shape:
                shape_properties = {
                    "diversidad": random.randint(1, 10),
                    "masa_critica": random.randint(1, 10),
                    "orden": random.randint(1, 10),
                }
                shape_avg = (shape_properties["diversidad"] + shape_properties["masa_critica"] + shape_properties["orden"]) / 3
                
                shape_polygon = Polygon(self.current_shape)
                self.shapes.append({
                    "coords": self.current_shape,
                    "polygon": shape_polygon,
                    "avg": shape_avg,
                    "properties": shape_properties
                })
                self.canvas.create_polygon(self.current_shape, outline="black", width=2)
                self.check_intersections()

    def get_current_shape(self, x, y):
        if self.current_mode == "rectangle":
            return [
                (self.start_x, self.start_y),
                (x, self.start_y),
                (x, y),
                (self.start_x, y)
            ]
        elif self.current_mode == "circle":
            r = ((x - self.start_x) ** 2 + (y - self.start_y) ** 2) ** 0.5
            return [
                (
                    self.start_x + r * cos(radians(theta)),
                    self.start_y + r * sin(radians(theta))
                ) for theta in range(0, 360, 10)
            ]
        elif self.current_mode == "polyline":
            pass  # Polilínea aún no implementada
        return None

    def check_intersections(self):
        self.intersections.clear()
        self.canvas.delete("intersection")

        for i, shape1 in enumerate(self.shapes):
            for j, shape2 in enumerate(self.shapes):
                if i < j:
                    if shape1["polygon"].intersects(shape2["polygon"]):
                        intersection = shape1["polygon"].intersection(shape2["polygon"])
                        avg_shapes = (shape1["avg"] + shape2["avg"]) / 2
                        self.intersections.append({
                            "coords": intersection,
                            "shapes": [i, j],
                            "avg": avg_shapes
                        })
                        self.draw_intersection(intersection, avg_shapes)

    def draw_intersection(self, intersection, avg_shapes):
        color = "dark gray" if avg_shapes > 7 else "gray" if avg_shapes>5 else "light gray"

        if isinstance(intersection, Polygon):
            coords = list(intersection.exterior.coords)
            if len(coords) >= 3:
                flat_coords = [coord for point in coords for coord in point]
                self.canvas.create_polygon(flat_coords, fill=color, tags="intersection", outline=color)
        elif isinstance(intersection, Point):
            x, y = intersection.x, intersection.y
            self.canvas.create_oval(x - 2, y - 2, x + 2, y + 2, fill=color, tags="intersection", outline=color)

    def rotate_image(self, angle):
        self.rotation_angle += angle

    def rotate_left(self, event):
        self.rotate_image(-10)

    def rotate_right(self, event):
        self.rotate_image(10)
        
    def undo_last_shape(self):
        if self.shapes:
            self.shapes.pop()
            self.canvas.delete("all")
            self.redraw_shapes()

    def redraw_shapes(self):
        for shape in self.shapes:
            self.canvas.create_polygon(shape["coords"], outline="black", width=2)
        self.check_intersections()

if __name__ == "__main__":
    root = tk.Tk()
    app = ShapeApp(root)
    root.mainloop()
