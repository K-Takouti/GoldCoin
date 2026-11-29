import numpy as np
from PyQt6.QtCore import QObject,pyqtSignal
from matplotlib.lines import Line2D

from app.utils.utils_figure.manager_lines import ManagerLines
from app.utils.utils_figure.manager_tools import ManagerTools, MplCallback


class CrossHairTool(QObject):
    position_changed = pyqtSignal(float, float)
    position_cleared = pyqtSignal()

    def __init__(self, figure_widget):
        super().__init__(figure_widget)

        self.name_tool = "crosshair"

        self.fig = figure_widget.fig
        self.ax = figure_widget.ax
        self.mng_tools: ManagerTools = figure_widget.manager_tools
        self.mng_lines: ManagerLines = figure_widget.manager_lines

        self._selected_line_id: str | None = None
        self._selected_line: Line2D | None = None
        self._last_point: tuple[float, float] | None = None

        self._vline: Line2D | None = None
        self._hline: Line2D | None = None
        self._point: Line2D | None = None
        self._label = None

    def get_callbacks(self) -> dict[str, MplCallback]:
        return {
            "motion_notify_event": self.on_motion,
            "axes_leave_event": self.on_axes_leave,
            "figure_leave_event": self.on_figure_leave,
        }

    def activate(self, exclusive: bool = True):
        if exclusive:
            self.mng_tools.activate_exclusive(self.name_tool)
        else:
            self.mng_tools.activate(self.name_tool)

    def deactivate(self):
        self.mng_tools.deactivate(self.name_tool)

    def on_activate(self):
        self._ensure_artists()
        self.fig.canvas.draw_idle()
        self._connect_manager_signals()
        self._refresh_selected_line()
        self._hide_overlay()

    def on_deactivate(self):
        self._disconnect_manager_signals()
        self._selected_line_id = None
        self._selected_line = None
        self._hide_overlay()

    def _connect_manager_signals(self):
        self.mng_lines.selection_changed.connect(self._on_selection_changed)
        self.mng_lines.line_changed.connect(self._on_line_changed)
        self.mng_lines.line_removed.connect(self._on_line_changed)

    def _disconnect_manager_signals(self):
        for signal, slot in (
            (self.mng_lines.selection_changed, self._on_selection_changed),
            (self.mng_lines.line_changed, self._on_line_changed),
            (self.mng_lines.line_removed, self._on_line_changed),
        ):
            try:
                signal.disconnect(slot)
            except (TypeError, RuntimeError):
                pass

    def _ensure_artists(self):
        if self._vline in self.ax.lines:
            return
        self._vline = self._hline = self._point = self._label = None
        xlim = self.ax.get_xlim()
        ylim = self.ax.get_ylim()
        autoscalex = self.ax.get_autoscalex_on()
        autoscaley = self.ax.get_autoscaley_on()

        if self._vline is None:
            self._vline = self.ax.axvline(
                x=0.0,
                visible=False,
                color="0.25",
                linestyle="--",
                linewidth=1.0,
                zorder=1000,
            )

        if self._hline is None:
            self._hline = self.ax.axhline(
                y=0.0,
                visible=False,
                color="0.25",
                linestyle="--",
                linewidth=1.0,
                zorder=1000,
            )

        if self._point is None:
            self._point, = self.ax.plot(
                [],
                [],
                linestyle="",
                marker="o",
                markersize=6,
                markerfacecolor="white",
                markeredgecolor="0.10",
                markeredgewidth=1.5,
                visible=False,
                zorder=1001,
                scalex=False,
                scaley=False,
            )

        if self._label is None:
            self._label = self.ax.text(
                0.02,
                0.98,
                "",
                transform=self.ax.transAxes,
                ha="left",
                va="top",
                visible=False,
                zorder=1002,
                bbox={
                    "boxstyle": "round,pad=0.25",
                    "facecolor": "white",
                    "edgecolor": "0.75",
                    "alpha": 0.90,
                },
            )

        for artist in (self._vline, self._hline, self._point, self._label):
            self.fig.canvas._register_tool_artist(artist)
        self.ax.set_xlim(xlim)
        self.ax.set_ylim(ylim)
        self.ax.set_autoscalex_on(autoscalex)
        self.ax.set_autoscaley_on(autoscaley)

    def _hide_overlay(self):
        was_visible = any(
            artist is not None and artist.get_visible()
            for artist in (self._vline, self._hline, self._point, self._label)
        )

        if not was_visible:
            return

        for artist in (self._vline, self._hline, self._point, self._label):
            if artist is not None:
                artist.set_visible(False)

        self._last_point = None
        self.position_cleared.emit()
        self.fig.canvas.draw_idle()

    def _refresh_selected_line(self):
        model_line = self.mng_lines.get_single_selected_model_line()
        if model_line is None:
            self._selected_line_id = None
            self._selected_line = None
            return

        self._selected_line_id = model_line.id_line
        self._selected_line = model_line.line

    def _on_selection_changed(self):
        self._refresh_selected_line()
        self._hide_overlay()

    def _on_line_changed(self, line_id: str):
        if line_id != self._selected_line_id:
            return

        self._refresh_selected_line()
        self._hide_overlay()

    def on_axes_leave(self, event):
        if event.inaxes is not self.ax:
            return

        self._hide_overlay()

    def on_figure_leave(self, event):
        self._hide_overlay()

    def on_motion(self, event):
        if self.fig.canvas._pan_active:
            return
        if event.inaxes is not self.ax:
            self._hide_overlay()
            return

        if event.x is None or event.y is None:
            self._hide_overlay()
            return

        line = self._selected_line
        if line is None or not line.get_visible():
            self._hide_overlay()
            return

        point = self._find_nearest_point(line, event.x, event.y)
        if point is None:
            self._hide_overlay()
            return

        if point == self._last_point and self._point.get_visible():
            return

        x_data, y_data = point

        self._vline.set_xdata([x_data, x_data])
        self._hline.set_ydata([y_data, y_data])
        self._point.set_data([x_data], [y_data])
        self._label.set_text(f"x = {x_data:.6g}\ny = {y_data:.6g}")

        self._vline.set_visible(True)
        self._hline.set_visible(True)
        self._point.set_visible(True)
        self._label.set_visible(True)

        new_point = (x_data, y_data)
        if new_point != self._last_point:
            self._last_point = new_point
            self.position_changed.emit(x_data, y_data)

        self.fig.canvas.draw_idle()

    def _find_nearest_point(self, line: Line2D, mouse_x: float, mouse_y: float):
        points = line.get_xydata()
        if not len(points):
            return None
        points_px = self.ax.transData.transform(points)
        valid = np.isfinite(points_px).all(axis=1)
        if not np.any(valid):
            return None
        points = points[valid]
        delta = points_px[valid] - (mouse_x, mouse_y)
        dist2 = np.einsum("ij,ij->i", delta, delta)
        idx = int(np.argmin(dist2))
        return float(points[idx, 0]), float(points[idx, 1])
