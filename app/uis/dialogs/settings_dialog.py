import sys
from dataclasses import fields
from PyQt6.QtCore import QEvent, QSignalBlocker, QTimer
# ---
from PyQt6 import uic
from PyQt6.QtWidgets import (QDialogButtonBox, QApplication, QCheckBox, QDialog, QDialogButtonBox, 
                             QFormLayout, QHBoxLayout, QLabel, QLineEdit, 
                             QListWidget, QListWidgetItem, QStackedWidget, 
                             QScrollArea, QVBoxLayout, QWidget, QComboBox, QSpinBox, QDoubleSpinBox, QFrame)
# ---
from app.config.models.model_app import AppConfig
from app.config.paths import resource_path
from app.config.config_enums import FontFamily, ThemeName, AxisScale


class SettingsDialog(QDialog):
    def __init__(
        self,
        initial_config: AppConfig,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._layout_timer = QTimer(self)
        self._layout_timer.setSingleShot(True)
        self._layout_timer.timeout.connect(self._update_category_width)

        # ------------------------------ Load UI  
        path = str(resource_path("app/uis/dialogs/SettingsDialog.ui"))
        uic.loadUi(path, self)

        # ------------------------------ Configs
        self._original_cfg  = initial_config
        self._draft_cfg     = initial_config

        # ------------------------------ Widgets Typing

        self.section_changed = { f.name : False  for f in fields(AppConfig)}

        # --- Apperance Page - UI 
        self.themesComboBox             : QComboBox
        self.fontComboBox               : QComboBox
        self.fontSizeSpinBox            : QSpinBox

        # --- Figure Page
        self.dPISpinBox                 : QSpinBox

        # --- OK/Cancel 
        self.buttonBox                  : QDialogButtonBox

        # ------------------------------ Setting Up
        self.fontSizeSpinBox.setRange(*initial_config.ui.FONT_SIZE_RANGE)
        self.dPISpinBox.setRange(*initial_config.figure.DPI_RANGE)
        self.dPISpinBox.setToolTip("Rendering resolution only; on-screen dimensions stay fixed. Export resolution is set separately.")
        self.fontComboBox.clear()
        self.fontComboBox.addItems([font.value for font in FontFamily])
        self._extend_pages()
        for index in range(self.pagesConfigStacked.count()):
            page = self.pagesConfigStacked.widget(index)
            self.pagesConfigStacked.removeWidget(page)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setWidget(page)
            self.pagesConfigStacked.insertWidget(index, scroll)
            for form in page.findChildren(QFormLayout):
                form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.pagesConfigStacked.setCurrentIndex(0)
        self._load_from_cfg(self._draft_cfg)
        self._connect_signals()
        self._update_category_width()

    def _update_category_width(self):
        self.category_list.doItemsLayout()
        self.category_list.setFixedWidth(self.category_list.sizeHintForColumn(0) + 32)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange) and hasattr(self, "category_list"):
            self._layout_timer.start(0)

    def _separator(self, form):
        line = QFrame()
        line.setObjectName("settingsSeparator")
        line.setFixedHeight(1)
        form.addRow(line)

    def _extend_pages(self) -> None:
        self.category_list.item(0).setText("Appearance")
        self.category_list.setCurrentRow(0)
        separator = QFrame()
        separator.setObjectName("settingsSeparator")
        separator.setFixedHeight(1)
        self.formLayout_2.insertRow(1, separator)

        self.xScaleComboBox = QComboBox()
        self.yScaleComboBox = QComboBox()
        for combo in (self.xScaleComboBox, self.yScaleComboBox):
            for scale in AxisScale:
                combo.addItem(scale.value.title(), scale)
            combo.setToolTip("Log scales hide nonpositive values without changing the data.")
        self.gridCheckBox = QCheckBox("Show grid")
        self.formLayout_3.addRow("X axis scale:", self.xScaleComboBox)
        self.formLayout_3.addRow("Y axis scale:", self.yScaleComboBox)
        self.formLayout_3.addRow(self.gridCheckBox)
        self._separator(self.formLayout_3)
        self.lineWidthSpinBox = QDoubleSpinBox()
        self.lineWidthSpinBox.setRange(*self._draft_cfg.figure.LINE_WIDTH_RANGE)
        self.lineWidthSpinBox.setDecimals(2)
        self.lineWidthSpinBox.setSingleStep(0.1)
        self.lineWidthSpinBox.setSuffix(" pt")
        self.antialiasCheckBox = QCheckBox("Smooth lines")
        self.formLayout_3.addRow("Default line width:", self.lineWidthSpinBox)
        self.formLayout_3.addRow("Antialiasing:", self.antialiasCheckBox)
        note = QLabel("Line width applies to simulations using the default width; saved simulation styles are kept. Antialiasing applies to new curves.")
        note.setWordWrap(True)
        self.formLayout_3.addRow(note)
        self._separator(self.formLayout_3)
        self.autoOpenLinePanelCheckBox = QCheckBox("Open Lines on selection")
        self.formLayout_3.addRow(self.autoOpenLinePanelCheckBox)

        simulation_page = QWidget()
        simulation_form = QFormLayout(simulation_page)
        self.splineMethodComboBox = QComboBox()
        self.splineMethodComboBox.addItem("Linear", "linear")
        self.splineMethodComboBox.addItem("Cubic", "cubic")
        self.splinePointsSpinBox = QSpinBox()
        self.splinePointsSpinBox.setRange(*self._draft_cfg.simulation.POINTS_RANGE)
        self.splinePointsSpinBox.setSingleStep(100)
        simulation_form.addRow("Default interpolation:", self.splineMethodComboBox)
        simulation_form.addRow("Interpolation points:", self.splinePointsSpinBox)
        note = QLabel("Defaults apply to new simulations after restarting the application. Existing simulation inputs are kept.")
        note.setWordWrap(True)
        simulation_form.addRow(note)
        self.category_list.addItem("Simulation")
        self.pagesConfigStacked.addWidget(simulation_page)

        export_page = QWidget()
        export_form = QFormLayout(export_page)
        self.exportDpiSpinBox = QSpinBox()
        self.exportDpiSpinBox.setRange(*self._draft_cfg.export.DPI_RANGE)
        self.exportDpiSpinBox.setSingleStep(10)
        self.exportDpiSpinBox.setSuffix(" dpi")
        self.transparentCheckBox = QCheckBox("Transparent background")
        self.tightBboxCheckBox = QCheckBox("Crop extra margins")
        export_form.addRow("Default resolution:", self.exportDpiSpinBox)
        self._separator(export_form)
        export_form.addRow(self.transparentCheckBox)
        export_form.addRow(self.tightBboxCheckBox)
        note = QLabel("Used when opening Save figure. You can adjust these values for each export.")
        note.setWordWrap(True)
        export_form.addRow(note)
        self.category_list.addItem("Export")
        self.pagesConfigStacked.addWidget(export_page)

        saving_page = QWidget()
        saving_form = QFormLayout(saving_page)
        self.autosaveCheckBox = QCheckBox("Save a recovery copy automatically")
        self.autosaveIntervalSpinBox = QSpinBox()
        self.autosaveIntervalSpinBox.setRange(1, 2147483)
        self.autosaveIntervalSpinBox.setSuffix(" s")
        self.backupCheckBox = QCheckBox("Keep previous project versions")
        self.backupCountSpinBox = QSpinBox()
        self.backupCountSpinBox.setRange(1, 1000)
        self.confirmOverwriteCheckBox = QCheckBox("Confirm overwrite in Save As")
        saving_form.addRow(self.autosaveCheckBox)
        saving_form.addRow("Autosave interval:", self.autosaveIntervalSpinBox)
        self._separator(saving_form)
        saving_form.addRow(self.backupCheckBox)
        saving_form.addRow("Previous versions:", self.backupCountSpinBox)
        self._separator(saving_form)
        saving_form.addRow(self.confirmOverwriteCheckBox)
        note = QLabel("Autosave keeps a separate recovery copy, including untitled projects. Use File → Recover Autosaved Session to restore it. Save Project writes your chosen project file.")
        note.setWordWrap(True)
        saving_form.addRow(note)
        self.category_list.addItem("Projects")
        self.pagesConfigStacked.addWidget(saving_page)

    # ------------------------------ Loading Configs

    def _load_from_cfg(self, cfg: AppConfig) -> None:
        widgets = (
            self.themesComboBox, self.fontComboBox, self.fontSizeSpinBox,
            self.dPISpinBox, self.lineWidthSpinBox, self.antialiasCheckBox,
            self.xScaleComboBox, self.yScaleComboBox, self.gridCheckBox,
            self.autoOpenLinePanelCheckBox,
            self.splineMethodComboBox, self.splinePointsSpinBox,
            self.exportDpiSpinBox, self.transparentCheckBox, self.tightBboxCheckBox,
            self.autosaveCheckBox, self.autosaveIntervalSpinBox, self.backupCheckBox,
            self.backupCountSpinBox, self.confirmOverwriteCheckBox,
        )
        blockers = [QSignalBlocker(widget) for widget in widgets]
        self.themesComboBox.setCurrentText(cfg.ui.theme.value)
        self.fontComboBox.setCurrentText(cfg.ui.font_family.value)
        self.fontSizeSpinBox.setValue(cfg.ui.font_size)
        self.xScaleComboBox.setCurrentIndex(self.xScaleComboBox.findData(cfg.figure.default_x_scale))
        self.yScaleComboBox.setCurrentIndex(self.yScaleComboBox.findData(cfg.figure.default_y_scale))
        self.gridCheckBox.setChecked(cfg.figure.show_grid)
        self.dPISpinBox.setValue(cfg.figure.dpi)
        self.lineWidthSpinBox.setValue(cfg.figure.line_width)
        self.antialiasCheckBox.setChecked(cfg.figure.antialias)
        self.autoOpenLinePanelCheckBox.setChecked(cfg.interaction.auto_open_line_panel)
        self.splineMethodComboBox.setCurrentIndex(self.splineMethodComboBox.findData(cfg.simulation.spline_method))
        self.splinePointsSpinBox.setValue(cfg.simulation.spline_points)
        self.exportDpiSpinBox.setValue(cfg.export.dpi)
        self.transparentCheckBox.setChecked(cfg.export.transparent)
        self.tightBboxCheckBox.setChecked(cfg.export.tight_bbox)
        self.autosaveCheckBox.setChecked(cfg.saving.autosave_enabled)
        self.autosaveIntervalSpinBox.setValue(cfg.saving.autosave_interval_seconds)
        self.backupCheckBox.setChecked(cfg.saving.backup_on_save)
        self.backupCountSpinBox.setValue(cfg.saving.backup_count)
        self.confirmOverwriteCheckBox.setChecked(cfg.saving.confirm_overwrite)
        for blocker in blockers:
            blocker.unblock()


    # ------------------------------ Connecting Signals
    def _connect_signals(self) -> None:

        # --- Apperance Page - UI 
        self.themesComboBox.currentTextChanged.connect(self._on_ui_changed)
        self.fontComboBox.currentTextChanged.connect(self._on_ui_changed)
        self.fontSizeSpinBox.valueChanged.connect(self._on_ui_changed)

        # --- Figure Page
        self.xScaleComboBox.currentIndexChanged.connect(self._on_figure_changed)
        self.yScaleComboBox.currentIndexChanged.connect(self._on_figure_changed)
        self.gridCheckBox.toggled.connect(self._on_figure_changed)
        self.dPISpinBox.valueChanged.connect(self._on_figure_changed)
        self.lineWidthSpinBox.valueChanged.connect(self._on_figure_changed)
        self.antialiasCheckBox.toggled.connect(self._on_figure_changed)
        self.autoOpenLinePanelCheckBox.toggled.connect(self._on_interaction_changed)
        self.splineMethodComboBox.currentIndexChanged.connect(self._on_simulation_changed)
        self.splinePointsSpinBox.valueChanged.connect(self._on_simulation_changed)
        self.exportDpiSpinBox.valueChanged.connect(self._on_export_changed)
        self.transparentCheckBox.toggled.connect(self._on_export_changed)
        self.tightBboxCheckBox.toggled.connect(self._on_export_changed)
        self.autosaveCheckBox.toggled.connect(self._on_saving_changed)
        self.autosaveIntervalSpinBox.valueChanged.connect(self._on_saving_changed)
        self.backupCheckBox.toggled.connect(self._on_saving_changed)
        self.backupCountSpinBox.valueChanged.connect(self._on_saving_changed)
        self.confirmOverwriteCheckBox.toggled.connect(self._on_saving_changed)

        # --- OK / Cancel
        self.buttonBox.accepted.connect(self.accept)
        self.buttonBox.rejected.connect(self.reject)

    # ------------------------------ OK/Cancel Callbacks 
    def result_config(self) -> AppConfig:
        return self._draft_cfg

    def reset_to_original(self) -> None:
        self._draft_cfg = self._original_cfg
        self._load_from_cfg(self._original_cfg)
        self.section_changed = {f.name: False for f in fields(AppConfig)}


    # ------------------------------ Register Changes 
    def _on_ui_changed(self) -> None:
        self.section_changed['ui'] = True
        self._draft_cfg = self._draft_cfg.updated(
            ui = self._draft_cfg.ui.updated(
                theme       = ThemeName(self.themesComboBox.currentText()),
                font_family = FontFamily(self.fontComboBox.currentText()),
                font_size   = self.fontSizeSpinBox.value(),
            )
        )
    
    def _on_figure_changed(self) -> None:
        self.section_changed['figure'] = True
        self._draft_cfg = self._draft_cfg.updated(
            figure = self._draft_cfg.figure.updated(
                default_x_scale=self.xScaleComboBox.currentData(),
                default_y_scale=self.yScaleComboBox.currentData(),
                show_grid=self.gridCheckBox.isChecked(),
                dpi = self.dPISpinBox.value(),
                line_width = self.lineWidthSpinBox.value(),
                antialias = self.antialiasCheckBox.isChecked(),
            )
        )





    def _on_interaction_changed(self) -> None:
        self.section_changed['interaction'] = True
        self._draft_cfg = self._draft_cfg.updated(
            interaction=self._draft_cfg.interaction.updated(
                auto_open_line_panel=self.autoOpenLinePanelCheckBox.isChecked(),
            )
        )

    def _on_simulation_changed(self) -> None:
        self.section_changed['simulation'] = True
        self._draft_cfg = self._draft_cfg.updated(
            simulation=self._draft_cfg.simulation.updated(
                spline_method=self.splineMethodComboBox.currentData(),
                spline_points=self.splinePointsSpinBox.value(),
            )
        )

    def _on_export_changed(self) -> None:
        self.section_changed['export'] = True
        self._draft_cfg = self._draft_cfg.updated(
            export=self._draft_cfg.export.updated(
                dpi=self.exportDpiSpinBox.value(),
                transparent=self.transparentCheckBox.isChecked(),
                tight_bbox=self.tightBboxCheckBox.isChecked(),
            )
        )

    def _on_saving_changed(self) -> None:
        self.section_changed['saving'] = True
        self._draft_cfg = self._draft_cfg.updated(saving=self._draft_cfg.saving.updated(
            autosave_enabled=self.autosaveCheckBox.isChecked(),
            autosave_interval_seconds=self.autosaveIntervalSpinBox.value(),
            backup_on_save=self.backupCheckBox.isChecked(),
            backup_count=self.backupCountSpinBox.value(),
            confirm_overwrite=self.confirmOverwriteCheckBox.isChecked(),
        ))


#%% Tests
"""
--------------------------       --------------------------
-------------------------- TESTS --------------------------
--------------------------       --------------------------
"""

''' python -m app.uis.config.config_gui '''

if __name__ == "__main__":
    init_config = AppConfig()

    app = QApplication(sys.argv)
    dialog = SettingsDialog(initial_config= init_config)

    if dialog.exec():
        print("Pressed OK OUTSIDE")
    else:
        print("Pressed Cancel")
