import tkinter as tk
import json
import random
import load_frame as load_frame
import tkinter.messagebox as messagebox
from PIL import Image, ImageDraw, ImageTk
from shapely.geometry import Polygon, Point, LineString
import random
from tkinter import filedialog


#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   VENTANA Y BOTONES   ///////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////

class ShapeApp:
    def __init__(self, root):
        self.root = root

        # Marco principal para organizar el lienzo y el menú de botones
        self.main_frame = tk.Frame(self.root)
        self.main_frame.pack(fill="both", expand=True)
        
        # Desactivo el redimencionado
        self.root.resizable(False, False)
        
        # Frame para el lienzo
        self.canvas_frame = tk.Frame(self.main_frame)
        self.canvas_frame.pack(side="left", fill="both", expand=True)

        # Lienzo para dibujar
        self.canvas = tk.Canvas(self.canvas_frame, width=900, height=900, bg="#ccffcc")  # Verde claro personalizado
        self.canvas.pack(fill="both", expand=True, padx=10, pady=10)


        # Frame para el menú de botones
        self.menu_frame = tk.Frame(self.main_frame)
        self.menu_frame.pack(side="right", fill="y", padx=10, pady=10)

        # Botones de acciones
        self.create_buttons()

        # Modos de dibujo
        self.current_mode = "pencil"  # Default: Dibujar formas irregulares
        self.start_x, self.start_y = None, None
        self.current_shape = []  # Almacena temporalmente las coordenadas de las figuras que se están dibujando actualmente.
        self.segments = [] #Lista para almecenar los segmentos y su color para componer a una figura
        self.shapes = []  # Lista para almacenar las formas dibujadas (coordenadas, polígonos y propiedades)
        self.intersections = []  # Lista para almacenar las intersecciones y las shapes que las generan
        self.selected_segments = []  # Lista para almacenar los segmentos seleccionados (para cambiar el color del borde)
        self.selected_shape = None  # Forma seleccionada
        self.temp_line = None  # Línea temporal
        self.file_path = None  # Ruta de la imagen cargada (si aplica)
        self.filename = "Figures.json"  #Archivo json que almacena las figuras (El nombre lo designa el usuatio)
        self.draw_mode = True #Boolean para habilitar el dibujado de figuras

        # Colores de borde
        self.border_color = "black"  # Color de borde por defecto

        # Menú para elegir formas
        self.create_menu()
        
        # Cargar imagen
        self.load_image()

        # Enlazar eventos del lienzo
        self.canvas.focus_force()
        self.canvas.bind("<Return>", self.on_enter)
        self.canvas.bind("<Motion>", self.on_motion)
        self.canvas.bind("<Button-1>", self.start_drawing)  # Cuando se toca clic izquierdo
        self.canvas.bind("<B1-Motion>", self.drawing)  # Mientras se mantiene presionado el mouse
        self.canvas.bind("<ButtonRelease-1>", self.end_drawing)  # Cuando se deja de presionar el clic izquierdo

    # Botones de acciones
    def create_buttons(self):
        button_width = 15  # Ancho estándar para todos los botones

        # Crear los botones con un ancho fijo y organizarlos en el menu_frame
        tk.Button(self.menu_frame, text="Retroceder", command=self.undo_last_shape, width=button_width).pack(pady=5)
        tk.Button(self.menu_frame, text="Seleccionar", command=self.set_select_mode, width=button_width).pack(pady=5)
        tk.Button(self.menu_frame, text="Borde Rojo", command=lambda: self.change_border_color("red"), width=button_width).pack(pady=5)
        tk.Button(self.menu_frame, text="Borde Azul", command=lambda: self.change_border_color("blue"), width=button_width).pack(pady=5)
        tk.Button(self.menu_frame, text="Borde Negro", command=lambda: self.change_border_color("black"), width=button_width).pack(pady=5)
        tk.Button(self.menu_frame, text="Cargar imagen", command=self.load_image, width=button_width).pack(pady=5)
        tk.Button(self.menu_frame, text="Eliminar imagen", command=self.delete_image, width=button_width).pack(pady=5)
        tk.Button(self.menu_frame, text="Cargar Proyecto", command=self.load_project, width=button_width).pack(pady=5)



#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   MENÚ DE DIBUJO  ///////////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////    
    # Menu principal
    def create_menu(self):
        menu = tk.Menu(self.root)
        self.root.config(menu=menu)
        draw_menu = tk.Menu(menu, tearoff=0)
        menu.add_cascade(label="Dibujar", menu=draw_menu)
        draw_menu.add_command(label="Lápiz", command=self.set_pencil_mode)
        draw_menu.add_command(label="Polilínea", command=self.set_polyline_mode)
        
    def set_polyline_mode(self):
        self.current_shape = []
        self.current_mode = "polyline"
    
    def set_pencil_mode(self):
        self.current_shape = []
        self.current_mode = "pencil"
        
    def set_select_mode(self):
        self.current_mode = "select"

