import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageDraw, ImageTk

#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   BORRADO Y REDIBUJADO   ////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
def redraw_shapes(shapes, canvas):
    # Dibujar las figuras cargadas
    for shape in shapes:
        shape_type = shape["type"]
        elements = shape["elements"]
          
        for i in range(1,len(elements)):
            canvas.create_line(
                (elements[i-1])["coord"], 
                (elements[i])["coord"], 
                fill=(elements[i-1])["color"], 
                width=2, 
                capstyle=tk.ROUND, # Extremos redondeados
                joinstyle=tk.ROUND # Uniones redondeadas
            )
           
        # Si es una polilinea dibujo una linea entre el ultimo punto y el primero 
        if shape_type == "Polyline":
            canvas.create_line(
                (elements[len(elements) - 1])["coord"], 
                (elements[0])["coord"], 
                fill=(elements[len(elements) - 1])["color"], 
                width=2, 
                capstyle=tk.ROUND, # Extremos redondeados
                joinstyle=tk.ROUND # Uniones redondeadas
            )
            
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   CARGAR IMAGEN   ///////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////// 
def load_image(canvas, canvas_frame, file_path=None):
    """
    Carga una imagen desde el path especificado y la coloca en el lienzo.
    
    param canvas: Lienzo de tipo Tkinter.Canvas donde se colocará la imagen.
    param file_path: Ruta del archivo de imagen.
    return: Una referencia al objeto PhotoImage necesario para mantener la imagen en el lienzo por el garbage collector.
    """
    if not file_path:
        file_path = filedialog.askopenfilename(
        title="Seleccionar imagen",
        filetypes=[("Archivos de imagen", "*.png;*.jpg;*.jpeg;*.bmp;*.gif")]
        )
    
    try:
        # Cargar la imagen utilizando Pillow
        image = Image.open(file_path)
        # Convertir la imagen a un formato compatible con Tkinter
        image_tk = ImageTk.PhotoImage(image)
        # Dibujar la imagen en el lienzo
        image_id = canvas.create_image(400, 400, anchor="center", image=image_tk, tags="image_tag")
        # Ajustar la región de desplazamiento del canvas para coincidir con el tamaño de la imagen
        canvas.config(scrollregion=(0, 0, image.width, image.height))
        # Ajustar el tamaño del lienzo al de la imagen
        canvas.config(width=image.width, height=image.height)
        # Ajustar las barras de desplazamiento para manejar imágenes más grandes que el canvas
        canvas_frame.config(width=min(image.width, 800), height=min(image.height, 800))
        # Retornar la referencia de la imagen para evitar que sea recolectada por el garbage collector
        return image, image_id, image_tk, file_path
    except Exception as e:
        raise ValueError(f"Error al cargar la imagen: {e}")



        
def change_image(canvas, canvas_frame, file_path):
    file_path = None
    return load_image(canvas, canvas_frame, file_path)



    
def delete_image(canvas, file_path):
    if file_path: 
        file_path = None
    canvas.delete("image_tag")


    
#Por si se necesita mas adelante esto recarga todo el lienzo      
def recargar_lienzo(self, canvas):
    if self.shapes:
        redraw_shapes(self)
        self.check_intersections(canvas)



def subdivide_segments(segments, factor=10):
    #Subdivide los segmentos en segmentos mas cortos para un suavizado temporal (porque no se guarda)
    new_segments = []
    for segment in segments:
        (x1, y1), (x2, y2) = segment["segment"]
        color = segment["color"]
        value = segment["value"]
        # Generar puntos subdivididos
        for j in range(factor):
            t = j / factor
            new_x = x1 * (1 - t) + x2 * t
            new_y = y1 * (1 - t) + y2 * t
            new_x_next = x1 * (1 - (t + 1 / factor)) + x2 * (t + 1 / factor)
            new_y_next = y1 * (1 - (t + 1 / factor)) + y2 * (t + 1 / factor)
            # Añadir el subsegmento generado
            new_segments.append({
                "segment": ((new_x, new_y), (new_x_next, new_y_next)),
                "color": color,
                "value": value
            })
    return new_segments