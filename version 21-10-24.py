import tkinter as tk
from shapely.geometry import Polygon, LineString
from math import cos, sin, radians
import random

class ShapeApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Shape Drawing App")
        self.canvas = tk.Canvas(root, width=900, height=900, bg="white")
        self.canvas.pack()
        
        self.shapes = []
        self.current_polyline = []
        self.dashed_line = None
        self.rotation_angle = 0
        self.border_color = "black"
        
        self.canvas.bind("<Return>", self.close_polyline)
        self.canvas.bind("<Button-1>", self.start_polyline)
        self.canvas.bind("<Motion>", self.update_dashed_line)
        self.root.bind("<Left>", self.rotate_left)
        self.root.bind("<Right>", self.rotate_right)
        #self.root.bind("<BackSpace>", lambda event: self.undo_last_shape())

    def close_polyline(self, event):
        if len(self.current_polyline) > 2:
            # Cerrar la polilínea uniendo el primer y último punto
            self.current_polyline.append((event.x, event.y))
            self.canvas.create_line(self.current_polyline[-2], self.current_polyline[-1], fill=self.border_color, width=2)
            
            # Guardar la polilínea en la lista de formas
            shape = {
                "coords": self.current_polyline,
                "diversidad": random.randint(1, 10),
                "masa_crítica": random.randint(1, 10),
                "orden": random.randint(1, 10)
            }
            self.shapes.append(shape)

            # Eliminar la línea punteada temporal
            if self.dashed_line:
                self.canvas.delete(self.dashed_line)
                self.dashed_line = None

            # Limpiar la polilínea actual
            self.current_polyline = []
            
            # Verificar intersecciones
            self.check_intersections()

    def start_polyline(self, event):
        # Añadir el punto actual a la polilínea
        self.current_polyline.append((event.x, event.y))
        self.canvas.create_oval(event.x - 2, event.y - 2, event.x + 2, event.y + 2, fill="black")

        # Si es el primer punto, no hay línea previa, por lo que no hacemos nada
        if len(self.current_polyline) > 1:
            # Dibujar la línea entre el penúltimo y el último punto
            self.canvas.create_line(self.current_polyline[-2], self.current_polyline[-1], dash=(5, 2), fill=self.border_color)

    def update_dashed_line(self, event):
        # Dibujar la línea punteada en tiempo real entre el último punto y el cursor
        if len(self.current_polyline) > 0:
            if self.dashed_line:
                self.canvas.delete(self.dashed_line)
            self.dashed_line = self.canvas.create_line(self.current_polyline[-1], (event.x, event.y), dash=(5, 2), fill=self.border_color)


    def check_intersections(self):
        self.canvas.delete("intersection")
        for i, shape1 in enumerate(self.shapes):
            for shape2 in self.shapes[i + 1:]:
                poly1 = Polygon(shape1["coords"])
                poly2 = Polygon(shape2["coords"])
                if poly1.intersects(poly2):
                    intersection = poly1.intersection(poly2)
                    avg_shapes = (shape1["diversidad"] + shape2["diversidad"]) / 2
                    if isinstance(intersection, Polygon):
                        fill_color = self.get_color_based_on_avg(avg_shapes)
                        intersection_coords = list(intersection.exterior.coords)
                        self.canvas.create_polygon(intersection_coords, fill=fill_color, tags="intersection")

    def get_color_based_on_avg(self, avg):
        if avg < 4:
            return "red"
        elif 4 <= avg < 7:
            return "yellow"
        else:
            return "green"

    def rotate_left(self, event):
        self.rotation_angle -= 5
        self.rotate_canvas()

    def rotate_right(self, event):
        self.rotation_angle += 5
        self.rotate_canvas()

    def rotate_canvas(self):
        self.canvas.delete("all")
        self.check_intersections()
        for shape in self.shapes:
            rotated_coords = []
            for x, y in shape["coords"]:
                x_new = (x - 450) * cos(radians(self.rotation_angle)) - (y - 450) * sin(radians(self.rotation_angle)) + 450
                y_new = (x - 450) * sin(radians(self.rotation_angle)) + (y - 450) * cos(radians(self.rotation_angle)) + 450
                rotated_coords.append((x_new, y_new))
            self.canvas.create_polygon(rotated_coords, outline="black", width=2)

    def undo_last_shape(self):
        if self.shapes:
            self.shapes.pop()
            self.canvas.delete("all")
            self.check_intersections()
            for shape in self.shapes:
                self.canvas.create_polygon(shape["coords"], outline="black", width=2)

    def change_border_color(self, color):
        self.border_color = color


if __name__ == "__main__":
    root = tk.Tk()
    app = ShapeApp(root)
    root.mainloop()
