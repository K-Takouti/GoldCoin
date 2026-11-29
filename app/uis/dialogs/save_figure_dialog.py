from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict, dataclass
from pathlib import Path

from app.config.paths import documents_directory

from PyQt6.QtCore import Qt, QSize, QSignalBlocker, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPixmap, QDoubleValidator
from PyQt6.QtWidgets import (
    QDialog, QWidget, QHBoxLayout, QVBoxLayout, QTabWidget,
    QFormLayout, QFileDialog, QDialogButtonBox, QLabel, QGroupBox,
    QLineEdit, QCheckBox, QPushButton, QColorDialog, QScrollArea,
    QDoubleSpinBox, QComboBox, QSizePolicy,
)
from matplotlib.figure import Figure
from matplotlib.container import ErrorbarContainer
from matplotlib.lines import Line2D
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.colors import to_hex
from numpy import ndarray

from app.config.models.model_app import ExportConfig
from app.models.plot import ModelErrorBarStyle, x_unit_label


@dataclass
class PreviewErrorBars:
    deviation: ndarray
    style: ModelErrorBarStyle
    visible: bool
    artists: ErrorbarContainer | None = None

    def render(self, ax, line):
        if self.artists is not None:
            self.artists.remove()
            self.artists = None
        if self.visible and line.get_visible():
            self.artists = ax.errorbar(*line.get_data(), yerr=self.deviation, fmt="none",
                                      **(asdict(self.style) | {"label": "_nolegend_"}))

    def legend_handle(self, line):
        if self.artists is None:
            return line
        return ErrorbarContainer((line, *self.artists.lines[1:]), has_yerr=True)


@contextmanager
def blocked_signals(widgets):
    blockers = [QSignalBlocker(widget) for widget in widgets]
    try:
        yield
    finally:
        for blocker in blockers:
            blocker.unblock()


class AxisLimitSpinBox(QDoubleSpinBox):
    def __init__(self):
        super().__init__()
        self.setDecimals(323)
        self.setRange(-1e100, 1e100)
        self.setSingleStep(0.1)

    def textFromValue(self, value):
        return self.locale().toString(value, 'g', 17)

    def valueFromText(self, text):
        return self.locale().toDouble(text)[0]

    def validate(self, text, pos):
        validator = QDoubleValidator(self.minimum(), self.maximum(), 323)
        validator.setLocale(self.locale())
        return validator.validate(text, pos)


class PreviewCanvas(FigureCanvas):
    render_error = pyqtSignal(str)

    def __init__(self, parent=None):
        self.fig = Figure(layout="tight")
        self.ax = self.fig.add_subplot(111)
        super().__init__(self.fig)
        self.setParent(parent)

    def draw(self):
        try:
            super().draw()
        except ValueError as error:
            self.render_error.emit(str(error).strip().splitlines()[-1])
        else:
            self.render_error.emit("")

    @staticmethod
    def _grid_is_on(ax):
        return any(line.get_visible() for line in (*ax.get_xgridlines(), *ax.get_ygridlines()))

    def load_from_axes(self, source_ax, lines=None):
        self.ax.clear()
        self.fig.set_facecolor(source_ax.figure.get_facecolor())
        self.ax.set_facecolor(source_ax.get_facecolor())
        self.ax.set_xscale(source_ax.get_xscale())
        self.ax.set_yscale(source_ax.get_yscale())
        self.data_lines = []
        self.data_units = {}
        self.unit_label = None
        self.errorbars = {}
        for source_line in source_ax.lines if lines is None else lines:
            line = Line2D([], [])
            line.update_from(source_line)
            line.set_data(*deepcopy(source_line.get_data()))
            line.set_transform(self.ax.transData)
            line.set_animated(False)
            self.ax.add_line(line)
            self.data_lines.append(line)
        for name, spine in source_ax.spines.items():
            self.ax.spines[name].set_color(spine.get_edgecolor())
            self.ax.spines[name].set_linewidth(spine.get_linewidth())
            self.ax.spines[name].set_visible(spine.get_visible())
        for target, source in ((self.ax.xaxis, source_ax.xaxis), (self.ax.yaxis, source_ax.yaxis)):
            for which in ("major", "minor"):
                target.set_tick_params(which=which, **source.get_tick_params(which=which))
            target.label.set_color(source.label.get_color())
            target.label.set_fontproperties(source.label.get_fontproperties())
            target.labelpad = source.labelpad
            target.get_offset_text().set_color(source.get_offset_text().get_color())
            target.get_offset_text().set_fontproperties(source.get_offset_text().get_fontproperties())
        self.ax.set_title(source_ax.get_title(), color=source_ax.title.get_color(),
                          fontproperties=source_ax.title.get_fontproperties())
        self.ax.set_xlabel(source_ax.get_xlabel())
        self.ax.set_ylabel(source_ax.get_ylabel())
        unit_label = getattr(source_ax.figure, "_unit_label", None)
        if unit_label is not None:
            annotation = self.ax.text(*unit_label.get_position(), unit_label.get_text())
            annotation.update_from(unit_label)
            annotation.set_transform(self.ax.transAxes)
            self.unit_label = annotation
        self.ax.set_xlim(source_ax.get_xlim())
        self.ax.set_ylim(source_ax.get_ylim())
        self.ax.set_axisbelow(source_ax.get_axisbelow())
        for target, source in ((self.ax.xaxis, source_ax.xaxis), (self.ax.yaxis, source_ax.yaxis)):
            grid = source.get_gridlines()[0]
            target.grid(self._grid_is_on(source_ax), color=grid.get_color(),
                        linewidth=grid.get_linewidth(), linestyle=grid.get_linestyle(),
                        alpha=grid.get_alpha())


