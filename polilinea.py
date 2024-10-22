import tkinter as tk
from shapely.geometry import Polygon, LineString

class DrawingApp:
    def __init__(self, root):
        self.root = root
        self.canvas = tk.Canvas(root, width=500, height=500)
        self.canvas.pack()

        self.current_mode = "polyline"
        self.current_shape = []
        self.temp_line = None
        self.shapes = []

        self.start_x, self.start_y = None, None

        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Motion>", self.on_motion)
        self.root.bind("<Return>", self.on_enter)

    def on_click(self, event):
        if self.current_mode == "polyline":
            # Agregar el punto actual a la lista de puntos
            if not self.current_shape:
                self.start_x, self.start_y = event.x, event.y
            self.current_shape.append((event.x, event.y))

            # Dibujar una línea desde el último punto hasta el punto actual
            if len(self.current_shape) > 1:
                self.canvas.create_line(self.current_shape[-2], self.current_shape[-1], fill="black", width=2)
        
    def on_motion(self, event):
        if self.current_mode == "polyline" and self.current_shape:
            # Eliminar la línea punteada temporal anterior
            if self.temp_line:
                self.canvas.delete(self.temp_line)
            
            # Dibujar una línea punteada desde el último punto hasta el punto actual
            self.temp_line = self.canvas.create_line(self.current_shape[-1], (event.x, event.y), fill="black", dash=(4, 2))

    def on_enter(self, event):
        if self.current_mode == "polyline" and len(self.current_shape) > 2:
            # Cerrar la polilínea al presionar Enter
            self.canvas.create_line(self.current_shape[-1], self.current_shape[0], fill="black", width=2)
            self.shapes.append({"coords": self.current_shape})  # Guardar la forma
            self.current_shape = []
            if self.temp_line:
                self.canvas.delete(self.temp_line)  # Eliminar la línea punteada

root = tk.Tk()
app = DrawingApp(root)
root.mainloop()