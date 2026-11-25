# SIM-03 — Dominio operativo y clamps (Plan de Pruebas 6.1)

## Objetivo y criterio del plan

**Caso:** SIM-03, Motor, P1, riesgo R04, actividad 6.2. El plan exige ejecutar SAT-01 y CP-MOT-4X-05 o una regresión equivalente; inspeccionar Masa Crítica (MC) y contadores. Se aprueba si las propiedades se mantienen en el dominio operativo **[1,7]** y los *clamps* son explicables y correctamente identificados. Evidencia: diagnóstico, cálculo base/bruto/final y captura.

**Importante:** el caso 3x SAT-REG-01 de este kit es una **regresión sintética equivalente**, NO una reproducción literal del SAT-01 histórico; la documentación anterior advierte que faltan entradas del SAT-01 original. El escenario 4X-05 se reproduce con los parámetros controlados de la batería SIM-01.

## Instalación

1. Cerrar la aplicación (no se necesita GUI para los ensayos del motor).
2. Desde la raíz de `nuevaversion-proyecto`, descomprimir `SIM-03_Kit_Dominio_y_Clamps_v1.zip` conservando carpetas. Se creará únicamente `tests/sim_03_dominio/`.
3. Ejecutar en PowerShell:

```powershell
python tests/sim_03_dominio/validar_sim_03.py
```

El programa importa el motor **de tu repositorio** (`urban_interfaces/simulation/simulation_engine.py`). No copia ni reemplaza código de producción. Necesita el entorno habitual del proyecto.

## Ensayos incluidos

| Ensayo | Ticks | MC: base / bruto / final | Clamps esperados |
| --- | ---: | --- | ---: |
| SAT-REG-01 3x, presión alta | 300 | 3,6667 / 7,9167 / 7 | 300 |
| CP-MOT-4X-05 4x, presión alta | 300 | 4 / 8,4 / 7 | 300 |
| 4x, promedio opcional de emisores | 300 | 4 / 5,4667 / 5,4667 | 0 |
| 4x, presión negativa | 300 | 4 / -0,4 / 1 | 300 |
| 2x, presión positiva extrema | 300 | 3,4 / 12,4 / 7 | 300 |
| 2x, presión negativa extrema | 300 | 3,4 / -5,6 / 1 | 300 |
| 4x, cinco propiedades saturadas arriba | 300 | 4 / 8,4 / 7 | 1500 |
| 4x, cinco propiedades saturadas abajo | 300 | 4 / -0,4 / 1 | 1500 |
| 2x, entrada exactamente en el límite inferior | 25 | 1 / 1 / 1 | 0 |
| 2x, entrada exactamente en el límite superior | 25 | 7 / 7 / 7 | 0 |
| Un factor, clamp por regla interna positiva | 1 | 4 / 8 / 7 | 1 |
| Un factor, clamp por regla interna negativa | 1 | 4 / 0 / 1 | 1 |

**Total:** 12 escenarios; 2.452 ticks controlados y dos ensayos complementarios de rechazo de entradas fuera de [1,7].

Cada tick verifica las cinco propiedades de todos los factores y de las interfases, el estado calculado con fórmulas independientes y los contadores de saturación; también comprueba los últimos 100 eventos de diagnóstico, el límite real del historial del motor. Los ensayos son deterministas con semilla 12345.

## Evidencias

El script crea una carpeta nueva por ejecución dentro de `tests/sim_03_dominio/resultados/AAAAMMDD_HHMMSS_microsegundos/`, con:

- `SIM-03_resultado.json`: controles, entradas, diagnósticos y dictamen.
- `SIM-03_trayectorias.json`: serie de estados por iteración y contadores acumulados.
- `SIM-03_resumen.txt`: tabla de base/bruto/final y eventos, útil para captura.

El terminal debe terminar con `RESULTADO SIM-03 (motor): APROBADO`. En caso de error el programa termina con código 1 y deja evidencia del fallo.

**Captura prevista por el plan:** tomar una captura de PowerShell con la tabla de resultados, o abrir `SIM-03_resumen.txt` y fotografiarla, conservándola junto al JSON. La prueba se ejecuta por API del motor: no constituye una prueba de la GUI ni de los comandos de pausa/reinicio (eso corresponde a SIM-04).

## Enviar para revisión

Enviar la salida de PowerShell, `SIM-03_resultado.json` y, si es posible, la captura del resumen. No es necesario adjuntar el archivo completo de trayectorias salvo que falle una comprobación o se solicite una auditoría numérica detallada.

## Comprobaciones efectuadas al preparar el kit

Se ejecutó una validación local con el mismo SHA-256 de motor recibido en SIM-01/SIM-02: los 12 escenarios y los dos rechazos superaron las comprobaciones. También se alteró artificialmente la intensidad de una regla del fixture para confirmar que el validador rechaza el resultado y devuelve un código distinto de cero. **Esto no reemplaza la ejecución en Windows sobre el repositorio vigente.**
