import tkinter as tk
from tkinter import filedialog
from PIL import Image, ImageTk

class ImageCanvasApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Image Canvas with Zoom and Drawing")

        # Variables para la imagen y el zoom
        self.image = None
        self.image_tk = None
        self.image_id = None
        self.original_image = None
        self.scale_factor = 1.0
        self.min_scale_factor = 1.0  # Zoom mínimo (imagen del tamaño del canvas)
        self.max_scale_factor = 5.0  # Zoom máximo

        # Lista para almacenar los dibujos
        self.drawings = []

        # Crear un canvas con barras de desplazamiento
        self.canvas_frame = tk.Frame(root)
        self.canvas_frame.pack(fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(self.canvas_frame, cursor="cross")
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.scroll_y = tk.Scrollbar(self.canvas_frame, orient=tk.VERTICAL, command=self.canvas.yview)
        self.scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        self.scroll_x = tk.Scrollbar(root, orient=tk.HORIZONTAL, command=self.canvas.xview)
        self.scroll_x.pack(side=tk.BOTTOM, fill=tk.X)

        self.canvas.configure(yscrollcommand=self.scroll_y.set, xscrollcommand=self.scroll_x.set)
        self.canvas.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))

        self.setup_ui()
        self.setup_bindings()

    def setup_ui(self):
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)

        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="File", menu=file_menu)
        file_menu.add_command(label="Open Image", command=self.open_image)
        file_menu.add_command(label="Exit", command=self.root.quit)

        self.draw_mode = tk.StringVar(value="freehand")
        draw_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Draw", menu=draw_menu)
        draw_menu.add_radiobutton(label="Freehand", variable=self.draw_mode, value="freehand")
        draw_menu.add_radiobutton(label="Polyline", variable=self.draw_mode, value="polyline")

    def setup_bindings(self):
        self.canvas.bind("<ButtonPress-1>", self.on_button_press)
        self.canvas.bind("<B1-Motion>", self.on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_button_release)
        self.canvas.bind("<MouseWheel>", self.on_mouse_wheel)
        self.canvas.bind("<Button-4>", self.on_mouse_wheel)
        self.canvas.bind("<Button-5>", self.on_mouse_wheel)

    def open_image(self):
        file_path = filedialog.askopenfilename(filetypes=[("Image Files", "*.png;*.jpg;*.jpeg;*.bmp;*.gif")])
        if file_path:
            self.image = Image.open(file_path)
            self.original_image = self.image.copy()  # Guardar una copia de la imagen original
            self.scale_factor = 1.0

            # Ajustar el tamaño del canvas al tamaño de la imagen
            self.canvas.config(width=self.image.width, height=self.image.height)
            self.update_image()

    def update_image(self):
        """Actualiza la imagen en el canvas según el nivel de zoom."""
        if self.image:
            # Calcular el nuevo tamaño de la imagen
            new_width = int(self.original_image.width * self.scale_factor)
            new_height = int(self.original_image.height * self.scale_factor)

            # Redimensionar la imagen
            resized_image = self.original_image.resize((new_width, new_height), Image.Resampling.LANCZOS)
            self.image_tk = ImageTk.PhotoImage(resized_image)

            # Mostrar la imagen en el canvas
            if self.image_id:
                self.canvas.delete(self.image_id)
            self.image_id = self.canvas.create_image(0, 0, anchor=tk.NW, image=self.image_tk)

            # Redibujar los dibujos existentes
            self.redraw_drawings()

            # Ajustar la posición de la imagen para que no se desplace
            self.adjust_image_position()

    def redraw_drawings(self):
        """Redibuja los dibujos en el canvas según el nivel de zoom actual."""
        for drawing in self.drawings:
            if drawing["type"] == "line":
                scaled_points = [(x * self.scale_factor, y * self.scale_factor) for x, y in drawing["points"]]
                self.canvas.create_line(scaled_points, fill=drawing["color"], width=drawing["width"])

    def on_button_press(self, event):
        self.start_x = self.canvas.canvasx(event.x) / self.scale_factor
        self.start_y = self.canvas.canvasy(event.y) / self.scale_factor
        if self.draw_mode.get() == "polyline":
            self.polyline_points = [(self.start_x, self.start_y)]

    def on_mouse_drag(self, event):
        x = self.canvas.canvasx(event.x) / self.scale_factor
        y = self.canvas.canvasy(event.y) / self.scale_factor
        if self.draw_mode.get() == "freehand":
            self.drawings.append({
                "type": "line",
                "points": [(self.start_x, self.start_y), (x, y)],
                "color": "red",
                "width": 2
            })
            self.canvas.create_line(
                self.start_x * self.scale_factor, self.start_y * self.scale_factor,
                x * self.scale_factor, y * self.scale_factor,
                fill="red", width=2
            )
            self.start_x = x
            self.start_y = y
        elif self.draw_mode.get() == "polyline":
            self.canvas.create_line(
                self.start_x * self.scale_factor, self.start_y * self.scale_factor,
                x * self.scale_factor, y * self.scale_factor,
                fill="blue", width=2
            )
            self.start_x = x
            self.start_y = y

    def on_button_release(self, event):
        if self.draw_mode.get() == "polyline":
            x = self.canvas.canvasx(event.x) / self.scale_factor
            y = self.canvas.canvasy(event.y) / self.scale_factor
            self.polyline_points.append((x, y))
            self.drawings.append({
                "type": "line",
                "points": self.polyline_points,
                "color": "blue",
                "width": 2
            })
            self.canvas.create_line(
                [(p[0] * self.scale_factor, p[1] * self.scale_factor) for p in self.polyline_points],
                fill="blue", width=2
            )

    def on_mouse_wheel(self, event):
        # Determinar la dirección del zoom
        if event.num == 5 or event.delta == -120:  # Scroll down (alejar)
            scale_factor = 0.9
        elif event.num == 4 or event.delta == 120:  # Scroll up (acercar)
            scale_factor = 1.1
        else:
            return

        # Calcular el nuevo factor de escala
        new_scale_factor = self.scale_factor * scale_factor

        # Limitar el zoom para que la imagen no sea más pequeña que el canvas
        if new_scale_factor < self.min_scale_factor:
            new_scale_factor = self.min_scale_factor
        elif new_scale_factor > self.max_scale_factor:
            new_scale_factor = self.max_scale_factor

        # Aplicar el zoom si el factor de escala cambió
        if new_scale_factor != self.scale_factor:
            self.scale_factor = new_scale_factor
            self.update_image()

    def adjust_image_position(self):
        """Ajusta la posición de la imagen para que esté alineada con el canvas."""
        if self.image_id:
            # Obtener las coordenadas actuales de la imagen
            x1, y1, x2, y2 = self.canvas.bbox(self.image_id)

            # Calcular el desplazamiento necesario para centrar la imagen
            canvas_width = self.canvas.winfo_width()
            canvas_height = self.canvas.winfo_height()
            img_width = x2 - x1
            img_height = y2 - y1

            dx = (canvas_width - img_width) / 2 - x1
            dy = (canvas_height - img_height) / 2 - y1

            # Mover la imagen para que esté centrada
            self.canvas.move(self.image_id, dx, dy)

if __name__ == "__main__":
    root = tk.Tk()
    app = ImageCanvasApp(root)
    root.mainloop()