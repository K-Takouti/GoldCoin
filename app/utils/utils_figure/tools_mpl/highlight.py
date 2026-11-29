from PyQt6.QtCore import QObject

from app.utils.utils_figure.manager_lines import ManagerLines
from app.utils.utils_figure.manager_tools import ManagerTools, MplCallback


class HighlightLine(QObject):

    def __init__(self, figure_widget):
        super().__init__(figure_widget)

        self.name_tool = "highlight"
        self.ax = figure_widget.ax
        self.mng_tools: ManagerTools = figure_widget.manager_tools
        self.mng_lines: ManagerLines = figure_widget.manager_lines

        self._current_line = None

    def get_callbacks(self) -> dict[str, MplCallback]:
        return {
            "motion_notify_event": self.on_motion,
            "figure_leave_event": self.on_deactivate,
        }

    def activate(self):
        self.mng_tools.activate(self.name_tool)

    def deactivate(self):
        self.mng_tools.deactivate(self.name_tool)

    def on_deactivate(self, event=None):
        self.mng_lines.set_hovered_line(None)
        self._current_line = None

    def get_current_gid(self):
        if self._current_line is None:
            return None
        return self._current_line.get_gid()

    def _find_hovered_line(self, event):
        model = self.mng_lines.find_line_at(event)
        return model.line if model is not None else None

    def on_motion(self, event):
        pan = self.mng_tools.get_tool("pan")
        if pan is not None and pan._is_panning:
            return
        hovered_line = self._find_hovered_line(event)
        gid = None if hovered_line is None else hovered_line.get_gid()

        self.mng_lines.set_hovered_line(gid)
        self._current_line = hovered_line
