# --- Extern
from matplotlib.figure import Figure as MatplotlibFigure
from matplotlib.lines import Line2D
import matplotlib.ticker as ticker

# --- App
from app.models.plot import ModelFigStyle, x_unit_label


class FigureCustom(MatplotlibFigure):
    """
    Single-axes Matplotlib figure with configurable appearance.

    Manages Line2D objects through add_line(), update_line(), and
    remove_line(). These methods return False for invalid ownership.

    Limits stay fixed unless autoscale=True or fit_lines() is called.
    clear_plot() resets the axes and reapplies the current style.

    Intended for linear axes. No direct Qt dependency.
    The caller requests redraws through the attached canvas.
    """

    def __init__(self, *, fig_style: ModelFigStyle | None = None):
        super().__init__()

        self.fig_style = fig_style if fig_style is not None else ModelFigStyle()

        self.set_dpi(self.fig_style.dpi)
        self.ax = self.add_subplot(111)
        self.ax.set_autoscale_on(False)
        self._unit_label = None

        self.apply_style()

    # ------------------------------------------------------------------ Clearing
    def clear_plot(self) -> None:
        """Reset axes contents and state, then reapply the current style."""
        self.ax.clear()
        self.ax.set_autoscale_on(False)
        self._unit_label = None
        self.apply_style()

    # ------------------------------------------------------------------ Lines
    def _check_line(self, line: Line2D) -> bool:
        return isinstance(line, Line2D) and line in self.ax.lines

    def add_line(
        self,
        line: Line2D,
        *,
        autoscale: bool = False,
    ) -> bool:
        """Attach a line; return False if invalid or already attached."""
        if not isinstance(line, Line2D):
            return False

        if line.axes is not None or line.get_figure() is not None:
            return False

        self.ax.add_line(line)

        if autoscale:
            self.fit_lines()

        return True

    def update_line(
        self,
        line: Line2D,
        x,
        y,
        *,
        autoscale: bool = False,
    ) -> bool:
        """Replace line data; return False if the line is not managed here."""
        if not self._check_line(line):
            return False

        line.set_data(x, y)

        if autoscale:
            self.fit_lines()

        return True

    def remove_line(
        self,
        line: Line2D,
        *,
        autoscale: bool = False,
    ) -> bool:
        """Remove a line; return False if the line is not managed here."""
        if not self._check_line(line):
            return False

        line.remove()

        if autoscale:
            self.fit_lines()

        return True

    # ------------------------------------------------------------------ View
    def set_x_units(self, units):
        self.fig_style.label_text = x_unit_label(units)
        self._unit_label.set_text(self.fig_style.label_text)

    def fit_lines(self) -> None:
        """Fit existing lines; preserve current limits if no lines remain."""
        if not self.ax.lines:
            return

        self.ax.relim()
        self.ax.set_autoscale_on(True)

        try:
            self.ax.autoscale_view()
        finally:
            self.ax.set_autoscale_on(False)

    # ------------------------------------------------------------------ Appearance
    def draw(self, renderer):
        if self.fig_style.layout == "fixed":
            m = self.fig_style
            ratio = self.canvas.device_pixel_ratio
            width = max(self.bbox.width / ratio, m.minimum_width)
            height = max(self.bbox.height / ratio, m.minimum_height)
            self.ax.set_position((
                m.left_padding / width,
                m.bottom_padding / height,
                1 - (m.left_padding + m.right_padding) / width,
                1 - (m.bottom_padding + m.top_padding) / height,
            ))
        super().draw(renderer)

    def apply_style(self) -> None:
        """Apply style settings without clearing data or requesting a redraw."""
        m = self.fig_style
        color = m.foreground_color

        # --- Figure
        self.set_facecolor(m.facecolor)
        self.set_frameon(m.frameon)
        self.set_layout_engine("none" if m.layout == "fixed" else m.layout)
        self.ax.set_in_layout(m.layout != "fixed")

        # --- Axes
        self.ax.set_facecolor(m.axes_facecolor)
        self.ax.patch.set_visible(m.axes_patch_visible)
        if self.ax.get_xscale() != m.x_scale:
            self.ax.set_xscale(m.x_scale)
        if self.ax.get_yscale() != m.y_scale:
            self.ax.set_yscale(m.y_scale)

        # --- Tick placement
        for axis, nbins in (
            (self.ax.xaxis, m.xmajor_nbins),
            (self.ax.yaxis, m.ymajor_nbins),
        ):
            if axis.get_scale() == "linear":
                axis.set_major_locator(ticker.MaxNLocator(
                    nbins=nbins, min_n_ticks=3,
                    steps=[1, 2, 2.5, 5, 10], prune=m.major_prune,
                ))
                formatter = ticker.ScalarFormatter(useOffset=True, useMathText=True)
                formatter.set_scientific(True)
                formatter.set_powerlimits((m.scientific_lower_limit, m.scientific_upper_limit))
                axis.set_major_formatter(formatter)
            elif axis.get_scale() == "log":
                axis.set_major_locator(ticker.LogLocator(base=10, numticks=nbins))
                axis.set_major_formatter(ticker.LogFormatterSciNotation(base=10))
            axis.get_offset_text().set_color(color)
            axis.get_offset_text().set_fontsize(m.offset_text_size)
            axis.get_offset_text().set_fontfamily(m.font_family)
            axis.label.set(color=color, fontsize=m.axis_labelsize,
                           fontfamily=m.font_family, fontweight="normal")
            axis.labelpad = m.axis_label_padding

        if m.minor_ticks_visible:
            self.ax.minorticks_on()
        else:
            self.ax.minorticks_off()

        # --- Grid
        self.ax.set_axisbelow(True)
        self.ax.grid(False, which="both")

        if m.grid_visible:
            self.ax.grid(
                True,
                which=m.grid_which,
                linestyle=m.grid_linestyle,
                linewidth=m.grid_linewidth,
                color=m.grid_color,
                alpha=m.grid_alpha,
            )

        # --- Spines
        for spine in self.ax.spines.values():
            spine.set_linewidth(m.spine_linewidth)
            spine.set_zorder(m.spine_zorder)
            spine.set_color(m.spine_color)

        # --- Tick appearance
        self.ax.tick_params(
            axis=m.tick_axis,
            which="both",
            direction=m.tick_direction,
            color=m.spine_color,
            labelcolor=color,
            zorder=m.tick_zorder,
        )
        self.ax.tick_params(
            axis=m.tick_axis,
            which="major",
            length=m.major_tick_length,
            width=m.major_tick_width,
            labelsize=m.tick_labelsize,
            pad=m.label_padding,
        )
        self.ax.tick_params(
            axis=m.tick_axis,
            which="minor",
            length=m.minor_tick_length,
            width=m.minor_tick_width,
        )

        for label in (*self.ax.get_xticklabels(), *self.ax.get_yticklabels()):
            label.set_fontfamily(m.font_family)
            label.set_fontweight("normal")
        for location in ("left", "center", "right"):
            self.ax.set_title(self.ax.get_title(loc=location), loc=location,
                              color=color, fontsize=m.title_size,
                              fontfamily=m.font_family, fontweight="normal",
                              pad=m.title_padding)

        # --- Unit label
        if self._unit_label is None or self._unit_label not in self.ax.texts:
            self._unit_label = self.ax.text(
                *m.label_position,
                m.label_text,
                transform=self.ax.transAxes,
            )

        self._unit_label.set(
            text=m.label_text,
            position=m.label_position,
            transform=self.ax.transAxes,
            horizontalalignment=m.label_ha,
            verticalalignment=m.label_va,
            color=color,
            fontsize=m.label_fontsize,
            fontweight=m.label_fontweight,
            fontfamily=m.font_family,
            clip_on=m.label_clip_on,
        )


