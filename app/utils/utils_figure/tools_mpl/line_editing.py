from app.utils.utils_figure.tools_mpl.span_selector import SpanSelectorTool


LINE_EDITING_TOOLS = {
    "keep_portion": ("Keep selected portion", "keep"),
    "remove_portion": ("Remove selected portion", "remove"),
}


class LineEditingTool(SpanSelectorTool):
    def __init__(self, canvas, name, operation):
        super().__init__(canvas)
        self.name_tool = name
        self.operation = operation
        self.canvas = canvas
        self.target = None
        self.selector_options = {"minspan": 0}

    def get_callbacks(self):
        callbacks = super().get_callbacks()
        callbacks.update(button_press_event=self.on_press, key_press_event=self.on_key,
                         figure_leave_event=self.cancel)
        return callbacks

    def on_press(self, event):
        self.target = None
        if event.button != 1 or event.inaxes is not self.ax:
            return
        model = self.canvas.manager_lines.get_single_selected_model_line()
        if model is None or not model.line.get_visible():
            return
        self.target = (model, model.line.get_xdata(), model.line.get_ydata())
        self.span_selector.press(event)

    def on_key(self, event):
        if event.key == "escape":
            self.cancel()
        else:
            self.span_selector.on_key_press(event)

    def cancel(self, event=None):
        self.target = None
        self.span_selector.clear()
        self.canvas.draw_idle()

    def on_deactivate(self):
        self.target = None
        super().on_deactivate()

    def on_span_selector(self, xmin, xmax):
        target, self.target = self.target, None
        if target is not None:
            model, x, y = target
            manager = self.canvas.manager_lines
            if (manager.get_model_line(model.id_line) is model
                    and model.line.get_xdata() is x and model.line.get_ydata() is y):
                manager.edit_line_segment(model.id_line, self.operation, xmin, xmax)
        self.span_selector.clear()
        self.canvas.draw_idle()
