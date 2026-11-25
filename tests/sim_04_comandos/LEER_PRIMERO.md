# SIM-04 — Ejecución por iteración y comandos

**Fundamento**: Plan de Pruebas 6.1, SIM-04, actividad 6.3, prioridad P1.

**Criterio**: iniciar, detener, reiniciar y continuar un escenario conocido; comparar ticks y estados previstos. Sin saltos no explicados; el reinicio restaura el último escenario inicial aplicado.

## Preparación

Desde la raíz `nuevaversion-proyecto`, con la aplicación cerrada:

```powershell
python tests/sim_04_comandos/preparar_sim_04.py
python main.py
```

Abrí `projects/SIM-04_00_trabajo.json` desde Inicio y entrá en **Simular Proyecto**.

Si se informa que ya existe el proyecto SIM-04, NO se sobrescribe; preservá el escenario de trabajo anterior o renombralo manualmente si querés iniciar un ensayo completamente nuevo.

## Recorrido GUI

1. **Inicio**: antes de empezar, seleccionar un mismo factor (no cambiarlo en todo el ensayo), registrar sus cinco propiedades en panel izquierdo y capturar `Ticks: 0`, botones y lienzo.
2. **Iniciar**: presionar `Iniciar / Continuar`, dejar avanzar al menos 5 ticks, presionar `Detener`; capturar pantalla inmediatamente y anotar el tick final `T1`.
3. **Pausa comprobada**: esperar **3 segundos** sin hacer nada; comprobar que continúa en `T1`. Capturar.
4. **Continuar**: presionar `Iniciar / Continuar`, dejar avanzar algunos ticks más, pulsar `Detener`; registrar `T2 > T1` y capturar.
5. **Segunda pausa**: esperar 3 segundos; comprobar que sigue en `T2`.
6. **Reiniciar**: presionar `Reiniciar`, comprobar `Ticks: 0`, que las cinco propiedades del factor seleccionado recuperan sus valores de inicio, que `Iniciar / Continuar` está habilitado y `Detener` deshabilitado. Capturar.
7. **Segunda ejecución**: iniciar nuevamente, avanzar unos ticks, detener, reiniciar y comprobar otra vez `Ticks: 0`. Capturar.

**Importante**: no modificar el escenario, no presionar `Aplicar cambios`, no cambiar de factor en medio del recorrido. El tiempo de 100 ms/tick es orientativo en la versión de referencia y no se usa como criterio exacto; se juzgan las transiciones y estados, no un cronómetro de pared. No sobrescribir REG-02.

## Registrar resultados

Después de terminar y cerrar la aplicación:

```powershell
python tests/sim_04_comandos/registrar_sim_04.py
```

Completá el cuestionario con los **ticks reales anotados** y las cinco propiedades del mismo factor antes del inicio y después del reinicio (se acepta coma decimal). El script no controla el GUI ni usa PyQt: contrasta únicamente las observaciones que ingresaste. Genera `tests/sim_04_comandos/resultados/SIM-04_resultado.json`.

El registro aprobado no cierra por sí mismo el caso: la evidencia visual es indispensable. Guardá capturas de inicio, primera pausa, pausa sostenida, continuación, reinicio y nueva ejecución. Enviá capturas + JSON + salida PowerShell para cotejo.

### Qué hacer si hay una discrepancia

NO corregir manualmente los ticks ni el JSON generado. Registrar la discrepancia original, adjuntar captura y salida de consola. Si el reinicio restaura un escenario diferente, confirmar que antes de iniciar no se aplicaron cambios al escenario (el snapshot se define al cargar el proyecto o aplicar cambios).
