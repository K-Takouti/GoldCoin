import numpy as np
from matplotlib.transforms import Bbox
from matplotlib.path import Path
from matplotlib.backend_bases import MouseButton
from PyQt6.QtCore import QPoint

from app.utils.utils_figure.tools_mpl.span_selector import SpanSelectorTool


def intersects_visible_path(path, bounds):
    vertices = path.vertices
    finite = np.isfinite(vertices).all(axis=1)
    starts = np.flatnonzero(finite & ~np.r_[False, finite[:-1]])
    ends = np.flatnonzero(finite & ~np.r_[finite[1:], False]) + 1
    return any(Path(vertices[start:end]).intersects_bbox(bounds, filled=False)
               for start, end in zip(starts, ends))


class SelectLinesTool(SpanSelectorTool):
    def __init__(self, figure_widget):
        super().__init__(figure_widget, rectangle=True)
        self.name_tool = "selectlines"
        self.canvas = figure_widget
        self._press = None
        self._dragged = False
        self.selector_options = {
            "button": [MouseButton.RIGHT],
            "state_modifier_keys": {"square": "not-used", "center": "not-used"},
        }

    def get_callbacks(self):
        callbacks = super().get_callbacks()
        callbacks.update(button_press_event=self.on_press, motion_notify_event=self.on_motion,
                         button_release_event=self.on_release, figure_leave_event=self.cancel,
                         key_press_event=self.on_key)
        return callbacks

    def on_press(self, event):
        if event.button != MouseButton.RIGHT or event.inaxes is not self.ax:
            return
        self._press = event
        self._dragged = False
        self.tm.get_tool("scrollzoom")._finish_scroll()
        self.span_selector.press(event)

    @property
    def dragging(self):
        return self._press is not None

    def on_deactivate(self):
        self._press = None
        super().on_deactivate()

    def on_motion(self, event):
        if self._press is None:
            return
        self._dragged |= (event.x - self._press.x) ** 2 + (event.y - self._press.y) ** 2 >= 36
        self.span_selector.onmove(event)

    def on_release(self, event):
        if self._press is None or event.button != MouseButton.RIGHT:
            return
        press = self._press
        dragged = self._dragged or (event.x - press.x) ** 2 + (event.y - press.y) ** 2 >= 36
        self.span_selector.release(event)
        self._press = None
        if not dragged and event.inaxes is self.ax:
            line = self.canvas.manager_lines.find_line_at(event)
            ratio = self.canvas.device_pixel_ratio
            position = QPoint(round(event.x / ratio), round((self.figure.bbox.height - event.y) / ratio))
            self.canvas.line_context_requested.emit(line.id_line if line else None, self.canvas.mapToGlobal(position))
        self.span_selector.clear()
        self.canvas.draw_idle()

    def open_menu(self, event, *, allow_empty=False):
        if not allow_empty and not self.canvas.manager_lines.get_selected_line_ids():
            return
        ratio = self.canvas.device_pixel_ratio
        position = QPoint(round(event.x / ratio), round((self.figure.bbox.height - event.y) / ratio))
        self.canvas.line_selection_context_requested.emit(self.canvas.mapToGlobal(position))

    def cancel(self, event=None):
        self._press = None
        self._dragged = False
        self.span_selector.clear()
        self.canvas.draw_idle()

    def on_key(self, event):
        if event.key == "escape":
            self.cancel()
        else:
            self.span_selector.on_key_press(event)

    def _on_rectangle(self, press, release):
        corners = self.ax.transData.transform([
            (press.xdata, press.ydata), (release.xdata, release.ydata),
        ])
        bounds = Bbox.from_extents(*corners.min(axis=0), *corners.max(axis=0))
        targets = []
        for model in self.canvas.manager_lines.iter_visible_lines():
            line = model.line
            path = line.get_transform().transform_path(line.get_path())
            vertices = path.vertices
            inside = ((vertices[:, 0] >= bounds.xmin) & (vertices[:, 0] <= bounds.xmax)
                      & (vertices[:, 1] >= bounds.ymin) & (vertices[:, 1] <= bounds.ymax))
            connected = line.get_linestyle() not in ("None", "", " ")
            markers = line.get_marker() not in ("None", "", " ", None)
            if ((connected and intersects_visible_path(path, bounds))
                    or ((connected or markers) and np.any(inside))):
                targets.append(model.id_line)
                continue
            if model.errorbars is not None:
                for bar in model.errorbars.lines[2]:
                    if bar.get_visible() and any(
                        intersects_visible_path(bar.get_transform().transform_path(path), bounds)
                        for path in bar.get_paths()
                    ):
                        targets.append(model.id_line)
                        break
        modifiers = press.modifiers
        mode = "toggle" if modifiers & {"control", "ctrl"} else "add" if "shift" in modifiers else "replace"
        self.canvas.line_actions.select_many(targets, mode)
        self.span_selector.clear()
        self.canvas.draw_idle()
        self.open_menu(release)
