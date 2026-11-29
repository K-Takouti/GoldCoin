from uuid import uuid4
from itertools import cycle

import numpy as np
from matplotlib.lines import Line2D
from matplotlib.colors import to_hex

from goldcoin_gaussian.numerics import evaluate_gaussian
from app.models.plot import ModelLine, ModelLineBundle, ModelLineStyle


class GaussianRenderer:
    def __init__(self, canvas, residual_canvas, residual_axes, *, add_bundle):
        self.canvas = canvas
        self.add_bundle = add_bundle
        self.residual_canvas = residual_canvas
        self.residual_axes = residual_axes
        self.colors = cycle(("tab:orange", "tab:purple", "tab:green", "tab:pink", "tab:cyan"))

    def draw(self, record, source, tag):
        result = record.result
        center, sigma = result.values["center"], result.values["sigma"]
        x = np.unique(np.concatenate((
            np.linspace(result.options.xmin, result.options.xmax, 400),
            np.linspace(max(result.options.xmin, center - 4 * sigma),
                        min(result.options.xmax, center + 4 * sigma), 300),
            [center],
        )))
        y = evaluate_gaussian(x, result.values, result.reference)
        parameters = {"Fit": record.name, "Source": record.source_label,
                      "Range": f"{result.options.xmin:.6g} – {result.options.xmax:.6g}",
                      **{name.title(): value for name, value in result.values.items()},
                      "RMSE": result.rmse, "R²": result.r_squared}
        manager = self.canvas.manager_lines
        model = manager.get_model_line(record.line_id)
        if model is not None:
            manager.update_model_line(model.id_line, x, y, parameters, x_unit=source.x_unit)
            return
        color = next(self.colors)
        if to_hex(color) == to_hex(source.line.get_color()):
            color = next(self.colors)
        style = ModelLineStyle(color=color, linestyle="--", linewidth=2.2)
        model = ModelLine(id_line=record.line_id, source_line_id=record.source_id, fit_id=record.id,
                          parameters=parameters, linestyle=style, x_unit=source.x_unit,
                          line=Line2D(x, y, label=record.name, **style.mpl_line_style()))
        bundle = ModelLineBundle(id_bundle=str(uuid4()), tag=tag, model=record.name)
        bundle.add_model_line(model)
        limits = self.canvas.ax.get_xlim(), self.canvas.ax.get_ylim()
        self.add_bundle(bundle)
        self.canvas.ax.set_xlim(limits[0])
        self.canvas.ax.set_ylim(limits[1])
        self.canvas.draw_idle()

    def draw_residuals(self, result, background, foreground, source_points=None, *, x_unit=None):
        axes = self.residual_axes
        axes.clear()
        self.residual_canvas.figure.set_facecolor(background)
        axes.set_facecolor(background)
        if result is not None:
            x, residuals = result.x, result.residuals
            if source_points is not None:
                x, y = source_points.T
                residuals = y - evaluate_gaussian(x, result.values, result.reference)
                residuals = np.where((x >= result.options.xmin) & (x <= result.options.xmax), residuals, np.nan)
            axes.plot(x, residuals, color="tab:blue", linewidth=1)
            axes.axhline(0, color=foreground, linewidth=0.6)
            axes.set_xlabel(f"x ({x_unit})" if x_unit else "x", color=foreground, fontsize=8)
            axes.set_ylabel("Data − fit", color=foreground, fontsize=8)
        axes.tick_params(colors=foreground, labelsize=7)
        for spine in axes.spines.values():
            spine.set_color(foreground)
        self.residual_canvas.draw_idle()
