class Validacion:

    def validar_campos(
        self,
        nombre_factor,
        diversidad,
        masa_critica,
        orden,
        entropia,
        calidad,
        coef_crecimiento,
        coef_mantenimiento,
    ):
        """
        Valida los campos principales del factor según la especificación
        técnica y matemática del motor v1.1.

        - Propiedades: 1.0 .. 7.0
        - Coeficientes: 0.0 .. 2.0, con 1.0 como valor neutro
        """

        if not nombre_factor.strip():
            return "El nombre del factor no puede estar vacío."

        campos = {
            "Diversidad": diversidad,
            "Masa crítica": masa_critica,
            "Orden": orden,
            "Entropía": entropia,
            "Calidad": calidad,
            "Coeficiente de crecimiento": coef_crecimiento,
            "Coeficiente de mantenimiento": coef_mantenimiento,
        }

        for label, raw in campos.items():
            if not str(raw).strip():
                return f"{label} no puede estar vacío."

        try:
            prop_values = {
                "Diversidad": float(diversidad),
                "Masa crítica": float(masa_critica),
                "Orden": float(orden),
                "Entropía": float(entropia),
                "Calidad": float(calidad),
            }
            coef_values = {
                "Coeficiente de crecimiento": float(coef_crecimiento),
                "Coeficiente de mantenimiento": float(coef_mantenimiento),
            }
        except (TypeError, ValueError):
            return "Todos los valores numéricos deben ser válidos."

        for label, value in prop_values.items():
            if not 1.0 <= value <= 7.0:
                return f"{label} debe estar entre 1.0 y 7.0."

        for label, value in coef_values.items():
            if not 0.0 <= value <= 2.0:
                return f"{label} debe estar entre 0.0 y 2.0."

        return True
