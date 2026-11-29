import numpy as np
from PyQt6.QtCore import QObject, QTimer
from matplotlib.lines import Line2D
from scipy.signal import argrelextrema

from app.utils.utils_figure.manager_lines import ManagerLines
from app.utils.utils_figure.manager_tools import ManagerTools, MplCallback


class ExtremaTool(QObject):
    def __init__(self, figure_widget, order: int = 1):
        super().__init__(figure_widget)

        self.name_tool = "extrema"

        self.fig = figure_widget.fig
        self.ax = figure_widget.ax
        self.mng_tools: ManagerTools = figure_widget.manager_tools
        self.mng_lines: ManagerLines = figure_widget.manager_lines

        self.order = max(1, int(order))
        self.hover_radius_px = 10

        self._marker_artists: list[Line2D] = []
        self._point_groups: list[dict] = []   # [{"points": Nx2 array, "color": color}, ...]
        self._refresh_pending = False
        self._hover_key: tuple[float, float] | None = None

        self._hover_annotation = self.ax.annotate(
            "",
            (0.0, 0.0),
            xytext=(8, 10),
            textcoords="offset points",
            ha="left",
            va="bottom",
            fontsize=7,
            color="white",
            visible=False,
            zorder=901,
            bbox=dict(
                boxstyle="round,pad=0.25",
                facecolor="black",
                edgecolor="none",
                alpha=0.85,
            ),
        )
        self.fig.canvas._register_tool_artist(self._hover_annotation)

    def get_callbacks(self) -> dict[str, MplCallback]:
        return {
            "motion_notify_event": self.on_motion,
            "axes_leave_event": self.on_axes_leave,
            "figure_leave_event": self.on_figure_leave,
        }

    def activate(self):
        self.mng_tools.activate(self.name_tool)

    def deactivate(self):
        self.mng_tools.deactivate(self.name_tool)

    def on_activate(self):
        self._connect_manager_signals()
        self.refresh()

    def on_deactivate(self):
        self._disconnect_manager_signals()
        self._refresh_pending = False
        self._hover_key = None
        self._clear_overlay(draw=False)
        self._hide_annotation(draw=False)
        self.fig.canvas.draw_idle()

    # --------------------------------------------------------- public
    def refresh(self):
        self._clear_overlay(draw=False)
        self._hide_annotation(draw=False)

        for model_line in self.mng_lines.iter_lines():
            line = model_line.line
            if not line.get_visible():
                continue

            min_points, max_points = self._find_extrema_points(line)
            color = line.get_color()

            self._add_marker_group(min_points, color=color)
            self._add_marker_group(max_points, color=color)

        self.fig.canvas.draw_idle()

    def schedule_refresh(self, *_):
        if self._refresh_pending:
            return

        self._refresh_pending = True
        QTimer.singleShot(0, self._flush_refresh)

    # --------------------------------------------------------- hover
    def on_motion(self, event):
        if self.fig.canvas._pan_active:
            return
        if event.inaxes is not self.ax or event.x is None or event.y is None:
            self._hide_annotation()
            return

        hit = self._find_hovered_extremum(event.x, event.y)
        if hit is None:
            self._hide_annotation()
            return

        x_val, y_val, color = hit
        key = (x_val, y_val)

        if self._hover_key == key and self._hover_annotation.get_visible():
            return

        self._hover_key = key
        self._hover_annotation.xy = (x_val, y_val)
        self._hover_annotation.set_text(f"({x_val:.3g}, {y_val:.3g})")
        self._hover_annotation.get_bbox_patch().set_facecolor(color)
        self._hover_annotation.set_visible(True)
        self.fig.canvas.draw_idle()

    def on_axes_leave(self, event):
        if event.inaxes is self.ax:
            self._hide_annotation()

    def on_figure_leave(self, event):
        self._hide_annotation()

    def _find_hovered_extremum(self, mouse_x: float, mouse_y: float):
        best = None
        best_dist2 = self.hover_radius_px ** 2

        mouse_px = np.array([mouse_x, mouse_y], dtype=float)

        for group in self._point_groups:
            points = group["points"]
            if len(points) == 0:
                continue

            pts_px = self.ax.transData.transform(points)
            delta = pts_px - mouse_px
            dist2 = np.einsum("ij,ij->i", delta, delta)
            idx = int(np.argmin(dist2))
            d2 = float(dist2[idx])

            if d2 <= best_dist2:
                best_dist2 = d2
                best = (
                    float(points[idx, 0]),
                    float(points[idx, 1]),
                    group["color"],
                )

        return best

    def _hide_annotation(self, draw: bool = True):
        if not self._hover_annotation.get_visible():
            return

        self._hover_key = None
        self._hover_annotation.set_visible(False)

        if draw:
            self.fig.canvas.draw_idle()

    # --------------------------------------------------------- data / draw
    def _find_extrema_points(self, line: Line2D) -> tuple[np.ndarray, np.ndarray]:
        empty = np.empty((0, 2), dtype=float)

        x = np.asarray(line.get_xdata(), dtype=float)
        y = np.asarray(line.get_ydata(), dtype=float)

        if x.size == 0 or y.size == 0:
            return empty, empty

        size = min(x.size, y.size)
        x = x[:size]
        y = y[:size]

        valid = np.isfinite(x) & np.isfinite(y)
        if not np.any(valid):
            return empty, empty

        runs = np.split(np.flatnonzero(valid), np.flatnonzero(np.diff(np.flatnonzero(valid)) != 1) + 1)
        min_idx = np.concatenate([run[argrelextrema(y[run], np.less, order=self.order)[0]] for run in runs])
        max_idx = np.concatenate([run[argrelextrema(y[run], np.greater, order=self.order)[0]] for run in runs])

        min_points = empty if min_idx.size == 0 else np.column_stack((x[min_idx], y[min_idx]))
        max_points = empty if max_idx.size == 0 else np.column_stack((x[max_idx], y[max_idx]))

        return min_points, max_points

    def _add_marker_group(self, points: np.ndarray, color):
        if len(points) == 0:
            return

        artist, = self.ax.plot(
            points[:, 0],
            points[:, 1],
            linestyle="",
            marker="o",
            markersize=5,
            markerfacecolor=color,
            markeredgecolor="white",
            markeredgewidth=0.9,
            visible=True,
            zorder=900,
            scalex=False,
            scaley=False,
        )

        self._marker_artists.append(artist)
        self._point_groups.append({
            "points": points,
            "color": color,
        })

    def _clear_overlay(self, draw: bool = False):
        for artist in self._marker_artists:
            try:
                artist.remove()
            except ValueError:
                pass
        self._marker_artists.clear()
        self._point_groups.clear()

        if draw:
            self.fig.canvas.draw_idle()

    # --------------------------------------------------------- signal wiring
    def _flush_refresh(self):
        if not self._refresh_pending:
            return
        self._refresh_pending = False
        if not self.mng_tools.is_active(self.name_tool):
            return
        self.refresh()

    def _connect_manager_signals(self):
        self.mng_lines.line_added.connect(self.schedule_refresh)
        self.mng_lines.line_removed.connect(self.schedule_refresh)
        self.mng_lines.line_changed.connect(self.schedule_refresh)
        self.mng_lines.bundle_added.connect(self.schedule_refresh)
        self.mng_lines.bundle_removed.connect(self.schedule_refresh)
        self.mng_lines.bundle_changed.connect(self.schedule_refresh)

    def _disconnect_manager_signals(self):
        for signal in (
            self.mng_lines.line_added,
            self.mng_lines.line_removed,
            self.mng_lines.line_changed,
            self.mng_lines.bundle_added,
            self.mng_lines.bundle_removed,
            self.mng_lines.bundle_changed,
        ):
            try:
                signal.disconnect(self.schedule_refresh)
            except (TypeError, RuntimeError):
                pass
