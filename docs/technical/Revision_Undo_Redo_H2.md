# Revisión Undo/Redo contra H2

## Estructura implementada

- `EditProjectCommand(QUndoCommand)`
- `CreateFactorCommand(EditProjectCommand)`
- `DeleteFactorCommand(EditProjectCommand)`
- `MoveShapeCommand(EditProjectCommand)`
- `EditGeometryCommand(EditProjectCommand)`
- `EditFactorDataCommand(EditProjectCommand)`
- `EditEdgeValueCommand(EditProjectCommand)`
- `ChangeSmoothingCommand(EditProjectCommand)`

La implementación conserva el mecanismo de snapshots `before/after` ya validado funcionalmente. La jerarquía de comandos aporta la correspondencia semántica prevista por el diagrama de clases H2 sin modificar el comportamiento probado.

## Correspondencia de operaciones

| Operación | Comando |
|---|---|
| Crear factor | `CreateFactorCommand` |
| Eliminar factor | `DeleteFactorCommand` |
| Mover figura | `MoveShapeCommand` |
| Mover handle / eliminar vértice | `EditGeometryCommand` |
| Editar datos del factor | `EditFactorDataCommand` |
| Pintar borde / aplicar borde masivo | `EditEdgeValueCommand` |
| Cambiar RDP, distancia mínima, Chaikin o preset | `ChangeSmoothingCommand` |

## ProjectSession

`EditProjectCommand` acepta `session=None`. `DrawingView` incorpora `set_project_session(session)`, pero la integración real con `ProjectSession` se deja para la etapa de integración, evitando crear ahora una dependencia incompleta.

## Validación estática

Los archivos `edit_project_commands.py`, `drawing_view.py` y `drawing_frame.py` superaron `py_compile` sin errores de sintaxis.
