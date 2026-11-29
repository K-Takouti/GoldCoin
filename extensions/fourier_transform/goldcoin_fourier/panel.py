from PyQt6.QtCore import QEvent, QTimer, Qt, pyqtSignal
from PyQt6.QtWidgets import QCheckBox, QComboBox, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure


class FourierPanel(QWidget):
    appearance_changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        title = QLabel("Fourier transform")
        title.setObjectName("menu_title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        scroll.setWidget(content)
        layout.addWidget(scroll)
        layout = QVBoxLayout(content)
        self.source = QComboBox()
        self.history = QComboBox()
        for combo in (self.source, self.history):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(15)
        layout.addWidget(QLabel("Source curve"))
        layout.addWidget(self.source)
        self.use_selection = QPushButton("Use plot selection")
        layout.addWidget(self.use_selection)
        self.window = QComboBox()
        self.window.addItem("Rectangular (no window)", "none")
        self.window.addItem("Hann", "hann")
        layout.addWidget(QLabel("Window"))
        layout.addWidget(self.window)
        self.remove_mean = QCheckBox("Remove mean before transform")
        layout.addWidget(self.remove_mean)
        note = QLabel("Requires uniformly spaced, finite samples. Frequency is cycles per source x unit (for wavelength in nm: cycles/nm, not optical frequency). Amplitudes use window gain correction. Saved curves change only when you click Update. The main figure labels mixed units when spectra and source curves are visible together.")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addWidget(QLabel("Saved spectra"))
        layout.addWidget(self.history)
        self.preview = FigureCanvasQTAgg(Figure(figsize=(4, 2.5), layout="constrained"))
        self.preview.setMinimumHeight(180)
        self.preview.setMinimumWidth(200)
        self.axes = self.preview.figure.add_subplot()
        layout.addWidget(self.preview)
        self.create = QPushButton("Create amplitude spectrum")
        self.update = QPushButton("Update selected spectrum")
        self.delete = QPushButton("Delete selected spectrum")
        for button in (self.create, self.update, self.delete):
            layout.addWidget(button)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self._appearance_timer = QTimer(self)
        self._appearance_timer.setSingleShot(True)
        self._appearance_timer.timeout.connect(self.appearance_changed)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.PaletteChange, QEvent.Type.StyleChange) and hasattr(self, "_appearance_timer"):
            self._appearance_timer.start(0)

    def draw_preview(self, frequency=None, amplitude=None, *, x_unit="cycles / source x unit"):
        axes = self.axes
        axes.clear()
        background = self.palette().base().color().name()
        foreground = self.palette().text().color().name()
        self.preview.figure.set_facecolor(background)
        axes.set_facecolor(background)
        if frequency is not None:
            axes.plot(frequency, amplitude, color="tab:purple", linewidth=1)
        axes.set_xlabel(f"Frequency ({x_unit})", color=foreground, fontsize=8)
        axes.set_ylabel("Amplitude", color=foreground, fontsize=8)
        axes.tick_params(colors=foreground, labelsize=8)
        for spine in axes.spines.values():
            spine.set_color(foreground)
        self.preview.draw_idle()
