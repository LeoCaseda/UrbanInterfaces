import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from Validacion import Validacion

class LoadApp:
    def __init__(self, root, on_save_callback):
        self.root = root
        self.root.title("Ingreso de datos de interface")
        self.root.geometry("400x400")  # Tamaño predefinido de la ventana
        
        self.on_save_callback = on_save_callback
        
        # Evitar que la ventana se pueda maximizar
        root.resizable(False, False)
        self.propiedades = {}

        # Crear un marco para centrar el formulario
        self.form_frame = tk.Frame(self.root)
        self.form_frame.place(relx=0.5, rely=0.5, anchor=tk.CENTER)  # Centrar el formulario
        
        # Deshabilitar el botón de cerrar
        self.root.protocol("WM_DELETE_WINDOW", self.deshabilitar_cerrar)

        # Crear el formulario
        self.crear_formulario()


    def deshabilitar_cerrar(self):
        """Función para deshabilitar el botón de cerrar."""
        messagebox.showinfo("Información", "No puedes cerrar esta ventana hasta guardar el factor.")

    def crear_formulario(self):
        for i in range(11):
            self.form_frame.grid_rowconfigure(i, weight=1)
        for i in range(2):
            self.form_frame.grid_columnconfigure(i, weight=1)

        # Menú desplegable para el tipo de factor
        tk.Label(self.form_frame, text="Tipo de factor: ").grid(row=0, column=0, sticky="w", padx=5)
        self.tipo_factor_var = tk.StringVar(self.form_frame)
        self.tipo_factor_var.set("Fisico")  # Valor por defecto
        tipo_factor_options = ["Fisico", "Simbolico", "Cultural"]
        self.tipo_factor_menu = tk.OptionMenu(self.form_frame, self.tipo_factor_var, *tipo_factor_options)
        self.tipo_factor_menu.grid(row=0, column=1, sticky="ew", padx=5)

        # Menú desplegable para los componentes del factor
        tk.Label(self.form_frame, text="Componente del Factor:").grid(row=1, column=0, sticky="w", padx=5)
        self.componente_var = tk.StringVar(self.form_frame)
        self.componente_var.set("Componente 1")  # Valor por defecto
        componente_options = [f"Componente {i}" for i in range(1, 11)]
        self.componente_menu = tk.OptionMenu(self.form_frame, self.componente_var, *componente_options)
        self.componente_menu.grid(row=1, column=1, sticky="ew", padx=5)

        # Otros campos del formulario
        tk.Label(self.form_frame, text="Nombre del Factor:").grid(row=2, column=0, sticky="w", padx=5)
        self.factor_name_entry = tk.Entry(self.form_frame)
        self.factor_name_entry.grid(row=2, column=1, sticky="ew", padx=5)

        tk.Label(self.form_frame, text="Diversidad:").grid(row=3, column=0, sticky="w", padx=5)
        self.diversity_entry = tk.Entry(self.form_frame)
        self.diversity_entry.grid(row=3, column=1, sticky="ew", padx=5)

        tk.Label(self.form_frame, text="Masa Crítica:").grid(row=4, column=0, sticky="w", padx=5)
        self.masa_critica_entry = tk.Entry(self.form_frame)
        self.masa_critica_entry.grid(row=4, column=1, sticky="ew", padx=5)

        tk.Label(self.form_frame, text="Orden:").grid(row=5, column=0, sticky="w", padx=5)
        self.orden_entry = tk.Entry(self.form_frame)
        self.orden_entry.grid(row=5, column=1, sticky="ew", padx=5)

        tk.Label(self.form_frame, text="Calidad:").grid(row=6, column=0, sticky="w", padx=5)
        self.calidad_entry = tk.Entry(self.form_frame)
        self.calidad_entry.grid(row=6, column=1, sticky="ew", padx=5)

        tk.Label(self.form_frame, text="Coeficiente de Crecimiento:").grid(row=7, column=0, sticky="w", padx=5)
        self.coef_crecimiento_entry = tk.Entry(self.form_frame)
        self.coef_crecimiento_entry.grid(row=7, column=1, sticky="ew", padx=5)

        tk.Label(self.form_frame, text="Coeficiente de Mantenimiento:").grid(row=8, column=0, sticky="w", padx=5)
        self.coef_mantenimiento_entry = tk.Entry(self.form_frame)
        self.coef_mantenimiento_entry.grid(row=8, column=1, sticky="ew", padx=5)

        # Menú desplegable para los roles del factor
        tk.Label(self.form_frame, text="Tipo de Rol: ").grid(row=9, column=0, sticky="w", padx=5)
        self.tipo_rol_var = tk.StringVar(self.form_frame)
        self.tipo_rol_var.set("Gestor")  # Valor por defecto
        tipo_rol_options = ["Gestor", "Transmisor", "Productor"]
        self.tipo_rol_menu = tk.OptionMenu(self.form_frame, self.tipo_rol_var, *tipo_rol_options)
        self.tipo_rol_menu.grid(row=9, column=1, sticky="ew", padx=5)

        # Permeabilidad
        tk.Label(self.form_frame, text="Tipo de Permeabilidad: ").grid(row=10, column=0, sticky="w", padx=5)
        self.tipo_permeabilidad_var = tk.StringVar(self.form_frame)
        self.tipo_permeabilidad_var.set("Cerrado")  # Valor por defecto
        tipo_permeabilidad_options = ["Cerrado", "Abierto"]
        self.tipo_permeabilidad_menu = tk.OptionMenu(self.form_frame, self.tipo_permeabilidad_var, *tipo_permeabilidad_options)
        self.tipo_permeabilidad_menu.grid(row=10, column=1, sticky="ew", padx=5)

        tk.Button(self.form_frame, text="Guardar Factor", command=self.guardar_factor).grid(row=11, columnspan=2, pady=10)


    def guardar_factor(self):
        # Aquí puedes implementar la lógica para guardar los datos del formulario
        try:
            tipo_factor = self.tipo_factor_var.get()
            componente = self.componente_var.get()
            nombre_factor = self.factor_name_entry.get()
            diversidad = self.diversity_entry.get()
            masa_critica = self.masa_critica_entry.get()
            orden = self.orden_entry.get()
            calidad = self.calidad_entry.get()
            coef_crecimiento = self.coef_crecimiento_entry.get()
            coef_mantenimiento = self.coef_mantenimiento_entry.get()
            tipo_rol = self.tipo_rol_var.get()
            tipo_permeabilidad = self.tipo_permeabilidad_var.get()

            # Crear instancia de la clase Validacion
            validacion = Validacion()

            # Validar los campos utilizando la clase Validacion
            if validacion.validar_campos(nombre_factor, diversidad, masa_critica, orden, calidad, coef_crecimiento, coef_mantenimiento):
                # Convertir los valores a los tipos correctos si la validación fue exitosa
                nombre_factor = str(nombre_factor)
                diversidad = float(diversidad)
                masa_critica = float(masa_critica)
                orden = float(orden)
                calidad = float(calidad)
                coef_crecimiento = float(coef_crecimiento)
                coef_mantenimiento = float(coef_mantenimiento)

                # Guardar todos los datos del formulario en un diccionario de propiedades (luego de ser validados por la clase Validación)
                propiedades = {
                    "tipo_factor":tipo_factor,
                    "componente":componente,
                    "nombre_factor":nombre_factor,
                    "diversidad":diversidad,
                    "masa_critica":masa_critica,
                    "orden":orden,
                    "calidad":calidad,
                    "coef_crecimiento":coef_crecimiento,
                    "coef_mantenimiento":coef_mantenimiento,
                    "tipo_permeabilidad":tipo_permeabilidad,
                    "tipo_rol":tipo_rol
                }

                # Mostrar mensaje de éxito
                messagebox.showinfo("Éxito", "Factor guardado exitosamente.")
                self.root.destroy()
                
                # Notificar al callback
                if self.on_save_callback:
                    self.on_save_callback(propiedades)

        except ValueError as e:
            print(f"Error de validación: {e}")
            messagebox.showerror("Error", str(e))
            return None

        


if __name__ == "__main__":
    root = tk.Tk()
    app = LoadApp(root)
    root.mainloop()
