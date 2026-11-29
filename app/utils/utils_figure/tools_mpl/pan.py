from PyQt6.QtCore import QObject, QTimer
from matplotlib.backend_bases import MouseButton
from matplotlib.axes import Axes

from app.utils.utils_figure.manager_tools import ManagerTools, MplCallback


class PanTool(QObject):
    def __init__(self, figure_widget):
        super().__init__(figure_widget)

        self.name_tool = "pan"

        self.fig = figure_widget.fig
        self.ax: Axes = figure_widget.ax
        self.mng_tools: ManagerTools = figure_widget.manager_tools

        self._press_xy: tuple[float, float] | None = None
        self._is_panning = False
        self._pan_ax: Axes | None = None
        self._drag_threshold_px = 6
        self._pending_motion = None
        self._frame_timer = QTimer(self)
        self._frame_timer.setSingleShot(True)
        self._frame_timer.setInterval(16)
        self._frame_timer.timeout.connect(self._flush_motion)

    def get_callbacks(self) -> dict[str, MplCallback]:
        return {
            "button_press_event": self.on_press,
            "motion_notify_event": self.on_motion,
            "button_release_event": self.on_release,
            "figure_leave_event": self.on_leave,
        }

    def activate(self, exclusive: bool = False):
        if exclusive:
            self.mng_tools.activate_exclusive(self.name_tool)
        else:
            self.mng_tools.activate(self.name_tool)

    def deactivate(self):
        self.mng_tools.deactivate(self.name_tool)

    def on_deactivate(self):
        self.on_leave()

    def on_leave(self, event=None):
        if self._is_panning and self._pan_ax is not None:
            self._flush_motion()
            self._pan_ax.end_pan()

        self._reset_gesture()

    def _reset_gesture(self):
        self._frame_timer.stop()
        self._pending_motion = None
        if self._is_panning:
            self.fig.canvas._pan_active = False
            self.fig.canvas._invalidate_line_background()
            self.fig.canvas.draw_idle()
        self._press_xy = None
        self._is_panning = False
        self._pan_ax = None

    def on_press(self, event):
        if event.button is not MouseButton.LEFT:
            return

        if event.inaxes != self.ax:
            return

        if event.x is None or event.y is None:
            return

        if not self.ax.get_navigate():
            return

        if not self.ax.can_pan():
            return

        self.on_leave()
        self._press_xy = (event.x, event.y)
        self._is_panning = False
        self._pan_ax = None

    def on_motion(self, event):
        if self._press_xy is None:
            return

        if event.x is None or event.y is None:
            return

        buttons = getattr(event, "buttons", None)
        if buttons is not None and MouseButton.LEFT not in buttons:
            self.on_leave()
            return

        if not self._is_panning:
            dx = event.x - self._press_xy[0]
            dy = event.y - self._press_xy[1]
            dist2 = dx * dx + dy * dy

            if dist2 < self._drag_threshold_px ** 2:
                return

            self._pan_ax = self.ax
            self._pan_ax.start_pan(self._press_xy[0], self._press_xy[1], MouseButton.LEFT)
            self._is_panning = True
            self.fig.canvas._pan_active = True
            self.fig.canvas._invalidate_line_background()

        key = event.key if event.key in ("x", "y") else None
        if event.modifiers == {"ctrl"}:
            key = "control"
        elif event.modifiers == {"shift"}:
            key = "shift"
        self._pending_motion = (key, event.x, event.y)
        if not self._frame_timer.isActive():
            self._frame_timer.start()

    def _flush_motion(self):
        self._frame_timer.stop()
        if self._pending_motion is None or self._pan_ax is None:
            return
        key, x, y = self._pending_motion
        self._pending_motion = None
        self._pan_ax.drag_pan(MouseButton.LEFT, key, x, y)
        self.fig.canvas.draw_idle()

    def on_release(self, event):
        if event.button is not MouseButton.LEFT:
            return

        self.on_leave()
