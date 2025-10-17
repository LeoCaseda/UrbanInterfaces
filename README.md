
# Proyecto de Simulación — Estructura organizada

## Cómo ejecutar
```bash
cd ProyectoSimulacion
python main.py
```

## Estructura
```
ProyectoSimulacion/
├── main.py
├── README.md
├── core/
│   ├── __init__.py
│   ├── data_manager.py
│   ├── rules_loader.py
│   └── simulation.py
└── ui/
    ├── __init__.py
    ├── drawing_frame.py
    ├── drawing_view.py
    ├── login_frame.py
    └── main_frame.py
```

- `core/` contiene lógica de negocio (simulación, reglas, persistencia).
- `ui/` contiene todas las pantallas PyQt5.
- `assets/` queda reservado para íconos e imágenes.
- El código mantiene tus clases y comportamiento original, con pequeñas mejoras de robustez.
