from PyQt6.QtCore import QObject
from matplotlib.backend_bases import MouseButton

from app.utils.utils_figure.manager_lines import ManagerLines
from app.utils.utils_figure.manager_tools import ManagerTools, MplCallback


class PickLine(QObject):
    def __init__(self, figure_widget):
        super().__init__(figure_widget)
        self.name_tool = "pickline"
        self.canvas = figure_widget
        self.ax = figure_widget.ax
        self.mng_tools: ManagerTools = figure_widget.manager_tools
        self.mng_lines: ManagerLines = figure_widget.manager_lines
        self._press = None

    def get_callbacks(self) -> dict[str, MplCallback]:
        return {
            "button_press_event": self.on_button_press,
            "motion_notify_event": self.on_motion,
            "button_release_event": self.on_button_release,
            "figure_leave_event": self.on_deactivate,
        }

    def activate(self):
        self.mng_tools.activate(self.name_tool)

    def deactivate(self):
        self.mng_tools.deactivate(self.name_tool)

    def on_deactivate(self, event=None):
        self._press = None

    def on_button_press(self, event):
        self._press = event if event.button == MouseButton.LEFT and event.inaxes is self.ax else None

    def on_motion(self, event):
        if self._press is not None:
            if (event.x - self._press.x) ** 2 + (event.y - self._press.y) ** 2 >= 36:
                self._press = None

    def on_button_release(self, event):
        press, self._press = self._press, None
        if press is None or event.button != MouseButton.LEFT or event.inaxes is not self.ax:
            return
        if (event.x - press.x) ** 2 + (event.y - press.y) ** 2 >= 36:
            return

        self.select_at(event, press.modifiers)

    def select_at(self, event, modifiers):
        model_line = self.mng_lines.find_line_at(event)
        mode = "toggle" if modifiers & {"control", "ctrl"} else "add" if "shift" in modifiers else "single"
        self.canvas.line_actions.select(model_line.id_line if model_line else None, mode)
        if model_line is not None:
            self.canvas.line_activated.emit(model_line.id_line)
