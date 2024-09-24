import tkinter as tk
from PIL import Image, ImageTk
from shapely.geometry import Polygon, Point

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

        # Menú para elegir formas
        self.create_menu()

        # Enlazar eventos
        self.canvas.bind("<Button-1>", self.start_drawing)
        self.canvas.bind("<B1-Motion>", self.drawing)
        self.canvas.bind("<ButtonRelease-1>", self.end_drawing)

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

    def set_pencil_mode(self):
        self.current_mode = "pencil"

    def set_rectangle_mode(self):
        self.current_mode = "rectangle"

    def set_circle_mode(self):
        self.current_mode = "circle"

    def start_drawing(self, event):
        self.start_x, self.start_y = event.x, event.y
        if self.current_mode == "pencil":
            self.current_shape = [self.start_x, self.start_y]  # Almacena la forma

    def drawing(self, event):
        if self.current_mode == "pencil":
            # Dibujar línea mientras se mueve el ratón
            self.canvas.create_line(self.start_x, self.start_y, event.x, event.y, fill="black", width=2)
            self.current_shape += [event.x, event.y]  # Almacenar puntos
            self.start_x, self.start_y = event.x, event.y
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
            # Convertir la forma dibujada en un polígono de Shapely
            if len(self.current_shape) >= 6:  # Necesitamos al menos 3 puntos
                # Cerrar el polígono manualmente conectando el último punto con el primero
                self.current_shape.append(self.current_shape[0])  # Cerrar en el eje X
                self.current_shape.append(self.current_shape[1])  # Cerrar en el eje Y
                polygon = Polygon([(self.current_shape[i], self.current_shape[i+1]) for i in range(0, len(self.current_shape), 2)])
                self.shapes.append((self.current_shape, polygon))
            self.current_shape = None
        elif self.current_mode == "rectangle":
            rect_coords = self.canvas.coords(self.current_shape)
            polygon = Polygon([(rect_coords[0], rect_coords[1]), (rect_coords[2], rect_coords[1]),
                               (rect_coords[2], rect_coords[3]), (rect_coords[0], rect_coords[3])])
            self.shapes.append((rect_coords, polygon))
        elif self.current_mode == "circle":
            oval_coords = self.canvas.coords(self.current_shape)
            center_x = (oval_coords[0] + oval_coords[2]) / 2
            center_y = (oval_coords[1] + oval_coords[3]) / 2
            radius = (oval_coords[2] - oval_coords[0]) / 2
            circle = Point(center_x, center_y).buffer(radius)
            self.shapes.append((oval_coords, circle))

        # Verificar las intersecciones después de cada dibujo
        self.check_intersections()

        self.current_shape = None

    def check_intersections(self):
        # Eliminar todas las intersecciones previas del lienzo
        self.canvas.delete("intersection")
        
        # Comparar cada par de formas para verificar intersecciones
        for i, (_, shape1) in enumerate(self.shapes):
            for j, (_, shape2) in enumerate(self.shapes):
                if i != j and shape1.intersects(shape2):
                    intersection = shape1.intersection(shape2)
                    self.draw_intersection(intersection)

    def draw_intersection(self, intersection):
        if isinstance(intersection, Polygon):
            # Si la intersección es un polígono, extraemos los puntos y los dibujamos
            coords = list(intersection.exterior.coords)
            if len(coords) >= 3:
                flat_coords = [coord for point in coords for coord in point]
                self.canvas.create_polygon(flat_coords, fill="red", tags="intersection", outline="red")
        elif isinstance(intersection, Point):
            # Si la intersección es un punto, dibujarlo como un pequeño círculo
            x, y = intersection.x, intersection.y
            self.canvas.create_oval(x - 2, y - 2, x + 2, y + 2, fill="red", tags="intersection", outline="red")

    def rotate_image(self, angle):
        self.rotation_angle += angle

    def rotate_left(self, event):
        self.rotate_image(-10)

    def rotate_right(self, event):
        self.rotate_image(10)

root = tk.Tk()
app = ShapeApp(root)
root.mainloop()