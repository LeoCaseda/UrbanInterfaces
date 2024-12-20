import tkinter as tk
from tkinter import ttk, Canvas, filedialog
from tkinter.messagebox import showinfo
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import random

def import_image(canvas):
    """Import and display an image on the canvas."""
    file_path = filedialog.askopenfilename()
    if file_path:
        img = tk.PhotoImage(file=file_path)
        canvas.image = img  # Keep a reference to avoid garbage collection
        canvas.create_image(0, 0, anchor='nw', image=img)

def create_bar_chart(panel):
    """Create a bar chart for the right panel."""
    data = {'MC': 7, 'DI': 6, 'OR': 3, 'CA': 5, 'EN': 4}
    colors = ['#ff5959', '#ffcc33', '#66cc33', '#3399ff', '#9933ff']
    fig, ax = plt.subplots(figsize=(3, 3), dpi=80)
    ax.bar(data.keys(), data.values(), color=colors)
    ax.axhline(y=4, color='gray', linestyle='--', label='Nivel de equilibrio')
    ax.set_title('NIVEL INTELIGENCIA AMBIENTAL\nNIA: 4.2')
    canvas = FigureCanvasTkAgg(fig, master=panel)
    canvas.draw()
    canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

def create_combination_buttons(panel):
    """Create a grid of 32 combination buttons."""
    for i in range(32):
        button = ttk.Button(panel, text=f'{i+1}', width=3)
        row, col = divmod(i, 8)
        button.grid(row=row, column=col, padx=2, pady=2)

def create_main_window():
    root = tk.Tk()
    root.title("Interfaz Completa")
    root.geometry("1200x700")
    
    # Top Menu Panels
    top_frame = tk.Frame(root)
    top_frame.pack(fill=tk.X, padx=5, pady=5)
    
    ttk.Label(top_frame, text="Archivo").grid(row=0, column=0)
    archivo_combo = ttk.Combobox(top_frame, values=["Opcion 1", "Opcion 2"])
    archivo_combo.grid(row=1, column=0)
    
    ttk.Label(top_frame, text="Seleccione un barrio").grid(row=0, column=1)
    barrio_combo = ttk.Combobox(top_frame)
    barrio_combo.grid(row=1, column=1)

    ttk.Label(top_frame, text="Seleccione un factor\npara ver sus interfaces").grid(row=0, column=2)
    factor_combo = ttk.Combobox(top_frame)
    factor_combo.grid(row=1, column=2)
    
    # Time Selection (T0-T10)
    time_frame = tk.Frame(root)
    time_frame.pack(fill=tk.X)
    ttk.Label(time_frame, text="COMPORTAMIENTO DE LAS INTERFASES EN EL TIEMPO").pack()
    
    time_buttons = [f'T{i}' for i in range(11)]
    for t in time_buttons:
        ttk.Button(time_frame, text=t, width=5).pack(side=tk.LEFT, padx=2)

    # Main Content Frame
    content_frame = tk.Frame(root)
    content_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

    # Left Panel
    left_frame = tk.Frame(content_frame)
    left_frame.pack(side=tk.LEFT, fill=tk.Y)
    
    tk.Button(left_frame, text="Delete", fg="red").pack(pady=5)

    # Canvas (White space in the middle)
    canvas_frame = tk.Frame(content_frame)
    canvas_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    canvas = Canvas(canvas_frame, bg="white")
    canvas.pack(fill=tk.BOTH, expand=True)

    ttk.Button(left_frame, text="Importar Imagen", command=lambda: import_image(canvas)).pack(pady=5)

    # Right Panel
    right_frame = tk.Frame(content_frame)
    right_frame.pack(side=tk.RIGHT, fill=tk.Y)

    create_bar_chart(right_frame)

    # Bottom Panels
    bottom_frame = tk.Frame(root)
    bottom_frame.pack(fill=tk.X, padx=5, pady=5)
    
    # Panel de Modificación de Valores
    tk.Label(bottom_frame, text="PANEL DE MODIFICACION DE VALORES").grid(row=0, column=0, columnspan=8)
    labels = ["MC", "DI", "OR", "EAm", "CA", "EN"]
    for i, label in enumerate(labels):
        tk.Label(bottom_frame, text=label).grid(row=1, column=i*2)
        ttk.Entry(bottom_frame, width=5).grid(row=1, column=i*2+1)
        ttk.Button(bottom_frame, text="OK").grid(row=2, column=i*2)
        ttk.Button(bottom_frame, text="Cancel").grid(row=2, column=i*2+1)
    
    # Panel de Combinación de Factores
    combination_frame = tk.LabelFrame(root, text="PANEL DE COMBINACION DE FACTORES")
    combination_frame.pack(side=tk.LEFT, padx=5, pady=5)
    create_combination_buttons(combination_frame)

    # Panel de Filtro de Datos
    filter_frame = tk.LabelFrame(root, text="PANEL DE FILTRO DE DATOS")
    filter_frame.pack(side=tk.RIGHT, padx=5, pady=5)

    tk.Label(filter_frame, text="SEGÚN NIVEL INTELIGENCIA").pack()
    intelligence_levels = [str(i+1) for i in range(7)]
    for level in intelligence_levels:
        ttk.Button(filter_frame, text=level, width=3).pack(side=tk.LEFT, padx=2)

    tk.Label(filter_frame, text="SEGÚN NIVEL DE SUPERPOSICIÓN").pack(pady=5)
    ttk.Entry(filter_frame, width=10).pack()

    root.mainloop()
    


if __name__ == "__main__":
    create_main_window()
