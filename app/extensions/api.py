from collections.abc import Callable
from dataclasses import dataclass, field

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import QWidget

from app.config.store import ConfigStore
from app.actions import LineAction
from app.models.plot import CurveLimitError
from app.utils.main_utils import show_error_popup
from app.utils.utils_figure.figure_widget import AppFigureCanvas


class ExtensionController(QObject):
    state_changed = pyqtSignal()
    picks_source_lines = False

    def activate_line(self, line_id):
        pass

    @property
    def busy(self):
        return False

    def capture_state(self):
        return {}

    def prepare_state(self, state, lines):
        return state

    def restore_state(self, state):
        pass

    def clear_session(self):
        pass

    def shutdown(self):
        pass


@dataclass
class ExtensionContext:
    key: str
    owner: QWidget
    canvas: AppFigureCanvas
    config: ConfigStore
    open_panel: Callable[[], None]
    report_error: Callable[[str, Exception], None]
    _connections: list = field(default_factory=list, init=False)
    _actions: list = field(default_factory=list, init=False)
    _tools: list = field(default_factory=list, init=False)

    @property
    def lines(self):
        return self.canvas.manager_lines

    @property
    def tools(self):
        return self.canvas.manager_tools

    @property
    def actions(self):
        return self.canvas.line_actions

    def add_bundle(self, bundle):
        for line in bundle.model_lines:
            line.extension_key = self.key
        self.canvas.add_line_bundle(bundle)

    def guarded(self, callback):
        def invoke(*args, **kwargs):
            try:
                return callback(*args, **kwargs)
            except CurveLimitError as error:
                show_error_popup(str(error))
            except Exception as error:
                self.report_error(self.key, error)
        return invoke

    def connect(self, signal, callback):
        connection = signal.connect(self.guarded(callback))
        self._connections.append(connection)

    def register_action(self, key, label, callback, *, category="Extension actions", single_line=False):
        key = f"{self.key}.{key}"
        self.actions.register(LineAction(key, label, self.guarded(callback), category, single_line=single_line))
        self._actions.append(key)

    def register_tool(self, tool, conflicts_with=(), *, interaction=True):
        conflicts = set(conflicts_with)
        if interaction:
            conflicts.update(self.canvas.interaction_tools)
        self.tools.register(tool, conflicts, symmetric=interaction)
        self._tools.append(tool.name_tool)
        if interaction:
            self.canvas.interaction_tools = (*self.canvas.interaction_tools, tool.name_tool)

    def dispose(self):
        for connection in self._connections:
            QObject.disconnect(connection)
        self._connections.clear()
        for key in self._actions:
            self.actions.unregister(key)
        self._actions.clear()
        for name in self._tools:
            try:
                self.tools.unregister(name)
            except Exception as error:
                self.report_error(self.key, error)
        self.canvas.interaction_tools = tuple(name for name in self.canvas.interaction_tools if name not in self._tools)
        self._tools.clear()
