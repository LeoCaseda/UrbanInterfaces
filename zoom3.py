import tkinter as tk
from PIL import Image, ImageTk

class ZoomCanvas(tk.Canvas):
    def __init__(self, parent, image_path, *args, **kwargs):
        super().__init__(parent, *args, **kwargs)
        self.parent = parent
        self.scale_factor = 1.0
        self.zoom_step = 1.1  # Factor de zoom
        self.image_original = Image.open(image_path)
        self.image = ImageTk.PhotoImage(self.image_original)
        
        # Imagen inicial centrada
        self.image_id = self.create_image(450, 450, anchor="center", image=self.image)
        
        # Dibujar una figura sobre la imagen (ejemplo: rectángulo)
        self.rect_id = self.create_rectangle(400, 400, 500, 500, outline="red", width=3)

        self.config(scrollregion=self.bbox("all"))  # Ajustar la región de desplazamiento
        
        # Eventos de zoom con la rueda del ratón
        self.bind("<MouseWheel>", self.zoom)
        self.bind("<ButtonPress-1>", self.start_move)
        self.bind("<B1-Motion>", self.move_canvas)

    def zoom(self, event):
        """Realiza zoom en la posición actual del mouse, centrando la imagen."""
        if event.delta > 0:
            new_scale = self.zoom_step
        else:
            new_scale = 1 / self.zoom_step

        # Obtener la posición del cursor antes del zoom
        x = self.canvasx(event.x)
        y = self.canvasy(event.y)

        # Escalar la imagen
        self.scale_factor *= new_scale
        new_size = (int(self.image_original.width * self.scale_factor),
                    int(self.image_original.height * self.scale_factor))
        resized = self.image_original.resize(new_size, Image.Resampling.LANCZOS)
        self.image = ImageTk.PhotoImage(resized)
        self.itemconfig(self.image_id, image=self.image)

        # Escalar figuras dibujadas
        self.scale("all", x, y, new_scale, new_scale)

        # Ajustar la región del scroll
        self.config(scrollregion=self.bbox("all"))

    def start_move(self, event):
        """Marca el punto inicial del movimiento."""
        self.scan_mark(event.x, event.y)

    def move_canvas(self, event):
        """Permite desplazar el canvas arrastrando con el mouse."""
        self.scan_dragto(event.x, event.y, gain=1)

# Configurar ventana principal
root = tk.Tk()
root.title("Zoom centrado en Canvas")
canvas = ZoomCanvas(root, "pikachu.jpg", width=900, height=900, bg="white")
canvas.pack(expand=True, fill="both")
root.mainloop()