# ---------------------------------------------------------------------- Manual test
# Run: python -m app.utils.utils_figure.figure_custom

if __name__ == "__main__":
    import sys
    import numpy as np

    from PyQt6.QtWidgets import (
        QApplication,
        QWidget,
        QVBoxLayout,
        QPushButton,
        QCheckBox,
    )
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg

    app = QApplication(sys.argv)

    window = QWidget()
    window.setWindowTitle("FigureCustom test")
    window.resize(900, 600)
    window.setStyleSheet("background-color: white; color: black;")

    layout = QVBoxLayout(window)

    figure = FigureCustom(
        fig_style=ModelFigStyle(label_text="nm"),
    )
    canvas = FigureCanvasQTAgg(figure)
    layout.addWidget(canvas)

    x = np.linspace(400, 800, 500)
    line = Line2D(x, np.sin(x / 30), color="#3498db")
    figure.add_line(line, autoscale=True)

    autoscale_box = QCheckBox("Fit view after line changes")
    autoscale_box.setChecked(True)
    layout.addWidget(autoscale_box)

    def add_line():
        figure.add_line(line, autoscale=autoscale_box.isChecked())
        canvas.draw_idle()

    def update_line():
        figure.update_line(
            line,
            x,
            -1.5 * np.asarray(line.get_ydata()),
            autoscale=autoscale_box.isChecked(),
        )
        canvas.draw_idle()

    def remove_line():
        figure.remove_line(line, autoscale=autoscale_box.isChecked())
        canvas.draw_idle()

    def fit_view():
        figure.fit_lines()
        canvas.draw_idle()

    def toggle_grid():
        figure.fig_style.grid_visible = not figure.fig_style.grid_visible
        figure.apply_style()
        canvas.draw_idle()

    def clear_plot():
        figure.clear_plot()
        canvas.draw_idle()

    for text, callback in (
        ("Add line", add_line),
        ("Update line", update_line),
        ("Remove line", remove_line),
        ("Fit view", fit_view),
        ("Toggle grid", toggle_grid),
        ("Clear plot", clear_plot),
    ):
        button = QPushButton(text)
        button.clicked.connect(callback)
        layout.addWidget(button)

    window.show()
    sys.exit(app.exec())
