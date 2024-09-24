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
        self.intersections = []  # Lista para almacenar intersecciones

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

        # Marco para el formulario de propiedades
        self.form_frame = tk.Frame(self.root)
        self.form_frame.place(x=850, y=0)
        
        self.current_shape_properties = None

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
                self.shapes.append(("polygon", self.current_shape, polygon, None))  # Se añade None para el campo de propiedades
            self.current_shape = None
        elif self.current_mode == "polyline":
            # Cerrar la polilínea al terminar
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
                self.shapes.append(("polygon", self.current_shape, polygon, None))  # Se añade None para el campo de propiedades
            self.current_shape = None
        elif self.current_mode == "rectangle":
            rect_coords = self.canvas.coords(self.current_shape)
            polygon = Polygon([(rect_coords[0], rect_coords[1]), (rect_coords[2], rect_coords[1]),
                            (rect_coords[2], rect_coords[3]), (rect_coords[0], rect_coords[3])])
            self.shapes.append(("rectangle", rect_coords, polygon, None))
        elif self.current_mode == "circle":
            oval_coords = self.canvas.coords(self.current_shape)
            center_x = (oval_coords[0] + oval_coords[2]) / 2
            center_y = (oval_coords[1] + oval_coords[3]) / 2
            radius = (oval_coords[2] - oval_coords[0]) / 2
            circle = Point(center_x, center_y).buffer(radius)
            self.shapes.append(("circle", oval_coords, circle, None))

        # Mostrar formulario para capturar las propiedades del factor
        self.show_formulario()
        self.check_intersections()

    def show_formulario(self):
        self.form_frame.tkraise()
        self.crear_formulario()
        self.form_frame.lift()
    
    def crear_formulario(self):
        # Limpiar el marco antes de agregar nuevos widgets
        for widget in self.form_frame.winfo_children():
            widget.destroy()
        
        # Menú desplegable para el tipo de factor
        tk.Label(self.form_frame, text="Tipo de factor: ").grid(row=0, column=0)
        self.tipo_factor_var = tk.StringVar(self.form_frame)
        self.tipo_factor_var.set("Fisico")  # Valor por defecto
        tipo_factor_options = ["Fisico", "Simbolico", "Cultural"]
        self.tipo_factor_menu = tk.OptionMenu(self.form_frame, self.tipo_factor_var, *tipo_factor_options)
        self.tipo_factor_menu.grid(row=0, column=1)

        # Menú desplegable para los componentes del factor
        tk.Label(self.form_frame, text="Componente del Factor:").grid(row=1, column=0)
        self.componente_var = tk.StringVar(self.form_frame)
        self.componente_var.set("Componente 1")  # Valor por defecto
        componente_options = [f"Componente {i}" for i in range(1, 11)]
        self.componente_menu = tk.OptionMenu(self.form_frame, self.componente_var, *componente_options)
        self.componente_menu.grid(row=1, column=1)

        # Otros campos del formulario
        tk.Label(self.form_frame, text="Nombre del Factor:").grid(row=2, column=0)
        self.factor_name_entry = tk.Entry(self.form_frame)
        self.factor_name_entry.grid(row=2, column=1)

        tk.Label(self.form_frame, text="Diversidad:").grid(row=3, column=0)
        self.diversity_entry = tk.Entry(self.form_frame)
        self.diversity_entry.grid(row=3, column=1)

        tk.Label(self.form_frame, text="Masa Crítica:").grid(row=4, column=0)
        self.masa_critica_entry = tk.Entry(self.form_frame)
        self.masa_critica_entry.grid(row=4, column=1)

        tk.Label(self.form_frame, text="Orden:").grid(row=5, column=0)
        self.orden_entry = tk.Entry(self.form_frame)
        self.orden_entry.grid(row=5, column=1)

        tk.Label(self.form_frame, text="Calidad:").grid(row=6, column=0)
        self.calidad_entry = tk.Entry(self.form_frame)
        self.calidad_entry.grid(row=6, column=1)

        tk.Label(self.form_frame, text="Coeficiente de Crecimiento:").grid(row=7, column=0)
        self.coef_crecimiento_entry = tk.Entry(self.form_frame)
        self.coef_crecimiento_entry.grid(row=7, column=1)

        tk.Label(self.form_frame, text="Coeficiente de Mantenimiento:").grid(row=8, column=0)
        self.coef_mantenimiento_entry = tk.Entry(self.form_frame)
        self.coef_mantenimiento_entry.grid(row=8, column=1)

        # Menú desplegable para los roles del factor
        tk.Label(self.form_frame, text="Tipo de Rol: ").grid(row=9, column=0)
        self.tipo_rol_var = tk.StringVar(self.form_frame)
        self.tipo_rol_var.set("Gestor")  # Valor por defecto
        tipo_rol_options = ["Gestor", "Transmisor", "Productor"]
        self.tipo_rol_menu = tk.OptionMenu(self.form_frame, self.tipo_rol_var, *tipo_rol_options)
        self.tipo_rol_menu.grid(row=9, column=1)

        # Permeabilidad
        tk.Label(self.form_frame, text="Tipo de Permeabilidad: ").grid(row=10, column=0)
        self.tipo_permeabilidad_var = tk.StringVar(self.form_frame)
        self.tipo_permeabilidad_var.set("Cerrado")  # Valor por defecto
        tipo_permeabilidad_options = ["Cerrado", "Abierto"]
        self.tipo_permeabilidad_menu = tk.OptionMenu(self.form_frame, self.tipo_permeabilidad_var, *tipo_permeabilidad_options)
        self.tipo_permeabilidad_menu.grid(row=10, column=1)

        # Botón para guardar el factor
        tk.Button(self.form_frame, text="Guardar Factor", command=self.guardar_factor).grid(row=11, columnspan=2)

    def guardar_factor(self):
        # Crear diccionario con las propiedades ingresadas
        self.current_shape_properties = {
            "Tipo de Factor": self.tipo_factor_var.get(),
            "Componente del Factor": self.componente_var.get(),
            "Nombre del Factor": self.factor_name_entry.get(),
            "Diversidad": float(self.diversity_entry.get()),
            "Masa Crítica": float(self.masa_critica_entry.get()),
            "Orden": float(self.orden_entry.get()),
            "Calidad": float(self.calidad_entry.get()),
            "Coeficiente de Crecimiento": float(self.coef_crecimiento_entry.get()),
            "Coeficiente de Mantenimiento": float(self.coef_mantenimiento_entry.get()),
            "Tipo de Rol": self.tipo_rol_var.get(),
            "Tipo de Permeabilidad": self.tipo_permeabilidad_var.get(),
        }

        # Asignar las propiedades al último shape creado
        if self.shapes and self.current_shape_properties:
            self.shapes[-1] = (*self.shapes[-1][:3], self.current_shape_properties)

        # Ocultar el formulario
        self.form_frame.lower()
        self.current_shape_properties = None  # Resetear las propiedades actuales
        print("Propiedades guardadas:", self.shapes[-1])

    def check_intersections(self):
        # Verificar intersecciones y almacenar intersecciones con formas involucradas
        for i in range(len(self.shapes)):
            for j in range(i + 1, len(self.shapes)):
                shape1 = self.shapes[i]
                shape2 = self.shapes[j]
                if shape1[2].intersects(shape2[2]):
                    intersection = shape1[2].intersection(shape2[2])
                    if intersection.is_empty:
                        continue
                    coords = list(intersection.exterior.coords)
                    self.intersections.append({"coordenadas": coords, "shapes": [shape1, shape2]})
                    # Dibujar intersección
                    if len(coords) > 2:
                        self.canvas.create_polygon(coords, fill='red', stipple="gray25", outline='red')
        print("Intersecciones:", self.intersections)

    def undo_last_shape(self):
        if self.shapes:
            last_shape = self.shapes.pop()
            self.canvas.delete(last_shape[1])
            self.intersections = []
            self.check_intersections()

    def rotate_left(self, event):
        self.rotation_angle -= 10
        self.rotate_shapes()

    def rotate_right(self, event):
        self.rotation_angle += 10
        self.rotate_shapes()

    """def rotate_shapes(self):
        for shape in self.shapes:
            if shape[0] == "rectangle":
                coords = shape[1]
                cx = (coords[0] + coords[2]) / 2
                cy = (coords[1] + coords[3]) / 2
                new_coords = []
                for x, y in zip(coords[0::2], coords[1::2]):
                    new_x = cx + (x - cx) * cos(radians(self.rotation_angle)) - (y - cy) * sin(radians(self.rotation_angle))
                    new_y = cy + (x - cx) * sin(radians(self.rotation_angle)) + (y - cy) * cos(radians(self.rotation_angle))
                    new_coords.extend([new_x, new_y])
                self.canvas.coords(shape[1], *new_coords)
        self.check_intersections()"""


if __name__ == "__main__":
    root = tk.Tk()
    app = ShapeApp(root)
    root.mainloop()
