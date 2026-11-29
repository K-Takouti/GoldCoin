from PyQt6.QtCore import QTimer, pyqtSignal

from app.utils.utils_figure.tools_mpl.span_selector import SpanSelectorTool


class ExtensionRangeTool(SpanSelectorTool):
    active_changed = pyqtSignal(bool)
    region_selected = pyqtSignal(float, float)

    def __init__(self, figure_widget, name):
        super().__init__(figure_widget)
        self.name_tool = name
        self._previous_tool = "pan"

    def trigger(self, checked=False):
        if self.tm.is_active(self.name_tool):
            self.disable()
        else:
            self._previous_tool = next(
                (name for name in self.figure.canvas.interaction_tools if self.tm.is_active(name)), "pan")
            self.figure.canvas.set_interaction_tool(self.name_tool)

    def disable(self, event=None):
        active = self.tm.is_active(self.name_tool)
        super().disable(event)
        if active:
            self.figure.canvas.set_interaction_tool(self._previous_tool)

    def on_activate(self):
        super().on_activate()
        self.span_selector.minspan = 0
        self.active_changed.emit(True)

    def on_deactivate(self):
        super().on_deactivate()
        self.active_changed.emit(False)
        self.figure.canvas.draw_idle()

    def get_callbacks(self):
        callbacks = super().get_callbacks()
        callbacks["key_press_event"] = self.on_key_press
        return callbacks

    def on_key_press(self, event):
        if event.key == "escape":
            self.disable()
        else:
            self.span_selector.on_key_press(event)

    def on_span_selector(self, xmin, xmax):
        self.region_selected.emit(xmin, xmax)
        QTimer.singleShot(0, self.disable)
