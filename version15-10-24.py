import tkinter as tk
from shapely.geometry import Polygon, LineString, box

class ShapeApp:
    def __init__(self, root):
        self.root = root
        self.canvas = tk.Canvas(root, width=800, height=600, bg="white")
        self.canvas.pack()

        # Modos de dibujo
        self.current_mode = "pencil"  # Default: Dibujar formas irregulares
        self.start_x, self.start_y = None, None
        self.current_shape = []
        self.shapes = []  # Lista para almacenar las formas dibujadas
        self.selected_segments = []  # Lista de segmentos seleccionados

        # Colores de borde
        self.border_color = "black"

        # Menú para elegir formas
        self.create_menu()

        # Enlazar eventos
        self.canvas.bind("<Button-1>", self.start_drawing) # Se llama a este metodo cuando presiono click
        self.canvas.bind("<B1-Motion>", self.drawing) # Este evento ocurre mientras tengo presionado el click
        self.canvas.bind("<ButtonRelease-1>", self.end_drawing) # Este evento ocurre cuando dejo de tocar click

        # Botón de seleccionar
        self.select_button = tk.Button(self.canvas, text="Seleccionar", command=self.set_select_mode)
        self.select_button.place(x=600, y=0)

        # Botones para cambiar color de borde
        self.red_button = tk.Button(self.canvas, text="Borde Rojo", command=lambda: self.change_border_color("red"))
        self.red_button.place(x=500, y=0)
        self.blue_button = tk.Button(self.canvas, text="Borde Azul", command=lambda: self.change_border_color("blue"))
        self.blue_button.place(x=400, y=0)
        self.blue_button = tk.Button(self.canvas, text="Borde Negro", command=lambda: self.change_border_color("black"))
        self.blue_button.place(x=300, y=0)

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

    def set_select_mode(self):
        self.current_mode = "select"

    def change_border_color(self, color):
        self.border_color = color

    def start_drawing(self, event):
        self.start_x, self.start_y = event.x, event.y
        if self.current_mode == "pencil":
            self.current_shape = [(self.start_x, self.start_y)]
        elif self.current_mode == "select":
            self.selected_segments = []  # Limpiar selección anterior

    def drawing(self, event):
        if self.current_mode == "pencil":
            self.current_shape.append((event.x, event.y))
            self.canvas.create_line(self.current_shape[-2], self.current_shape[-1], fill="black", width=2)
        elif self.current_mode == "select":
            self.canvas.delete("selection")
            selection_area = box(self.start_x, self.start_y, event.x, event.y)
            self.canvas.create_rectangle(self.start_x, self.start_y, event.x, event.y, outline="blue", dash=(4, 2), tags="selection")
            for shape in self.shapes:
                coords = shape["coords"]
                for i in range(len(coords) - 1):
                    edge = LineString([coords[i], coords[i+1]])
                    if edge.intersects(selection_area):
                        self.selected_segments.append((coords[i], coords[i+1]))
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
            if len(self.current_shape) > 2:
                # Cerrar la figura conectando el último punto con el primero
                self.current_shape.append(self.current_shape[0])
                self.canvas.create_line(self.current_shape[-2], self.current_shape[-1], fill="black", width=2)
                self.shapes.append({
                    "coords": self.current_shape
                })
            self.current_shape = []
        elif self.current_mode == "select":
            self.canvas.delete("selection")
            self.apply_border_color_to_selected_segments()

    def apply_border_color_to_selected_segments(self):
        for segment in self.selected_segments:
            self.canvas.create_line(segment[0][0], segment[0][1], segment[1][0], segment[1][1], fill=self.border_color, width=2)

if __name__ == "__main__":
    root = tk.Tk()
    app = ShapeApp(root)
    root.mainloop()
