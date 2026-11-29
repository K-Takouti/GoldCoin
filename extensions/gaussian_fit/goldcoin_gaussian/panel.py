from PyQt6.QtCore import QEvent, QTimer, Qt, pyqtSignal
from math import isfinite
from PyQt6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QPlainTextEdit, QPushButton, QScrollArea, QTabWidget, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget, QHeaderView,
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

from goldcoin_gaussian.numerics import GaussianOptions, PARAMETERS


class AnalysisSection(QWidget):
    appearance_changed = pyqtSignal()
    state_changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._layout_timer = QTimer(self)
        self._layout_timer.setSingleShot(True)
        self._layout_timer.timeout.connect(self._resize_controls)
        self._appearance_timer = QTimer(self)
        self._appearance_timer.setSingleShot(True)
        self._appearance_timer.timeout.connect(self.appearance_changed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 0, 6, 6)
        title = QLabel("Gaussian analysis")
        title.setObjectName("menu_title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setMinimumHeight(39)
        layout.addWidget(title)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        setup = self._tab("Fit setup")
        sources_label = QLabel("Source curves")
        sources_label.setWordWrap(True)
        sources_label.setToolTip("Each selected source produces an independent fit.")
        setup.addWidget(sources_label)
        self.sources = QListWidget()
        self.sources.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.sources.setFixedHeight(100)
        setup.addWidget(self.sources)
        self.use_selection = QPushButton("Use plot selection")
        setup.addWidget(self.use_selection)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.xmin = QLineEdit()
        self.xmax = QLineEdit()
        self.xmin.setPlaceholderText("Minimum x")
        self.xmax.setPlaceholderText("Maximum x")
        form.addRow("Range start", self.xmin)
        form.addRow("Range end", self.xmax)
        self.gaussian_button = QPushButton("Choose range on figure")
        self.gaussian_button.setCheckable(True)
        form.addRow(self.gaussian_button)
        self.baseline = QComboBox()
        for text, value in (("Constant", "constant"), ("Linear", "linear"), ("Zero", "none")):
            self.baseline.addItem(text, value)
        self.polarity = QComboBox()
        self.polarity.addItem("Positive peak", "peak")
        self.polarity.addItem("Negative dip", "dip")
        form.addRow("Baseline", self.baseline)
        form.addRow("Feature", self.polarity)
        setup.addLayout(form)
        formula = QLabel("Initial parameters · enter a value or leave auto")
        formula.setWordWrap(True)
        formula.setToolTip("Unweighted fit: y = b + m(x − x₀) + A exp[−(x − μ)² / (2σ²)]. x₀ is the range midpoint. The fit uses plotted samples, including any existing interpolation. Center, sigma and FWHM use x units; amplitude and baseline use y units; slope uses y/x; area uses x·y.")
        setup.addWidget(formula)
        self.parameters = QTableWidget(5, 3)
        self.parameters.setHorizontalHeaderLabels(["Parameter", "Initial value", "Fixed"])
        self.parameters.verticalHeader().hide()
        self.parameters.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.parameters.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.parameters.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.parameters.setFixedHeight(184)
        for row, name in enumerate(PARAMETERS):
            label = QTableWidgetItem(name.title())
            label.setFlags(label.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.parameters.setItem(row, 0, label)
            self.parameters.setItem(row, 1, QTableWidgetItem("auto"))
            fixed = QTableWidgetItem()
            fixed.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            fixed.setCheckState(Qt.CheckState.Unchecked)
            self.parameters.setItem(row, 2, fixed)
        setup.addWidget(self.parameters)
        self.reset_parameters = QPushButton("Reset initial values")
        self.reset_parameters.clicked.connect(self.reset_initial)
        setup.addWidget(self.reset_parameters)
        buttons = QHBoxLayout()
        self.fit_button = QPushButton("Create fit(s)")
        self.cancel_button = QPushButton("Cancel fit")
        self.cancel_button.setEnabled(False)
        buttons.addWidget(self.fit_button)
        buttons.addWidget(self.cancel_button)
        layout.addLayout(buttons)
        self.update_setup_button = QPushButton("Update selected fit")
        layout.addWidget(self.update_setup_button)
        setup.addStretch()
        results = self._tab("Results")
        self.history = QListWidget()
        self.history.setFixedHeight(110)
        results.addWidget(self.history)
        self.show_curve = QCheckBox("Show curve")
        self.edit_button = QPushButton("Edit settings")
        self.remove_button = QPushButton("Delete fit")
        result_actions = QHBoxLayout()
        results.addWidget(self.show_curve)
        result_actions.addWidget(self.edit_button)
        result_actions.addWidget(self.remove_button)
        results.addLayout(result_actions)
        self.update_button = self.update_setup_button
        self.result_context = QLabel("Select a fit to inspect its results.")
        self.result_context.setWordWrap(True)
        results.addWidget(self.result_context)
        self.result_table = QTableWidget(7, 3)
        self.result_table.setHorizontalHeaderLabels(["Parameter", "Value", "Std. error"])
        self.result_table.verticalHeader().hide()
        self.result_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.result_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.result_table.setFixedHeight(245)
        results.addWidget(self.result_table)
        self.statistics = QLabel()
        self.statistics.setWordWrap(True)
        results.addWidget(self.statistics)
        self.residual_canvas = FigureCanvasQTAgg(Figure(figsize=(3, 1.8), layout="constrained"))
        self.residual_canvas.setMinimumHeight(180)
        self.residual_axes = self.residual_canvas.figure.add_subplot()
        results.addWidget(self.residual_canvas)
        results.addStretch()
        self.gaussian_result = QPlainTextEdit("Select sources, choose a range, then create fits.")
        self.gaussian_result.setReadOnly(True)
        self.gaussian_result.setFixedHeight(66)
        layout.addWidget(self.gaussian_result)
        self.baseline.currentIndexChanged.connect(self._baseline_fields)
        self._baseline_fields()
        self.set_busy(False)
        self._resize_controls()
        for signal in (self.xmin.textChanged, self.xmax.textChanged,
                       self.baseline.currentIndexChanged, self.polarity.currentIndexChanged,
                       self.parameters.itemChanged, self.history.currentRowChanged,
                       self.sources.itemSelectionChanged, self.tabs.currentChanged):
            signal.connect(self.state_changed)

    def capture_state(self):
        return {
            "xmin": self.xmin.text(), "xmax": self.xmax.text(),
            "baseline": self.baseline.currentIndex(), "polarity": self.polarity.currentIndex(),
            "parameters": [(self.parameters.item(row, 1).text(),
                            self.parameters.item(row, 2).checkState().value)
                           for row in range(self.parameters.rowCount())],
            "tab": self.tabs.currentIndex(),
        }

    def restore_state(self, state):
        self.xmin.setText(state["xmin"])
        self.xmax.setText(state["xmax"])
        self.baseline.setCurrentIndex(state["baseline"])
        self.polarity.setCurrentIndex(state["polarity"])
        for row, (text, checked) in enumerate(state["parameters"]):
            self.parameters.item(row, 1).setText(text)
            self.parameters.item(row, 2).setCheckState(Qt.CheckState(checked))
        self.tabs.setCurrentIndex(state["tab"])
        self.gaussian_result.clear()

    def _tab(self, title):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(8)
        scroll.setWidget(content)
        self.tabs.addTab(scroll, title)
        return layout

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange) and hasattr(self, "gaussian_result"):
            self._layout_timer.start(0)
        if event.type() in (QEvent.Type.PaletteChange, QEvent.Type.StyleChange) and hasattr(self, "residual_canvas"):
            self._appearance_timer.start(0)

    def _resize_controls(self):
        for table in (self.parameters, self.result_table):
            table.verticalHeader().setDefaultSectionSize(table.fontMetrics().height() + 12)
            table.resizeRowsToContents()
            height = table.horizontalHeader().sizeHint().height()
            height += sum(table.rowHeight(row) for row in range(table.rowCount()))
            table.setFixedHeight(height + 2 * table.frameWidth() + table.horizontalScrollBar().sizeHint().height())
        line_height = self.fontMetrics().lineSpacing()
        self.sources.setFixedHeight(4 * line_height + 16)
        self.history.setFixedHeight(4 * line_height + 16)
        self.gaussian_result.setFixedHeight(3 * line_height + 16)

    def _baseline_fields(self):
        for row, enabled in ((3, self.baseline.currentData() != "none"),
                             (4, self.baseline.currentData() == "linear")):
            for column in (1, 2):
                item = self.parameters.item(row, column)
                flags = item.flags()
                item.setFlags(flags | Qt.ItemFlag.ItemIsEnabled if enabled else flags & ~Qt.ItemFlag.ItemIsEnabled)

    def reset_initial(self):
        for row in range(5):
            self.parameters.item(row, 1).setText("auto")
            self.parameters.item(row, 2).setCheckState(Qt.CheckState.Unchecked)

    def options(self):
        def number(text, name):
            try:
                value = float(text)
            except ValueError:
                raise ValueError(f"Enter a numeric value for {name}.") from None
            if not isfinite(value):
                raise ValueError(f"Enter a finite value for {name}.")
            return value

        initial, fixed = {}, {}
        for row, name in enumerate(PARAMETERS):
            item = self.parameters.item(row, 1)
            if not item.flags() & Qt.ItemFlag.ItemIsEnabled:
                continue
            text = item.text().strip().lower()
            is_fixed = self.parameters.item(row, 2).checkState() == Qt.CheckState.Checked
            if text in ("", "auto"):
                if is_fixed:
                    raise ValueError(f"Enter a numeric value for fixed {name}.")
            else:
                value = number(text, name)
                (fixed if is_fixed else initial)[name] = value
        return GaussianOptions(number(self.xmin.text(), "range start"), number(self.xmax.text(), "range end"),
                               self.baseline.currentData(), self.polarity.currentData(), initial, fixed)

    def load_options(self, options):
        self.xmin.setText(f"{options.xmin:.12g}")
        self.xmax.setText(f"{options.xmax:.12g}")
        self.baseline.setCurrentIndex(self.baseline.findData(options.baseline))
        self.polarity.setCurrentIndex(self.polarity.findData(options.polarity))
        self.reset_initial()
        for row, name in enumerate(PARAMETERS):
            value = options.fixed.get(name, options.initial.get(name))
            if value is not None:
                self.parameters.item(row, 1).setText(f"{value:.12g}")
            if name in options.fixed:
                self.parameters.item(row, 2).setCheckState(Qt.CheckState.Checked)

    def set_busy(self, busy):
        for widget in (self.sources, self.use_selection, self.xmin, self.xmax, self.baseline,
                       self.polarity, self.parameters, self.reset_parameters, self.gaussian_button,
                       self.fit_button, self.edit_button, self.update_button):
            widget.setEnabled(not busy)
        self.cancel_button.setEnabled(busy)