#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   CÓDIGO DE DIBUJO   ///////////////////////////////////////////////////////////////////////
#////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////


    def start_drawing(self, event):
        self.start_x, self.start_y = event.x, event.y
        if self.current_mode == "pencil" and self.draw_mode:
            self.current_shape = [(self.start_x, self.start_y)]  # Iniciar la lista de puntos
        elif self.current_mode == "select":
            self.selected_segments = []  # Limpiar selección anterior
        elif self.current_mode == "polyline" and self.draw_mode:
            # Agregar el punto actual a la lista de puntos
            if not self.current_shape:
                self.start_x, self.start_y = event.x, event.y
            self.current_shape.append((event.x, event.y))
            # Dibujar una línea desde el último punto hasta el punto actual
            if len(self.current_shape) > 1:
                self.canvas.create_line(self.current_shape[-2], self.current_shape[-1],fill=self.border_color, width=6)
                self.segments.append({"segment": (self.current_shape[-2], self.current_shape[-1]), "color": self.border_color})
        
                
                
    def drawing(self, event):
        self.canvas.focus_set() 
        if self.current_mode == "pencil" and self.draw_mode:
            # Agregar los puntos a la lista y dibuja una línea entre el último y el nuevo punto
            self.current_shape.append((event.x, event.y))
            self.canvas.create_line(self.current_shape[-2], self.current_shape[-1],fill = self.border_color, width=6)
            self.segments.append({"segment": (self.current_shape[-2], self.current_shape[-1]), "color": self.border_color})
        elif self.current_mode == "select":
            self.canvas.delete("selection")
            selection_polygon = Polygon([
                (self.start_x, self.start_y),
                (event.x, self.start_y),
                (event.x, event.y),
                (self.start_x, event.y)
            ])
            self.canvas.create_rectangle(self.start_x, self.start_y, event.x, event.y, outline="black", dash=(4, 2), tags="selection")
            for shape in self.shapes:
                coords = shape["coords"]
                for i in range(len(coords) - 1):
                    print(f"Coords en el índice {i}: {coords[i]}, Coords en el índice {i+1}: {coords[i+1]}")
                    edge = LineString([coords[i], coords[i+1]])   
                    if edge.intersects(selection_polygon):
                        self.selected_segments.append((coords[i], coords[i+1]))
    
                        
    def on_motion(self, event):
        if self.current_mode == "polyline" and self.draw_mode:
            # Verificar que `self.current_shape` no esté vacío
            if self.current_shape:
                # Eliminar la línea punteada temporal anterior
                if self.temp_line:
                    self.canvas.delete(self.temp_line)
                
                # Dibujar una línea punteada desde el último punto hasta el punto actual
                self.temp_line = self.canvas.create_line(self.current_shape[-1], (event.x, event.y), dash=(4, 2))

        
            
              
    def on_enter(self, event):
        if self.current_mode == "polyline" and len(self.current_shape) > 2:
            # Dibujar la línea cerrada
            self.canvas.create_line(self.current_shape[-1], self.current_shape[0], fill=self.border_color, width=6)
            self.segments.append({"segment": (self.current_shape[-1], self.current_shape[0]), "color": self.border_color})

            # Crear el polígono cerrando la polilínea
            polyline_polygon = Polygon(self.current_shape)

            # Propiedades del polígono
            shape_properties = {
                "diversidad": random.randint(1, 10),
                "masa_critica": random.randint(1, 10),
                "orden": random.randint(1, 10),
            }
            shape_avg = (shape_properties["diversidad"] + shape_properties["masa_critica"] + shape_properties["orden"]) / 3

            # Guardar la polilínea con sus propiedades
            self.shapes.append({
                "type": "polyline",  # Identifica que es una polilínea
                "segments": self.segments,
                "polygon": polyline_polygon,
                "avg": shape_avg,
                "properties": shape_properties,
            })
            
            self.store_figure(self.shapes)
            self.check_intersections(self.canvas)
            
            # Limpiar la forma actual después de crear la polilínea
            if self.temp_line:
                self.canvas.delete(self.temp_line)  # Eliminar la línea punteada

        self.current_shape = []
        self.segments = []

        new_frame = tk.Toplevel(self.root)  # Toplevel crea una ventana secundaria}
        new_frame.attributes("-topmost", True)
        load_frame.LoadApp(new_frame)

        self.draw_mode = True


    def end_drawing(self, event):    
        if self.current_mode == "pencil" and self.draw_mode:
            self.draw_mode = False
            # Código que ya tienes para crear un polígono con puntos del lápiz
            if len(self.current_shape) > 2:
                shape_polygon = Polygon(self.current_shape)
                
                # Cerrar el polígono y dibujarlo
                self.current_shape.append(self.current_shape[0])
                self.segments.append({"segment": (self.current_shape[-1], self.current_shape[0]), "color": self.border_color})
                self.canvas.create_polygon(self.current_shape, outline=self.border_color, fill = "", width=6)
                
                shape_properties = {
                    "diversidad": random.randint(1, 10),
                    "masa_critica": random.randint(1, 10),
                    "orden": random.randint(1, 10),
                }
                shape_avg = (shape_properties["diversidad"] + shape_properties["masa_critica"] + shape_properties["orden"]) / 3
                self.shapes.append({
                    "type": "freehand",
                    "segments": self.segments,
                    "polygon": shape_polygon,
                    "avg": shape_avg,
                    "properties": shape_properties,
                })
                self.check_intersections(self.canvas)
                self.store_figure(self.shapes)
                
                if not shape_polygon.is_valid:
                    messagebox.showwarning("Polígono Inválido", "El polígono dibujado es inválido. Por favor, dibuje nuevamente.")
                    self.canvas.delete("current_shape")
                    self.undo_last_shape()
                    self.draw_mode = True

                
        elif self.current_mode == "select":
            self.canvas.delete("selection")
            self.apply_border_color_to_selected_segments()
        
        


