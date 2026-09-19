# Proyecto PFC - estructura alineada con H2

Este paquete reorganiza el código actual según las responsabilidades definidas en H2.

## Ejecución

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

También puede ejecutarse como paquete:

```bash
python -m urban_interfaces
```

## Organización

- `urban_interfaces/ui/`: ventanas y diálogos de presentación.
- `urban_interfaces/application/`: coordinación de aplicación y servicios.
- `urban_interfaces/core/`: modelos, registros, núcleo gráfico y comandos Undo/Redo.
- `urban_interfaces/simulation/`: motor y estructuras de simulación.
- `urban_interfaces/persistence/`: repositorio de proyectos (estructura H2; implementación completa pendiente de 3.5).
- `urban_interfaces/resources/`: catálogo estable, reglas de ejemplo y recursos visuales de la app.
- `urban_interfaces/utils/`: validaciones, catálogo y resolución centralizada de rutas.
- `projects/`: proyectos generados por el usuario.
- `imagenes/`: compatibilidad temporal con el guardado actual de imágenes; en 3.5 se migrará a assets propios por proyecto.
- `tests/`: evidencias/pruebas por módulo.
- `docs/`: documentación técnica y de testing.

## Imports

Los imports entre módulos del paquete se convirtieron a imports relativos (`.`, `..`, `...`). El único import absoluto de aplicación está en `main.py`, que actúa como lanzador externo del paquete. Las rutas de archivos se centralizan en `urban_interfaces/utils/paths.py`.

## validacion.py

Se conserva como `urban_interfaces/utils/validacion.py`. Es necesaria: `FactorDialog` utiliza `Validacion` para validar nombre y valores del factor antes de guardar.

## Módulos H2 preparados pero aún no integrados

`ProjectSession`, `RuleRequirementService`, `SimulationScenario`, `SimulationRunResult` y `ProjectRepository` tienen su ubicación definitiva y una estructura mínima. No se presentan como funcionalidades terminadas; su integración/implementación completa corresponde a las actividades siguientes.

## Nota arquitectónica transitoria

`DrawingView` todavía abre `FactorDialog` directamente. Funcionalmente se conserva para no romper el editor ya probado. En la integración 3.6 conviene invertir esa dependencia mediante señales/controlador para que el núcleo gráfico no dependa directamente de la capa UI.

## Organizacion actual utilizada

Proyecto_PFC_H2_Organizado/
│
├── main.py
├── run_windows.bat
├── requirements.txt
├── README.md
│
├── urban_interfaces/
│   ├── ui/
│   │   ├── login_frame.py
│   │   ├── drawing_frame.py
│   │   ├── rules_frame.py
│   │   ├── main_frame.py
│   │   ├── styles.py
│   │   └── dialogs/
│   │       ├── factor_dialog.py
│   │       └── custom_file_dialog.py
│   │
│   ├── application/
│   │   ├── project_session.py
│   │   └── services/
│   │       ├── intersection_service.py
│   │       └── rule_requirement_service.py
│   │
│   ├── core/
│   │   ├── models/
│   │   ├── registries/
│   │   ├── graphics/
│   │   └── commands/
│   │
│   ├── simulation/
│   ├── persistence/
│   ├── resources/
│   └── utils/
│       ├── component_catalog.py
│       ├── validacion.py
│       └── paths.py
│
├── projects/
├── imagenes/
└── docs/