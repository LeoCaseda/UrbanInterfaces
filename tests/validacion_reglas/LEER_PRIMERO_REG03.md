# REG-03 — Signo, tendencia y probabilidad

**Plan de Pruebas 6.1:** REG-03, P1, riesgo R04, actividades 6.2/6.3.

**Objetivo exacto:** definir una regla de impacto positivo y otra negativo con condiciones estable y ascendente; evaluar sus efectos frente a un cálculo independiente y probar la activación probabilística con semillas fijas. Las capturas del editor NO demuestran los resultados numéricos del motor.

**No modifica el software de producción ni sobrescribe evidencias anteriores.** Se utiliza el proyecto REG-01 aprobado, pero solo como origen de una copia nueva. Se conservan las dos matrices internas ya aprobadas.

## 0. Instalar y preparar

Cerrá completamente la aplicación. Descomprimí el ZIP en la raíz de `nuevaversion-proyecto`, respetando la estructura `tests/validacion_reglas`.

```powershell
python tests/validacion_reglas/preparar_reg_03.py
```

El script requiere `projects/REG-01_01_configurado_2_factores.json`, ya aprobado en REG-01. Crea con **modo exclusivo**:

- `projects/REG-03_00_trabajo.json` (editable)
- `projects/REG-03_01_referencia.json` (línea base, NO editar)

No modifica REG-01 y se niega a sobrescribir si alguno de los archivos REG-03 ya existe.

## 1. Configurar impacto positivo condicionado a tendencia estable

Ejecutá `python main.py`, abrí `REG-03_00_trabajo.json` desde Inicio y entrá a **Cargar / Configurar Reglas**.

- Origen: **1 - TRAZADO**; destino: **2 - PARCELARIO**.
- Celda: **fila Orden × columna Calidad**.
- Retirá las dos condiciones anteriores (la expresión con **AND**) para dejar **una única condición**.
- Nueva condición: **`> si Masa Crítica =`**. Se interpreta: efecto positivo si la tendencia de la **Masa Crítica** del emisor es **estable**.
- Intensidad **20 %**; probabilidad **100 %**.

**Captura 1:** celda OR×CA positiva y sus parámetros.

## 2. Configurar impacto negativo condicionado a tendencia ascendente

- Origen: **2 - PARCELARIO**; destino: **1 - TRAZADO**.
- Celda: **fila Diversidad × columna Entropía**.
- Conservá la condición que ya trae REG-01: **`< si Calidad >`**. Se interpreta: efecto negativo si la tendencia de la **Calidad** del emisor es **ascendente**.
- Intensidad **20 %** (conservar); cambiá probabilidad a **100 %**.

**Captura 2:** celda DI×EN negativa con probabilidad 100 %.

No modifiques las otras dos matrices internas: las necesitamos para mantener la cobertura de reglas, pero los ensayos numéricos de impactos externos se aíslan en el script de validación.

Guardá las reglas mediante Opciones → Guardar y cerrá la aplicación. Copiá el resultado sin alterar el trabajo:

```powershell
Copy-Item ".\projects\REG-03_00_trabajo.json" ".\projects\REG-03_02_signos_tendencias.json"
```

Si el archivo ya existe de una corrida previa, conservá antes una copia para trazabilidad en vez de sobrescribir silenciosamente.

## 3. Escenario probabilístico (40 %)

Reabrí `REG-03_00_trabajo.json`. En el editor de reglas seleccioná **Trazado → Parcelario**, celda **Orden × Calidad**.

- Conservá **`> si Masa Crítica =`** e **intensidad 20 %**.
- Cambiá **solamente la probabilidad a 40 %**.
- No modifiques ninguna otra matriz, celda o propiedad.

**Captura 3:** regla positiva con probabilidad 40 %.

Guardá desde Reglas, cerrá completamente la aplicación, y copiá:

```powershell
Copy-Item ".\projects\REG-03_00_trabajo.json" ".\projects\REG-03_03_probabilidad.json"
```

## 4. Validación automática con motor REAL y cálculo independiente

Desde la raíz del repositorio:

```powershell
python tests/validacion_reglas/validar_reg_03.py
```

El validador **no modifica el motor ni los JSON**; importa el `SimulationEngine` real instalado en `urban_interfaces/simulation/simulation_engine.py`.

Controles incluidos:

1. Misma geometría, factores, lienzo, alcance y metadatos en los tres archivos.
2. Solo dos celdas externas cambian respecto de REG-01, y solo una probabilidad cambia entre las dos versiones de REG-03.
3. Cálculo independiente de fuerza direccional positiva, con tendencia estable: emisor MC/OR/DI = 4, transmisor = 1, receptor abierto = 1, intensidad = .20; impacto esperado en **Calidad: +0.8**.
4. Cálculo independiente de fuerza direccional negativa, con tendencia ascendente: emisor DI = 4, transmisor = 1, receptor abierto = 1; impacto esperado en **Entropía: -0.8**.
5. Las condiciones opuestas (tendencia ascendente para regla estable y tendencia estable para regla ascendente) producen **cero impacto**.
6. Probabilidad 40 %: 80 evaluaciones de la regla positiva bajo semillas **12345** y **98765**. Comparación exacta contra un generador `random.Random(seed)` independiente, repetición con la misma semilla y diferencia controlada con semillas distintas. **No** se exige que 40 % de 80 evaluaciones disparen exactamente; eso sería incorrecto.

La fase numérica fija los vectores de tendencia a propósito. No deben confundirse esos valores controlados con las tendencias del primer tick visual de MainFrame, que se recalculan durante la iteración.

Se genera `tests/validacion_reglas/resultados/REG-03_resultado.json`, incluyendo hash del motor, resultados, secuencias observadas y esperadas, y fallos si existen.

**Si el script informa API incompatible o resultado numérico distinto, no corrijas el motor ni alteres el validador por tu cuenta:** compartime la salida, el JSON y tu `urban_interfaces/simulation/simulation_engine.py` actual para verificarlo contra la revisión v46.

## 5. Evidencia y cierre

Aportá las tres capturas del editor, la consola y `REG-03_resultado.json`. Si querés verificar la integración visual, abrí el simulador sin pretender que un solo tick reproduzca los estados de tendencia forzados de los ensayos aislados.

El resultado automático `APROBADO_DATOS_PENDIENTE_VERIFICACION_GUI` no implica todavía cierre integral: se coteja manualmente que las tres capturas corresponden al archivo y al estado esperado. Si falla algún resultado no se aprueba REG-03.