#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   BORDES DE COLOR   /////////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////        

    def apply_border_color_to_selected_segments(self):
        for segment in self.selected_segments:
            self.canvas.create_line(segment[0][0], segment[0][1], segment[1][0], segment[1][1], fill=self.border_color, width=6)
            
    def change_border_color(self, color):
        self.border_color = color
        if self.selected_shape:
            # Cambia el color del borde de la forma seleccionada
            self.canvas.create_polygon(self.selected_shape["coords"], outline=color, width=6)


#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   INTERSECCIONES   //////////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////

    def check_intersections(self, canvas):
        self.intersections.clear()
        canvas.delete("intersection")

        for i, shape1 in enumerate(self.shapes):
            for j, shape2 in enumerate(self.shapes):
                if i < j:  # Mantén esta comparación para no duplicar las comparaciones
                    if shape1["polygon"].is_valid and shape2["polygon"].is_valid and shape1["polygon"].intersects(shape2["polygon"]):
                        intersection = shape1["polygon"].intersection(shape2["polygon"])

                        # Si la intersección está vacía, continúa con la siguiente iteración
                        if intersection.is_empty:
                            continue

                        # Verifica si la intersección es un Polygon o Point y almacénala
                        if isinstance(intersection, Polygon) or isinstance(intersection, Point):
                            avg_shapes = (shape1["avg"] + shape2["avg"]) / 2
                            self.store_intersection(intersection, [i, j], avg_shapes, canvas)

                        # Maneja el caso donde hay múltiples geometrías en la intersección
                        elif hasattr(intersection, 'geoms'):
                            for geom in intersection.geoms:
                                if isinstance(geom, Polygon) or isinstance(geom, Point):
                                    avg_shapes = (shape1["avg"] + shape2["avg"]) / 2
                                    self.store_intersection(geom, [i, j], avg_shapes, canvas)

    def store_intersection(self, intersection, shape_indices, avg_shapes, canvas):
        self.intersections.append({
            "coords": intersection,
            "shapes": shape_indices,
            "avg": avg_shapes
        })
        self.draw_intersection(intersection, avg_shapes, canvas)

    def draw_intersection(self, intersection, avg_shapes, canvas):
        color = "dark gray" if avg_shapes > 5 else "light gray"

        if isinstance(intersection, Polygon):
            coords = list(intersection.exterior.coords)
            if len(coords) >= 3:
                flat_coords = [coord for point in coords for coord in point]
                canvas.create_polygon(flat_coords, fill=color, tags="intersection", outline=self.border_color, width=6)
        elif isinstance(intersection, Point):
            x, y = intersection.x, intersection.y
            canvas.create_oval(x - 2, y - 2, x + 2, y + 2, fill=color, tags="intersection", outline=self.border_color, width=6)


