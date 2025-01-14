import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageTk
import matplotlib.pyplot as plt
import json
from shapely.geometry import Polygon, Point, LineString
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import ShapeApp as vf

class CustomInterface():
    def __init__(self, root):
        self.root = root
        self.root.title("Interfaz Gráfica Personalizada")
        self.root.geometry("1520x1020")
        self.root.configure(bg="#d9d9d9")
        
        # Configuración de Widgets
        self.create_menus()
        self.create_panels()
        self.create_canvas()
        self.create_factor_modification_panel()
        
        # Cargar imágenes
        self.canvas.bind("<Double-1>", lambda event: self.load_image(self.canvas, self.canvas_frame, self.file_path))
        
        self.file_path = None  # Ruta de la imagen cargada (si aplica)
        self.filename = "Figures.json"  #Archivo json que almacena las figuras (El nombre lo designa el usuatio)
        self.shapes = []  # Lista para almacenar las formas dibujadas (coordenadas, polígonos y propiedades)
        self.intersections = []  # Lista para almacenar las intersecciones y las shapes que las generan
        
        # Colores de borde
        self.border_color = "black"  # Color de borde por defecto
        
        
        self.root.resizable(False, False)
        
        # Establecer el logo
        self.set_window_logo("logo_interfases.ico")  # Cambia esto a la ruta de tu imagen
        
    
    def create_menus(self):
        # Menú Archivo
        self.label_file = tk.Label(self.root, bg="#d9d9d9")
        self.label_file.place(x=20, y=10)
        
        title_label = tk.Label(self.root, text="Archivo", bg="#d9d9d9", fg="#094293", font=("Arial", 10, "bold"))
        title_label.place(x=20, y=10) 
        
        self.file_menu = ttk.Combobox(self.root, values=["Nuevo", "Abrir", "Editar", "Guardar", "Borrar"])
        self.file_menu.set("Seleccione una opción")
        self.file_menu.place(x=20, y=30, width=200)

        # Menú Seleccione un barrio
        self.label_bar = tk.Label(self.root, bg="#d9d9d9")
        self.label_bar.place(x=330, y=10)
        
        title_label = tk.Label(self.root, text="Seleccione un barrio", bg="#d9d9d9", fg="#094293", font=("Arial", 10, "bold"))
        title_label.place(x=330, y=10) 
        
        self.bar_menu = ttk.Combobox(self.root, values=[
            "  Fomento 9 de Julio", "  Mayoráz", "  Gral. Alvear", 
            "  Marcial Candioti", "  Sargento Cabral", "  Mariano comas", 
            "  Santa Rosa de Lima", "  Coronel Dorrego", "  Las delicias", "  Schneider"])
        self.bar_menu.set("Seleccione un barrio")
        self.bar_menu.place(x=330, y=30, width=300)
    
    def create_panels(self):
        # Panel lateral izquierdo
  
        
        title_label = tk.Label(self.root, text="Seleccione un factor\npara ver sus interfaces", bg="#d9d9d9", fg="#094293", font=("Arial", 10, "bold"))
        title_label.place(x=20, y=80) 
        
        # Factores con Encabezados no seleccionables
        factors = [
            "Físicos", "  1 - TRAZADO", "  2 - PARCELARIO", "  3 - DENSIDAD EDILICIA", "  4 - TIPOLOGÍA EDILICIA", 
                "  5 - AREAS ESPECIALES", "  6 - INFRAEST. URBANA PROD.", "  7 - VERDE URBANO", "  8 - CORREDORES VERDES",
                "  9 - ESPACIOS VERDES", "  10 - INFRAESTRUCTURA DE", "  11 - SERVICIOS", "  12 - ESPACIO PÚBLICO",
                "  13 - MEDIO NATURAL", "  14 - SERVICIOS URBANOS", "  15 - FLUJO VEHICULAR", "  16 - NORMATIVA",
                "  17 - ARTE URBANO",
            "Sociales", "  18 - POBLACION/DENSIDAD", "  19 - POBLACION/NSE", "  20 - APOB/AMBIENTE SOCIAL",
                "  21 - ACTIV. EN EL ESPACIO PUB.", "  22 - EQUIPAMIENTO",  "  23 - COMERCIO",
                "  24 - USO DEL SUELO", "  25 - FLUJO PEATONAL", "  26 - FLUJO PEATONAL ESTAC.",
            "Simbólicos", "  27 - SIMBOLISMO ESPACIO PÚB.", "  28 - SIMBOLISMO ACTIVIDADES", "  29 - SIMBOLISMO EDIFICIOS",
            "Compuestos", "  30 - CONFORT AMBIENTAL", "  31 - ACCESIBILIDAD", "  32 - VALOR DEL SUELO",
        ]
        
        self.factor_menu = ttk.Combobox(self.root, state="readonly")
        self.factor_menu['values'] = factors
        self.factor_menu.set("Seleccione un factor")
        self.factor_menu.place(x=20, y=120, width=200)

        # Bloquear la selección de categorías
        self.factor_menu.bind("<<ComboboxSelected>>", self.prevent_category_selection)
        
        # Botón de carga de proyecto
        self.load_project_btn = tk.Button(self.root, text="Cargar Proyecto", bg="#e6e6e6", command=self.load_project)
        self.load_project_btn.place(x=20, y=160, width=95)
        
        # Botón de carga de imagen
        self.load_image_btn = tk.Button(self.root, text="Cambiar imagen", bg="#e6e6e6", command=lambda: self.change_image(self.canvas, self.canvas_frame, self.file_path))
        self.load_image_btn.place(x=20, y=190, width=95)
        
        # Botón Delete
        self.delete_btn = tk.Button(self.root, text="Delete", bg="#e6e6e6", command=self.delete_action)
        self.delete_btn.place(x=140, y=160, width=80)
        
        # Panel derecho
        self.panel_right = tk.LabelFrame(self.root, bg="#d9d9d9")
        self.panel_right.place(x=1260, y=80, width=230, height=350)
        
        # Agregar un Label encima con el texto del título y color personalizado
        title_label = tk.Label(self.root, text="NIVEL INTELIGENCIA AMBIENTAL", bg="#d9d9d9", fg="#094293", font=("Arial", 10, "bold"))
        title_label.place(x=1267, y=55)  # Ajustar posición para que quede como título
        
        
        self.create_bar_chart(self.panel_right)
        
        # Agregar imagen encima del panel derecho
        image_path = "logo_interfases.jpg"  # Cambia esto por la ruta de tu imagen
        try:
            img = Image.open(image_path)
            img = img.resize((200, 40))  # Ajusta el tamaño según tus necesidades
            self.img_tk = ImageTk.PhotoImage(img)  # Mantén una referencia para evitar que se elimine la imagen
            self.image_label = tk.Label(self.root, image=self.img_tk, bg="#d9d9d9")
            self.image_label.place(x=1275, y=0)  # Ajusta las coordenadas según la posición deseada
        except Exception as e:
            print(f"Error al cargar la imagen: {e}")
        
            
        # Panel derecho (medio)
        self.panel_right = tk.LabelFrame(self.root, bg="#d9d9d9")
        self.panel_right.place(x=1260, y=400, width=230, height=310)
        self.factor_combination_panel()
        
        # Panel derecho (abajo)
        self.panel_right = tk.LabelFrame(self.root, bg="#d9d9d9")
        self.panel_right.place(x=1260, y=700, width=230, height=250)
        
        # Agregar un Label encima con el texto del título y color personalizado
        title_label = tk.Label(self.root, text="PANEL DE FILTRO DE DATOS", bg="#d9d9d9", fg="#094293", font=("Arial", 10, "bold"))
        title_label.place(x=1267, y=710)  # Ajustar posición para que quede como título
        
        title_label = tk.Label(self.root, text="SEGÚN NIVEL INTELIGENCIA", bg="#d9d9d9", fg="#094293", font=("Arial", 10, "bold"))
        title_label.place(x=1268, y=740)  # Ajustar posición para que quede como título
        
        title_label = tk.Label(self.root, text="(Seleccione el nivel deseado)", bg="#d9d9d9", fg="#094293", font=("Arial", 10, "bold"))
        title_label.place(x=1267, y=760)  # Ajustar posición para que quede como título
    
        self.filter_data_panel()
        
        title_label = tk.Label(self.root, text="SEGÚN NIVEL DE SUPERPOSICIÓN", bg="#d9d9d9", fg="#094293", font=("Arial", 10, "bold"))
        title_label.place(x=1262, y=850)  # Ajustar posición para que quede como título
        
        title_label = tk.Label(self.root, text="(Ingrese un número > 1 < o = a 32)", bg="#d9d9d9", fg="#094293", font=("Arial", 10, "bold"))
        title_label.place(x=1262, y=870)  # Ajustar posición para que quede como título
        
        
        self.mc_entry = tk.Entry(self.root)
        self.mc_entry.place(x=1300, y=900, width=45)
        tk.Button(self.root, text="OK", command=self.ok_action).place(x=1355, y=900, width=45, height=22)
        tk.Button(self.root, text="Cancel", command=self.cancel_action).place(x=1410, y=900, width=45, height=22)
        
    def prevent_category_selection(self, event):
        """Evita que las categorías (no seleccionables) sean seleccionadas."""
        selected_value = self.factor_menu.get()
        categories = ["Físicos", "Sociales", "Simbólicos", "Compuestos"]
        if selected_value.strip() in categories:
            messagebox.showinfo("Categoría no seleccionable", f"'{selected_value.strip()}' no se puede seleccionar.")
            self.factor_menu.set("Seleccione un factor")
    
    
    def create_canvas(self):
        # Canvas con Scrollbar
        self.canvas_frame = tk.Frame(self.root, bg="white", bd=2, relief="groove")
        self.canvas_frame.place(x=330, y=80, width=900, height=900)
        
        self.canvas = tk.Canvas(self.canvas_frame, bg="white") #ESTO PONERLO ARRIBA PARA QUE HACER SCROLL DE 900x900 pero aparece de 800x700
        #self.h_scroll = tk.Scrollbar(canvas_frame, orient="horizontal", command=self.canvas.xview)
        #self.v_scroll = tk.Scrollbar(canvas_frame, orient="vertical", command=self.canvas.yview)
        
        #self.canvas.configure(xscrollcommand=self.h_scroll.set, yscrollcommand=self.v_scroll.set)
        
        #self.h_scroll.pack(side="bottom", fill="x")
        #self.v_scroll.pack(side="right", fill="y")
        self.canvas.pack(expand=True, fill="both")
        
    
    def create_factor_modification_panel(self):
        # Panel inferior
        panel = tk.LabelFrame(self.root, bg="#d9d9d9")  # Sin texto en el LabelFrame
        panel.place(x=20, y=450, width=280, height=530)
        
        # Agregar un Label encima con el texto del título y color personalizado
        title_label = tk.Label(self.root, text="PANEL DE MODIFICACIÓN DE VALORES", bg="#d9d9d9", fg="#094293", font=("Arial", 10, "bold"))
        title_label.place(x=30, y=440)  # Ajustar posición para que quede como título
        
        tk.Label(panel, text="MC:", bg="#d9d9d9").place(x=10, y=30)
        self.mc_entry = tk.Entry(panel)
        self.mc_entry.place(x=40, y=30, width=50)
        tk.Button(panel, text="OK", command=self.ok_action).place(x=100, y=30, width=40)
        tk.Button(panel, text="Cancel", command=self.ok_action).place(x=150, y=30, width=45)
        
        tk.Label(panel, text="DI:", bg="#d9d9d9").place(x=10, y=60)
        self.di_entry = tk.Entry(panel)
        self.di_entry.place(x=40, y=60, width=50)
        tk.Button(panel, text="OK", command=self.ok_action).place(x=100, y=60, width=40)
        tk.Button(panel, text="Cancel", command=self.ok_action).place(x=150, y=60, width=45)
        
        tk.Label(panel, text="OR:", bg="#d9d9d9").place(x=10, y=90)
        self.di_entry = tk.Entry(panel)
        self.di_entry.place(x=40, y=90, width=50)
        tk.Button(panel, text="OK", command=self.ok_action).place(x=100, y=90, width=40)
        tk.Button(panel, text="Cancel", command=self.ok_action).place(x=150, y=90, width=45)
        
        tk.Label(panel, text="EAm:", bg="#d9d9d9").place(x=10, y=120)
        self.mc_entry = tk.Entry(panel)
        self.mc_entry.place(x=40, y=120, width=50)
        tk.Button(panel, text="OK", command=self.ok_action).place(x=100, y=120, width=40)
        tk.Button(panel, text="Cancel", command=self.ok_action).place(x=150, y=120, width=45)
        
        tk.Label(panel, text="CA:", bg="#d9d9d9").place(x=10, y=150)
        self.mc_entry = tk.Entry(panel)
        self.mc_entry.place(x=40, y=150, width=50)
        tk.Button(panel, text="OK", command=self.ok_action).place(x=100, y=150, width=40)
        tk.Button(panel, text="Cancel", command=self.ok_action).place(x=150, y=150, width=45)
        
        tk.Label(panel, text="EN:", bg="#d9d9d9").place(x=10, y=180)
        self.mc_entry = tk.Entry(panel)
        self.mc_entry.place(x=40, y=180, width=50)
        tk.Button(panel, text="OK", command=self.ok_action).place(x=100, y=180, width=40)
        tk.Button(panel, text="Cancel", command=self.ok_action).place(x=150, y=180, width=45)
        
        tk.Label(panel, text="VINCULO", bg="#d9d9d9").place(x=100, y=220)
        tk.Label(panel, text="Contacto", bg="#d9d9d9").place(x=10, y=250)
        self.mc_entry = tk.Entry(panel)
        self.mc_entry.place(x=80, y=250, width=40)
        tk.Button(panel, text="OK", command=self.ok_action).place(x=130, y=250, width=40, height=22)
        tk.Label(panel, text="Abierto", bg="#d9d9d9").place(x=10, y=310)
        self.mc_entry = tk.Entry(panel)
        self.mc_entry.place(x=80, y=310, width=40)
        tk.Button(panel, text="OK", command=self.ok_action).place(x=130, y=310, width=40, height=22)
        
        tk.Label(panel, text="Inclusion", bg="#d9d9d9").place(x=10, y=280)
        self.mc_entry = tk.Entry(panel)
        self.mc_entry.place(x=80, y=280, width=40)
        tk.Button(panel, text="OK", command=self.ok_action).place(x=130, y=280, width=40, height=22)
        tk.Label(panel, text="Cerrado", bg="#d9d9d9").place(x=10, y=340)
        self.mc_entry = tk.Entry(panel)
        self.mc_entry.place(x=80, y=340, width=40)
        tk.Button(panel, text="OK", command=self.ok_action).place(x=130, y=340, width=40, height=22)
        
        tk.Label(panel, text="Nro. Factor \na vincular", bg="#d9d9d9").place(x=10, y=370)
        self.mc_entry = tk.Entry(panel)
        self.mc_entry.place(x=80, y=375, width=40)
        tk.Button(panel, text="OK", command=self.ok_action).place(x=130, y=375, width=40, height=22)
        
        tk.Label(panel, text="Coef. Crecim.", bg="#d9d9d9").place(x=10, y=420)
        self.mc_entry = tk.Entry(panel)
        self.mc_entry.place(x=90, y=420, width=40)
        tk.Button(panel, text="OK", command=self.ok_action).place(x=140, y=420, width=40, height=22)
        tk.Button(panel, text="Cancel", command=self.cancel_action).place(x=190, y=420, width=45, height=22)
        
        tk.Label(panel, text="Coef. Manten.", bg="#d9d9d9").place(x=10, y=450)
        self.mc_entry = tk.Entry(panel)
        self.mc_entry.place(x=90, y=450, width=40)
        tk.Button(panel, text="OK", command=self.ok_action).place(x=140, y=450, width=40, height=22)
        tk.Button(panel, text="Cancel", command=self.cancel_action).place(x=190, y=450, width=45, height=22)
        
        tk.Label(panel, text="Borde", bg="#d9d9d9").place(x=10, y=480)
        self.mc_entry = tk.Entry(panel)
        self.mc_entry.place(x=90, y=480, width=40)
        tk.Button(panel, text="OK", command=self.ok_action).place(x=140, y=480, width=40, height=22)
        tk.Button(panel, text="Cancel", command=self.cancel_action).place(x=190, y=480, width=45, height=22)
        
    
    def ok_action(self):
        messagebox.showinfo("Acción", "Botón OK presionado")
    

    def cancel_action(self):
        messagebox.showinfo("Acción", "Botón Cancel presionado")
    
    
    def delete_action(self):
        self.canvas.delete("all")
        self.file_path = None
        messagebox.showinfo("Eliminar", "Se eliminaron todos los elementos del lienzo")
        
        
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////   CARGA DEL PROYECTO Y CHEQUEO DE INTERSECCIONES   //////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////         
    def load_project(self):
        vf.ShapeApp.load_project(self)
        self.check_intersections(self.canvas)
        
    def check_intersections(self, camvas):
        vf.ShapeApp.check_intersections(self, camvas)
        
    def store_intersection(self, intersection, shape_indices, avg_shapes, canvas):
        vf.ShapeApp.store_intersection(self, intersection, shape_indices, avg_shapes, canvas)
        
    def draw_intersection(self, intersection, avg_shapes, canvas):
        vf.ShapeApp.draw_intersection(self, intersection, avg_shapes, canvas)
        
        
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////
#///////////////////////////////////////////////////////   BORDES DE COLOR   /////////////////////////////////////////////////////////////////////////
#/////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////////        
    
    def apply_border_color_to_selected_segments(self):
        vf.ShapeApp.apply_border_color_to_selected_segments(self)
        
    def change_border_color(self, color):
        vf.ShapeApp.change_border_color(self, color)
    
    def load_image(self, canvas, canvas_frame, file_path):
        vf.ShapeApp.load_image(self, canvas, canvas_frame, file_path)
        
    def change_image(self, canvas, canvas_frame, file_path):
        vf.ShapeApp.change_image(self, canvas, canvas_frame, file_path)
        
    def delete_all_canvas(self):
        vf.ShapeApp.delete_all_canvas(self)
        
    def recargar_lienzo(self, canvas):
        vf.ShapeApp.recargar_lienzo(self, canvas)
        
    def redraw_shapes(self, canvas):
        vf.ShapeApp.redraw_shapes(self, canvas)


        
        
    def set_window_logo(self, logo_path):
        try:
            if logo_path.endswith(".ico"):
                self.root.iconbitmap(logo_path)  # Para archivos .ico
            else:
                # Para otros formatos como .jpg o .png
                logo_image = Image.open(logo_path)
                logo_photo = ImageTk.PhotoImage(logo_image)
                self.tk.call('wm', 'iconphoto', self._w, logo_photo)
        except Exception as e:
            messagebox.showerror("Error al cargar el logo", f"No se pudo cargar el logo: {e}")



    def create_bar_chart(self, panel):
        """Create a bar chart for the right panel."""
        data = {'MC': 7, 'DI': 6, 'OR': 3, 'CA': 5, 'EN': 4}
        colors = ['#ff5959', '#ffcc33', '#66cc33', '#3399ff', '#9933ff']
        fig, ax = plt.subplots(figsize=(3, 3), dpi=80)
        ax.bar(data.keys(), data.values(), color=colors)
        ax.axhline(y=4, color='gray', linestyle='--', label='Nivel de equilibrio')
        ax.set_title('NIA: 4.2')
        canvas = FigureCanvasTkAgg(fig, master=panel)
        canvas.draw()
        canvas.get_tk_widget().pack(fill=tk.BOTH, expand=False)
    


    def factor_combination_panel(self):
        # Panel de combinación de factores
        label = tk.Label(self.panel_right, text="PANEL DE COMBINACION DE FACTORES\n(Selecciona mas de un factor)", bg="lightgray")
        label.pack(pady=10)

        # Crear una cuadrícula de 32 botones
        button_frame = tk.Frame(self.panel_right, bg="lightgray")
        button_frame.pack(pady=10)

        button_count = 0
        #32 botones
        for i in range(7):  # 7 filas
            for j in range(5):  # 5 columnas
                if(button_count<32):
                    button = tk.Button(
                        button_frame, 
                        text=f"{i * 5 + j + 1}", 
                        width=3, 
                        height=1
                    )
                    button.grid(row=i, column=j, padx=5, pady=3)
                    button_count += 1
                
    def filter_data_panel(self):
        # Panel de combinación de factores
        label = tk.Label(self.panel_right, text="", bg="lightgray")
        label.pack(pady=25)

        # Crear una cuadrícula de 7 botones
        button_frame = tk.Frame(self.panel_right, bg="lightgray")
        button_frame.pack(pady=10)

        button_count = 0
        #32 botones
        for i in range(2):  # 2 filas
            for j in range(5):  # 5 columnas
                if(button_count<7):
                    button = tk.Button(
                        button_frame, 
                        text=f"{i * 5 + j + 1}", 
                        width=3, 
                        height=1
                    )
                    button.grid(row=i, column=j, padx=5, pady=3)
                    button_count += 1

if __name__ == "__main__":
    root = tk.Tk()
    app = CustomInterface(root)
    root.mainloop()
