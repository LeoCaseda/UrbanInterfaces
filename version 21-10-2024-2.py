import tkinter as tk
import json
import random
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
        self.shapes = []  # Lista para almacenar las formas dibujadas (coordenadas, polígonos y propiedades)
        self.intersections = []  # Lista para almacenar las intersecciones y las shapes que las generan
        self.selected_segments = []  # Lista para almacenar los segmentos seleccionados (para cambiar el color del borde)
        self.selected_shape = None  # Forma seleccionada
        self.temp_line = None  # Línea temporal
        self.file_path = None  # Ruta de la imagen cargada (si aplica)
        self.filename = "Figures.json"  #Archivo json que almacena las figuras (El nombre lo designa el usuatio)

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

        # Rotación
        self.rotation_angle = 0
        self.root.bind("<Left>", self.rotate_left)
        self.root.bind("<Right>", self.rotate_right)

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
        tk.Button(self.menu_frame, text="Cargar Proyecto", command=self.load_proyect, width=button_width).pack(pady=5)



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
        draw_menu.add_command(label="Rectángulo", command=self.set_rectangle_mode)
        draw_menu.add_command(label="Círculo", command=self.set_circle_mode)
        draw_menu.add_command(label="Polilínea", command=self.set_polyline_mode)
        
    def set_polyline_mode(self):
        self.current_shape = []
        self.current_mode = "polyline"
    
    def set_pencil_mode(self):
        self.current_mode = "pencil"

    def set_rectangle_mode(self):
        self.current_mode = "rectangle"

    def set_circle_mode(self):
        self.current_mode = "circle"
        
    def set_select_mode(self):
        self.current_mode = "select"

