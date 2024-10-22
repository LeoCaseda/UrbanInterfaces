import tkinter as tk
from PIL import Image, ImageTk
from shapely.geometry import Polygon, Point
from shapely.validation import explain_validity

class ShapeApp:
    def __init__(self, root):
        self.root = root
        self.canvas = tk.Canvas(root, width=800, height=600, bg="white")
        self.canvas.pack()

        # Modos de dibujo
        self.current_mode = "pencil"  # Default: Dibujar formas irregulares
        self.start_x, self.start_y = None, None
        self.current_shape = None
        self.shapes = []  # Lista para almacenar las formas dibujadas (coordenadas y polígonos)
        self.intersections = []  # Lista para almacenar las intersecciones y las shapes que las generan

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
        self.polyline_points = []  # Reiniciar puntos de la polilínea
        self.is_drawing_polyline = True  # Activar el modo de dibujo de polilínea   

    def start_drawing(self, event):
        self.start_x, self.start_y = event.x, event.y
        if self.current_mode in ["pencil", "polyline"]:
            self.current_shape = [self.start_x, self.start_y]  # Almacena la forma

    def drawing(self, event):
        if self.current_mode == "pencil":
            # Dibujar línea mientras se mueve el ratón (para figuras a mano alzada)
            self.canvas.create_line(self.start_x, self.start_y, event.x, event.y, fill="black", width=2)
            self.current_shape += [event.x, event.y]  # Almacenar puntos
            self.start_x, self.start_y = event.x, event.y
        elif self.current_mode == "polyline":
            # Dibujar líneas rectas entre puntos
            if len(self.current_shape) >= 2:
                self.canvas.create_line(self.start_x, self.start_y, event.x, event.y, fill="black", width=2)
            self.start_x, self.start_y = event.x, event.y
            self.current_shape += [self.start_x, self.start_y]
        elif self.current_mode == "rectangle":
            if self.current_shape:
                self.canvas.delete(self.current_shape)
            self.current_shape = self.canvas.create_rectangle(self.start_x, self.start_y, event.x, event.y, outline="black")
        elif self.current_mode == "circle":
            if self.current_shape:
                self.canvas.delete(self.current_shape)
            radius = ((event.x - self.start_x)**2 + (event.y - self.start_y)**2) ** 0.5
            self.current_shape = self.canvas.create_oval(self.start_x - radius, self.start_y - radius,
                                                         self.start_x + radius, self.start_y + radius, outline="black")

    def end_drawing(self, event):
        if self.current_mode == "pencil":
            if len(self.current_shape) >= 4:
                x_first, y_first = self.current_shape[0], self.current_shape[1]
                x_last, y_last = self.current_shape[-2], self.current_shape[-1]
                
                if (x_first, y_first) != (x_last, y_last):
                    self.canvas.create_line(x_last, y_last, x_first, y_first, fill="black", width=2)
                    self.current_shape += [x_first, y_first]  # Cerrar figura a mano alzada
                
            if len(self.current_shape) >= 6:
                polygon = Polygon([(self.current_shape[i], self.current_shape[i+1]) for i in range(0, len(self.current_shape), 2)])
                if not polygon.is_valid:
                    polygon = polygon.buffer(0)
                self.shapes.append(("polygon", self.current_shape, polygon))
            self.current_shape = None
        elif self.current_mode == "polyline":
            if len(self.current_shape) >= 4:
                x_first, y_first = self.current_shape[0], self.current_shape[1]
                x_last, y_last = self.current_shape[-2], self.current_shape[-1]
                
                if (x_first, y_first) != (x_last, y_last):
                    self.canvas.create_line(x_last, y_last, x_first, y_first, fill="black", width=2)
                    self.current_shape += [x_first, y_first]  # Cerrar polilínea

            if len(self.current_shape) >= 6:
                polygon = Polygon([(self.current_shape[i], self.current_shape[i+1]) for i in range(0, len(self.current_shape), 2)])
                if not polygon.is_valid:
                    polygon = polygon.buffer(0)
                self.shapes.append(("polygon", self.current_shape, polygon))
            self.current_shape = None
        elif self.current_mode == "rectangle":
            rect_coords = self.canvas.coords(self.current_shape)
            polygon = Polygon([(rect_coords[0], rect_coords[1]), (rect_coords[2], rect_coords[1]),
                            (rect_coords[2], rect_coords[3]), (rect_coords[0], rect_coords[3])])
            self.shapes.append(("rectangle", rect_coords, polygon))
        elif self.current_mode == "circle":
            oval_coords = self.canvas.coords(self.current_shape)
            center_x = (oval_coords[0] + oval_coords[2]) / 2
            center_y = (oval_coords[1] + oval_coords[3]) / 2
            radius = (oval_coords[2] - oval_coords[0]) / 2
            circle = Point(center_x, center_y).buffer(radius)
            self.shapes.append(("circle", oval_coords, circle))

        
        self.check_intersections()

        self.current_shape = None

    def check_intersections(self):
        self.canvas.delete("intersection")
        self.intersections.clear()

        for i, (shape_type1, coords1, shape1) in enumerate(self.shapes):
            for j, (shape_type2, coords2, shape2) in enumerate(self.shapes):
                if i != j and shape1.is_valid and shape2.is_valid and shape1.intersects(shape2):
                    intersection = shape1.intersection(shape2)

                    if intersection.is_empty:
                        continue
                    elif isinstance(intersection, Polygon) or isinstance(intersection, Point):
                        self.store_intersection(intersection, [i, j])
                    else:
                        if hasattr(intersection, 'geoms'):
                            for geom in intersection.geoms:
                                if isinstance(geom, Polygon) or isinstance(geom, Point):
                                    self.store_intersection(geom, [i, j])

    def store_intersection(self, intersection, shape_indices):
        intersection_coords = list(intersection.exterior.coords) if isinstance(intersection, Polygon) else [(intersection.x, intersection.y)]
        self.intersections.append({"coords": intersection_coords, "shapes": shape_indices})
        self.draw_intersection(intersection)
        print(f"Coordenadas del area: {intersection.exterior.coords}")
        print(f"Shapes involucradas: {shape_indices}")

    def draw_intersection(self, intersection):
        if isinstance(intersection, Polygon):
            coords = list(intersection.exterior.coords)
            if len(coords) >= 3:
                flat_coords = [coord for point in coords for coord in point]
                self.canvas.create_polygon(flat_coords, fill="red", tags="intersection", outline="red")
        elif isinstance(intersection, Point):
            x, y = intersection.x, intersection.y
            self.canvas.create_oval(x - 2, y - 2, x + 2, y + 2, fill="red", tags="intersection", outline="red")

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
        for shape_type, shape_data, polygon in self.shapes:
            if shape_type == "polygon":
                self.canvas.create_polygon(shape_data, outline="black", width=2, fill="")
            elif shape_type == "rectangle":
                self.canvas.create_rectangle(shape_data, outline="black", width=2)
            elif shape_type == "circle":
                self.canvas.create_oval(shape_data, outline="black", width=2)
                
        # Recalcular y redibujar intersecciones
        self.check_intersections()

if __name__ == "__main__":
    root = tk.Tk()
    app = ShapeApp(root)
    root.mainloop()


