class Validacion:
    
    def validar_campos(self, nombre_factor, diversidad, masa_critica, orden, entropia, calidad, coef_crecimiento, coef_mantenimiento):
        """
        Valida que todos los campos del formulario.
        Retorna True si es válido, o un string con el mensaje de error si no lo es.
        """
        
        # Verificación de campos vacíos
        if not nombre_factor.strip():
            return "El nombre del factor no puede estar vacío."
        if not diversidad.strip():
            return "La diversidad no puede estar vacía."
        if not masa_critica.strip():
            return "La masa crítica no puede estar vacía."
        if not orden.strip():
            return "El orden no puede estar vacío."
        if not entropia.strip():
            return "La entropía no puede estar vacía."
        if not calidad.strip():
            return "La calidad no puede estar vacía."
        if not coef_crecimiento.strip():
            return "El coeficiente de crecimiento no puede estar vacío."
        if not coef_mantenimiento.strip():
            return "El coeficiente de mantenimiento no puede estar vacío."

        # Verificación de que los valores numéricos sean válidos
        try:
            float(diversidad)
            float(masa_critica)
            float(orden)
            float(entropia)
            float(calidad)
            float(coef_crecimiento)
            float(coef_mantenimiento)
        except ValueError:
            return "Todos los valores numéricos (diversidad, orden, etc.) deben ser válidos."

        # NOTA: Quité la validación .isalpha() porque "Equipamiento barrial" 
        # (tu ejemplo) fallaría. La validación de "no vacío" es la más importante.

        return True # Si todo está bien, retorna True