#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   CÓDIGO DE DIBUJO   ///////////////////////////////////////////////////////////////////////
#////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////


    def start_drawing(self, event):
        self.start_x, self.start_y = event.x, event.y
        if self.current_mode == "pencil":
            self.current_shape = [(self.start_x, self.start_y)]  # Iniciar la lista de puntos
        elif self.current_mode == "select":
            self.selected_segments = []  # Limpiar selección anterior
        elif self.current_mode == "polyline":
            # Agregar el punto actual a la lista de puntos
            if not self.current_shape:
                self.start_x, self.start_y = event.x, event.y
            self.current_shape.append((event.x, event.y))

            # Dibujar una línea desde el último punto hasta el punto actual
            if len(self.current_shape) > 1:
                self.canvas.create_line(self.current_shape[-2], self.current_shape[-1],fill=self.border_color, width=6)
        elif self.current_mode == "rectangle":
            # Inicializar las coordenadas para el rectángulo
            self.current_shape = [(self.start_x, self.start_y, event.x, event.y)]
            self.rect_id = self.canvas.create_rectangle(self.start_x, self.start_y, event.x, event.y, outline=self.border_color, width=6)
        elif self.current_mode == "circle":
             # Inicializar las coordenadas para el círculo
            self.current_shape = [(self.start_x, self.start_y, event.x, event.y)]
            self.oval_id = self.canvas.create_oval(self.start_x, self.start_y, event.x, event.y, outline=self.border_color, width=6)
          
            
                
                
    def drawing(self, event):
        self.canvas.focus_set() 
        if self.current_mode == "pencil":
            # Agregar los puntos a la lista y dibujar una línea entre el último y el nuevo punto
            self.current_shape.append((event.x, event.y))
            self.canvas.create_line(self.current_shape[-2], self.current_shape[-1],fill = self.border_color, width=6)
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
        elif self.current_mode == "rectangle":
            # Actualizar las coordenadas del rectángulo
            self.canvas.coords(self.rect_id, self.start_x, self.start_y, event.x, event.y)
        elif self.current_mode == "circle":
            if self.current_mode == "circle":
                # Calcular el radio para asegurar que sea un círculo y no una elipse
                radius = ((event.x - self.start_x) ** 2 + (event.y - self.start_y) ** 2) ** 0.5
                # Actualizar las coordenadas del círculo manteniendo el relleno
                self.canvas.coords(self.oval_id, self.start_x - radius, self.start_y - radius, self.start_x + radius, self.start_y + radius)
    
                        
    def on_motion(self, event):
        self.canvas.focus_set() 
        if self.current_mode == "polyline" and self.current_shape:
            # Eliminar la línea punteada temporal anterior
            if self.temp_line:
                self.canvas.delete(self.temp_line)
            
            # Dibujar una línea punteada desde el último punto hasta el punto actual
            self.temp_line = self.canvas.create_line(self.current_shape[-1], (event.x, event.y), dash=(4, 2))  
            
              
    def on_enter(self, event):
        if self.current_mode == "polyline" and len(self.current_shape) > 2:
            # Dibujar la línea cerrada
            self.canvas.create_line(self.current_shape[-1], self.current_shape[0], fill=self.border_color, width=6)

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
                "coords": self.current_shape,
                "polygon": polyline_polygon,
                "avg": shape_avg,
                "properties": shape_properties,
                "type": "polygon"  # Añade el tipo
            })

            self.check_intersections()
            self.store_figure(self.shapes)
            
            # Limpiar la forma actual después de crear la polilínea
            self.current_shape = []
            if self.temp_line:
                self.canvas.delete(self.temp_line)  # Eliminar la línea punteada

        


    def end_drawing(self, event):
        if self.current_mode == "rectangle":
            # Obtén las coordenadas del rectángulo y crea un polígono Shapely
            shape_coords = self.canvas.coords(self.rect_id)
            rect_polygon = Polygon([
                (shape_coords[0], shape_coords[1]),
                (shape_coords[2], shape_coords[1]),
                (shape_coords[2], shape_coords[3]),
                (shape_coords[0], shape_coords[3])
            ])
            
            # Guarda las propiedades del polígono
            shape_properties = {
                "diversidad": random.randint(1, 10),
                "masa_critica": random.randint(1, 10),
                "orden": random.randint(1, 10),
            }
            shape_avg = (shape_properties["diversidad"] + shape_properties["masa_critica"] + shape_properties["orden"]) / 3
            self.shapes.append({
                "type": "rectangle",
                "coords": shape_coords,
                "polygon": rect_polygon,
                "avg": shape_avg,
                "properties": shape_properties,
                "type": "rectangle"
            })
            self.check_intersections()
    
            
        elif self.current_mode == "circle":
            # Obtén las coordenadas y crea un círculo aproximado como un polígono
            shape_coords = self.canvas.coords(self.oval_id)
            center_x = (shape_coords[0] + shape_coords[2]) / 2
            center_y = (shape_coords[1] + shape_coords[3]) / 2
            radius = abs(shape_coords[2] - shape_coords[0]) / 2

            # Aproximación del círculo con un buffer alrededor del punto central
            circle_polygon = Point(center_x, center_y).buffer(radius)

            shape_properties = {
                "diversidad": random.randint(1, 10),
                "masa_critica": random.randint(1, 10),
                "orden": random.randint(1, 10),
            }
            shape_avg = (shape_properties["diversidad"] + shape_properties["masa_critica"] + shape_properties["orden"]) / 3
            self.shapes.append({
                "type": "circle",
                "coords": shape_coords,
                "polygon": circle_polygon,
                "avg": shape_avg,
                "properties": shape_properties,
                "type": "circle"
            })
            self.check_intersections()
 
            
        elif self.current_mode == "free_hand":
            # Código que ya tienes para crear un polígono con puntos del lápiz
            if len(self.current_shape) > 2:
                shape_polygon = Polygon(self.current_shape)
                
                # Cerrar el polígono y dibujarlo
                self.current_shape.append(self.current_shape[0])
                self.canvas.create_polygon(self.current_shape, outline=self.border_color, fill = "", width=6)

                shape_properties = {
                    "diversidad": random.randint(1, 10),
                    "masa_critica": random.randint(1, 10),
                    "orden": random.randint(1, 10),
                }
                shape_avg = (shape_properties["diversidad"] + shape_properties["masa_critica"] + shape_properties["orden"]) / 3
                self.shapes.append({
                    "type": "freehand",
                    "coords": self.current_shape,
                    "polygon": shape_polygon,
                    "avg": shape_avg,
                    "properties": shape_properties,
                    "type": "polygon" 
                })
                self.check_intersections()
                
                if not shape_polygon.is_valid:
                    messagebox.showwarning("Polígono Inválido", "El polígono dibujado es inválido. Por favor, dibuje nuevamente.")
                    self.canvas.delete("current_shape")
                    self.undo_last_shape()
                
                    
        elif self.current_mode == "select":
            self.canvas.delete("selection")
            self.apply_border_color_to_selected_segments()

        self.store_figure(self.shapes)
        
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

    def check_intersections(self):
        self.intersections.clear()
        self.canvas.delete("intersection")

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
                            self.store_intersection(intersection, [i, j], avg_shapes)

                        # Maneja el caso donde hay múltiples geometrías en la intersección
                        elif hasattr(intersection, 'geoms'):
                            for geom in intersection.geoms:
                                if isinstance(geom, Polygon) or isinstance(geom, Point):
                                    avg_shapes = (shape1["avg"] + shape2["avg"]) / 2
                                    self.store_intersection(geom, [i, j], avg_shapes)

    def store_intersection(self, intersection, shape_indices, avg_shapes):
        self.intersections.append({
            "coords": intersection,
            "shapes": shape_indices,
            "avg": avg_shapes
        })
        self.draw_intersection(intersection, avg_shapes)
    
    def draw_intersection(self, intersection, avg_shapes):
        color = "dark gray" if avg_shapes > 5 else "light gray"

        if isinstance(intersection, Polygon):
            coords = list(intersection.exterior.coords)
            if len(coords) >= 3:
                flat_coords = [coord for point in coords for coord in point]
                self.canvas.create_polygon(flat_coords, fill=color, tags="intersection", outline=self.border_color, width = 6)
        elif isinstance(intersection, Point):
            x, y = intersection.x, intersection.y
            self.canvas.create_oval(x - 2, y - 2, x + 2, y + 2, fill=color, tags="intersection", outline=self.border_color, width = 6)

