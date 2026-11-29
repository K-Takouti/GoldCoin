import numpy as np

from PyQt6.QtCore import QObject, QTimer
from matplotlib.axes import Axes

from app.models.plot import ModelScrollZoom
from app.utils.utils_figure.manager_tools import ManagerTools, MplCallback


class ScrollZoomTool(QObject):
    def __init__(self, figure_widget, *, config: ModelScrollZoom | None = None):
        super().__init__(figure_widget)

        self.name_tool = "scrollzoom"

        self.fig = figure_widget.fig
        self.ax: Axes = figure_widget.ax
        self.mng_tools: ManagerTools = figure_widget.manager_tools

        self.config = config if config is not None else ModelScrollZoom()
        self._settle_timer = QTimer(self)
        self._settle_timer.setSingleShot(True)
        self._settle_timer.setInterval(150)
        self._settle_timer.timeout.connect(self._finish_scroll)

    @property
    def base_scale(self):
        return self.config.scale_factor

    @base_scale.setter
    def base_scale(self, value):
        self.config.scale_factor = value

    @property
    def min_span(self):
        return self.config.minimum_transformed_span

    @min_span.setter
    def min_span(self, value):
        self.config.minimum_transformed_span = value

    def get_callbacks(self) -> dict[str, MplCallback]:
        return {
            "scroll_event": self.on_scroll,
        }

    def enable(self, event=None):
        self.mng_tools.activate(self.name_tool)

    def disable(self, event=None):
        self.mng_tools.deactivate(self.name_tool)

    def on_deactivate(self):
        self._finish_scroll()

    def _finish_scroll(self):
        self._settle_timer.stop()
        canvas = self.fig.canvas
        if canvas._scroll_active:
            canvas._scroll_active = False
            canvas._invalidate_line_background()
            canvas.draw_idle()

    def on_scroll(self, event):
        if self.mng_tools.get_tool("selectlines").dragging:
            return
        if event.inaxes is not self.ax:
            return

        if event.xdata is None or event.ydata is None:
            return

        if event.step > 0:
            scale_factor = 1 / self.base_scale   # zoom in
        elif event.step < 0:
            scale_factor = self.base_scale       # zoom out
        else:
            return

        xlim = self.ax.get_xlim()
        ylim = self.ax.get_ylim()

        new_xlim = self._zoom_limits(
            xlim, event.xdata, scale_factor, axis=self.ax.xaxis
        ) if self.config.zoom_x else xlim
        new_ylim = self._zoom_limits(
            ylim, event.ydata, scale_factor, axis=self.ax.yaxis
        ) if self.config.zoom_y else ylim

        if new_xlim == xlim and new_ylim == ylim:
            return

        canvas = self.fig.canvas
        if not canvas._scroll_active:
            canvas._scroll_active = True
            canvas._invalidate_line_background()
        if new_xlim != xlim:
            self.ax.set_xlim(new_xlim)
        if new_ylim != ylim:
            self.ax.set_ylim(new_ylim)
        canvas.draw_idle()
        self._settle_timer.start()

    def _zoom_limits(
        self,
        limits: tuple[float, float],
        center: float,
        scale_factor: float,
        *,
        axis=None,
    ) -> tuple[float, float]:
        lo, hi = limits
        transform = None
        if axis is not None and axis.get_scale() != "linear":
            transform = axis.get_transform()
            lo, hi, center = transform.transform(np.asarray([lo, hi, center], dtype=float))

        new_lo = center - (center - lo) * scale_factor
        new_hi = center + (hi - center) * scale_factor

        minimum_span = max(
            self.min_span,
            np.finfo(float).eps * max(abs(new_lo), abs(new_hi), 1.0) * 128,
        )
        if abs(new_hi - new_lo) <= minimum_span:
            return limits

        if transform is not None:
            new_lo, new_hi = transform.inverted().transform(np.asarray([new_lo, new_hi]))
            if not np.isfinite(new_lo) or not np.isfinite(new_hi):
                return limits
        return (float(new_lo), float(new_hi))
