from itertools import chain
import sys

from PyQt6 import uic
from PyQt6.QtWidgets import QWidget, QLabel,QTabWidget,QApplication,QLineEdit,QPushButton, QStackedWidget,QLayout
from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from app.config.config_enums import ThemeName
from app.models.plot import ModelLine
from app.models.simulation import Parameter
from app.config.paths import resource_path
from app.utils.utils_const import SimulationTag
from app.utils.utils_figure.manager_lines import ManagerLines

# --- Temporary
from app.utils.utils_panel.model_line_widget import ModelLineWidgetItem
from app.utils.utils_panel.theme_model_widgets import get_qss_scrollbar
from app.utils.utils_panel.model_bundle_widget import ModelBundleWidgetItem
from app.models.plot import ModelLineBundle


class PanelSection(QWidget):

    # --- PyQt Signals 
    bundle_context_requested = pyqtSignal(str, object)
    bundle_selected = pyqtSignal(bool,str)
    bundle_removed  = pyqtSignal(str)   # TODO 
    
    # line_selected   = pyqtSignal(str)
    delete_selected_requested = pyqtSignal(object)
    keep_selected_requested = pyqtSignal(object)
    line_selection_requested = pyqtSignal(str)
    line_context_requested = pyqtSignal(str, object)
    line_highlight_changed = pyqtSignal(bool, str) # Done

    def __init__(self,parent=None):
        super().__init__(parent)

        # ------------------------------------------------------------ Load UI
        path = str(resource_path('app/uis/panel/PanelSection.ui'))
        uic.loadUi(path, self)

        # --------------------------------------------------------- Registry of ModelLineWidgetItem
        self.widgets_bundle_by_id   : dict[str, ModelBundleWidgetItem]  = {} 
        self.copy_widget_bundle     : ModelBundleWidgetItem | None      = None # For repainting purposes              
        self._selected_bundle       : str                               = None

        self.widgets_line_by_id     : dict[str, ModelLineWidgetItem]    = {} 
        self.manager_lines: ManagerLines | None = None

        # --------------------------------------------------------- Typing and Children to ease the work
        self.panel_stacked          : QStackedWidget   = self.findChild(QStackedWidget, "panel_section_stacked_widget")
        # --- PAGE 0 of panel_stacked
        self.bundle_section         : QWidget       # Contains the whole the page
        self.tabs_bundles           : QTabWidget    # Contains Lit and Exp Tabs for 
        self.scroll_lit_widget      : QWidget       # Containes Lit ModelBundleItemWidgets
        self.scroll_exp_widget      : QWidget       # Containes Exp ModelBundleItemWidgets
        # --- PAGE 1
        self.lines_section          : QWidget
        self.details_bundle_widget  : QWidget
        self.panel_lines            : QWidget
        self.btn_delete_selected    : QPushButton
        self.btn_keep_selected      : QPushButton
        self.label_selected_num     : QLabel
        # --- Adding stretch 
        self.scroll_lit_widget.layout().addStretch()                        # Makes sure the ModelLineWidgetItems Appear at the top
        self.scroll_exp_widget.layout().addStretch()
        self.panel_lines.layout().setSizeConstraint(QLayout.SizeConstraint.SetMinAndMaxSize)
        self.label_selected_num.setToolTip("Selected lines in this bundle")

        # --------------------------------------------------------- Connecting
        
        # --- Buttons 
        self.btn_delete_selected.clicked.connect(self._delete_selected_lines)
        self.btn_keep_selected.clicked.connect(self._keep_selected_lines)
        self.sync_selection()
  
    # ------------------------------------------------------------ Adding
    def add_bundle_widget(self, mlb : ModelLineBundle):
        bundle_widget           = ModelBundleWidgetItem(mlb)                        # Create a Widget for it
        self.widgets_bundle_by_id[mlb.id_bundle] = bundle_widget                    # Register The Widget 
        bundle_widget.context_requested.connect(self.bundle_context_requested)
        bundle_widget.deletion_requested.connect(self.bundle_removed.emit)
        bundle_widget.selection_requested.connect(self.toggle_bundle_widget)        # Get Informed if the Widget is clicked
        self.bundle_selected.connect(bundle_widget.on_bundle_selected)              # Inform the Widget if Another Widget got clicked
        container = self.scroll_exp_widget if mlb.tag == SimulationTag.EXPERIMENTAL else self.scroll_lit_widget
        container.layout().insertWidget(0, bundle_widget)

    # ------------------------------------------------------------ Selecting
    def toggle_bundle_widget(self, bundle_id: str):
        self.open_bundle(None if self._selected_bundle == bundle_id else bundle_id)

    def open_bundle(self, bundle_id: str | None):
        if self._selected_bundle == bundle_id:
            return
        if self.manager_lines is not None:
            hovered = self.manager_lines.get_hovered_line_id()
            if hovered in self.widgets_line_by_id:
                self.line_highlight_changed.emit(False, hovered)
        if self._selected_bundle is not None:
            self.bundle_selected.emit(False, self._selected_bundle)
        self._selected_bundle = bundle_id
        self._clear_layout(self.details_bundle_widget.layout())
        self._clear_layout(self.panel_lines.layout())
        self.copy_widget_bundle = None
        self.widgets_line_by_id.clear()
        color = self.widgets_bundle_by_id[bundle_id].bundle_color if bundle_id is not None else None
        self.scroll_lines.setStyleSheet(get_qss_scrollbar(color) if color else "")
        self.panel_stacked.setCurrentIndex(0 if bundle_id is None else 1)
        if bundle_id is not None:
            bundle = self.widgets_bundle_by_id[bundle_id].bundle
            self.tabs_bundles.setCurrentIndex(1 if bundle.tag == SimulationTag.EXPERIMENTAL else 0)
            self.bundle_selected.emit(True, bundle_id)
            self.copy_widget_bundle = ModelBundleWidgetItem(bundle, bundle_color=color)
            self.copy_widget_bundle.set_selected(True)
            self.copy_widget_bundle.setToolTip("Click to return to bundles")
            self.copy_widget_bundle.selection_requested.connect(self.toggle_bundle_widget)
            self.copy_widget_bundle.context_requested.connect(self.bundle_context_requested)
            self.copy_widget_bundle.deletion_requested.connect(self.bundle_removed.emit)
            self.details_bundle_widget.layout().addWidget(self.copy_widget_bundle)
            self._populate_panel_lines(bundle_id)
        self.sync_selection()

    def open_line(self, line_id: str):
        line = self.manager_lines.get_model_line(line_id)
        if line is None:
            return
        self.open_bundle(line.id_bundle)
        QTimer.singleShot(0, lambda: self._scroll_to_line(line_id))

    def _scroll_to_line(self, line_id: str):
        widget = self.widgets_line_by_id.get(line_id)
        if widget is not None:
            self.panel_lines.layout().activate()
            self.scroll_lines.ensureWidgetVisible(widget)

    def toggle_line_widget(self, line_id: str):
        self.line_selection_requested.emit(line_id)

    def sync_selection(self):
        selected = self.manager_lines.get_selected_line_ids() if self.manager_lines else set()
        hovered = self.manager_lines.get_hovered_line_id() if self.manager_lines else None
        for line_id, widget in self.widgets_line_by_id.items():
            widget.set_selected(line_id in selected)
            widget.set_hovered(line_id == hovered)
        count = len(selected.intersection(self.widgets_line_by_id))
        self.label_selected_num.setText(str(count))
        self.btn_delete_selected.setEnabled(count > 0)
        self.btn_keep_selected.setEnabled(count > 0)

    def remove_line_widget(self, line_id: str):
        widget = self.widgets_line_by_id.pop(line_id, None)
        self._delete_widget(self.panel_lines.layout(), widget)
        self.sync_selection()

    def remove_bundle_widget(self, bundle_id: str):
        if self._selected_bundle == bundle_id:
            self.open_bundle(None)
        widget = self.widgets_bundle_by_id.pop(bundle_id)
        self._delete_widget(widget.parentWidget().layout(), widget)

    # ------------------------------------------------------------ Apply Theme

    def apply_theme_on_widget_items(self, theme : ThemeName):

        # for widget in chain(self.widgets_bundle_by_id , self.widgets_line_by_id):
        for widget in self.widgets_bundle_by_id.values():
            widget.apply_stylesheet()
        
        if self.copy_widget_bundle:
            self.copy_widget_bundle.apply_stylesheet()

        for widget in self.widgets_line_by_id.values():
            widget.apply_stylesheet()


    # ------------------------------------------------------------ Highlighting and Selecting

    # --- Highlighting
    def entered_line_widget(self, line_id): 
        self.line_highlight_changed.emit(True, line_id)

    def exited_line_widget(self, line_id):  
        self.line_highlight_changed.emit(False, line_id)

    def on_line_highlight_changed(self, on:bool , line_id : str):
        widget = self.widgets_line_by_id.get(line_id)
        if widget:
            widget.set_hovered(on)

    # ---- Selecting
    def on_select_line(self, on: bool, line_id):
        self.sync_selection()

    def _delete_selected_lines(self):
        self.delete_selected_requested.emit(tuple(self.widgets_line_by_id))

    def _keep_selected_lines(self):
        self.keep_selected_requested.emit(tuple(self.widgets_line_by_id))

    # ------------------------------------------------------------ Helpers
    def _populate_panel_lines(self , bundle_id : str):
        mlb : ModelLineBundle = self.widgets_bundle_by_id[bundle_id].bundle
        for line in mlb.model_lines:
            if line :
                line_widget = self._line_widget(line)
                self.panel_lines.layout().addWidget(line_widget)
                self.widgets_line_by_id[line.id_line] = line_widget
        self.panel_lines.layout().addStretch()

    def _line_widget(self, line):
        widget = ModelLineWidgetItem(line, bundle_color=self.widgets_bundle_by_id[line.id_bundle].bundle_color)
        widget.selection_requested.connect(self.toggle_line_widget)
        widget.context_requested.connect(self.line_context_requested)
        widget.hover_requested.connect(self.entered_line_widget)
        widget.hover_clear_requested.connect(self.exited_line_widget)
        return widget

    def refresh_bundle_widget(self, bundle_id):
        widget = self.widgets_bundle_by_id[bundle_id]
        widget.refresh()
        if self._selected_bundle == bundle_id:
            self.copy_widget_bundle.refresh()
            self.scroll_lines.setStyleSheet(get_qss_scrollbar(widget.bundle_color))
            for line in widget.bundle.model_lines:
                self.refresh_line_widget(line.id_line)

    def refresh_line_widget(self, line_id):
        old = self.widgets_line_by_id.get(line_id)
        if old is not None:
            layout = self.panel_lines.layout()
            index = layout.indexOf(old)
            self._delete_widget(layout, old)
            widget = self._line_widget(self.manager_lines.get_model_line(line_id))
            self.widgets_line_by_id[line_id] = widget
            layout.insertWidget(index, widget)
            self.sync_selection()

    def _clear_layout(self, layout: QLayout):
        ''' Clears All Widgets inside a given Layout'''
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            child_layout = item.layout()

            if child_layout is not None:
                self._clear_layout(child_layout)   # not self.clear_layout(...)
            elif widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def _delete_widget(self, layout :QLayout , widget: QWidget):
        if widget is None:
            return
        try:
            widget.setParent(None)
            widget.deleteLater()
        except RuntimeError:
            pass


#%% Test
"""
--------------------------       --------------------------
-------------------------- TESTS --------------------------
--------------------------       --------------------------
"""

''' python -m app.uis.panel.panel_gui '''


if __name__ == "__main__":

    # --- Needed For Testing
    from numpy import linspace
    from numpy.random import random as nprandom
    from matplotlib.lines import Line2D
    from random import choice, choices , randint
    from string import ascii_letters
    from app.models.plot import ModelLineBundle
    from app.utils.utils_test.random_bundle import make_radom_bundle_line


    def add_model_line_bundle():
        window.add_bundle_widget(make_radom_bundle_line() )

    app = QApplication(sys.argv)
    window =  PanelSection()
    layout = window.layout()

    btn = QPushButton("Add A ModelLineBundle")
    btn.clicked.connect(add_model_line_bundle)
    layout.addWidget(btn)

    window.show()
    sys.exit(app.exec())
