from copy import deepcopy
from functools import partial

from PyQt6.QtCore import QEvent, QObject, pyqtSignal

from app.extensions.api import ExtensionContext, ExtensionController
from app.extensions.registry import load_extensions
from app.uis.error_handler import handle_exception


class ExtensionHost(QObject):
    state_changed = pyqtSignal()

    def __init__(self, view, store):
        super().__init__(view)
        self.view = view
        self.controllers = {}
        self.contexts = {}
        self.errors = []
        self._saved_states = {}
        self._initial_states = {}
        for definition in load_extensions(self.report_error):
            panel = None
            controller = None
            context = ExtensionContext(definition.key, view, view.main_figure, store,
                                       partial(self.open_panel, definition.key), self.report_error)
            try:
                if definition.key in view._sections:
                    raise ValueError(f"Duplicate sidebar section: {definition.key}")
                panel = definition.create_view()
                controller = definition.create_controller(context, panel)
                if not isinstance(controller, ExtensionController):
                    raise TypeError("Controller must inherit ExtensionController.")
                controller.setParent(panel)
                initial = deepcopy(controller.capture_state())
                self.view.add_section(definition.key, definition.title, definition.icon, panel)
                self.view.extension_views[definition.key] = panel
                controller.state_changed.connect(self.state_changed)
                self.controllers[definition.key] = controller
                self.contexts[definition.key] = context
                panel.installEventFilter(self)
                self._initial_states[definition.key] = initial
            except Exception as error:
                self.report_error(definition.key, error)
                if isinstance(controller, ExtensionController):
                    try:
                        controller.shutdown()
                    except Exception as cleanup_error:
                        self.report_error(definition.key, cleanup_error)
                context.dispose()
                if panel is not None:
                    panel.deleteLater()

        self._activation_connection = view.main_figure.line_activated.connect(self.activate_line)

    def activate_line(self, line_id):
        lines = self.view.main_figure.manager_lines
        if not lines.is_model_line_selected(line_id):
            return
        key = self.view.current_section()
        current = self.controllers.get(key)
        if current is None or not current.picks_source_lines:
            key = lines.get_model_line(line_id).extension_key
        elif lines.get_selected_line_ids() != {line_id}:
            return
        if key in self.controllers:
            try:
                self.controllers[key].activate_line(line_id)
            except Exception as error:
                self.report_error(key, error)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Hide:
            for key, panel in self.view.extension_views.items():
                if watched is panel:
                    for name in self.contexts[key]._tools:
                        tool = self.contexts[key].tools.get_tool(name)
                        if tool is not None:
                            try:
                                self.contexts[key].tools.deactivate(name)
                            except Exception as error:
                                self.report_error(key, error)
        return super().eventFilter(watched, event)

    def report_error(self, key, error):
        message = f"Extension '{key}': {error}"
        handle_exception(type(error), error, error.__traceback__)
        self.errors.append(message)
        self.view.statusBar().showMessage(message)

    def open_panel(self, key):
        self.view.show_section(key)
        self.view.collapse_icon.setChecked(True)

    @property
    def busy(self):
        for key, controller in self.controllers.items():
            try:
                if controller.busy:
                    return True
            except Exception as error:
                self.report_error(key, error)
                return True
        return False

    def _call(self, key, method, *args):
        try:
            return getattr(self.controllers[key], method)(*args)
        except Exception as error:
            self.report_error(key, error)
            raise RuntimeError(f"Extension '{key}' failed to {method}: {error}") from error

    def capture_state(self):
        states = deepcopy(self._saved_states)
        for key in self.controllers:
            states[key] = self._call(key, "capture_state")
        return states

    def prepare_state(self, states, lines):
        prepared = {}
        for key, state in (self._initial_states | states).items():
            if key in self.controllers:
                prepared[key] = self._call(key, "prepare_state", deepcopy(state), lines)
        return deepcopy(states), prepared

    def clear_session(self):
        for key in self.controllers:
            self._call(key, "clear_session")
        self._saved_states = {}

    def restore_state(self, state):
        saved, prepared = state
        self._saved_states = saved
        for key, data in prepared.items():
            self._call(key, "restore_state", data)
        missing = saved.keys() - self.controllers.keys()
        if missing:
            self.view.statusBar().showMessage("Unavailable extensions; saved state retained: " + ", ".join(sorted(missing)))

    def shutdown(self):
        QObject.disconnect(self._activation_connection)
        for key, controller in self.controllers.items():
            try:
                controller.shutdown()
            except Exception as error:
                self.report_error(key, error)
            try:
                self.contexts[key].dispose()
            except Exception as error:
                self.report_error(key, error)
