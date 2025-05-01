import tkinter as tk
import json
import random
from load_frame import LoadApp as LoadApp
import tkinter.messagebox as messagebox
from PIL import Image, ImageDraw, ImageTk
from shapely.geometry import Polygon, Point, LineString
import random
from tkinter import filedialog
from itertools import combinations
import Utils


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

        # Modos de dibujo
        self.current_mode = tk.StringVar(value="Pencil")  # Modo dibujar inicial
        self.border_color = tk.StringVar(value="Black")  # Color inicial
        self.border_value = tk.StringVar(value="0")  # Variable para almacenar el valor del borde
        self.start_x, self.start_y = None, None
        self.current_shape = []  # Almacena temporalmente las coordenadas de las figuras que se están dibujando actualmente
        self.current_polygon = []  # Almacena temporalmente el poligon, ya sea polilinea o forma libre
        self.segments = [] #Lista para almecenar los segmentos y su color para componer a una figura
        self.shapes = []  # Lista para almacenar las formas dibujadas (coordenadas, polígonos y propiedades)
        self.intersections = []  # Lista para almacenar las intersecciones y las shapes que las generan
        self.temp_line = None  # Línea temporal
        self.file_path = None  # Ruta de la imagen cargada (si aplica)
        self.canvas_image_id = None  # ID de la imagen en el canvas (si aplica)
        self.images_ref = []  # Lista para almacenar referencias a objetos PhotoImage.
        self.filename = "Figures.json"  #Archivo json que almacena las figuras (El nombre lo designa el usuatio)
        self.draw_mode = True #Boolean para habilitar el dibujado de figuras
   
        # Variables para la imagen y el zoom
        self.scale_factor = 1.0
        self.zoom_step = 1.1  # Factor de zoom


        # Menú para elegir formas
        self.create_menu()
        
        # Botones de accionesdef on_mouse
        self.create_buttons()

        self.handle_load_image()

        # Enlazar eventos del lienzo
        self.canvas.focus_force()
        self.canvas.bind("<Return>", self.on_enter)
        self.canvas.bind("<Motion>", self.on_motion)
        self.canvas.bind("<Button-1>", self.start_drawing)  # Cuando se toca clic izquierdo
        self.canvas.bind("<B1-Motion>", self.drawing)  # Mientras se mantiene presionado el mouse
        self.canvas.bind("<ButtonRelease-1>", self.end_drawing)  # Cuando se deja de presionar el clic izquierdo
        self.canvas.bind("<MouseWheel>", self.zoom)  # Para Windows
        self.canvas.bind("<Button-4>", self.zoom)    # Para Linux (scroll up)
        self.canvas.bind("<Button-5>", self.zoom)    # Para Linux (scroll down)
        self.canvas.bind("<Leave>", self.on_leave)           # Restaurar cursor al salir

    # Botones de acciones
    def create_buttons(self):
        button_width = 15  # Ancho estándar para todos los botones

        # Crear los botones con un ancho fijo y organizarlos en el menu_frame
        tk.Button(self.menu_frame, text="Retroceder", command=lambda: self.undo_last_shape(True), width=button_width).pack(pady=5)
        
        # Frame para el valor del borde
        border_frame = tk.Frame(self.menu_frame)
        border_frame.pack(pady=5)

        # Etiqueta "Valor de Borde"
        tk.Label(
            border_frame, 
            text="Valor de Borde:"
        ).pack(side=tk.LEFT, padx=5)

        # Campo de entrada para el valor del borde
        self.border_entry = tk.Entry(border_frame, textvariable=self.border_value, width=10)
        self.border_entry.pack(side=tk.LEFT)

        # Frame para los botones OK y Cancel, colocado debajo del Entry
        buttons_frame = tk.Frame(self.menu_frame)
        buttons_frame.pack(pady=5)  # Añadir espacio entre el Entry y los botones

        # Botón "OK"
        self.ok_button = tk.Button(buttons_frame, text="OK", command=self.on_ok, width=7)
        self.ok_button.pack(side=tk.LEFT, padx=5)

        # Botón "Cancel"
        self.cancel_button = tk.Button(buttons_frame, text="Cancel", command=self.on_cancel, width=7)
        self.cancel_button.pack(side=tk.LEFT, padx=5)



    def on_ok(self):
        self.canvas.focus_set()
        #self.border_entry.config(state="disabled")

    def on_cancel(self):
        self.border_value.set("0")
        self.border_entry.config(state="normal")
        
    def on_leave(self, event):
        # Restaurar cursor predeterminado al salir del canvas
        self.canvas.config(cursor="")


