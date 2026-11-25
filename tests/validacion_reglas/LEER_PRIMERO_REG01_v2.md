# REG-01 — Kit corregido v2: dos componentes, sin superposiciones internas

## Aclaracion metodologica (IMPORTANTE)

Una **regla interna** `TRAZADO → TRAZADO` (o `PARCELARIO → PARCELARIO`)
pertenece a la matriz de reglas del componente. **No exige dibujar dos
factores del mismo componente que se superpongan**. Una **interfase geometrica**
requiere una interaccion espacial entre factores. Para esta prueba se usa una
sola superposicion entre **un factor de Trazado y uno de Parcelario**.

Esto no significa que el editor deba prohibir las superposiciones entre
factores del mismo componente; solo evitamos construir un caso de prueba
urbanisticamente poco representativo.

## Contenido

- `tests/fixtures/REG-01_base_2_factores.json`: dos rectangulos, uno por
  componente, sin plano ni reglas configuradas.
- `tests/validacion_reglas/preparar_reg_01.py`: copia el fixture a
  `projects/REG-01_trabajo_2_factores.json` sin sobrescribir archivos existentes.
- `tests/validacion_reglas/validar_reg_01.py`: compara JSON realmente guardados
  desde la aplicacion; valida las cuatro matrices, sus condiciones, operadores,
  intensidades y probabilidades, integridad del proyecto y recuperacion.

**El kit NO modifica codigo de produccion.** Descomprimilo en la raiz de
`nuevaversion-proyecto`. Si ya instalaste el kit v1, deja los archivos del
kit anterior intactos: este kit usa nombres distintos de fixture y proyectos,
pero reemplaza los scripts de prueba `preparar_reg_01.py` y `validar_reg_01.py`.

## Escenario de prueba

- Factor **1**, componente **1 - TRAZADO**, poligono rectangular x=80..280,
  y=80..280.
- Factor **2**, componente **2 - PARCELARIO**, poligono rectangular x=180..380,
  y=160..360.
- Unica superposicion geometrica: area **12.000 u²** (100 × 120).
- Lienzo **800 × 800**, sin plano base.
- Cuatro **matrices requeridas**: `TRAZADO|TRAZADO` (interna),
  `PARCELARIO|PARCELARIO` (interna), `TRAZADO|PARCELARIO` y
  `PARCELARIO|TRAZADO` (dos externas dirigidas). **No hay cuatro interfases**.

## Preparacion

Cerrar la aplicacion; luego ejecutar desde PowerShell en la raiz del repo:

```powershell
python tests/validacion_reglas/preparar_reg_01.py
python main.py
```

En Inicio, hacer clic en **Abrir Proyecto Existente** y elegir
`projects/REG-01_trabajo_2_factores.json`. Verificar que ambos factores
se vean, que el proyecto este activo y que se habilite
**Cargar / Configurar Reglas**. Si no ocurre, detener y enviar captura.

## Configuracion (mismas cuatro matrices que el kit anterior)

En el editor de reglas, elegir el componente de origen y destino antes de
editar la celda especificada:

| Relacion | Celda (fila x columna) | Condiciones | Intensidad | Probabilidad |
|---|---|---|---|---|
| Interna Trazado → Trazado | Masa Critica × Orden | `> si Orden <` | 60 % | 75 % |
| Interna Parcelario → Parcelario | Calidad × Diversidad | `< si Masa Critica =` | 80 % | 50 % |
| Externa Trazado → Parcelario | Orden × Calidad | `> si Masa Critica <` **AND** `> si Diversidad =` | 40 % | 75 % |
| Externa Parcelario → Trazado | Diversidad × Entropia | `< si Calidad >` | 20 % | 25 % |

Las direcciones Trazado → Parcelario y Parcelario → Trazado se configuran
por separado y deben retener sus valores diferentes. No agregues condiciones
extra en otras celdas. Guardar las cuatro matrices desde el editor.

## Evidencia de persistencia

1. Capturar las cuatro reglas configuradas; guardar desde el editor de reglas,
   volver a Inicio y cerrar completamente `python main.py`.
2. Generar copia del primer guardado:

```powershell
Copy-Item ".\projects\REG-01_trabajo_2_factores.json" ".\projects\REG-01_01_configurado_2_factores.json"
```

3. Reiniciar `python main.py`, abrir `REG-01_trabajo_2_factores.json` y entrar
   otra vez al editor de reglas. Verificar visualmente las cuatro matrices,
   incluidos **AND**, intensidades y probabilidades. No volver a cargarlas.
4. Guardar sin editar valores, cerrar totalmente y generar segunda copia:

```powershell
Copy-Item ".\projects\REG-01_trabajo_2_factores.json" ".\projects\REG-01_02_reabierto_2_factores.json"
```

5. Ejecutar:

```powershell
python tests/validacion_reglas/validar_reg_01.py
```

Salida: `tests/validacion_reglas/resultados/REG-01_resultado.json`.

## Criterios de aprobacion

- Una sola superposicion geometrica entre factores de distintos componentes,
  y **ningun par de factores del mismo componente**.
- Cuatro relaciones/matrices validas: dos internas y dos externas dirigidas.
- Condiciones, operadores, **AND**, intensidad y probabilidad exactos.
- Lienzo, dos figuras y propiedades sin cambios; ausencia de plano base.
- Snapshot de reglas identico antes y despues de reiniciar la aplicacion.
- Registro de capturas de configuracion y recuperacion; el script solo
  verifica datos y dejara la interfaz marcada como pendiente de cotejo.

Si la aplicacion calcula un alcance diferente o el formato de celdas no
coincide, **no modificar manualmente los JSON ni relajar el validador**:
registrar la diferencia y revisar el codigo en una siguiente iteracion.
