from time import monotonic

from PyQt6.QtCore import QObject
from matplotlib.axes import Axes
from matplotlib.backend_bases import MouseButton

from app.utils.utils_figure.manager_tools import ManagerTools, MplCallback


class AutoScaleTool(QObject):
    def __init__(self, figure_widget):
        super().__init__(figure_widget)

        self.name_tool = "autoscale"

        self.fig = figure_widget.fig
        self.ax: Axes = figure_widget.ax
        self.figure_widget = figure_widget
        self.mng_tools: ManagerTools = figure_widget.manager_tools

        self._outside_click_count = 0
        self._last_outside_click_time = 0.0
        self._triple_click_timeout_s = 0.7

    def get_callbacks(self) -> dict[str, MplCallback]:
        return {
            "button_press_event": self.on_press,
        }

    def activate(self):
        self.mng_tools.activate(self.name_tool)

    def deactivate(self):
        self.mng_tools.deactivate(self.name_tool)

    def on_deactivate(self):
        self._reset_outside_clicks()

    def on_press(self, event):
        if event.button is MouseButton.MIDDLE and event.inaxes is self.ax:
            self._reset_outside_clicks()
            self.figure_widget.autoscale_to_data()
            return

        if event.inaxes is None and event.button is MouseButton.LEFT:
            now = monotonic()

            if now - self._last_outside_click_time <= self._triple_click_timeout_s:
                self._outside_click_count += 1
            else:
                self._outside_click_count = 1

            self._last_outside_click_time = now

            if self._outside_click_count >= 3:
                self._reset_outside_clicks()
                self.figure_widget.autoscale_to_data()
            return

        self._reset_outside_clicks()

    def _reset_outside_clicks(self):
        self._outside_click_count = 0
        self._last_outside_click_time = 0.0
