
from PyQt6.QtWidgets import (QApplication, QScrollArea, QListWidget, QStackedWidget)

import sys
from app.resources.icon_theme_manager import IconThemeManager
from app.uis.application_menu import ApplicationMenu

from app.config.paths import resource_path

from app.uis.panel.panel_gui import PanelSection
from app.utils.main_utils import get_style
from app.utils.utils_uis import NoFocusDelegate

from PyQt6 import uic
from PyQt6.QtCore import QLocale, Qt, pyqtSignal, QSize, QTimer, QEvent
from PyQt6.QtGui import QDoubleValidator, QIcon
from PyQt6.QtWidgets import QFrame, QVBoxLayout, QComboBox, QLabel, QListView, QListWidgetItem, QMainWindow, QPushButton, QWidget,QStyle,QStyleFactory

# --- 
from app.utils.utils_figure.figure_widget import AppFigureCanvas



class MainView(QMainWindow):

    ############################################################
    #                          Signals                         #
    ############################################################
    # --- Menu Bar
    signal_change_section = pyqtSignal(int)

    # --- Figure 
    signal_change_btn_fig = pyqtSignal(int)
    signal_change_btn_zoom = pyqtSignal(int)


    ############################################################
    #                           Init                           #
    ############################################################
    def __init__(self):
        super(MainView,self).__init__()
        uic.loadUi(str(resource_path('app/uis/maingui.ui')), self)
        self.application_menu = ApplicationMenu(self.menuBar())


        ############################################################
        #                      Main Window                         #
        ############################################################
        available = self.screen().availableGeometry()
        self.resize(available.size() * 0.9)
        self.move(available.center() - self.rect().center())
        if available.width() < 1100 or available.height() < 700:
            self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)

        ############################################################
        #                       Menu Bar                           #
        ############################################################

        self.menu_icons.clear()
        self.menu_icons.setUniformItemSizes(False)
        self.menu_icons.setGridSize(QSize())
        self.menu_icons.setSpacing(2)
        self.menu_icons.setItemDelegate(NoFocusDelegate())
        self.menu_bar.setMinimumWidth(140)
        self.menu_bar.setMaximumWidth(16777215)
        self.menu_pane.setMinimumWidth(200)
        self.menu_pane.setMaximumWidth(16777215)
        section_scroll = QScrollArea(self.menu_pane)
        section_scroll.setWidgetResizable(True)
        section_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.verticalLayout_5.replaceWidget(self.menu_stacked, section_scroll)
        section_scroll.setWidget(self.menu_stacked)
        self.figure_pane.setMinimumWidth(self.main_figure.minimumWidth())
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self._layout_font = None
        self._layout_timer = QTimer(self)
        self._layout_timer.setSingleShot(True)
        self._layout_timer.timeout.connect(self._resize_sidebar)
        self._navigation_timer = QTimer(self)
        self._navigation_timer.setSingleShot(True)
        self._navigation_timer.timeout.connect(self.update_font_layout)
        self.compact_sidebar_button = QPushButton(self.menu_bar)
        self.compact_sidebar_button.setCheckable(True)
        self.compact_sidebar_button.setToolTip("Toggle icons-only sidebar")
        self.compact_sidebar_button.setAccessibleName("Toggle icons-only sidebar")
        IconThemeManager.bind(self.compact_sidebar_button, "fold_icon")
        self.verticalLayout_2.insertWidget(2, self.compact_sidebar_button)
        self.compact_sidebar_button.toggled.connect(self.set_sidebar_compact)
        self._section_groups = []
        self._sections = {}
        self._section_items = {}
        self.extension_views = {}
        self._add_section_group("Simulations")
        self.add_section("experimental", "Experimental", "experimental_icon", self.exp_section)
        self.add_section("literature", "Literature", "literatur_icon", self.lit_section)
        self._add_section_group("Lines")
        self.add_section("lines", "Lines", "manager_icon", self.panel_section)
        self._add_section_group("Extensions")
        self.menu_icons.currentItemChanged.connect(self._select_section)
        self.menu_icons.itemPressed.connect(lambda _item: self.collapse_icon.setChecked(True))
        self.show_section("experimental")
        self.set_sidebar_compact(True)

        ############################################################
        #                        Figure                            #
        ############################################################
        # --- Typings
        self.main_figure            : AppFigureCanvas

        # Figure Btns
        self.figure_btns.setItemDelegate(NoFocusDelegate())

        # Zoom Btns
        self.zoom_btns.addItem(QListWidgetItem(""))
        self.zoom_btns.addItem(QListWidgetItem(""))
        self.zoom_btns.addItem(QListWidgetItem(""))
        for toolbar, names in (
            (self.figure_btns, ("crosshair_icon", "maximum_icon", "measure_icon")),
            (self.zoom_btns, ("mouse_icon", "zoomarea_icon", "span_icon", "fit_icon", "fit_selected_icon")),
        ):
            for index, name in enumerate(names):
                IconThemeManager.bind(toolbar.item(index), name)
        IconThemeManager.register_icons(self)
        self.figure_btns.item(2).setToolTip("Drag Measure: drag between two points to read Δx and Δy. Escape clears.")
        self.zoom_btns.item(3).setToolTip("Fit all data")
        self.zoom_btns.item(4).setToolTip("Fit selected lines: fit the view to visible selected lines.")
        self.zoom_btns.setItemDelegate(NoFocusDelegate())
        self.zoom_btns.setSpacing(0)

        # Connectiing
        self.figure_btns.itemClicked.connect(self.change_btn_fig)
        self.zoom_btns.currentRowChanged.connect(self.change_btn_zoom)
        self.zoom_btns.setCurrentRow(0)

        self.line_editing_btns = QListWidget(self.widget)
        self.line_editing_btns.setObjectName("lineEditingTools")
        self.line_editing_btns.setAccessibleName("Line Editing")
        self.line_editing_btns.setItemDelegate(NoFocusDelegate())
        self.line_editing_btns.setIconSize(QSize(28, 28))
        self.line_editing_btns.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.line_editing_btns.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        item = QListWidgetItem("Editing: Off", self.line_editing_btns)
        IconThemeManager.bind(item, "scissors_icon")
        item.setToolTip("Line Editing is off. Select one line, then choose Keep or Remove.")
        self.horizontalLayout_3.insertWidget(2, self.line_editing_btns)
        self.toolbar_scroll = QScrollArea()
        self.toolbar_scroll.setWidgetResizable(True)
        self.toolbar_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.toolbar_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.verticalLayout_6.replaceWidget(self.widget, self.toolbar_scroll)
        self.toolbar_scroll.setWidget(self.widget)
        self._size_figure_toolbar()

        ############################################################
        #                      Experimental                        #
        ############################################################
        self.upload_button          = self.exp_section.upload_button
        self.status_upload          = self.exp_section.status_upload
        self.exp_plot_button        = self.exp_section.exp_plot_button
        self.exp_placeholder_widget = self.exp_section.exp_placeholder_widget

        # ############################################################
        # #                       Literatur                          #
        # ############################################################
        self.lit_plot_button = self.lit_section.lit_plot_button
        self.lit_placeholder_widget = self.lit_section.lit_placeholder_widget
        QApplication.instance().installEventFilter(self)

        ############################################################
        #                       Analysis                           #
        ############################################################
        # TODO not implemented yet

        ############################################################
        #                     Panel Section                        #
        ############################################################
        self.panel_section : PanelSection = self.findChild(QWidget, "panel_section")


    ############################################################
    #                       Methodes                           #
    ############################################################

    def _size_figure_toolbar(self):
        editing = self.line_editing_btns
        metrics = editing.fontMetrics()
        cell = max(editing.iconSize().height(), metrics.height()) + 12
        height = cell + 4
        self.widget.setFixedHeight(height)
        self.save_icon.setFixedSize(height, height)
        for toolbar in (self.figure_btns, self.zoom_btns):
            toolbar.setFixedHeight(height)
            toolbar.setGridSize(QSize(cell, cell))
            for index in range(toolbar.count()):
                toolbar.item(index).setSizeHint(QSize(cell, cell))
        self.zoom_btns.setFixedWidth(self.zoom_btns.count() * cell + 4)
        self.figure_btns.setMinimumWidth(self.figure_btns.count() * cell + 4)
        width = metrics.horizontalAdvance("Editing: Remove") + editing.iconSize().width() + 24
        editing.item(0).setSizeHint(QSize(width, cell))
        editing.setFixedSize(width + 4, height)
        self.toolbar_scroll.setFixedHeight(height + self.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent))

    def update_font_layout(self):
        compact = self.compact_sidebar_button.isChecked()
        for item in self._section_groups:
            group = self.menu_icons.itemWidget(item)
            group.ensurePolished()
            group.layout().invalidate()
            item.setSizeHint(group.sizeHint() + QSize(12, 0))
        metrics = self.menu_icons.fontMetrics()
        icon_size = self.menu_icons.iconSize()
        for item in self._section_items.values():
            item.setSizeHint(QSize(48, 48) if compact else QSize(
                metrics.horizontalAdvance(item.toolTip()) + icon_size.width() + 24,
                max(metrics.height(), icon_size.height()) + 16))
        self.menu_icons.doItemsLayout()
        width = self.menu_icons.sizeHintForColumn(0) + 24
        self.menu_bar.setFixedWidth(60 if self.compact_sidebar_button.isChecked() else max(140, width))
        if hasattr(self, "toolbar_scroll"):
            self._size_figure_toolbar()
        font = self.font().toString()
        if font != self._layout_font:
            self._layout_timer.start(0)
            self._layout_font = font

    def set_sidebar_compact(self, compact):
        if self.compact_sidebar_button.isChecked() != compact:
            self.compact_sidebar_button.setChecked(compact)
            return
        self.compact_sidebar_button.setText("" if compact else "Icons only")
        IconThemeManager.bind(self.compact_sidebar_button, "unfold_icon" if compact else "fold_icon")
        for item in self._section_groups:
            group = self.menu_icons.itemWidget(item)
            group.findChild(QLabel).setVisible(not compact)
        for item in self._section_items.values():
            item.setText("" if compact else item.toolTip())
            item.setSizeHint(QSize(48, 48) if compact else QSize())
        self.update_font_layout()

    def _resize_sidebar(self):
        if not self.isVisible():
            return
        preferred = max(420, self.fontMetrics().horizontalAdvance("Min: 0000000 Max: 0000000 Step: 0000000") + 64)
        for section, scroll in (
            (self.exp_section, self.exp_section.exp_placeholder_scoll),
            (self.lit_section, self.lit_section.lit_placeholder_scoll),
        ):
            margins = section.layout().contentsMargins()
            content_width = scroll.widget().minimumSizeHint().width()
            preferred = max(preferred, content_width + margins.left() + margins.right()
                            + scroll.verticalScrollBar().sizeHint().width()
                            + 2 * (scroll.frameWidth() + self.menu_stacked.frameWidth()))
        available = self.splitter.width() - self.splitter.handleWidth() * (self.splitter.count() - 1)
        panel = min(preferred, available - self.figure_pane.minimumWidth())
        self.splitter.setSizes([panel, available - panel])

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange) and hasattr(self, "_navigation_timer"):
            self._navigation_timer.start(0)

    def showEvent(self, event):
        super().showEvent(event)
        self._layout_timer.start(0)

    def _add_section_group(self, title):
        item = QListWidgetItem("", self.menu_icons)
        item.setData(Qt.ItemDataRole.AccessibleTextRole, title)
        self._section_groups.append(item)
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        group = QWidget()
        group.setObjectName("navigationGroupContainer")
        group.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout = QVBoxLayout(group)
        layout.setContentsMargins(6, 8, 6, 6)
        layout.setSpacing(6)
        separator = QFrame()
        separator.setObjectName("navigationSeparator")
        separator.setFixedHeight(1)
        layout.addWidget(separator)
        label = QLabel(title)
        label.setObjectName("navigationGroup")
        layout.addWidget(label)
        self.menu_icons.setItemWidget(item, group)

    def add_section(self, key, title, icon, widget):
        if key in self._sections:
            raise ValueError(f"Duplicate sidebar section: {key}")
        self._sections[key] = widget
        if self.menu_stacked.indexOf(widget) < 0:
            self.menu_stacked.addWidget(widget)
        item = QListWidgetItem(title, self.menu_icons)
        item.setData(Qt.ItemDataRole.UserRole, key)
        item.setToolTip(title)
        item.setData(Qt.ItemDataRole.AccessibleTextRole, title)
        if self.compact_sidebar_button.isChecked():
            item.setText("")
            item.setSizeHint(QSize(48, 48))
        IconThemeManager.bind(item, icon)
        self._section_items[key] = item
        self._navigation_timer.start(0)

    def _select_section(self, current, previous):
        if current is not None:
            key = current.data(Qt.ItemDataRole.UserRole)
            self.menu_stacked.setCurrentWidget(self._sections[key])
            self.menu_stacked.show()

    def current_section(self):
        return self.menu_icons.currentItem().data(Qt.ItemDataRole.UserRole)

    def show_section(self, key):
        self.menu_icons.setCurrentItem(self._section_items.get(key, self._section_items["experimental"]))

    def change_btn_fig(self):
        index = self.figure_btns.currentRow()
        self.signal_change_btn_fig.emit(index)

    def change_btn_zoom(self,index):
        self.signal_change_btn_zoom.emit(index)

    def eventFilter(self, watched, event):
        if (event.type() == QEvent.Type.KeyPress
                and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and isinstance(watched, QWidget) and watched.window() is self
                and self.current_section() in ("experimental", "literature")):
            focus = self.focusWidget()
            if focus is not None:
                focus.clearFocus()
            self.keyPressEvent(event)
            return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.current_section() == "experimental":
                self.exp_plot_button.click()
            elif self.current_section() == "literature":
                self.lit_plot_button.click()
        else:
            super().keyPressEvent(event)


"""
--------------------------       --------------------------
-------------------------- TESTS --------------------------
--------------------------       --------------------------
"""

''' python -m app.uis.main_gui  '''

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainView()
    window.show()
    sys.exit(app.exec())
