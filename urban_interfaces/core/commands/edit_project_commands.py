import copy

from PyQt5.QtWidgets import QUndoCommand


class EditProjectCommand(QUndoCommand):
    """Comando base para operaciones reversibles del Editor de Proyecto.

    La implementación conserva el mecanismo de snapshots que ya fue validado
    funcionalmente: cada comando guarda el estado lógico anterior y posterior
    de DrawingView. Esto permite mantener consistentes geometría, factores,
    valores de borde e interfases derivadas al ejecutar Undo/Redo.

    ``session`` queda previsto para la futura integración con ProjectSession.
    En H3 no se fuerza todavía esa dependencia.
    """

    default_text = "Editar proyecto"

    def __init__(self, view, before_state, after_state, text=None, session=None):
        super().__init__(text or self.default_text)
        self._view = view
        self._before = copy.deepcopy(before_state)
        self._after = copy.deepcopy(after_state)
        self._session = session
        self._first_redo = True

    @property
    def session(self):
        return self._session

    def undo(self):
        self._view._restore_undo_state(self._before)
        self.after_change("undo")

    def redo(self):
        # QUndoStack llama redo() inmediatamente al hacer push(). La operación
        # ya fue aplicada por la interfaz, por lo que esa primera llamada se
        # omite. Las siguientes restauran el estado posterior.
        if self._first_redo:
            self._first_redo = False
            return
        self._view._restore_undo_state(self._after)
        self.after_change("redo")

    def after_change(self, direction):
        """Punto de extensión para la futura integración con ProjectSession.

        No se presupone todavía una API concreta de ProjectSession. Si en la
        etapa de integración la sesión ofrece un hook compatible, se invocará
        sin acoplar el comando a una implementación particular.
        """
        session = self._session
        if session is None:
            return

        hook = getattr(session, "on_edit_command_applied", None)
        if callable(hook):
            try:
                hook(command=self, direction=direction)
            except TypeError:
                try:
                    hook(self, direction)
                except Exception:
                    pass
            except Exception:
                pass


class CreateFactorCommand(EditProjectCommand):
    default_text = "Crear factor"


class DeleteFactorCommand(EditProjectCommand):
    default_text = "Eliminar factor"


class MoveShapeCommand(EditProjectCommand):
    default_text = "Mover figura"


class EditGeometryCommand(EditProjectCommand):
    default_text = "Editar geometría"


class EditFactorDataCommand(EditProjectCommand):
    default_text = "Editar datos del factor"


class EditEdgeValueCommand(EditProjectCommand):
    default_text = "Editar valor de borde"


class ChangeSmoothingCommand(EditProjectCommand):
    default_text = "Modificar forma libre"
