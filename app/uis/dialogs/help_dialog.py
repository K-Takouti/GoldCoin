from functools import lru_cache
from html import escape
from io import BytesIO

from matplotlib import rc_context
from matplotlib.font_manager import FontProperties
from matplotlib.mathtext import math_to_image

from PyQt6.QtCore import QEvent, Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QImage, QPalette, QTextDocument
from PyQt6.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QSplitter, QTextBrowser, QVBoxLayout, QWidget,
)


from .simulation_guides import MODEL_GUIDES


HELP_SECTIONS = (
    ("start", "Plot your first spectrum", """
        <p>Choose a calculated spectrum from <b>Literature</b> or work from a measured spectrum in <b>Experimental</b>.</p>
        <ol><li>Open a simulation section in the sidebar.</li>
        <li>In <b>Literature</b>, choose a material. In <b>Experimental</b>, use the upload button or <b>File → Import Data</b>.</li>
        <li>Check the model heading to enable it. Set its inputs; uncheck models you do not need.</li>
        <li>Press <b>Plot</b>. Each enabled model adds a bundle of curves; previous results remain.</li>
        <li>Open <b>Lines</b> to inspect results, or use <b>View → Fit → All Data</b> to bring visible curves into view.</li></ol>
        <p><b>Note:</b> Input edits take effect on the next plot. Appearance controls also synchronize with existing curves from that model.</p>"""),
    ("import", "Import a measured spectrum", """
        <p>Use measured data to scale absorbance or combine two stocks.</p>
        <ol><li>Prepare a text file with exactly two whitespace-separated numeric columns: wavelength in <i>nm</i>, then dimensionless <i>decadic absorbance</i>.</li>
        <li>Include at least two finite rows, with strictly increasing or decreasing wavelengths and no duplicates. Use decimal points or scientific notation; omit column headings or prefix them with #.</li>
        <li>Choose <b>File → Import Data</b>. The Experimental panel shows the loaded file name.</li>
        <li>Enable a model and press <b>Plot</b>. For the two-stock mixture, also use <b>Load stock 2 spectrum</b> in the model panel.</li></ol>
        <p><b>Warning:</b> Transmittance, percent absorption and absorption coefficients are not absorbance inputs. Measurements must be blank-corrected. The bundled spectra do not establish absolute concentration or particle size.</p>"""),
    ("parameters", "Set inputs and ranges", """
        <h2>One value or a sweep</h2><p><b>Min</b> alone sets one value; an empty Min uses the shown default. Enter both <b>Max</b> and <b>Step</b> to sweep from Min up to, but excluding, Max. Step must be positive and Max must exceed Min.</p>
        <p>The panel allows one varying parameter at a time. Clear its Max and Step fields before choosing another. Each sampled value produces a curve.</p>
        <h2>Gaussian sampling</h2><p>Where available, switch <b>Steps</b> to <b>Gauss</b>. Enter <b>Mean</b>, <b>Sigma</b> (standard deviation) and <b>Num</b> (sample count), or use the adjacent settings button. Without both Sigma and Num, only the mean value is used.</p>
        <p>Plotting generates individual random draws and, with at least two draws on a shared wavelength grid, an ensemble mean. Replotting draws new random samples. Samples outside the model’s physical input range can prevent plotting.</p>
        <h2>Interpolation and appearance</h2><p><b>Spline</b> and <b>Points</b> control the experimental wavelength grid. Higher-order interpolation can overshoot; it adds no measured information. Literature models always interpolate material constants linearly; only Points affects their grid.</p>
        <p>Use <b>Line</b>, <b>Points</b> and <b>Error bars</b> below the inputs to control visibility. The colored settings button changes appearance; the die chooses a random color.</p>"""),
    ("uncertainty", "Understand error bars", """
        <ol><li>Choose a model with <b>Gauss</b> mode and set its Mean, Sigma and Num.</li>
        <li>Use at least two samples and press <b>Plot</b>.</li>
        <li>Enable <b>Error bars</b>. Open <b>Lines</b> to find the ensemble mean among the individual draws.</li></ol>
        <p>The mean curve shows <i>±1 sample standard deviation (SD)</i> across simulated outputs at each wavelength. Individual draws and deterministic curves have no error bars.</p>
        <p><b>Warning:</b> This spread is not measurement uncertainty, standard error of the mean, or a confidence interval. Enabling Error bars cannot create uncertainty data for an existing deterministic curve.</p>"""),
    ("figure", "Navigate and measure", """
        <p>Hover over toolbar icons for their control names and interaction hints.</p>
        <ul><li><b>Zoom and pan:</b> use the figure toolbar to explore a region. <b>View → Fit → All Data</b> restores the view around visible curves; <b>Selected Lines</b> focuses on the selection.</li>
        <li><b>Drag Measure:</b> drag between two points to inspect their differences. Press <b>Escape</b> to clear the measurement.</li>
        <li><b>Inspect:</b> crosshair and extrema tools help locate coordinates and extrema on the plotted data.</li>
        <li><b>Line editing:</b> select one curve, open the scissors control, then choose Keep or Remove and drag an X interval. Escape cancels the drag; turn editing off when finished. Save your project before removing data.</li>
        <li><b>Axis scales:</b> right-click empty figure space to set X and Y independently to linear or logarithmic.</li></ul>
        <p><b>Note:</b> Logarithmic scales hide nonpositive samples without changing the source data. A blank view can mean that no visible data are positive on the selected axes.</p>"""),
    ("bundles", "Select and manage curves", """
        <ol><li>Click a curve to select or deselect it. <b>Ctrl-click</b> toggles selection; <b>Shift-click</b> adds to it. Right-drag selects a region.</li>
        <li>Open <b>Lines</b> to browse bundles and individual curves.</li>
        <li>Right-click a curve or bundle for appearance, visibility, selection, fit-to-view and deletion actions. Right-clicking a selected curve preserves the selection.</li></ol>
        <p><b>Edit</b> also provides select-all, clear-selection and delete-selected actions. Bundle appearance changes existing curves; changing scientific inputs requires plotting again.</p>
        <p><b>Warning:</b> Save a project before deleting results you may need later.</p>"""),
    ("projects", "Save, recover and export", """
        <ul><li><b>File → Save Project:</b> stores the workspace for later use. <b>Open Project</b> restores it.</li>
        <li><b>File → Recover Autosaved Session:</b> restores a recovery copy. Preferences control automatic recovery saving and previous project versions.</li>
        <li><b>File → Export Figure:</b> opens a preview with Output, Axes and Lines settings. Choose dimensions, resolution and appearance, then <b>Save</b>.</li></ul>
        <p><b>Note:</b> Export-dialog changes apply only to the saved figure. An exported image is not an editable project. Save a project separately to continue working.</p>"""),
    ("extensions", "Use analysis extensions", """
        <p>Installed analysis tools appear under <b>Extensions</b> in the sidebar and may add curve context-menu actions. Plot or import curves first, then choose sources in the extension.</p>
        <p>Use <b>Use plot selection</b> to copy your current curve selection into the extension. Analysis results are additional curves; source curves are preserved.</p>
        <p><b>Note:</b> If a tool is missing, its extension must be installed in the same application environment. Restart after installation. The guide describes Gaussian analysis and baseline correction when those extensions are available.</p>"""),
    ("gaussian", "Fit a Gaussian peak or dip", """
        <ol><li>Open <b>Gaussian analysis → Fit setup</b>. Select source curves or press <b>Use plot selection</b>.</li>
        <li>Enter <b>Range start</b> and <b>Range end</b>, or use <b>Choose range on figure</b> to mark the feature.</li>
        <li>Choose a constant, linear or zero <b>Baseline</b> and a positive peak or negative dip. Leave initial parameters as <b>auto</b>, or enter values. A fixed parameter requires a numeric value.</li>
        <li>Press <b>Create fit(s)</b>. Each source is fitted independently.</li>
        <li>In <b>Results</b>, select a fit to inspect parameters, standard errors, fit statistics and residuals. Use <b>Edit settings</b> and <b>Update selected fit</b> to revise it.</li></ol>
        <p><b>Limitations:</b> This is an unweighted single-Gaussian fit to plotted samples, including interpolation. It is not a multi-peak decomposition. Center, sigma and FWHM use X units; amplitude and baseline use Y units; area uses X × Y. Fit errors are distinct from simulation ensemble error bars.</p>"""),
    ("baseline", "Subtract a linear baseline", """
        <ol><li>Open <b>Baseline correction</b> and choose a <b>Source curve</b> or use the plot selection.</li>
        <li>Choose background-only regions on the figure, or enter Range start and Range end and press <b>Add region</b>. Exclude the peaks you want to retain.</li>
        <li>Inspect <b>Results</b>: the preview uses the current source and regions.</li>
        <li>Press <b>Create corrected curve</b> to save a result. To revise a saved correction, select it and press <b>Update selected correction</b>.</li></ol>
        <p>A straight line is fitted to finite samples in the selected regions and subtracted from the source. The original remains intact.</p>
        <p><b>Limitations:</b> Background regions must contain enough distinct X values to fit a line. Curved backgrounds and peaks included in the regions can bias the correction. Saved curves do not change until you update them.</p>"""),
    ("troubleshooting", "Resolve common problems", """
        <h2>No curve appears</h2><p>Enable at least one model, load the required material or spectrum, and press <b>Plot</b>. Check curve visibility in <b>Lines</b>, then fit all data. For logarithmic axes, ensure the plotted values are positive.</p>
        <h2>Import or simulation fails</h2><p>Check the two-column import format, finite values and unique ordered wavelengths. For mixtures, load both stocks with overlapping wavelengths. Check parameter units and physical limits; reduce the sweep or sample count if it exceeds the configured limit.</p>
        <h2>Error bars are absent</h2><p>They require an ensemble mean with at least two Gaussian draws. Set Sigma and Num, replot, then enable Error bars. Individual draws have none.</p>
        <h2>Controls do not fit</h2><p>Resize the side panel with its divider, scroll within the panel or dialog, or reduce the font size in <b>Settings → Preferences → Appearance</b>.</p>
        <h2>Unexpected error or lost work</h2><p>Use <b>File → Recover Autosaved Session</b> for recovery. Open <b>Help → Report a problem</b>, describe what happened and press <b>Review report</b>. Review the contents before saving a diagnostic ZIP or sending a report. Online sending requires a configured reporting service; local saving is available without it.</p>"""),
)

