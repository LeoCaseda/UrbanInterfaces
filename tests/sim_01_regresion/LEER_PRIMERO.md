# SIM-01 — Regresión del motor 2x / 3x / 4x

## Instalación (sin modificar producción)

1. Cerrar la aplicación y ubicarse en la raíz de `nuevaversion-proyecto`.
2. Descomprimir el ZIP en esa raíz. El kit ocupa únicamente `tests/sim_01_regresion/`.
3. No se debe copiar `simulation_engine(3).py` sobre el motor del repositorio: la batería utilizará el motor REAL de `urban_interfaces/simulation/simulation_engine.py`.

```powershell
Expand-Archive -LiteralPath ".\SIM-01_Kit_Regresion_Motor_v1.zip" -DestinationPath "." -Force
python tests/sim_01_regresion/ejecutar_sim_01.py
```

## Evidencia

La ejecución crea un directorio **nuevo** bajo `tests/sim_01_regresion/resultados/AAAAMMDD_HHMMSS/` con:
- `SIM-01_resultado.json`: comparación detallada contra las referencias de 2026-11-07;
- `2x_3x_sat/resultados_completos.json` y `4x/resultado_completo.json`;
- archivos `unittest.txt`, CSV y salidas de consola.

Enviar `SIM-01_resultado.json` junto con la salida de PowerShell; si falla alguna prueba, adjuntar el `unittest.txt` correspondiente.

## Alcance y controles

- Son **24 pruebas unitarias**: 12 del grupo 2x/3x/SAT y 12 de 4x.
- Corridas de referencia: **16** (2x,3x,SAT), **18** (4x deterministas) y **4** (4x probabilísticas).
- Verifica 300 ticks por corrida y comparación campo a campo de cada escenario con tolerancia numérica `1e-9`.
- Incluye contraste de firmas SHA-256 de las secuencias probabilísticas.
- Compara la huella del motor ejecutado con la histórica, sin confundir diferencias de versión con diferencias numéricas.
- Los escenarios son sintéticos y **no** reproducen el SAT-01 original cuando no está su entrada histórica completa.
- Los ensayos 4x probabilísticos usan `p=0.40` **a nivel API del motor**, que es independiente de las opciones discretas del editor gráfico.

## Historial preservado

Las referencias de 2026-11-07 se incluyen en `referencias/`; nunca se sobrescriben al ejecutar la batería.
Las adaptaciones al código histórico afectan únicamente rutas de importación, registro de SHA-256 y destino de salida. Las funciones numéricas y escenarios no fueron modificados.

## Si aparece ImportError

Ejecutar desde el mismo entorno Python donde funciona `python main.py`; no instalar dependencias hasta conocer el error específico. Si aparecen cambios de ruta, conservar la salida y enviarla.
