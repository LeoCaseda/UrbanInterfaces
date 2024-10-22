import tkinter as tk
import tkinter.messagebox as messagebox
from PIL import Image, ImageDraw, ImageGrab, ImageTk
from shapely.geometry import Polygon, Point, LineString
from shapely.validation import explain_validity
import random
from math import sin, cos, radians
from tkinter import filedialog


#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   VENTANA Y BOTONES   ///////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////

class ShapeApp:
    def __init__(self, root):
        self.root = root
        self.canvas = tk.Canvas(root, width=900, height=900, bg="yellow")
        self.canvas.pack()

        # Modos de dibujo
        self.current_mode = "pencil"  # Default: Dibujar formas irregulares
        self.start_x, self.start_y = None, None
        self.current_shape = [] # Almacena temporalmente las coordenadas de las figuras que se estan dibujando actualmente.
        self.shapes = []  # Lista para almacenar las formas dibujadas (coordenadas, polígonos y propiedades)
        self.intersections = []  # Lista para almacenar las intersecciones y las shapes que las generan
        self.selected_segments = []  # Lista para almacenar los segmentos seleccionados (para cambiar el color del borde)
        self.selected_shape = None  # Forma seleccionada
        self.temp_line = None # Linea temporal
        self.file_path = None #

        # Colores de borde
        self.border_color = "black"  # Color de borde por defecto

        # Menú para elegir formas
        self.create_menu()
        self.load_image()

        #Forzar el canvas
        self.canvas.focus_force()

        # Enlazar eventos
        self.canvas.bind("<Return>", self.on_enter)
        self.canvas.bind("<Motion>", self.on_motion)
        self.canvas.bind("<Button-1>", self.start_drawing) # Cuando se toca click derecho inicialmente llama a la función start_drawing
        self.canvas.bind("<B1-Motion>", self.drawing) # Mientras se mantiene presionado el mouse llama a la función drawing
        self.canvas.bind("<ButtonRelease-1>", self.end_drawing) # Cuando se deja de presionar el click derecho llama a la función end_drawing
        
        # Botón de retroceder
        self.undo_button = tk.Button(self.canvas, text="Retroceder", command=self.undo_last_shape)
        self.undo_button.place(x=700, y=0)

        # Botón de seleccionar
        self.select_button = tk.Button(self.canvas, text="Seleccionar", command=self.set_select_mode)
        self.select_button.place(x=600, y=0)

        # Botón para cambiar color a rojo
        self.red_button = tk.Button(self.canvas, text="Borde Rojo", command=lambda: self.change_border_color("red"))
        self.red_button.place(x=500, y=0)

        # Botón para cambiar color a azul
        self.blue_button = tk.Button(self.canvas, text="Borde Azul", command=lambda: self.change_border_color("blue"))
        self.blue_button.place(x=400, y=0)
        
        # Botón para cambiar color a negro
        self.blue_button = tk.Button(self.canvas, text="Borde Negro", command=lambda: self.change_border_color("black"))
        self.blue_button.place(x=300, y=0)
        
        # Botón para cargar la imagen
        self.red_button = tk.Button(self.canvas, text="Cargar imagen", command=lambda: self.load_image())
        self.red_button.place(x=200, y=0)
        
        # Botón para eliminar la imagen
        self.red_button = tk.Button(self.canvas, text="Eliminar imagen", command=lambda: self.delete_image())
        self.red_button.place(x=100, y=0)

        # Rotación
        self.rotation_angle = 0
        self.root.bind("<Left>", self.rotate_left)
        self.root.bind("<Right>", self.rotate_right)
         
        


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
            self.current_shape = [self.start_x, self.start_y]  # Almacena la forma
        elif self.current_mode == "select":
            self.selected_segments = []
        elif self.current_mode == "polyline":
            #Agregar el punto actual a la lista de puntos
            if not self.current_shape:
                self.start_x, self.start_y = event.x, event.y
            self.current_shape.append((event.x, event.y))
            # Dibujar una línea desde el último punto hasta el punto actual
            if len(self.current_shape) > 1:
                self.canvas.create_line(self.current_shape[-2], self.current_shape[-1], fill="black", width=2)

    def drawing(self, event):
        if self.current_mode == "pencil":
            # Dibujar línea mientras se mueve el ratón (para figuras a mano alzada)
            self.canvas.create_line(self.start_x, self.start_y, event.x, event.y, fill="black", width=2)
            self.current_shape += [event.x, event.y]  # Almacenar puntos
            self.start_x, self.start_y = event.x, event.y  
        elif self.current_mode == "rectangle":
            if self.current_shape:
                self.canvas.delete(self.current_shape)
            self.current_shape = self.canvas.create_rectangle(self.start_x, self.start_y, event.x, event.y, outline="black")
        elif self.current_mode == "circle":
            if self.current_shape:
                self.canvas.delete(self.current_shape)
            radius = ((event.x - self.start_x)**2 + (event.y - self.start_y)**2) ** 0.5
            self.current_shape = self.canvas.create_oval(self.start_x - radius, self.start_y - radius, self.start_x + radius, self.start_y + radius, outline="black")
        elif self.current_mode == "select":
            self.canvas.delete("selection")
            selection_polygon = Polygon([
                (self.start_x, self.start_y),
                (event.x, self.start_y),
                (event.x, event.y),
                (self.start_x, event.y)
            ])
            self.canvas.create_rectangle(self.start_x, self.start_y, event.x, event.y, outline="blue", dash=(4, 2), tags="selection")
            for shape in self.shapes:
                coords = shape["coords"]
                for i in range(len(coords) - 1):
                    edge = LineString([coords[i], coords[i+1]])
                    if edge.intersects(selection_polygon):
                        self.selected_segments.append((coords[i], coords[i+1]))
    
    
    def on_motion(self, event):
        self.canvas.focus_set() 
        if self.current_mode == "polyline" and self.current_shape:
            # Eliminar la línea punteada temporal anterior
            if self.temp_line:
                self.canvas.delete(self.temp_line)
            
            # Dibujar una línea punteada desde el último punto hasta el punto actual
            self.temp_line = self.canvas.create_line(self.current_shape[-1], (event.x, event.y), fill="black", dash=(4, 2))  
            
              
    def on_enter(self, event):
        self.canvas.focus_set() 
        if self.current_mode == "polyline" and len(self.current_shape) > 2:
            # Cerrar la polilínea al presionar Enter
            self.canvas.create_line(self.current_shape[-1], self.current_shape[0], fill="black", width=2)
            self.shapes.append({"coords": self.current_shape})  # Guardar la forma
            self.current_shape = []
            if self.temp_line:
                self.canvas.delete(self.temp_line)  # Eliminar la línea punteada
                      
    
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
                self.shapes.append(("polygon", self.current_shape, polygon))
            self.current_shape = None
            
        elif self.current_mode == "rectangle":
            rect_coords = self.canvas.coords(self.current_shape)
            polygon = Polygon([(rect_coords[0], rect_coords[1]), (rect_coords[2], rect_coords[1]),
                            (rect_coords[2], rect_coords[3]), (rect_coords[0], rect_coords[3])])
            self.shapes.append(("rectangle", rect_coords, polygon))
            
        elif self.current_mode == "circle":
            oval_coords = self.canvas.coords(self.current_shape)
            center_x = (oval_coords[0] + oval_coords[2]) / 2
            center_y = (oval_coords[1] + oval_coords[3]) / 2
            radius = (oval_coords[2] - oval_coords[0]) / 2
            circle = Point(center_x, center_y).buffer(radius)
            self.shapes.append(("circle", oval_coords, circle))

        elif self.current_mode == "select":
            self.canvas.delete("selection")
            self.apply_border_color_to_selected_segments()
        
        self.check_intersections()

        self.current_shape = None

        
            
            
            
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   BORDES DE COLOR   /////////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////        

    def apply_border_color_to_selected_segments(self):
        for segment in self.selected_segments:
            self.canvas.create_line(segment[0][0], segment[0][1], segment[1][0], segment[1][1], fill=self.border_color, width=2)
            
    def change_border_color(self, color):
        self.border_color = color
        if self.selected_shape:
            # Cambia el color del borde de la forma seleccionada
            self.canvas.create_polygon(self.selected_shape["coords"], outline=color, width=2)




