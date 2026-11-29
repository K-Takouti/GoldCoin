from dataclasses import asdict

import numpy as np

from app.models.plot import ModelLine
from app.utils.utils_figure.figure_custom import FigureCustom
from app.utils.utils_figure.manager_states import ManagerStates
from app.models.plot import ModelLineBundle



class ManagerFigure:
    def __init__(self, figure: FigureCustom):
        self.fig = figure
        self.ax = self.fig.ax


        self.pad_fraction = 0.05
        self.min_span = 1e-12

    # ---------------------------------------------------------
    # Artist attach / detach
    # ---------------------------------------------------------
    def add_model_line(self, model_line: ModelLine) -> bool:
        if not self.fig.add_line(model_line.line):
            return False

        model_line.line.set_gid(model_line.id_line)
        self.apply_line_visual_state(model_line, ManagerStates())
        return True

    def add_line_bundle(self, bundle: ModelLineBundle) -> None:
        for model_line in bundle.model_lines:
            self.add_model_line(model_line)

    def remove_model_line(self, model_line: ModelLine) -> None:
        if model_line.errorbars is not None:
            model_line.errorbars.remove()
            model_line.errorbars = None
        return self.fig.remove_line(model_line.line)

    def remove_line_bundle(self, bundle: ModelLineBundle) -> None:
        for model_line in bundle.model_lines:
            self.remove_model_line(model_line)

    # ---------------------------------------------------------
    # Visibility
    # ---------------------------------------------------------
    def set_model_line_visible(self, model_line: ModelLine, on: bool) -> None:
        model_line.line.set_visible(on)
        self.sync_errorbars(model_line)

    def set_line_bundle_visible(self, bundle: ModelLineBundle, on: bool) -> None:
        for model_line in bundle.model_lines:
            self.set_model_line_visible(model_line, on)

    # ---------------------------------------------------------
    # Autoscale from real model lines only
    # ---------------------------------------------------------
    def autoscale_model_lines(self, model_lines: list[ModelLine]) -> bool:
        xmin = xmax = ymin = ymax = None

        for model_line in model_lines:
            line = model_line.line
            if not line.get_visible():
                continue

            x = np.asarray(line.get_xdata(), dtype=float)
            y = np.asarray(line.get_ydata(), dtype=float)

            if x.size == 0 or y.size == 0:
                continue

            size = min(x.size, y.size)
            x = x[:size]
            y = y[:size]

            valid = np.isfinite(x) & np.isfinite(y)
            if self.ax.get_xscale() == "log":
                valid &= x > 0
            error = (np.asarray(model_line.uncertainty.standard_deviation)[:size]
                     if model_line.uncertainty is not None and model_line.linestyle.show_errors else np.zeros(size))
            if self.ax.get_yscale() == "log":
                valid &= y + error > 0
            if not np.any(valid):
                continue

            x = x[valid]
            y = y[valid]

            x_lo = float(np.min(x))
            x_hi = float(np.max(x))
            error = error[valid]
            bounds = np.concatenate((y, y - error, y + error))
            if self.ax.get_yscale() == "log":
                bounds = bounds[bounds > 0]
            y_lo = float(np.min(bounds))
            y_hi = float(np.max(bounds))

            xmin = x_lo if xmin is None else min(xmin, x_lo)
            xmax = x_hi if xmax is None else max(xmax, x_hi)
            ymin = y_lo if ymin is None else min(ymin, y_lo)
            ymax = y_hi if ymax is None else max(ymax, y_hi)

        if xmin is None:
            return False

        x0, x1 = self._expand_limits(xmin, xmax, self.ax.xaxis)
        y0, y1 = self._expand_limits(ymin, ymax, self.ax.yaxis)

        if self.ax.xaxis_inverted():
            x0, x1 = x1, x0
        if self.ax.yaxis_inverted():
            y0, y1 = y1, y0

        x_changed = self.ax.get_xlim() != (x0, x1)
        y_changed = self.ax.get_ylim() != (y0, y1)
        if not x_changed and not y_changed:
            return False
        if x_changed:
            self.ax.set_xlim(x0, x1)
        if y_changed:
            self.ax.set_ylim(y0, y1)
        return True

    def _expand_limits(self, lo: float, hi: float, axis=None) -> tuple[float, float]:
        if axis is not None and axis.get_scale() == "log":
            transform = axis.get_transform()
            bounds = self._expand_limits(*transform.transform([lo, hi]))
            return tuple(transform.inverted().transform(bounds))
        if lo > hi:
            lo, hi = hi, lo

        if lo == hi:
            half_span = max(abs(lo) * self.pad_fraction, 1.0 * self.pad_fraction, self.min_span)
            return lo - half_span, hi + half_span

        pad = max((hi - lo) * self.pad_fraction, self.min_span)
        return lo - pad, hi + pad

    # ---------------------------------------------------------
    # Visual state
    # ---------------------------------------------------------
    def build_line_style(self, model_line: ModelLine, state: ManagerStates) -> dict:
        style = model_line.linestyle.mpl_line_and_marker_style()

        if state.is_selected(model_line.id_line):
            style.update(model_line.linestyle.mpl_line_selected_overlay())
            style["markersize"] = model_line.linestyle.markersize + 2

        elif model_line.id_line == state.hovered_line_id:
            style.update(model_line.linestyle.mpl_line_hovered_overlay())
            style["markersize"] = model_line.linestyle.markersize * 1.2

        return style

    def apply_line_visual_state(self, model_line: ModelLine, state: ManagerStates) -> None:
        model_line.line.update(self.build_line_style(model_line, state))
        self.sync_errorbars(model_line, state)

    def sync_errorbars(self, model, state=None):
        if model.errorstyle is not None:
            model.errorstyle.ecolor = model.linestyle.color
        visible = model.line.get_visible() and model.linestyle.show_errors and model.uncertainty is not None
        if not visible:
            if model.errorbars is not None:
                for artist in (*model.errorbars.lines[1], *model.errorbars.lines[2]):
                    artist.set_visible(False)
            return
        x, y = model.line.get_xydata().T
        error = np.asarray(model.uncertainty.standard_deviation)
        style = model.errorstyle
        selected = state is not None and state.is_selected(model.id_line)
        hovered = state is not None and state.hovered_line_id == model.id_line
        width = style.elinewidth + 1 if selected else style.elinewidth * (1.5 if hovered else 1)
        if model.errorbars is not None and bool(model.errorbars.lines[1]) != (style.capsize > 0):
            model.errorbars.remove()
            model.errorbars = None
        if model.errorbars is None:
            model.errorbars = self.ax.errorbar(x, y, yerr=error, fmt="none", **asdict(style))
        caps, bars = model.errorbars.lines[1:]
        for cap, values in zip(caps, (y - error, y + error)):
            cap.set_data(x, values)
            cap.set(color=model.linestyle.color, markeredgecolor=model.linestyle.color,
                    markersize=2 * style.capsize, markeredgewidth=style.capthick,
                    alpha=style.alpha, zorder=style.zorder, visible=True)
        for bar in bars:
            bar.set_segments(np.stack((np.column_stack((x, y - error)),
                                       np.column_stack((x, y + error))), axis=1))
            bar.set(color=model.linestyle.color, linewidth=width,
                    alpha=style.alpha, zorder=style.zorder, visible=True)
