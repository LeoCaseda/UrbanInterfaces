# SIM-02 · Semilla y repetibilidad (Plan 6.1, pág. 6)

## Objetivo y alcance

- Motor real `urban_interfaces/simulation/simulation_engine.py` (no UI).
- Dos corridas de **300 ticks** con **el mismo JSON probabilístico**, parámetros y semilla 12345. Coincidencia exacta del vector de estado final, diagnóstico y hash de trayectoria completa.
- Tercera corrida con el mismo JSON y semilla 98765: registrar diferencias de evolución entre semillas; no exigir diferencias en el estado final, que podría coincidir por azar.
- Control determinista: misma configuración de 4 factores y 3 reglas pero probabilidad 100 %, semillas 12345 y 98765. Los resultados numéricos y el diagnóstico deben coincidir independientemente de la semilla. El campo informativo `seed` se excluye **solamente** al comparar los diagnósticos de semillas diferentes.

El archivo de entrada de cada ensayo es un **fixture JSON del motor**, no un proyecto `.json` del editor CAD. Cada corrida del mismo ensayo utiliza el mismo fixture en disco (se registra SHA-256). La batería de 4x de SIM-01 sustenta la elección del escenario. No modifica código de producción.

## Instalación

1. Cerrar la aplicación, descomprimir el ZIP en la **raíz** de `nuevaversion-proyecto`. Quedará `tests/sim_02_repetibilidad/`.
2. Ejecutar desde PowerShell:

```powershell
python tests/sim_02_repetibilidad/validar_sim_02.py
```

3. Conservar toda la carpeta `tests/sim_02_repetibilidad/resultados/AAAAMMDD_HHMMSS_microsegundos/` que genera cada ejecución. No sobreescribe resultados anteriores.
4. Enviar `SIM-02_resultado.json` y salida de PowerShell; si falla, adjuntar también `SIM-02_corridas_300_ticks.json`.

## Archivos

- `fixtures/SIM-02_4x_prob50.json`: escenario 4x con 3 emisores, intensidad 20 % y p=50 %.
- `fixtures/SIM-02_4x_det100.json`: mismo escenario con p=100 %.
- `validar_sim_02.py`: construye instancias nuevas del motor, factores e interfase para cada corrida, ejecuta 5x300 ticks y calcula hashes/diagnósticos.
- `resultados/.../SIM-02_resultado.json`: evaluación y evidencia del caso.
- `resultados/.../SIM-02_corridas_300_ticks.json`: serie por tick para diagnosis.

## Aclaraciones

- El valor final se compara exactamente entre corridas idénticas (mismo ejecutable, mismo escenario, misma semilla); no se aplica tolerancia numérica arbitraria.
- Las reglas `1 - TRAZADO -> 4 - TIPOLOGÍA EDILICIA`, `2 - PARCELARIO -> 4 - TIPOLOGÍA EDILICIA` y `3 - DENSIDAD EDILICIA -> 4 - TIPOLOGÍA EDILICIA` corresponden a **interacciones dirigidas entre componentes distintos**. No se crean factores del mismo componente superpuestos.
- Los clamps pueden aparecer en el modo suma bruta y se registran, pero el objetivo SIM-02 es *repetibilidad*. Los oráculos numéricos y saturación se cubren en SIM-01 y SIM-03.
- El resultado del motor es independiente de GUI: no se requieren capturas del editor de reglas.
- El validador registra el SHA-256 del motor y si coincide con SIM-01. Una versión distinta produce una advertencia, no aprobación automática ni error artificial de semilla.
