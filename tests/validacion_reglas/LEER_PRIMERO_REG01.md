# REG-01 — Creación, guardado y recuperación de reglas

**Plan de pruebas 6.1, prioridad P0, actividad 6.2.** Se evalúa que se creen y persistan reglas internas y dos externas **dirigidas** con operadores, condiciones, conectores, intensidad y probabilidad. Esta prueba **no ejecuta simulación**: las restricciones para habilitarla corresponden a REG-02.

## Contenido del kit

- `tests/fixtures/REG-01_base_4_factores.json`: escenario controlado sin plano ni reglas, cuatro rectángulos, dos componentes.
- `tests/validacion_reglas/preparar_reg_01.py`: crea una copia de trabajo sin sobrescribir una existente.
- `tests/validacion_reglas/validar_reg_01.py`: verifica la estructura de las reglas en los JSON **realmente guardados** por la aplicación; no rellena ni corrige datos.

**El kit no reemplaza código de producción.** Descomprimí en la raíz del repositorio `nuevaversion-proyecto` conservando las carpetas.

## Geometría del fixture

- Componentes: `1 - TRAZADO` (factores 1 y 2) y `2 - PARCELARIO` (factores 3 y 4).
- Pares con superposición positiva: 1–2 (2500 u²), 2–3 (2800 u²), 3–4 (2250 u²).
- Relaciones requeridas: `TRAZADO|TRAZADO`, `PARCELARIO|PARCELARIO`, `TRAZADO|PARCELARIO` y `PARCELARIO|TRAZADO`. Estas últimas **son dos direcciones diferentes** de una misma interacción geométrica, no una relación simétrica única.
- Lienzo de 800 × 800. No requiere imagen externa.

## Preparación

Desde PowerShell, ubicado en la raíz del proyecto:

```powershell
python tests/validacion_reglas/preparar_reg_01.py
python main.py
```

En Inicio, elegí **Abrir proyecto existente** y seleccioná `projects/REG-01_trabajo.json`. Al estar validado el proyecto con factores y alcance conocido, debería quedar disponible **Cargar / Configurar Reglas**. Si no se habilita, no alteres el JSON: informá el estado de la pantalla.

## Configuración EXACTA en el editor de reglas

Seleccioná en los dos desplegables superiores los componentes de cada relación y editá una celda de la matriz de cinco propiedades. Cada condición se define con dos operadores y una propiedad intermedia: `[primer operador] si [propiedad] [segundo operador]`. Agregá filas con **Ag.**, sin condiciones adicionales en las demás celdas.

### R1. Relación interna `1 - TRAZADO` → `1 - TRAZADO`

- Celda: fila **Masa Critica**, columna **Orden**.
- Una sola condición: `> si Orden <`.
- Intensidad **60 %**, probabilidad **75 %**.

### R2. Relación interna `2 - PARCELARIO` → `2 - PARCELARIO`

- Celda: fila **Calidad**, columna **Diversidad**.
- Una sola condición: `< si Masa Critica =`.
- Intensidad **80 %**, probabilidad **50 %**.

### R3. Relación externa dirigida `1 - TRAZADO` → `2 - PARCELARIO`

- Celda: fila **Orden**, columna **Calidad**.
- Primera condición: `> si Masa Critica <`.
- Agregar una **segunda** condición con conector **AND**.
- Segunda condición: `> si Diversidad =`.
- Intensidad **40 %**, probabilidad **75 %**.

### R4. Relación externa dirigida `2 - PARCELARIO` → `1 - TRAZADO`

- Celda: fila **Diversidad**, columna **entropia**.
- Una sola condición: `< si Calidad >`.
- Intensidad **20 %**, probabilidad **25 %**.

**Importante:** al cambiar los desplegables de componentes, la matriz debe conservar lo previamente escrito. Las direcciones A→B y B→A deben conservar valores diferentes. La segunda condición AND de R3 debe aparecer al volver a seleccionar esa relación.

## Guardado inicial

1. Capturá la vista de cada una de las cuatro relaciones configuradas (R1 a R4).
2. Usá **Guardar** desde el editor de reglas y cerralo volviendo a Inicio. El snapshot debe persistirse dentro del JSON del proyecto activo, no solo en un archivo independiente de reglas.
3. Cerrá completamente la aplicación (terminá `python main.py`).
4. En PowerShell guardá la evidencia del primer resultado:

```powershell
Copy-Item ".\projects\REG-01_trabajo.json" ".\projects\REG-01_01_configurado.json"
```

Podés mirar el contenido con un editor de texto: `rules` debe contener `reglas` con las cuatro combinaciones y sus matrices, además de `factores` y `metadata_categorias`.

## Recuperación tras reiniciar la aplicación

1. Volvé a iniciar `python main.py`, abrí **el mismo** `projects/REG-01_trabajo.json` desde Inicio.
2. Entrá a **Cargar / Configurar Reglas**. Verificá visualmente las cuatro relaciones, operadores, las dos condiciones de R3 con AND, intensidades y probabilidades. Capturá las pantallas. **No reingreses valores**: solo comprobá lo recuperado.
3. Volvé a guardar desde el editor de reglas sin editar las condiciones; regresá a Inicio y cerrá por completo la aplicación.
4. Guardá una segunda copia:

```powershell
Copy-Item ".\projects\REG-01_trabajo.json" ".\projects\REG-01_02_reabierto.json"
```

## Validador

```powershell
python tests/validacion_reglas/validar_reg_01.py
```

El resultado queda en `tests/validacion_reglas/resultados/REG-01_resultado.json`.

**Aprobación de datos:** cuatro relaciones requeridas y cuatro celdas esperadas con operadores, condiciones, conector AND, intensidad/probabilidad exactos; mismos factores/geometría/lienzo y mismo snapshot `rules` antes y después del reinicio.

**Aprobación integral:** además de `APROBADO` en datos, evidencia visual de carga/configuración, recuperación y ausencia de errores de interfaz. El script no puede observar Qt y reportará `APROBADO_DATOS_PENDIENTE_VERIFICACION_GUI` si lo demás es correcto.

### Precauciones

- No modifiques el fixture `tests/fixtures/REG-01_base_4_factores.json`.
- `preparar_reg_01.py` **no sobrescribe** un `REG-01_trabajo.json` existente. Si repetís desde cero, renombrá previamente las copias de evidencia y retiralo manualmente.
- Evitá tocar proyectos PER-01, PER-03 y GEO-01.
- Si la interfaz actual usa opciones distintas, o si el guardado del editor de reglas no se incorpora al JSON, detenete y compartí la captura; habrá que verificar la versión actual de `rules_frame.py` antes de modificar producción.
- Una diferencia de formato se registra como fallo o incompatibilidad; el validador no la normaliza silenciosamente.
