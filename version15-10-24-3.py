import tkinter as tk
from PIL import Image, ImageTk
from shapely.geometry import Polygon, Point, LineString
from shapely.validation import explain_validity
import random
from math import sin, cos, radians

class ShapeApp:
    def __init__(self, root):
        self.root = root
        self.canvas = tk.Canvas(root, width=800, height=600, bg="white")
        self.canvas.pack()

        self.current_mode = "pencil"
        self.start_x, self.start_y = None, None
        self.current_shape = []
        self.shapes = []
        self.selected_segment = None  # Segmento seleccionado
        self.border_segments = []  # Segmentos de bordes con longitud y ID

        # ID para los bordes
        self.segment_id_counter = 0

        self.create_menu()

        self.canvas.bind("<Button-1>", self.start_drawing)
        self.canvas.bind("<B1-Motion>", self.drawing)
        self.canvas.bind("<ButtonRelease-1>", self.end_drawing)

        # Botones para seleccionar el color del borde
        self.red_button = tk.Button(self.canvas, text="Borde Rojo", command=lambda: self.change_border_color("red"))
        self.red_button.place(x=500, y=0)

        self.blue_button = tk.Button(self.canvas, text="Borde Azul", command=lambda: self.change_border_color("blue"))
        self.blue_button.place(x=400, y=0)

        # Mostrar la longitud del borde
        self.length_label = tk.Label(self.canvas, text="Longitud del borde: N/A")
        self.length_label.place(x=300, y=0)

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
        elif self.current_mode == "select":
            self.selected_segment = None  # Limpiar selección anterior

    def drawing(self, event):
        if self.current_mode == "pencil":
            self.current_shape.append((event.x, event.y))
            self.canvas.create_line(self.current_shape[-2], self.current_shape[-1], fill="black", width=2)

    def end_drawing(self, event):
        if self.current_mode == "pencil":
            if len(self.current_shape) > 2:
                self.current_shape.append(self.current_shape[0])
                self.canvas.create_polygon(self.current_shape, outline="black", width=2)

            shape_polygon = Polygon(self.current_shape)
            self.shapes.append({
                "coords": self.current_shape,
                "polygon": shape_polygon
            })

    def change_border_color(self, color):
        if self.current_shape:
            # Seleccionar un segmento entre dos puntos cercanos
            for i in range(len(self.current_shape) - 1):
                if self.is_near_segment(self.start_x, self.start_y, self.current_shape[i], self.current_shape[i + 1]):
                    segment = (self.current_shape[i], self.current_shape[i + 1])
                    length = self.calculate_length(segment)

                    # Asignar ID y guardar el borde
                    self.segment_id_counter += 1
                    self.border_segments.append({
                        "id": self.segment_id_counter,
                        "segment": segment,
                        "length": length
                    })

                    # Dibujar el borde con el color seleccionado
                    self.canvas.create_line(segment[0][0], segment[0][1], segment[1][0], segment[1][1], fill=color, width=2)

                    # Mostrar la longitud del borde coloreado
                    self.length_label.config(text=f"Longitud del borde: {length:.2f} px (ID: {self.segment_id_counter})")
                    break

    def is_near_segment(self, x, y, point1, point2, tolerance=5):
        """Verifica si (x, y) está cerca del segmento entre point1 y point2."""
        line = LineString([point1, point2])
        point = Point(x, y)
        return line.distance(point) <= tolerance

    def calculate_length(self, segment):
        """Calcula la longitud del segmento usando la distancia euclidiana."""
        x1, y1 = segment[0]
        x2, y2 = segment[1]
        return ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5

if __name__ == "__main__":
    root = tk.Tk()
    app = ShapeApp(root)
    root.mainloop()