#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   INTERSECCIONES   //////////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////

    def check_intersections(self):
        self.canvas.delete("intersection")
        self.intersections.clear()

        for i, (shape_type1, coords1, shape1) in enumerate(self.shapes):
            for j, (shape_type2, coords2, shape2) in enumerate(self.shapes):
                if i != j and shape1.is_valid and shape2.is_valid and shape1.intersects(shape2):
                    intersection = shape1.intersection(shape2)

                    if intersection.is_empty:
                        continue
                    elif isinstance(intersection, Polygon) or isinstance(intersection, Point):
                        self.store_intersection(intersection, [i, j])
                    else:
                        if hasattr(intersection, 'geoms'):
                            for geom in intersection.geoms:
                                if isinstance(geom, Polygon) or isinstance(geom, Point):
                                    self.store_intersection(geom, [i, j])


    def store_intersection(self, intersection, shape_indices):
        intersection_coords = list(intersection.exterior.coords) if isinstance(intersection, Polygon) else [(intersection.x, intersection.y)]
        self.intersections.append({"coords": intersection_coords, "shapes": shape_indices})
        self.draw_intersection(intersection)
        print(f"Coordenadas del area: {intersection.exterior.coords}")
        print(f"Shapes involucradas: {shape_indices}")
        
        
    def draw_intersection(self, intersection):
        if isinstance(intersection, Polygon):
            coords = list(intersection.exterior.coords)
            if len(coords) >= 3:
                flat_coords = [coord for point in coords for coord in point]
                self.canvas.create_polygon(flat_coords, fill="red", tags="intersection", outline="red")
        elif isinstance(intersection, Point):
            x, y = intersection.x, intersection.y
            self.canvas.create_oval(x - 2, y - 2, x + 2, y + 2, fill="red", tags="intersection", outline="red")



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
#///////////////////////////////////////////////////////   BORRADO Y REDIBUJADO   ////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
        
    def undo_last_shape(self):
        
        if self.shapes:
            self.shapes.pop()
            self.canvas.delete("all")
            if self.file_path != None:     
                self.image = Image.open(self.file_path)
                self.canvas.config(width=self.image.width, height=self.image.height)
                self.root.geometry(f"{self.image.width}x{self.image.height}")  # Adjust window size
                self.canvas_image = ImageTk.PhotoImage(self.image)
                self.canvas_image_id = self.canvas.create_image(0, 0, anchor=tk.NW, image=self.canvas_image)
                self.draw = ImageDraw.Draw(self.image)  
            self.redraw_shapes()
            self.check_intersections()

    def redraw_shapes(self):
        for shape in self.shapes:
            self.canvas.create_polygon(shape["coords"], outline="blue", width=2)
      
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
            self.image = Image.open(self.file_path)
            self.canvas.config(width=self.image.width, height=self.image.height)
            self.root.geometry(f"{self.image.width}x{self.image.height}")  # Adjust window size
            self.canvas_image = ImageTk.PhotoImage(self.image)
            self.canvas_image_id = self.canvas.create_image(0, 0, anchor=tk.NW, image=self.canvas_image)
            self.draw = ImageDraw.Draw(self.image)   
            # Dar el enfoque al lienzo   
        elif self.file_path == None:
            return
        elif self.file_path != None:
            self.image = Image.open(self.file_path)
            self.canvas.config(width=self.image.width, height=self.image.height)
            self.root.geometry(f"{self.image.width}x{self.image.height}")  # Adjust window size
            self.canvas_image = ImageTk.PhotoImage(self.image)
            self.canvas_image_id = self.canvas.create_image(0, 0, anchor=tk.NW, image=self.canvas_image)
            self.draw = ImageDraw.Draw(self.image)   
        self.recargar_imagen()
 
        
    def delete_image(self):
        self.file_path = None
        if self.shapes:
            self.canvas.delete("all")
            self.redraw_shapes()
            self.check_intersections()   
            #self.comprobar_delete_image = True # 



if __name__ == "__main__":
    root = tk.Tk()
    app = ShapeApp(root)
    root.mainloop()