#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   MENÚ DE DIBUJO  ///////////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////    
    # Menu principal
    def create_menu(self):
        # Crear el menú principal
        menu = tk.Menu(self.root)
        self.root.config(menu=menu)

        # Menú Archivo
        file_menu = tk.Menu(menu, tearoff=0)
        menu.add_cascade(label="Archivo", menu=file_menu)
        file_menu.add_command(label="Nueva Imagen", command=lambda: self.handle_load_image())
        file_menu.add_command(label="Borrar Imagen", command=lambda: Utils.delete_image(self.canvas,self.file_path))
        file_menu.add_command(label="Abrir Proyecto", command=lambda: self.load_project()) 
        file_menu.add_command(label="Guardar Proyecto", command=lambda: self.store_figure(self.shapes))


        # Menú Dibujar
        draw_menu = tk.Menu(menu, tearoff=0)
        menu.add_cascade(label="Dibujar", menu=draw_menu)

        # Opciones de modo de dibujo
        modes = ["Pencil", "Polyline", "Select", "Pan"]
        for mode in modes:
            draw_menu.add_radiobutton(
                label=mode,
                variable=self.current_mode,  # Vincular con current_mode
                value=mode
            )
            self.current_shape = []

        # Menú Colores
        color_menu = tk.Menu(menu, tearoff=0)
        menu.add_cascade(label="Colores", menu=color_menu)

        # Opciones de colores
        colors = ["Red", "Black"]
        for color in colors:
            color_menu.add_radiobutton(
                label=color,
                variable=self.border_color,  # Vincular con border_color
                value=color
            )