#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   GUARDADO Y REDIBUJADO   ////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////


    def store_figure(self, shapes):
        data = []
        for shape in shapes:
            # Guardar la información relevante para cada figura
            shape_data = {
                "type": shape.get("type", "unknown"),  # Identifica el tipo de figura
                "avg": shape["avg"],  # Promedio de propiedades de la figura
                "properties": shape["properties"],  # Propiedades adicionales
            }

            # Guardar segmentos solo si están presentes
            if "segments" in shape:
                shape_data["segments"] = shape["segments"]
            
            # Guardar las coordenadas del polígono
            if "polygon" in shape:
                shape_data["coords"] = list(shape["polygon"].exterior.coords)  # Obtener las coordenadas del polígono

            # Añadir la figura procesada a la lista
            data.append(shape_data)

        # Guardar la lista de figuras en un archivo JSON
        with open(self.filename, 'w') as file:
            json.dump(data, file, indent=4)



    def load_project(self):
        with open(self.filename, 'r') as file:
            data = json.load(file)
            
        for item in data:
            shape_type = item["type"]
            properties = item["properties"]
            avg = item["avg"]
            segments = item.get("segments", [])  # Si no hay segmentos, será una lista vacía
            coords = item["coords"]

            # Reconstruir el polígono desde las coordenadas
            polygon = Polygon(coords)

            # Añadir la figura reconstruida a la lista de shapes
            shape_data = {
                "type": shape_type,
                "color": item.get("color", ""),  # Si no hay color, será vacío
                "coords": coords,
                "polygon": polygon,
                "avg": avg,
                "properties": properties,
                "segments": segments  # Guardar los segmentos, si existen
            }
            self.shapes.append(shape_data)

        # Dibujar las figuras cargadas
        for shape in self.shapes:
            shape_type = shape["type"]
            color = shape["color"]
            coords = shape["coords"]
            segments = shape["segments"]
            
            if shape_type == "polyline":
                # Dibujar la polilínea utilizando los segmentos
                for segment in segments:
                    self.canvas.create_line(segment["segment"][0], segment["segment"][1], fill=segment["color"], width=6)
            
            elif shape_type == "freehand":
                # Dibujar el polígono (lápiz) cerrando la figura
                self.canvas.create_polygon(coords, outline=color, fill="", width=6)
            
            # Si se tiene un polígono cerrado, también se puede dibujar
            if shape["polygon"].is_valid:  # Solo dibujar si el polígono es válido
                self.canvas.create_polygon(coords, outline=color, fill="", width=6)




       
        
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   BORRADO Y REDIBUJADO   ////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
        
    def undo_last_shape(self):
        
        if self.shapes:
            self.shapes.pop()
            self.canvas.delete("all")
            if self.file_path != None:     
                self.image = Image.open(self.file_path)
                if hasattr(self, 'canvas_image_id'):
                    self.canvas.delete(self.canvas_image_id)
                self.canvas_image = ImageTk.PhotoImage(self.image)
                self.canvas_image_id = self.canvas.create_image(0, 0, anchor=tk.NW, image=self.canvas_image)
                self.canvas.config(scrollregion=(0, 0, self.image.width, self.image.height))
                self.canvas.config(width=self.image.width, height=self.image.height)
                self.canvas_frame.config(width=min(self.image.width, 900), height=min(self.image.height, 900))
                self.draw = ImageDraw.Draw(self.image)
            self.redraw_shapes()
            self.check_intersections(self.canvas)

    def redraw_shapes(self):
        for shape in self.shapes:
            shape_type = shape["type"]  # Obtén el tipo de la figura

            if shape_type == "polyline":
                # Dibuja un polígono o una polilínea
                self.canvas.create_polygon(shape["coords"], outline="black", fill="", width=6)
            
            elif shape_type == "freehand":
                self.canvas.create_polygon(shape["coords"], outline="black", fill = "", width=6)

            
      
    #Por si se necesita mas adelante esto recarga todo el lienzo      
    def recargar_imagen(self):
        if self.shapes:
            #self.canvas.delete("all")
            #self.load_image()
            self.redraw_shapes()
            self.check_intersections(self.canvas)
 

#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   CARGAR IMAGEN   ///////////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////   
      
    def load_image(self):
        if self.file_path == None:
            self.file_path = filedialog.askopenfilename()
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

        elif self.file_path == None:
            return
        
        elif self.file_path != None:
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
            
        self.recargar_imagen()
 
        
    def delete_image(self):
        self.file_path = None
        if self.shapes:
            self.canvas.delete("all")
            self.redraw_shapes()
            self.check_intersections(self.canvas)   
            #self.comprobar_delete_image = True # 


#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////   MAIN   ///////////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////   

if __name__ == "__main__":
    root = tk.Tk()
    app = ShapeApp(root)
    root.mainloop()