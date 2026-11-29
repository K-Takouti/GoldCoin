import numpy as np
from PyQt6.QtCore import QObject
from matplotlib.widgets import RectangleSelector, SpanSelector
from matplotlib.colors import to_rgba


class SpanSelectorTool(QObject):
    def __init__(self, figure_widget, *, rectangle=False):
        super().__init__(figure_widget)
        self.name_tool = "zoom" if rectangle else "spanselector"
        self.figure = figure_widget.fig
        self.ax = figure_widget.ax
        self.tm = figure_widget.manager_tools
        self.lines = None
        self.span_selector = None
        self._rectangle = rectangle
        self.selector_options = {}

    def get_callbacks(self):
        selector = self.span_selector
        if selector is None:
            return {}
        return {
            "motion_notify_event": selector.onmove,
            "button_press_event": selector.press,
            "button_release_event": selector.release,
            "key_press_event": selector.on_key_press,
            "key_release_event": selector.on_key_release,
            "scroll_event": selector.on_scroll,
        }

    def enable(self, event=None):
        self.tm.activate_exclusive(self.name_tool)

    def disable(self, event=None):
        self.tm.deactivate(self.name_tool)

    def selection_props(self):
        color = self.figure.fig_style.selection_color
        return dict(facecolor=to_rgba(color, 0.22), edgecolor=color, linewidth=1.2)

    def on_activate(self):
        if self.span_selector is None:
            options = dict(useblit=False, button=[1], props=self.selection_props())
            if not self._rectangle:
                options["minspan"] = 0.05
            options.update(self.selector_options)
            if self._rectangle:
                self.span_selector = RectangleSelector(
                    self.ax, self._on_rectangle, minspanx=6, minspany=6,
                    spancoords="pixels", **options,
                )
            else:
                self.span_selector = SpanSelector(
                    self.ax, self.on_span_selector, "horizontal", **options,
                )
            self.span_selector.disconnect_events()
            for artist in self.span_selector.artists:
                artist.set_zorder(1100)
                self.figure.canvas._register_tool_artist(artist)
        self.span_selector.set_active(True)

    def on_deactivate(self):
        if self.span_selector is not None:
            self.span_selector.clear()
            self.span_selector.set_active(False)
            for artist in self.span_selector.artists:
                artist.remove()
            self.span_selector = None
        self.lines = None

    def trigger(self, sender=None, event=None, data=None):
        self.tm.toggle_active(self.name_tool, exclusive=True)

    def _set_limits(self, xmin, xmax, ymin, ymax):
        self.ax.set_xlim((xmax, xmin) if self.ax.xaxis_inverted() else (xmin, xmax))
        self.ax.set_ylim((ymax, ymin) if self.ax.yaxis_inverted() else (ymin, ymax))
        self.span_selector.clear()
        self.figure.canvas.draw_idle()

    def _on_rectangle(self, press, release):
        self._set_limits(
            min(press.xdata, release.xdata), max(press.xdata, release.xdata),
            min(press.ydata, release.ydata), max(press.ydata, release.ydata),
        )

    def on_span_selector(self, xmin, xmax):
        self.lines = [model.line for model in self.figure.canvas.manager_lines.iter_visible_lines()]
        ymin = ymax = None
        for line in self.lines:
            points = line.get_xydata()
            region = points[(points[:, 0] >= xmin) & (points[:, 0] <= xmax)]
            values = region[np.isfinite(region).all(axis=1), 1]
            if values.size:
                ymin = float(values.min()) if ymin is None else min(ymin, float(values.min()))
                ymax = float(values.max()) if ymax is None else max(ymax, float(values.max()))
        if ymin is not None:
            ymin, ymax = self.figure.canvas.manager_figure._expand_limits(ymin, ymax)
            self._set_limits(xmin, xmax, ymin, ymax)
        else:
            self.span_selector.clear()
