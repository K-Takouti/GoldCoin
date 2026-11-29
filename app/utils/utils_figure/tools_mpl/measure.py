from PyQt6.QtCore import QObject
from matplotlib.backend_bases import MouseButton


class MeasureTool(QObject):
    def __init__(self, canvas):
        super().__init__(canvas)
        self.name_tool = "measure"
        self.canvas = canvas
        self.ax = canvas.ax
        self._start = None
        self.line = None
        self.label = None

    def get_callbacks(self):
        return {
            "button_press_event": self.on_press,
            "motion_notify_event": self.on_motion,
            "button_release_event": self.on_release,
            "figure_leave_event": self.clear,
            "key_press_event": self.on_key,
        }

    def on_activate(self):
        self.line, = self.ax.plot([], [], marker="+", linestyle="--", linewidth=1.2, zorder=1100)
        self.label = self.ax.text(0.02, 0.98, "", transform=self.ax.transAxes,
                                  va="top", zorder=1101)
        for artist in (self.line, self.label):
            self.canvas._register_tool_artist(artist)
        self.apply_style()

    def apply_style(self):
        if self.line is not None:
            self.line.set_color(self.canvas.fig.fig_style.selection_color)
            self.label.set_color(self.canvas.fig.fig_style.foreground_color)

    def on_deactivate(self):
        self._start = None
        for artist in (self.line, self.label):
            artist.remove()
        self.line = self.label = None
        self.canvas._invalidate_line_background()
        self.canvas.draw_idle()

    def clear(self, event=None):
        self._start = None
        self.line.set_data([], [])
        self.label.set_text("")
        self.canvas.draw_idle()

    def on_key(self, event):
        if event.key == "escape":
            self.clear()

    def on_press(self, event):
        if event.button == MouseButton.LEFT and event.inaxes is self.ax:
            self._start = (event.xdata, event.ydata)
            self.on_motion(event)

    def on_motion(self, event):
        if self._start is None or event.inaxes is not self.ax:
            return
        x, y = self._start
        self.line.set_data([x, event.xdata], [y, event.ydata])
        self.label.set_text(f"Δx = {event.xdata - x:.6g}   Δy = {event.ydata - y:.6g}")
        self.canvas.draw_idle()

    def on_release(self, event):
        if event.button == MouseButton.LEFT:
            self.on_motion(event)
            self._start = None
