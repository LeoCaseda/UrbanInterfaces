# REG-02 - Requisitos internos obligatorios (Plan de Pruebas 6.1)

**Prioridad:** P1. **Riesgo:** R04. **Actividad:** 6.2.

**Procedimiento del plan:** Dejar al menos una relación interna sin condición; intentar habilitar simulación; completar y reintentar.
**Aprobación:** Se informa el requisito pendiente, no se permite simular con configuración inconsistente y se habilita al completar.

## Preparación segura

Desde la raíz del repositorio, con el kit extraído respetando la estructura:

```powershell
python tests/validacion_reglas/preparar_reg_02.py
```

El script requiere `projects/REG-01_01_configurado_2_factores.json` (caso REG-01 aprobado), pero **no lo modifica**. Crea dos archivos nuevos:

- `projects/REG-02_00_trabajo.json`: copia editable que se completará desde la interfaz.
- `projects/REG-02_01_pendiente.json`: evidencia congelada del proyecto incompleto.

No sobrescribe archivos existentes. Si los nombres ya existen, haga copia y retire o renombre las ejecuciones antiguas antes de volver a preparar.

El escenario conserva los 2 factores de componentes distintos y la única interfase de 12.000 u². Se deja vacía únicamente la regla interna `1 - TRAZADO|1 - TRAZADO`, celda fila **Masa Crítica** / columna **Orden**. Las otras tres matrices contienen condiciones configuradas en REG-01.

## Fase A: intento de simular sin regla interna

1. Ejecute `python main.py`.
2. En Inicio > Abrir proyecto existente, elija `projects/REG-02_00_trabajo.json`.
3. Observe el mensaje de apertura y el resumen de Inicio. Debería informar **una relación requerida pendiente** (`1 - TRAZADO|1 - TRAZADO`).
4. Verifique **Simular Proyecto deshabilitado**, con candado/tooltip indicando reglas faltantes. Por ser botón deshabilitado, no se espera que al hacer clic se abra un diálogo ni el simulador.
5. Capture la pantalla de Inicio, incluyendo el resumen y el botón deshabilitado. No modifique la evidencia `REG-02_01_pendiente.json`.
6. Ingrese en Cargar / Configurar Reglas y observe la matriz `1 - TRAZADO` COMBINADO CON `1 - TRAZADO` sin condición en **Masa Crítica × Orden**. Capture la matriz pendiente.

**Nota conceptual:** una regla interna es obligatoria para ese componente, pero **no exige superponer dos factores del mismo componente**.

## Fase B: completar la condición faltante

1. En la matriz `1 - TRAZADO | 1 - TRAZADO`, celda fila **Masa Crítica** / columna **Orden**, presione `Ag.`.
2. Configure la condición **`> si Orden <`**, intensidad **60 %**, probabilidad **75 %**. No cambie otras reglas.
3. Guarde las reglas mediante **Opciones > Guardar**. Cierre el editor de reglas y vuelva a Inicio.
4. Verifique que **Simular Proyecto se habilitó** y que desapareció el mensaje de reglas pendientes. Capture la pantalla.
5. Haga clic en **Simular Proyecto** y compruebe que se abre el módulo; **no es necesario ejecutar iteraciones**. Capture la ventana y vuelva a Inicio.
6. Cierre la aplicación. Cree la evidencia final:

```powershell
Copy-Item '.\projects\REG-02_00_trabajo.json' '.\projects\REG-02_02_completo.json'
```

Para reforzar la persistencia, se puede reiniciar la aplicación y comprobar que el botón sigue habilitado al volver a abrir `REG-02_02_completo.json`.

## Validación automatizada

```powershell
python tests/validacion_reglas/validar_reg_02.py
```

El script compara la referencia REG-01, la evidencia incompleta y la completa, verificando que la única modificación sea la regla interna de Trazado, que las otras tres permanecen completas, que geometrías y factores no cambiaron y que el proyecto final coincide con REG-01.

**Importante:** el script no puede certificar el estado de los botones ni la apertura real del simulador. Por eso un éxito de datos se informa como `APROBADO_DATOS_PENDIENTE_VERIFICACION_GUI`. El cierre integral requiere las capturas y el cotejo manual de las fases A y B.

## Si hay un fallo

Conserve la consola y `tests/validacion_reglas/resultados/REG-02_resultado.json`; adjunte capturas del botón de Inicio antes y después. Si las reglas están completas pero el simulador no se habilita, se registra una incidencia funcional, sin corregir automáticamente el resultado ni manipular el JSON del validador.
