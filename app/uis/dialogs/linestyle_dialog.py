from dataclasses import asdict, replace

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from numpy import full_like, linspace
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
    QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QMessageBox,
    QPushButton, QScrollArea, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from app.config.models.model_app import FigureConfig
from app.models.plot import ModelErrorBarStyle, ModelLineStyle


class AppearanceToggles(QWidget):
    changed = pyqtSignal(str, bool)
    components = (("show_line", "Line"), ("show_markers", "Points"), ("show_errors", "Error bars"))

    def __init__(self, style, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        self.buttons = {}
        for field, label in self.components:
            button = QCheckBox(label)
            button.setObjectName(field)
            button.toggled.connect(lambda on, field=field: self.changed.emit(field, on))
            self.buttons[field] = button
            layout.addWidget(button)
        layout.addStretch()
        self.set_style(style)

    def set_style(self, style):
        for field, button in self.buttons.items():
            button.blockSignals(True)
            button.setChecked(getattr(style, field))
            button.blockSignals(False)


def show_uncertainty_help(parent):
    QMessageBox.information(parent, "Error-bar method",
        "Gaussian ensemble mean ±1 sample standard deviation (SD, ddof=1).\n\n"
        "Set one parameter to Gaussian mode, specify its mean and sigma, and use at least two samples. "
        "Click Plot to create the mean curve. Other swept parameters are held fixed for each ensemble.\n\n"
        "SD describes the spread of simulated outputs, not measurement uncertainty. "
        "Standard error (SEM = SD/√n) estimates precision of the mean; "
        "a confidence interval additionally needs a confidence level and distribution assumptions. "
        "Neither SEM nor confidence intervals are displayed.\n\n"
        "Single imported spectra, deterministic curves, and individual Gaussian draws have no error bars.")


class LinePreviewCanvas(FigureCanvas):
    def __init__(self, line_style, error_style, parent=None):
        fig = Figure(figsize=(5, 1), dpi=100)
        super().__init__(fig)
        self.setParent(parent)
        self.ax = fig.add_axes([0, 0, 1, 1])
        self.ax.set_axis_off()
        self.ax.set(xlim=(0, 1), ylim=(0, 1))
        self.x = linspace(0.06, 0.94, 9)
        self.y = full_like(self.x, 0.5)
        self.ls, self.es = line_style, error_style
        self.line, = self.ax.plot(self.x, self.y, **self.ls.mpl_line_and_marker_style())
        self._err = None
        self.apply_es(error_style)

    def apply(self, line_style):
        self.ls = line_style
        self.line.set(**line_style.mpl_line_and_marker_style())
        self.apply_es(self.es)

    def apply_es(self, error_style):
        self.es = error_style
        self.es.ecolor = self.ls.color
        if self._err is not None:
            self._err.remove()
            self._err = None
        if self.ls.show_errors:
            self._err = self.ax.errorbar(self.x, self.y, yerr=0.25, fmt="none", **asdict(self.es))
        self.draw_idle()


class LineStyleSelector(QDialog):
    def __init__(self, line_style: ModelLineStyle, error_style: ModelErrorBarStyle,
                 parent=None, *, uncertainty_available=None):
        super().__init__(parent)
        self.setWindowTitle("Line appearance")
        self.setModal(True)
        self.resize(500, 430)
        self.ls, self.es = replace(line_style), replace(error_style)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        self.toggles = AppearanceToggles(self.ls)
        self.toggles.changed.connect(self.update_visibility)
        layout.addWidget(self.toggles)
        color_row = QHBoxLayout()
        color_row.addWidget(QLabel("Color"))
        self.color_button = QPushButton()
        self.color_button.setFixedWidth(80)
        self.color_button.clicked.connect(self.update_color)
        self._refresh_color()
        color_row.addWidget(self.color_button)
        color_row.addStretch()
        layout.addLayout(color_row)
        tabs = QTabWidget()
        layout.addWidget(tabs)
        for title, model, fields in (
            ("Line", self.ls, (("linestyle", "Style", self.ls.line_names),
                               ("linewidth", "Width", FigureConfig.LINE_WIDTH_RANGE),
                               ("alpha", "Opacity", (0., 1.)), ("zorder", "Layer", (0, 100)))),
            ("Points", self.ls, (("marker", "Shape", self.ls.marker_names),
                                 ("markersize", "Size", (1, 25)))),
            ("Error bars", self.es, (("elinewidth", "Width", (0.1, 10.)),
                                     ("capsize", "Cap size", (0., 12.)),
                                     ("capthick", "Cap width", (0.1, 10.)),
                                     ("alpha", "Opacity", (0., 1.)), ("zorder", "Layer", (0, 100)))),
        ):
            page = QWidget()
            form = QFormLayout(page)
            form.setSpacing(10)
            for field, label, choices in fields:
                if isinstance(choices, dict):
                    editor = QComboBox()
                    for value, text in choices.items():
                        editor.addItem(text, value)
                    editor.setCurrentIndex(editor.findData(getattr(model, field)))
                    editor.currentIndexChanged.connect(
                        lambda index, editor=editor, model=model, field=field:
                        self.update_value(model, field, editor.itemData(index)))
                else:
                    editor = QSpinBox() if all(type(value) is int for value in choices) else QDoubleSpinBox()
                    editor.setRange(*choices)
                    if isinstance(editor, QDoubleSpinBox):
                        editor.setSingleStep(0.1)
                    editor.setValue(getattr(model, field))
                    editor.valueChanged.connect(lambda value, model=model, field=field:
                                                self.update_value(model, field, value))
                form.addRow(label, editor)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.Shape.NoFrame)
            scroll.setWidget(page)
            tabs.addTab(scroll, title)
        status_row = QHBoxLayout()
        status = ("Mean ±1 SD on Gaussian ensemble curves." if uncertainty_available
                  else "No uncertainty data on these curves." if uncertainty_available is False
                  else "Error bars require a Gaussian ensemble mean.")
        status_label = QLabel(status)
        status_label.setWordWrap(True)
        status_row.addWidget(status_label, 1)
        help_button = QPushButton("Method…")
        help_button.clicked.connect(lambda: show_uncertainty_help(self))
        status_row.addWidget(help_button)
        layout.addLayout(status_row)
        if uncertainty_available is False:
            self.toggles.buttons["show_errors"].setEnabled(False)
            self.toggles.buttons["show_errors"].setToolTip("No uncertainty data. See Method for supported calculations.")
        layout.addWidget(QLabel("Appearance preview · illustrative values"))
        self.preview = LinePreviewCanvas(self.ls, self.es, self)
        self.preview.setFixedHeight(64)
        layout.addWidget(self.preview)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _refresh_color(self):
        self.color_button.setStyleSheet(f"background-color: {self.ls.color};")

    def update_color(self):
        color = QColorDialog.getColor(parent=self)
        if color.isValid():
            self.ls.color = color.name()
            self._refresh_color()
            self.preview.apply(self.ls)

    def update_visibility(self, field, on):
        setattr(self.ls, field, on)
        self.toggles.set_style(self.ls)
        self.preview.apply(self.ls)

    def update_value(self, model, field, value):
        setattr(model, field, value)
        self.preview.apply(self.ls)
