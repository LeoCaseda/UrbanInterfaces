# UrbanInterfaces — Simulación de interfases urbanas

Aplicación de escritorio para representar los factores de un sector urbano sobre un plano, calcular automáticamente las zonas donde se superponen (interfases) y simular, paso a paso y mediante reglas configurables, cómo evolucionan sus propiedades. Lleva a un programa el Modelo de Interfases del Dr. Marcelo Zárate y está pensada para explorar y discutir escenarios, no para predecir lo que ocurrirá en una ciudad real.

**Versión de entrega final — 17/12/2026.** Este repositorio conserva el código tal como se entregó al tribunal evaluador y no recibe cambios posteriores.

## Contexto académico

Proyecto Final de Carrera de Ingeniería Informática — Facultad de Ingeniería y Ciencias Hídricas (FICH), Universidad Nacional del Litoral.
*Desarrollo de un software de simulación de interfases urbanas para el análisis de interacciones entre factores.*

- Autor: Leonardo Raúl Caseda
- Director: Ing. Juan Mauro Loreficcio
- Asesor temático: Pablo José Novara
- Especialista del dominio: Dr. Marcelo Zárate

## Requisitos

- Windows 10/11 o Linux de 64 bits.
- Python 3.10 a 3.12. El desarrollo se hizo con Python 3.10.11; los ejecutables se compilaron con 3.11.9 (Windows) y 3.12.3 (Linux).

## Ejecución desde el código fuente

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
source .venv/bin/activate      # Linux
pip install -r requirements.txt
python main.py                 # o bien: python -m urban_interfaces
```

Al iniciar, la aplicación verifica la licencia de evaluación `license.json`, vigente hasta el 30/04/2027. El caso testigo del corredor Pedro Vittori, con sus variantes del 20 % y del 10 %, se abre desde la sección Tutoriales de la aplicación.

## Estructura

```
urban_interfaces/
  ui/            ventanas y diálogos
  application/   sesión del proyecto y servicios (interfases, reglas, comparador, licencia)
  core/          modelos, registros, núcleo gráfico y comandos de deshacer y rehacer
  simulation/    motor de simulación y registro de ejecuciones
  persistence/   lectura y escritura de proyectos y de ejecuciones
  utils/         rutas, catálogo de componentes y validaciones
  resources/     reglas, calculadoras, tutorial, imágenes y licencia incorporada
tests/           baterías de verificación y validación, con sus resultados
tools/           firma de licencias y script de compilación
documentos/      protocolos de usabilidad y fuentes de los diagramas
docs/            manual de usuario
```

## Pruebas

Las baterías automatizadas (`tests/validacion_motor`, `tests/sim_01_regresion` y `tests/tests_comparador_escenarios`, entre otras) se ejecutan con `pytest`. Las demás carpetas de `tests/` contienen los scripts de verificación (`validar_*.py`, `ejecutar_*.py`) y sus resultados en `resultados/`. Cada resultado registra la huella SHA-256 de sus entradas y del módulo evaluado. El detalle de cada batería está en el Informe Integral de Verificación y Validación, anexo D del informe final.

## Compilación

`tools/compilar_windows_onefile.bat` genera el ejecutable único para Windows con Python 3.11 y Nuitka 4.4.2. Las licencias de los ejecutables se firman con `tools/sign_license.py`; la clave privada no forma parte del repositorio.

## Documentación

- Manual de usuario: [`docs/Manual_Usuario_UrbanInterfaces.pdf`](docs/Manual_Usuario_UrbanInterfaces.pdf)
- El informe final del proyecto se entregó por separado.

## Licencias de terceros

Las dependencias se usan bajo sus propias licencias; PyQt5, bajo GPL v3.