#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   CÓDIGO DE DIBUJO   ///////////////////////////////////////////////////////////////////////
#////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////


    def zoom(self, event):
        """Realiza zoom en la posición actual del mouse, centrando la imagen."""
        ZOOM_MIN, ZOOM_MAX = 0.2, 10  # Límites de zoom

        if event.delta > 0:
            new_scale = self.zoom_step
        else:
            new_scale = 1 / self.zoom_step

        new_factor = self.scale_factor * new_scale

        # Limitar el zoom
        if not (ZOOM_MIN <= new_factor <= ZOOM_MAX):
            return  

        self.scale_factor = new_factor

        # Obtener la posición del cursor antes del zoom
        #x = self.canvas.canvasx(event.x)
        #y = self.canvas.canvasy(event.y)
        x=450
        y=450

        # Escalar la imagen solo si hay cambios significativos
        new_size = (int(self.image_original.width * self.scale_factor),
                    int(self.image_original.height * self.scale_factor))

        if new_size == (self.image.width(), self.image.height()):  
            return  # Evita redimensionar la misma imagen repetidamente

        resized = self.image_original.resize(new_size, Image.Resampling.LANCZOS)
        self.image = ImageTk.PhotoImage(resized)
        self.canvas.itemconfig(self.image_id, image=self.image)
            
        # Escalar figuras dibujadas
        self.canvas.scale("all", 450, 450, new_scale, new_scale)

        # Ajustar la región del scroll
        self.canvas.config(scrollregion=self.canvas.bbox("all"))
        
        # A partir de aquí: ACTUALIZAR COORDENADAS INTERNAS
        for shape in self.shapes:
            # Actualizar puntos de la figura principal
            new_coords = []
            for (px, py) in shape["coords"]:
                dx = px - x
                dy = py - y
                new_coords.append((x + dx * new_scale, y + dy * new_scale))
            shape["coords"] = new_coords

            # Actualizar segmentos si existen
            if "segments" in shape:
                new_segments = []
                for seg in shape["segments"]:
                    (x1, y1), (x2, y2) = seg["segment"]
                    dx1, dy1 = x1 - x, y1 - y
                    dx2, dy2 = x2 - x, y2 - y
                    new_seg = {
                        "segment": (
                            (x + dx1 * new_scale, y + dy1 * new_scale),
                            (x + dx2 * new_scale, y + dy2 * new_scale)
                        ),
                        "color": seg["color"],
                        "value": seg["value"]
                    }
                    new_segments.append(new_seg)
                shape["segments"] = new_segments

            # Actualizar el polígono si existe
            if "polygon" in shape:
                shape["polygon"] = Polygon(shape["coords"])

            
    def reset_zoom(self):
        # Restablece el zoom al valor original (1.0) y actualiza todo en pantalla.
        if self.scale_factor == 1.0:
            return  # Ya está en zoom original

        # Guardar el factor actual antes de resetearlo
        current_scale = self.scale_factor

        # Resetear el factor de escala
        self.scale_factor = 1.0

        # Restaurar imagen original
        self.image = ImageTk.PhotoImage(self.image_original)
        self.canvas.itemconfig(self.image_id, image=self.image)

        # Reescalar visualmente todos los objetos en el canvas para compensar el zoom actual
        self.canvas.scale("all", 450, 450, 1 / current_scale, 1 / current_scale)

        # Restaurar región de scroll
        self.canvas.config(scrollregion=self.canvas.bbox("all"))

        # Actualizar coordenadas en memoria: volver a coordenadas del mundo base
        for shape in self.shapes:
            new_coords = []
            for (px, py) in shape["coords"]:
                x = (px - 450) / current_scale + 450
                y = (py - 450) / current_scale + 450
                new_coords.append((x, y))
            shape["coords"] = new_coords

            if "segments" in shape:
                new_segments = []
                for seg in shape["segments"]:
                    (x1, y1), (x2, y2) = seg["segment"]
                    x1 = (x1 - 450) / current_scale + 450
                    y1 = (y1 - 450) / current_scale + 450
                    x2 = (x2 - 450) / current_scale + 450
                    y2 = (y2 - 450) / current_scale + 450
                    new_seg = {
                        "segment": ((x1, y1), (x2, y2)),
                        "color": seg["color"],
                        "value": seg["value"]
                    }
                    new_segments.append(new_seg)
                shape["segments"] = new_segments

            if "polygon" in shape:
                shape["polygon"] = Polygon(shape["coords"])
    
            
    """
    def adjust_image_position(self):
        #Ajusta la posición de la imagen para que esté alineada con el canvas.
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
    """
        

    def start_drawing(self, event):
        self.start_x, self.start_y = event.x, event.y
        if self.current_mode.get() == "Pencil" and self.draw_mode:
            self.current_shape = [(self.start_x, self.start_y)]  # Iniciar la lista de puntos
        elif self.current_mode.get() == "Polyline" and self.draw_mode:
            # Agregar el punto actual a la lista de puntos
            if not self.current_shape:
                self.start_x, self.start_y = event.x, event.y
            self.current_shape.append((event.x, event.y))
            # Dibujar una línea desde el último punto hasta el punto actual
            if len(self.current_shape) > 1:
                self.canvas.create_line(
                    self.current_shape[-2], 
                    self.current_shape[-1], 
                    fill=self.border_color.get(), 
                    width=2, 
                    capstyle=tk.ROUND, #Extremos redondeados
                    joinstyle=tk.ROUND #Uniones redondeadas
                )

                #Creo el segmento correspondiente con los puntos y el color
                self.segments.append({"segment": (self.current_shape[-2], self.current_shape[-1]), "color": self.border_color.get(), "value": self.border_value.get()})
        elif self.current_mode.get() == "Pan":
            self.last_x = event.x
            self.last_y = event.y
            self.canvas.config(cursor="hand2")  # Cambiar cursor a mano

                
                
    def drawing(self, event):
        self.canvas.focus_set() 
        if self.current_mode.get() == "Pencil" and self.draw_mode:
            # Agregar los puntos a la lista y dibuja una línea entre el último y el nuevo punto
            self.current_shape.append((event.x, event.y))
            self.canvas.create_line(
                self.current_shape[-2], 
                self.current_shape[-1],
                fill = self.border_color.get(), 
                width=2, 
                capstyle=tk.ROUND, #Extremos redondeados
                joinstyle=tk.ROUND #Uniones redondeadas
            )

            #Creo el segmento correspondiente con los puntos y el color
            self.segments.append({"segment": (self.current_shape[-2], self.current_shape[-1]), "color": self.border_color.get(),"value": self.border_value.get()})

        elif self.current_mode.get() == "Select":
            self.canvas.delete("selection")
            self.canvas.create_rectangle(self.start_x, self.start_y, event.x, event.y, outline="black", dash=(4, 2), tags="selection")
            
        elif self.current_mode.get() == "Pan":
            # Calcular el desplazamiento
            dx = event.x - self.last_x
            dy = event.y - self.last_y

            # Mover todos los objetos en el canvas
            self.canvas.move("all", dx, dy)

            # Actualizar la última posición
            self.last_x = event.x
            self.last_y = event.y
            
    
                        
    def on_motion(self, event):
        if self.current_mode.get() == "Polyline" and self.draw_mode:
            # Verificar que `self.current_shape` no esté vacío
            if self.current_shape:
                # Eliminar la línea punteada temporal anterior
                if self.temp_line:
                    self.canvas.delete(self.temp_line)
                
                # Dibujar una línea punteada desde el último punto hasta el punto actual
                self.temp_line = self.canvas.create_line(self.current_shape[-1], (event.x, event.y), dash=(4, 2))
        
            
              
    def on_enter(self, event):
        self.canvas.focus_set()
        if self.current_mode.get() == "Polyline" and len(self.current_shape) > 2:
            # Dibujar la línea cerrada
            self.canvas.create_line(
                self.current_shape[-1],
                self.current_shape[0],
                fill=self.border_color.get(),
                width=2,
                capstyle=tk.ROUND,  # Extremos redondeados
                joinstyle=tk.ROUND  # Uniones redondeadas
            )

            # Crear el segmento correspondiente con los puntos y el color
            self.segments.append({
                "segment": (self.current_shape[-1], self.current_shape[0]),
                "color": self.border_color.get(),
                "value": self.border_value.get()
            })

            # Crear el polígono cerrando la polilínea
            self.current_polygon = Polygon(self.current_shape)

        # Definir el callback para manejar los datos guardados
        def handle_save(propiedades):
            
            # Propiedades del polígono
            shape_properties = propiedades
            shape_avg = (shape_properties["diversidad"] + 
                        shape_properties["masa_critica"] + 
                        shape_properties["orden"]) / 3

            if self.current_mode.get() == "Polyline" and len(self.current_shape) > 2:
                # Guardar la polilínea con sus propiedades
                self.shapes.append({
                    "type": "Polyline",
                    "coords": self.current_shape,
                    "segments": self.segments,
                    "polygon": self.current_polygon,
                    "avg": shape_avg,
                    "properties": shape_properties,
                })
            elif self.current_mode.get() == "Pencil" and len(self.current_shape) > 2:
                # Guardar el dibujo a mano alzada con sus propiedades
                self.shapes.append({
                    "type": "Freehand",
                    "coords": self.current_shape,
                    "segments": self.segments,
                    "polygon": self.current_polygon,
                    "avg": shape_avg,
                    "properties": shape_properties,
                })
        
            self.check_intersections(self.canvas)
            # Limpiar la forma actual
            self.current_shape = []
            self.segments = []

            self.draw_mode = True
            self.canvas.focus_set()  # Mover el foco al canvas

            # Limpiar la forma actual después de crear la polilínea
            if self.temp_line:
                self.canvas.delete(self.temp_line)  # Eliminar la línea punteada

        # Crear una nueva ventana secundaria
        new_frame = tk.Toplevel(self.root)
        new_frame.attributes("-topmost", True)

        # Crear instancia de LoadApp con callback
        LoadApp(new_frame, on_save_callback=handle_save)

    



    def end_drawing(self, event):   
        self.canvas.focus_set() 
        if self.current_mode.get() == "Pencil" and self.draw_mode:
            self.draw_mode = False
            # Código que ya tienes para crear un polígono con puntos del lápiz
            if len(self.current_shape) > 2:

                self.current_polygon = Polygon(self.current_shape)

                # Cerrar el polígono y dibujarlo
                self.current_shape.append(self.current_shape[0])
                self.segments.append({"segment": (self.current_shape[-2], self.current_shape[-1]), "color": self.border_color.get(), "value": self.border_value.get()})
                self.canvas.create_polygon(self.current_shape, outline=self.border_color.get(), fill = "", width=2)
                
                self.check_intersections(self.canvas)
                
                if not self.current_polygon.is_valid:
                    messagebox.showwarning("Polígono Inválido", "El polígono dibujado es inválido. Por favor, dibuje nuevamente.")
                    self.undo_last_shape(False)
                    self.draw_mode = True
      

        elif self.current_mode.get() == "Select":
            selection_polygon = Polygon([
                (self.start_x, self.start_y),
                (event.x, self.start_y),
                (event.x, event.y),
                (self.start_x, event.y)
            ])
            for shape in self.shapes:
                if isinstance(shape["segments"], list):  # Verificar que "segments" es una lista
                    for i, segment in enumerate(shape["segments"]):
                        # Obtener el segmento como una línea
                        segment_line = LineString(segment["segment"])
                        # Verificar si el segmento se intersecta con el rectángulo de selección
                        if segment_line.intersects(selection_polygon):
                            segment["color"] = self.border_color.get()  # Cambiar el color del segmento
                            segment["value"] = self.border_value.get()
                    
                         # Actualizar el dibujo en el lienzo
                        coords1, coords2 = segment["segment"]
                        self.canvas.create_line(
                            coords1[0], coords1[1], 
                            coords2[0], coords2[1],
                            fill=segment["color"],
                            width=2, 
                            capstyle=tk.ROUND, #Extremos redondeados
                            joinstyle=tk.ROUND #Uniones redondeadas
                        )

            self.canvas.delete("selection")      
            
        elif self.current_mode.get() == "Pan":
            self.canvas.config(cursor="")  # Restaurar cursor predeterminado  
      