#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   ROTACION   ////////////////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////


    def rotate_image(self, angle):
        self.rotation_angle += angle

    def rotate_left(self, event):
        self.rotate_image(-10)

    def rotate_right(self, event):
        self.rotate_image(10)


#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   GUARDADO Y REDIBUJADO   ////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////

    def store_figure(self, shapes):
        data = []
        for shape in shapes:
            data.append({
                "type": shape.get("type", "unknown"),  # Identifica el tipo de figura
                "coords": shape["coords"],  # Coordenadas generales
                "properties": shape["properties"]  # Propiedades adicionales
            })
        with open(self.filename, 'w') as file:
            json.dump(data, file, indent=4)
            
    def load_proyect(self):
        with open(self.filename, 'r') as file:
            data = json.load(file)
        for item in data:
            shape_type = item["type"]
            coords = item["coords"]
            properties = item["properties"]
            
            if shape_type == "rectangle":
                polygon = Polygon([
                    (coords[0], coords[1]),
                    (coords[2], coords[1]),
                    (coords[2], coords[3]),
                    (coords[0], coords[3])
                ])
            elif shape_type == "circle":
                center_x = (coords[0] + coords[2]) / 2
                center_y = (coords[1] + coords[3]) / 2
                radius = abs(coords[2] - coords[0]) / 2
                polygon = Point(center_x, center_y).buffer(radius)
            elif shape_type == "freehand":
                polygon = Polygon(coords)
            elif shape_type == "polyline":
                polygon = Polygon(coords)  # Reconstruye el polígono a partir de las coordenadas
            else:
                continue  # Ignorar figuras desconocidas

            avg = (properties["diversidad"] + properties["masa_critica"] + properties["orden"]) / 3
            self.shapes.append({
                "type": shape_type,
                "coords": coords,
                "polygon": polygon,
                "avg": avg,
                "properties": properties
            })
        
        for shape in self.shapes:
            shape_type = shape["type"]  # Obtén el tipo de la figura

            if shape_type == "rectangle":
                # Dibuja un rectángulo
                coords = shape["coords"]
                self.canvas.create_rectangle(coords[0], coords[1], coords[2], coords[3], outline="black", fill="", width=6)

            elif shape_type == "circle":
                # Dibuja un círculo
                coords = shape["coords"]
                self.canvas.create_oval(coords[0], coords[1], coords[2], coords[3], outline="black", fill="", width=6)

            elif shape_type == "polyline":
                # Dibuja un polígono o una polilínea
                self.canvas.create_polygon(shape["coords"], outline="black", fill="", width=6)
            
            elif shape_type == "freehand":
                self.canvas.create_polygon(shape["coords"], outline="black", fill = "", width=6)


       
        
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
            self.check_intersections()

    def redraw_shapes(self):
        for shape in self.shapes:
            shape_type = shape["type"]  # Obtén el tipo de la figura

            if shape_type == "rectangle":
                # Dibuja un rectángulo
                coords = shape["coords"]
                self.canvas.create_rectangle(coords[0], coords[1], coords[2], coords[3], outline="black", fill="", width=6)

            elif shape_type == "circle":
                # Dibuja un círculo
                coords = shape["coords"]
                self.canvas.create_oval(coords[0], coords[1], coords[2], coords[3], outline="black", fill="", width=6)

            elif shape_type == "polyline":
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
            self.check_intersections()
 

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
            self.check_intersections()   
            #self.comprobar_delete_image = True # 


#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////   MAIN   ///////////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////   

if __name__ == "__main__":
    root = tk.Tk()
    app = ShapeApp(root)
    root.mainloop()