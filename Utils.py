import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageDraw, ImageTk

#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   BORRADO Y REDIBUJADO   ////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
        
def undo_last_shape(self):
    self.current_shape = []
    self.segments = []
    if self.shapes : self.shapes.pop()
    self.canvas.delete("all")
    load_image(self)
    redraw_shapes(self)
    self.check_intersections(self.canvas)
    self.draw_mode = True


def redraw_shapes(self):
    for shape in self.shapes:
        segments = shape["segments"]
        for segment in segments:
            self.canvas.create_line(
                segment["segment"][0],
                segment["segment"][1],
                fill=segment["color"], width=2,
                capstyle=tk.ROUND, #Extremos redondeados
                joinstyle=tk.ROUND #Uniones redondeadas
            )
            
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   CARGAR IMAGEN   ///////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////// 
      
def load_image(self):
    if self.file_path is None:
        # Pedir al usuario que seleccione un archivo
        self.file_path = filedialog.askopenfilename()
    
    if self.file_path:  # Asegurarse de que se seleccionó un archivo
        # Cargar la imagen
        self.image = Image.open(self.file_path)
        # Eliminar la imagen anterior en el canvas si existe
        if hasattr(self, 'canvas_image_id'):
            self.canvas.delete(self.canvas_image_id)
        # Convertir la imagen a un formato compatible con Tkinter
        self.canvas_image = ImageTk.PhotoImage(self.image)
        self.canvas_image_id = self.canvas.create_image(0, 0, anchor=tk.NW, image=self.canvas_image)
        # Ajustar la región de desplazamiento del canvas para coincidir con el tamaño de la imagen
        self.canvas.config(scrollregion=(0, 0, self.image.width, self.image.height))
        # Asegurar que el canvas tenga el tamaño de la imagen
        self.canvas.config(width=self.image.width, height=self.image.height)
        # Ajustar las barras de desplazamiento para manejar imágenes más grandes que el canvas
        self.canvas_frame.config(width=min(self.image.width, 900), height=min(self.image.height, 900))
        # Permitir dibujar sobre la imagen
        self.draw = ImageDraw.Draw(self.image)

        # Recargar el lienzo después de cargar la imagen
        self.recargar_lienzo(self.canvas)
        
def change_image(self):
    self.file_path = None
    self.load_image(self)



    
def delete_image(self, canvas):
    if self.file_path: 
        self.file_path = None
    canvas.delete("all")
    if self.shapes:
        self.redraw_shapes(canvas)
        self.check_intersections(canvas)   
        #self.comprobar_delete_image = True # 

    
    
#Por si se necesita mas adelante esto recarga todo el lienzo      
def recargar_lienzo(self, canvas):
    if self.shapes:
        redraw_shapes(canvas)
        self.check_intersections(canvas)