#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   INTERSECCIONES   //////////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////

    def check_intersections(self, canvas):
        self.intersections.clear()
        canvas.delete("intersection")

        num_shapes = len(self.shapes)
        processed_combinations = set()

        # Revisar todas las combinaciones posibles de figuras (2 a N figuras)
        for num in range(2, num_shapes + 1):
            for combination in combinations(range(num_shapes), num):
                combination = tuple(sorted(combination))

                # Evitar procesar combinaciones duplicadas
                if combination in processed_combinations:
                    continue

                # Obtener la intersección acumulativa para esta combinación
                intersection = self.shapes[combination[0]]["polygon"]
                for idx in combination[1:]:
                    intersection = intersection.intersection(self.shapes[idx]["polygon"])
                    if intersection.is_empty:
                        break

                # Si la intersección no está vacía, almacenarla
                if not intersection.is_empty:
                    processed_combinations.add(combination)

                    avg_shapes = sum(self.shapes[idx]["avg"] for idx in combination) / len(combination)

                    if isinstance(intersection, (Polygon, Point)):
                        self.store_intersection(intersection, list(combination), avg_shapes, canvas)
                    elif hasattr(intersection, 'geoms'):
                        for geom in intersection.geoms:
                            if isinstance(geom, (Polygon, Point)):
                                self.store_intersection(geom, list(combination), avg_shapes, canvas)


    def store_intersection(self, intersection, shape_indices, avg_shapes, canvas):
        self.intersections.append({
            "coords": intersection,
            "shapes": shape_indices,
            "avg": avg_shapes
        })
        print("-----------------------------------------------------------------------------------------------")
        print(len(shape_indices))
        print(shape_indices)
        if len(shape_indices) == 2:
            coords = list(intersection.exterior.coords)
            flat_coords = [coord for point in coords for coord in point]
            canvas.create_polygon(flat_coords, fill="red", tags="intersection", outline="", width=2)
        elif len(shape_indices) == 3:
            coords = list(intersection.exterior.coords)
            flat_coords = [coord for point in coords for coord in point]
            canvas.create_polygon(flat_coords, fill="blue", tags="intersection", outline="", width=2)
        elif len(shape_indices) == 4:
            coords = list(intersection.exterior.coords)
            flat_coords = [coord for point in coords for coord in point]
            canvas.create_polygon(flat_coords, fill="green", tags="intersection", outline="", width=2)
        elif len(shape_indices) == 5:
            coords = list(intersection.exterior.coords)
            flat_coords = [coord for point in coords for coord in point]
            canvas.create_polygon(flat_coords, fill="black", tags="intersection", outline="", width=2)
        #self.draw_intersection(intersection, avg_shapes, canvas)



    def draw_intersection(self, intersection, avg_shapes, canvas):
        color = "red" if avg_shapes > 5 else "black"

        if isinstance(intersection, Polygon):
            coords = list(intersection.exterior.coords)
            if len(coords) >= 3:
                flat_coords = [coord for point in coords for coord in point]
                canvas.create_polygon(flat_coords, fill=color, tags="intersection", stipple="gray25", outline="", width=2)
        elif isinstance(intersection, Point):
            x, y = intersection.x, intersection.y
            canvas.create_oval(x - 2, y - 2, x + 2, y + 2, fill=color, tags="intersection", outline=self.border_color.get(), width=2)


