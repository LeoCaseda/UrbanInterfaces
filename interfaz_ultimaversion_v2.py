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
        self.polyline_points = []  # Almacena los puntos de la polilínea
        self.temp_line = None  # Línea temporal de la polilínea

        # Menú para elegir formas
        self.create_menu()

        # Enlazar eventos
        self.canvas.bind("<Button-1>", self.start_drawing)
        self.canvas.bind("<Motion>", self.preview_line)  # Para la línea temporal de la polilínea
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
        draw_menu.add_command(label="Polilínea", command=self.set_polyline_mode)  # Añadir polilínea al menú

    def set_pencil_mode(self):
        self.current_mode = "pencil"

    def set_rectangle_mode(self):
        self.current_mode = "rectangle"

    def set_circle_mode(self):
        self.current_mode = "circle"
    
    def set_polyline_mode(self):
        self.current_mode = "polyline"  # Nuevo modo para polilínea
        self.polyline_points = []  # Reiniciar los puntos de la polilínea
        self.temp_line = None  # Eliminar la línea temporal

    def start_drawing(self, event):
        if self.current_mode == "polyline":
            # Agregar un nuevo punto a la polilínea
            self.polyline_points.append((event.x, event.y))
            if len(self.polyline_points) > 1:
                # Dibujar la línea desde el último punto hasta el nuevo
                self.canvas.create_line(self.polyline_points[-2], self.polyline_points[-1], fill="black", width=2)
            self.temp_line = None  # Limpiar la línea temporal
        else:
            self.start_x, self.start_y = event.x, event.y
            if self.current_mode == "pencil":
                self.current_shape = [self.start_x, self.start_y]  # Almacena la forma

    def preview_line(self, event):
        if self.current_mode == "polyline" and self.polyline_points:
            # Mostrar una línea temporal mientras mueves el ratón antes de hacer clic
            if self.temp_line:
                self.canvas.delete(self.temp_line)
            last_point = self.polyline_points[-1]
            self.temp_line = self.canvas.create_line(last_point[0], last_point[1], event.x, event.y, fill="gray", dash=(4, 2))

    def end_drawing(self, event):
        if self.current_mode == "polyline":
            # Cerrar la polilínea cuando se complete
            if len(self.polyline_points) >= 3:
                first_point = self.polyline_points[0]
                last_point = self.polyline_points[-1]
                
                if first_point != last_point:
                    # Dibujar la última línea de cierre
                    self.canvas.create_line(last_point[0], last_point[1], first_point[0], first_point[1], fill="black", width=2)
                    self.polyline_points.append(first_point)  # Cerrar la polilínea

                # Crear el polígono de la polilínea
                polygon = Polygon(self.polyline_points)
                if not polygon.is_valid:
                    polygon = polygon.buffer(0)
                self.shapes.append(("polygon", self.polyline_points, polygon))

                # Reiniciar los puntos para la próxima polilínea
                self.polyline_points = []
                self.temp_line = None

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

    def check_intersections(self):
        # Eliminar todas las intersecciones previas del lienzo
        self.canvas.delete("intersection")
        
        # Comparar cada par de formas para verificar intersecciones
        for i, (_, _, shape1) in enumerate(self.shapes):
            for j, (_, _, shape2) in enumerate(self.shapes):
                if i != j and shape1.is_valid and shape2.is_valid and shape1.intersects(shape2):
                    intersection = shape1.intersection(shape2)
                    
                    # Verificar si la intersección es válida
                    if intersection.is_empty:
                        continue  # No hay intersección
                    elif isinstance(intersection, Polygon) or isinstance(intersection, Point):
                        self.draw_intersection(intersection)
                    else:
                        # Manejar geometrías complejas como colecciones de polígonos/puntos
                        if hasattr(intersection, 'geoms'):
                            for geom in intersection.geoms:
                                if isinstance(geom, Polygon) or isinstance(geom, Point):
                                    self.draw_intersection(geom)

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
        
    def undo_last_shape(self):
        if self.shapes:
            self.shapes.pop()  # Elimina la última figura de la lista
            self.canvas.delete("all")  # Limpia el lienzo
            self.redraw_shapes()  # Redibuja todas las figuras restantes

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