class PreviewArea(QWidget):
    def __init__(self, canvas):
        super().__init__()
        self.canvas = canvas
        canvas.setParent(self)
        self.ratio = 1.0
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_ratio(self, width, height):
        self.ratio = width / height
        self._position_canvas()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_canvas()

    def _position_canvas(self):
        width = min(self.width(), int(self.height() * self.ratio))
        height = int(width / self.ratio)
        self.canvas.setGeometry((self.width() - width) // 2, (self.height() - height) // 2, width, height)


class ActionButtonBox(QDialogButtonBox):
    def showEvent(self, event):
        super().showEvent(event)
        for button in self.buttons():
            button.setAutoDefault(False)
            button.setDefault(False)


class SaveFigureDialog(QDialog):
    def __init__(self, source_canvas, parent=None, *, config: ExportConfig | None = None, directory: str = ""):
        super().__init__(parent if parent is not None else source_canvas)
        self.setWindowTitle("Save figure")
        self.resize(1120, 740)
        self._config = config if config is not None else ExportConfig()
        self._directory = str(Path(directory).expanduser()) if directory else documents_directory()
        self.source_canvas = source_canvas
        self.source_ax = source_canvas.ax
        self._original_limits = (*self.source_ax.get_xlim(), *self.source_ax.get_ylim())
        self._saving = False
        self._render_error = ""
        self._updating = False
        self.preview = PreviewCanvas()
        manager = getattr(source_canvas, "manager_lines", None)
        lines = [model.line for model in manager.iter_lines(include_original=True)] if manager is not None else None
        self.preview.load_from_axes(self.source_ax, lines)
        if manager is not None:
            self.preview.data_units = {
                line: model.x_unit for line, model in
                zip(self.preview.data_lines, manager.iter_lines(include_original=True))
            }
            for line, model in zip(self.preview.data_lines, manager.iter_lines()):
                line.update(model.linestyle.mpl_line_and_marker_style())
                if model.uncertainty is not None:
                    errors = PreviewErrorBars(deepcopy(model.uncertainty.standard_deviation),
                                              deepcopy(model.errorstyle), model.linestyle.show_errors)
                    self.preview.errorbars[line] = errors
                    errors.render(self.preview.ax, line)
        self.preview_area = PreviewArea(self.preview)
        if self.preview.fig.get_facecolor()[3] == 0:
            self.preview.fig.set_facecolor(self.palette().window().color().name())
        if not self.source_ax.patch.get_visible():
            self.preview.ax.set_facecolor(self.preview.fig.get_facecolor())

        self.tabs = QTabWidget()
        self.tabs.setMaximumWidth(16777215)
        for title, page in (("Output", self._make_figure_tab()),
                            ("Axes", self._make_axes_tab()),
                            ("Lines", self._make_lines_tab())):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.Shape.NoFrame)
            scroll.setWidget(page)
            self.tabs.addTab(scroll, title)

        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.status_label.setTextFormat(Qt.TextFormat.PlainText)
        self.buttons = ActionButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        self.save_button = self.buttons.button(QDialogButtonBox.StandardButton.Save)
        self.save_button.setText("Save…")
        self.buttons.accepted.connect(self.save_figure)
        self.buttons.rejected.connect(self.reject)

        content = QHBoxLayout()
        content.setSpacing(20)
        for title, widget, stretch in (("Preview", self.preview_area, 1), ("Export settings", self.tabs, 0)):
            panel = QVBoxLayout()
            heading = QLabel(title)
            font = heading.font()
            font.setBold(True)
            heading.setFont(font)
            panel.addWidget(heading)
            panel.addWidget(widget, 1)
            content.addLayout(panel, stretch)
        footer = QHBoxLayout()
        footer.addWidget(self.status_label, 1)
        footer.addWidget(self.buttons)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(16)
        layout.addLayout(content, 1)
        layout.addLayout(footer)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
            button.setDefault(False)

        self._spins = (self.spin_width, self.spin_height, self.spin_dpi,
                       self.spin_xmin, self.spin_xmax, self.spin_ymin, self.spin_ymax,
                       self.spin_linewidth, self.spin_alpha, *self.error_spins.values())
        for spin in self._spins:
            spin.setKeyboardTracking(False)
            spin.lineEdit().textChanged.connect(self._update_preview)
            spin.valueChanged.connect(self._update_preview)
        for edit in (self.edit_title, self.edit_xlabel, self.edit_ylabel, self.edit_line_label):
            edit.textChanged.connect(self._update_preview)
        for check in (self.check_grid, self.check_legend, self.check_line_visible,
                      self.check_transparent, self.check_tight_bbox, self.check_errors_visible):
            check.toggled.connect(self._update_preview)
        self.combo_linestyle.currentIndexChanged.connect(self._update_preview)
        self.combo_line.currentIndexChanged.connect(self._select_line)
        self.preview.render_error.connect(self._preview_rendered)
        self._update_preview()

    def _page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 16, 12, 12)
        layout.setSpacing(16)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        return page, layout

    def _group(self, title, layout):
        group = QGroupBox(title)
        form = QFormLayout(group)
        form.setContentsMargins(12, 24, 12, 12)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(10)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        layout.addWidget(group)
        return form

    def _spin(self, value, minimum, maximum, decimals, step, suffix=""):
        spin = QDoubleSpinBox()
        spin.setRange(minimum, maximum)
        spin.setDecimals(decimals)
        spin.setSingleStep(step)
        spin.setSuffix(suffix)
        spin.setValue(value)
        return spin

    def _make_figure_tab(self):
        page, layout = self._page()
        form = self._group("Image size", layout)
        width, height = self.source_ax.figure.get_size_inches()
        self.spin_width = self._spin(width, 0.1, 30, 2, 0.25, " in")
        self.spin_height = self._spin(height, 0.1, 30, 2, 0.25, " in")
        self.spin_dpi = self._spin(self._config.dpi, *ExportConfig.DPI_RANGE, 0, 10, " dpi")
        form.addRow("Width", self.spin_width)
        form.addRow("Height", self.spin_height)
        form.addRow("Resolution", self.spin_dpi)
        self.size_label = QLabel()
        form.addRow(self.size_label)
        form = self._group("Background", layout)
        self.btn_fig_facecolor = QPushButton()
        self.btn_axes_facecolor = QPushButton()
        self._set_button_color(self.btn_fig_facecolor, self.preview.fig.get_facecolor())
        self._set_button_color(self.btn_axes_facecolor, self.preview.ax.get_facecolor())
        self.btn_fig_facecolor.clicked.connect(self._pick_figure_facecolor)
        self.btn_axes_facecolor.clicked.connect(self._pick_axes_facecolor)
        form.addRow("Figure", self.btn_fig_facecolor)
        form.addRow("Plot area", self.btn_axes_facecolor)
        self.check_transparent = QCheckBox("Transparent background")
        self.check_transparent.setChecked(self._config.transparent)
        form.addRow(self.check_transparent)
        form = self._group("File options", layout)
        self.check_tight_bbox = QCheckBox("Crop extra margins")
        self.check_tight_bbox.setChecked(self._config.tight_bbox)
        form.addRow(self.check_tight_bbox)
        hint = QLabel("Choose PNG, PDF or SVG after clicking Save.\nCropping may change the final image dimensions.")
        hint.setWordWrap(True)
        form.addRow(hint)
        return page

    def _make_axes_tab(self):
        page, layout = self._page()
        form = self._group("Labels", layout)
        self.edit_title = QLineEdit(self.preview.ax.get_title())
        self.edit_xlabel = QLineEdit(self.preview.ax.get_xlabel())
        self.edit_ylabel = QLineEdit(self.preview.ax.get_ylabel())
        for title, edit in (("Title", self.edit_title), ("X axis", self.edit_xlabel), ("Y axis", self.edit_ylabel)):
            form.addRow(title, edit)
        form = self._group("Axis limits", layout)
        self.spin_xmin, self.spin_xmax, self.spin_ymin, self.spin_ymax = [AxisLimitSpinBox() for _ in range(4)]
        for title, spin, value in zip(("X start", "X end", "Y start", "Y end"), self._limit_spins(), self._original_limits):
            spin.setValue(value)
            form.addRow(title, spin)
        self.btn_reset_limits = QPushButton("Restore original limits")
        self.btn_reset_limits.clicked.connect(self._reset_limits_from_source)
        form.addRow(self.btn_reset_limits)
        form = self._group("Display", layout)
        self.check_grid = QCheckBox("Show grid")
        self.check_grid.setChecked(PreviewCanvas._grid_is_on(self.preview.ax))
        self.check_legend = QCheckBox("Show legend")
        self.check_legend.setToolTip("A legend needs at least one visible line with a legend label.")
        self.check_legend.setChecked(self.source_ax.get_legend() is not None)
        form.addRow(self.check_grid)
        form.addRow(self.check_legend)
        return page

    def _make_lines_tab(self):
        page, layout = self._page()
        form = self._group("Selected line", layout)
        self.combo_line = QComboBox()
        for index, line in enumerate(self.preview.data_lines):
            self.combo_line.addItem(self._line_name(line, index), index)
        self.combo_line.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo_line.setMinimumContentsLength(12)
        self.check_line_visible = QCheckBox("Show line")
        self.edit_line_label = QLineEdit()
        self.spin_linewidth = self._spin(1, 0.1, 20, 2, 0.25, " pt")
        self.spin_alpha = self._spin(1, 0, 1, 2, 0.05)
        self.spin_alpha.setToolTip("0 is transparent; 1 is fully opaque.")
        self.combo_linestyle = QComboBox()
        for label, value in (("Solid", "-"), ("Dashed", "--"), ("Dash-dot", "-."), ("Dotted", ":"), ("No line", "None")):
            self.combo_linestyle.addItem(label, value)
        form.addRow("Line", self.combo_line)
        form.addRow(self.check_line_visible)
        for label, widget in (("Legend label", self.edit_line_label), ("Width", self.spin_linewidth),
                              ("Opacity", self.spin_alpha), ("Style", self.combo_linestyle)):
            form.addRow(label, widget)
        self.line_hint = QLabel("Select a line to edit its appearance and legend label.")
        self.line_hint.setWordWrap(True)
        layout.addWidget(self.line_hint)
        form = self._group("Error bars", layout)
        self.check_errors_visible = QCheckBox("Show error bars")
        form.addRow(self.check_errors_visible)
        self.btn_error_color = QPushButton()
        self.btn_error_color.clicked.connect(self._pick_error_color)
        form.addRow("Color", self.btn_error_color)
        self.error_spins = {}
        for field, label, value, minimum, maximum, suffix in (
            ("elinewidth", "Width", 1, 0.1, 10, " pt"),
            ("capsize", "Cap size", 4, 0, 12, " pt"),
            ("capthick", "Cap width", 1, 0.1, 10, " pt"),
            ("alpha", "Opacity", 1, 0, 1, ""),
            ("zorder", "Layer", 5, 0, 100, ""),
        ):
            spin = self._spin(value, minimum, maximum, 2, 0.1, suffix)
            self.error_spins[field] = spin
            form.addRow(label, spin)
        self.error_hint = QLabel()
        self.error_hint.setWordWrap(True)
        form.addRow(self.error_hint)
        self._load_selected_line_into_controls()
        return page

    def _line_controls(self):
        return (self.check_line_visible, self.edit_line_label, self.spin_linewidth, self.spin_alpha, self.combo_linestyle)

    def _limit_spins(self):
        return (self.spin_xmin, self.spin_xmax, self.spin_ymin, self.spin_ymax)

    def _line_name(self, line, index):
        label = line.get_label()
        return label if label and not label.startswith("_") else f"Line {index + 1}"

    def _selected_preview_line(self):
        index = self.combo_line.currentIndex()
        return self.preview.data_lines[index] if index >= 0 else None

    def _load_selected_line_into_controls(self):
        line = self._selected_preview_line()
        self.combo_line.setEnabled(line is not None)
        for control in self._line_controls():
            control.setEnabled(line is not None)
        errors = self.preview.errorbars.get(line)
        error_controls = (self.check_errors_visible, self.btn_error_color, *self.error_spins.values())
        for control in error_controls:
            control.setEnabled(errors is not None)
        with blocked_signals((*error_controls, *(spin.lineEdit() for spin in self.error_spins.values()))):
            self.check_errors_visible.setChecked(errors is not None and errors.visible)
            style = errors.style if errors is not None else ModelErrorBarStyle()
            self._set_button_color(self.btn_error_color, style.ecolor)
            for field, spin in self.error_spins.items():
                spin.setValue(getattr(style, field))
        self.error_hint.setText("Mean ±1 sample SD. Changes apply only to the exported figure."
                               if errors is not None else "This line has no uncertainty data.")
        if line is None:
            self.combo_line.setPlaceholderText("No lines to edit")
            self.line_hint.setText("This figure has no data lines.")
            return
        with blocked_signals((*self._line_controls(), self.spin_linewidth.lineEdit(), self.spin_alpha.lineEdit())):
            self.check_line_visible.setChecked(line.get_visible())
            label = line.get_label()
            self.edit_line_label.setText("" if label.startswith("_") else label)
            self.spin_linewidth.setValue(line.get_linewidth())
            self.spin_alpha.setValue(1 if line.get_alpha() is None else line.get_alpha())
            self.combo_linestyle.setCurrentIndex(self.combo_linestyle.findData(line.get_linestyle()))
        self.line_hint.setText("Select a line to edit its appearance and legend label.")

    def _select_line(self):
        self._load_selected_line_into_controls()
        self._update_preview()

    def _set_button_color(self, button, color):
        value = to_hex(color, keep_alpha=False)
        swatch = QPixmap(18, 18)
        swatch.fill(QColor(value))
        button.setIcon(QIcon(swatch))
        button.setIconSize(QSize(18, 18))
        button.setText(value)
        button.setToolTip("Choose color")

    def _pick_color(self, color):
        selected = QColorDialog.getColor(QColor(to_hex(color)), self, "Choose color")
        return selected.name() if selected.isValid() else None

    def _pick_figure_facecolor(self):
        color = self._pick_color(self.preview.fig.get_facecolor())
        if color is not None:
            self.preview.fig.set_facecolor(color)
            self._set_button_color(self.btn_fig_facecolor, color)
            self._update_preview()

    def _pick_axes_facecolor(self):
        color = self._pick_color(self.preview.ax.get_facecolor())
        if color is not None:
            self.preview.ax.set_facecolor(color)
            self._set_button_color(self.btn_axes_facecolor, color)
            self._update_preview()

    def _pick_error_color(self):
        errors = self.preview.errorbars[self._selected_preview_line()]
        color = self._pick_color(errors.style.ecolor)
        if color is not None:
            errors.style.ecolor = color
            self._set_button_color(self.btn_error_color, color)
            self._update_preview()

    def _reset_limits_from_source(self):
        spins = self._limit_spins()
        with blocked_signals((*spins, *(spin.lineEdit() for spin in spins))):
            for spin, value in zip(spins, self._original_limits):
                spin.setValue(value)
                spin.lineEdit().setText(spin.textFromValue(value))
        self._update_preview()

    def _value(self, spin):
        return spin.valueFromText(spin.cleanText())

    def _input_error(self):
        for spin in self._spins:
            if spin.isEnabled() and not spin.hasAcceptableInput():
                return "Finish entering a valid number before saving."
        for name, axis, start, end in (
            ("X", self.preview.ax.xaxis, self.spin_xmin, self.spin_xmax),
            ("Y", self.preview.ax.yaxis, self.spin_ymin, self.spin_ymax),
        ):
            low, high = self._value(start), self._value(end)
            if low == high:
                return f"{name}-axis start and end must be different."
            if axis.get_scale() == "log" and min(low, high) <= 0:
                return f"{name}-axis limits must be positive for a logarithmic axis."
        return ""

    def _update_preview(self, *_):
        if self._updating:
            return
        transparent = self.check_transparent.isChecked()
        self.btn_fig_facecolor.setEnabled(not transparent)
        self.btn_axes_facecolor.setEnabled(not transparent)
        self.btn_reset_limits.setEnabled(any(
            not spin.hasAcceptableInput() or self._value(spin) != original
            for spin, original in zip(self._limit_spins(), self._original_limits)
        ))
        error = self._input_error()
        self.save_button.setEnabled(not error and not self._saving)
        self.status_label.setText(error or "Changes apply only to the exported figure.")
        if error:
            return
        self._updating = True
        try:
            width, height, dpi = (self._value(spin) for spin in (self.spin_width, self.spin_height, self.spin_dpi))
            self.preview_area.set_ratio(width, height)
            self.size_label.setText(f"{round(width * dpi):,} × {round(height * dpi):,} pixels before cropping")
            ax = self.preview.ax
            ax.set_title(self.edit_title.text())
            ax.set_xlabel(self.edit_xlabel.text())
            ax.set_ylabel(self.edit_ylabel.text())
            ax.set_xlim(self._value(self.spin_xmin), self._value(self.spin_xmax))
            ax.set_ylim(self._value(self.spin_ymin), self._value(self.spin_ymax))
            ax.grid(self.check_grid.isChecked())
            self.preview.fig.patch.set_visible(not transparent)
            ax.patch.set_visible(not transparent)
            line = self._selected_preview_line()
            if line is not None:
                line.set_visible(self.check_line_visible.isChecked())
                line.set_label(self.edit_line_label.text().strip() or "_nolegend_")
                line.set_linewidth(self._value(self.spin_linewidth))
                line.set_alpha(self._value(self.spin_alpha))
                line.set_linestyle(self.combo_linestyle.currentData())
                self.combo_line.setItemText(self.combo_line.currentIndex(), self._line_name(line, self.combo_line.currentIndex()))
                errors = self.preview.errorbars.get(line)
                if errors is not None:
                    errors.visible = self.check_errors_visible.isChecked()
                    for field, spin in self.error_spins.items():
                        setattr(errors.style, field, self._value(spin))
                    errors.render(ax, line)
            legend = ax.get_legend()
            if legend is not None:
                legend.remove()
            visible = []
            for line in self.preview.data_lines:
                label = line.get_label()
                if line.get_visible() and label and not label.startswith("_"):
                    errors = self.preview.errorbars.get(line)
                    visible.append((errors.legend_handle(line) if errors is not None else line, label))
            self.check_legend.setEnabled(bool(visible))
            if self.check_legend.isChecked() and visible:
                ax.legend(*zip(*visible))
            if self.preview.unit_label is not None and self.preview.data_units:
                self.preview.unit_label.set_text(x_unit_label(
                    unit for line, unit in self.preview.data_units.items() if line.get_visible()))
            self._render_error = ""
            self.preview.draw_idle()
        finally:
            self._updating = False

    def _preview_rendered(self, error):
        self._render_error = error
        invalid = self._input_error()
        self.save_button.setEnabled(not invalid and not error and not self._saving)
        self.status_label.setText(invalid or (f"Cannot render preview: {error}" if error else "Changes apply only to the exported figure."))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            focus = self.focusWidget()
            if isinstance(focus, QPushButton):
                focus.click()
            else:
                self._update_preview()
            event.accept()
            return
        super().keyPressEvent(event)

    def _choose_save_path(self):
        chooser = QFileDialog(self, "Save figure")
        chooser.setDirectory(self._directory)
        chooser.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        chooser.setNameFilters(["PNG (*.png)", "PDF (*.pdf)", "SVG (*.svg)"])
        chooser.setDefaultSuffix("png")
        chooser.filterSelected.connect(lambda name: chooser.setDefaultSuffix(name.split("*.")[1].split(")")[0]))
        try:
            return chooser.selectedFiles()[0] if chooser.exec() else ""
        finally:
            chooser.deleteLater()

    def save_figure(self):
        if self._saving or self._input_error():
            return
        self._saving = True
        self.save_button.setEnabled(False)
        try:
            path = self._choose_save_path()
            if not path:
                return
            if Path(path).suffix.lower() not in (".png", ".pdf", ".svg"):
                self.status_label.setText("Use a .png, .pdf or .svg file extension.")
                return
            export = deepcopy(self.preview.fig)
            export.set_size_inches(self._value(self.spin_width), self._value(self.spin_height), forward=False)
            export.savefig(path, dpi=self._value(self.spin_dpi),
                           transparent=self.check_transparent.isChecked(),
                           bbox_inches="tight" if self.check_tight_bbox.isChecked() else None)
        except (OSError, ValueError, RuntimeError) as error:
            self.status_label.setText(f"Could not save figure: {error}")
            return
        else:
            super().accept()
        finally:
            self._saving = False
            self.save_button.setEnabled(not self._input_error() and not self._render_error)

    def accept(self):
        self.save_figure()