#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   GUARDADO Y REDIBUJADO   ////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////


    def store_figure(self, shapes):
        self.reset_zoom()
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
        self.delete_all_canvas()
        self.handle_load_image()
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
            coords = shape["coords"]
            segments = shape["segments"]
            
            #new_segments = self.subdivide_segments(segments, 10)
            
            for segment in segments:
                self.canvas.create_line(
                    segment["segment"][0], 
                    segment["segment"][1], 
                    fill=segment["color"], 
                    width=2, 
                    capstyle=tk.ROUND, # Extremos redondeados
                    joinstyle=tk.ROUND # Uniones redondeadas
                )
            #elif shape_type == "freehand":
                # Dibujar el polígono (lápiz) cerrando la figura
                #self.canvas.create_polygon(coords, outline=self.border_color, fill="", width=2)
            
            # Si se tiene un polígono cerrado, también se puede dibujar
            #if shape["polygon"].is_valid:  # Solo dibujar si el polígono es válido
                #self.canvas.create_polygon(coords, outline=color, fill="", width=2)
        self.check_intersections(self.canvas)

        
        
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   BORRADO Y REDIBUJADO   ////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////

    def undo_last_shape(self, polygon_valid):
        self.current_shape = []
        self.segments = []
        if polygon_valid:
            if self.shapes : self.shapes.pop()
        self.current_polygon = []
        self.canvas.delete("all")
        self.handle_load_image()
        Utils.redraw_shapes(self.shapes, self.canvas)
        self.check_intersections(self.canvas)
        self.draw_mode = True


    def handle_load_image(self):
        self.image_original, self.image_id, self.image, self.file_path = Utils.load_image(self.canvas, self.canvas_frame, self.file_path)
        self.images_ref.append(self.image)  # Guarda la referencia a la imagen


    def delete_all_canvas(self):
        # Limpiar las figuras previas del canvas
        self.canvas.delete("all")
        
        # Limpiar la lista de shapes
        self.shapes.clear()

#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#////////////////////////////////////////////////////////////////   MAIN   ///////////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////   
if __name__ == "__main__":
    root = tk.Tk()
    app = ShapeApp(root)
    root.mainloop()