@lru_cache(maxsize=32)
def equation_image(formula, points, color):
    stream = BytesIO()
    with rc_context({"figure.facecolor": "none", "savefig.facecolor": "none"}):
        math_to_image(f"${formula}$", stream, prop=FontProperties(size=points),
                      dpi=288, format="png", color=color)
    return QImage.fromData(stream.getvalue())


class HelpDialog(QDialog):
    def __init__(self, simulations, parent=None):
        super().__init__(parent)
        self.setWindowTitle("GoldCoin Help")
        self.resize(self.screen().availableGeometry().size() * 0.9)
        self.resize(min(self.width(), 900), min(self.height(), 620))
        self.sections = QListWidget()
        self.sections.setObjectName("helpTopics")
        self.sections.setWordWrap(True)
        self.sections.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.sections.setAccessibleName("Help topics")
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search help…")
        self.search.setAccessibleName("Search help")
        self.search.setClearButtonEnabled(True)
        self.empty = QLabel("No matching topics. Try another word.")
        self.empty.setWordWrap(True)
        self.empty.hide()
        self.content = QTextBrowser()
        self.content.setAccessibleName("Help article")
        self.content.document().setDocumentMargin(16)
        self.content.setOpenLinks(False)
        self.content.anchorClicked.connect(self._follow_link)
        self.expanded = set()
        self.pages = {key: (title, text) for key, title, text in HELP_SECTIONS}
        for sim in simulations:
            guide = MODEL_GUIDES.get(sim.widget_name)
            if guide:
                text = " ".join((escape(sim.description), guide.summary, *guide.steps, guide.reading, guide.limit,
                                 *(heading + " " + body for heading, body in guide.details)))
            else:
                text = f"<p>{escape(sim.description)}</p>"
            self.pages[sim.widget_name] = (sim.title_label, text)
        self.groups = (
            ("Getting Started", ["start", "import", "projects"]),
            ("Simulations", ["parameters", "uncertainty", *[sim.widget_name for sim in simulations]]),
            ("Figure Tools", ["figure", "bundles"]),
            ("Extensions", ["extensions", "gaussian", "baseline"]),
            ("Troubleshooting", ["troubleshooting"]),
        )
        self._page_rows = {}
        for category, keys in self.groups:
            heading = QListWidgetItem(category, self.sections)
            heading.setFlags(Qt.ItemFlag.NoItemFlags)
            font = heading.font()
            font.setBold(True)
            heading.setFont(font)
            for key in keys:
                self._page_rows[key] = self.sections.count()
                item = QListWidgetItem(self.pages[key][0], self.sections)
                item.setData(Qt.ItemDataRole.UserRole, key)
        self.sections.currentRowChanged.connect(self._show_page)
        self.search.textChanged.connect(self._filter_topics)
        navigation = QWidget()
        nav_layout = QVBoxLayout(navigation)
        nav_layout.setContentsMargins(0, 0, 0, 0)
        nav_layout.addWidget(self.search)
        nav_layout.addWidget(self.empty)
        nav_layout.addWidget(self.sections)
        self.splitter = splitter = QSplitter()
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(navigation)
        splitter.addWidget(self.content)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([270, 600])
        splitter.splitterMoved.connect(lambda *_: self._refresh_article())
        layout = QVBoxLayout(self)
        layout.addWidget(splitter)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.close)
        layout.addWidget(buttons)
        self.sections.setCurrentRow(self._page_rows["start"])

    def _filter_topics(self, query):
        words = query.casefold().split()
        matches = []
        for category, keys in self.groups:
            visible = False
            for key in keys:
                title, body = self.pages[key]
                match = all(word in (title + " " + body).casefold() for word in words)
                self.sections.item(self._page_rows[key]).setHidden(not match)
                if match:
                    matches.append(self._page_rows[key])
                visible |= match
            self.sections.item(self._page_rows[keys[0]] - 1).setHidden(not visible)
        self.empty.setVisible(not matches)
        if matches:
            if self.sections.currentRow() not in matches:
                self.sections.setCurrentRow(matches[0])
            self._show_page(self.sections.currentRow())
        else:
            self.content.clear()

    def _follow_link(self, url):
        if url.scheme() == "https":
            QDesktopServices.openUrl(url)
        elif url.scheme() == "detail":
            detail = (self.sections.currentItem().data(Qt.ItemDataRole.UserRole), int(url.path()))
            self.expanded.symmetric_difference_update({detail})
            self._refresh_article()

    def _refresh_article(self):
        if self.sections.currentItem() and not self.sections.currentItem().isHidden():
            bar = self.content.verticalScrollBar()
            position = bar.value()
            self._show_page(self.sections.currentRow())
            bar.setValue(position)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "splitter"):
            direction = Qt.Orientation.Vertical if self.width() < 640 else Qt.Orientation.Horizontal
            if self.splitter.orientation() != direction:
                self.splitter.setOrientation(direction)
                self.splitter.setSizes([140, 440] if direction == Qt.Orientation.Vertical else [270, 600])
            self._refresh_article()

    def changeEvent(self, event):
        super().changeEvent(event)
        if hasattr(self, "_page_rows") and event.type() in (QEvent.Type.FontChange, QEvent.Type.PaletteChange):
            self._refresh_article()

    def _model_article(self, key, points):
        guide = MODEL_GUIDES[key]
        color = self.content.palette().color(QPalette.ColorRole.Text).name()
        image = equation_image(guide.equation, points + 2, color)
        resource = QUrl("equation:" + key)
        self.content.document().addResource(QTextDocument.ResourceType.ImageResource, resource, image)
        width = min(image.width() * self.content.logicalDpiX() / 288,
                    max(1, self.content.viewport().width() - 48))
        steps = "".join(f"<li>{step}</li>" for step in guide.steps)
        body = (f"<p>{guide.summary}</p><h2>How to use it</h2><ol>{steps}</ol>"
                f'<h2>How the prediction works</h2><p><img src="{resource.toString()}" width="{int(width)}" '
                f'height="{max(1, round(width * image.height() / image.width()))}" alt="{escape(guide.equation)}"></p>'
                f"<p>{guide.reading}</p><h2>When to use this model</h2><p>{guide.limit}</p>")
        for index, (heading, detail) in enumerate(guide.details):
            opened = (key, index) in self.expanded
            marker = "▾" if opened else "▸"
            body += f'<p><a href="detail:{index}">{marker} {heading}</a></p>'
            if opened:
                body += detail
        return body

    def _show_page(self, row):
        item = self.sections.item(row)
        if item is None:
            return
        key = item.data(Qt.ItemDataRole.UserRole)
        if key is not None:
            title, body = self.pages[key]
            font_size = self.content.font().pointSizeF()
            self.content.document().setDefaultStyleSheet(
                f"h1 {{ font-size: {font_size * 1.35}pt; margin-bottom: 16px; }}"
                f"h2 {{ font-size: {font_size * 1.1}pt; margin-top: 20px; }}"
                "p, li { margin-bottom: 10px; }"
            )
            if key in MODEL_GUIDES:
                body = self._model_article(key, font_size)
            self.content.setHtml(f"<h1>{escape(title)}</h1>{body}")
            self.content.verticalScrollBar().setValue(0)

    def show_section(self, key="start"):
        self.search.clear()
        self.sections.setCurrentRow(self._page_rows[key])
        self.show()
        self.raise_()
        self.activateWindow()
