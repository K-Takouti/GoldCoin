from PyQt6.QtCore import QEvent, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QFontDatabase
from PyQt6.QtWidgets import (
    QApplication,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.config.config_enums import ThemeName
from app.models.plot import ModelLineBundle
from string import Template
from matplotlib.colors import to_hex

from app.utils.utils_panel.theme_model_widgets import get_qss_bundle_card



class ModelBundleWidgetItem(QWidget):

    # --- Theme Flag
    THEME = ThemeName.LIGHT  # Default

    # --- Modes 
    MODE_STEPS = "Steps"
    MODE_GAUSS = "Gauss"

    context_requested = pyqtSignal(str, object)
    deletion_requested = pyqtSignal(str)
    selection_requested = pyqtSignal(str)
    hover_requested = pyqtSignal(str)
    hover_clear_requested = pyqtSignal(str)

    def __init__(self, bundle: ModelLineBundle, parent=None, *, bundle_color=None):
        super().__init__(parent)
        self._layout_timer = QTimer(self)
        self._layout_timer.setSingleShot(True)
        self._layout_timer.timeout.connect(self._sync_scroll_height)

        # --- Bundle Information 
        self.bundle = bundle
        self.bundle_id = bundle.id_bundle
        self.bundle_color = bundle_color or self._find_bundle_color()
        self._tag = bundle.tag.value
        self._title = bundle.model.replace("_", " ").title()
        self._parameters = bundle.parameters

        self._hovered = False
        self._selected = False

        self._setup_widget()

    # --- Class Methodes 
    @classmethod 
    def set_theme(cls, theme :ThemeName):
        cls.THEME = theme


    # ------------------------------------------------------------------ External API
    def on_bundle_selected(self, on: bool, selected_bundle_id: str):
        if selected_bundle_id != self.bundle_id:
            return
        self.set_selected(on)

    def set_selected(self, on: bool):
        if self._selected == on:
            return
        self._selected = on
        self.setProperty("selected", on)
        if on:
            self._hovered = False
            self.setProperty("hovered", False)
        self._refresh_style()

    def set_hovered(self, on: bool):
        if self._selected:
            on = False
        if self._hovered == on:
            return
        self._hovered = on
        self.setProperty("hovered", on)
        self._refresh_style()

    # ------------------------------------------------------------------ Mouse events
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.selection_requested.emit(self.bundle_id)
            event.accept()
            return
        super().mousePressEvent(event)

    def contextMenuEvent(self, event):
        self.context_requested.emit(self.bundle_id, event.globalPos())
        event.accept()

    def refresh(self):
        self.bundle_color = self._find_bundle_color()
        self.apply_stylesheet()

    def enterEvent(self, event):
        self.hover_requested.emit(self.bundle_id)
        self.set_hovered(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hover_clear_requested.emit(self.bundle_id)
        self.set_hovered(False)
        super().leaveEvent(event)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange) and hasattr(self, "tiles_container"):
            self._layout_timer.start(0)

    def eventFilter(self, watched, event):
        if watched is self.tiles_scroll.viewport():
            if event.type() == QEvent.Type.ContextMenu:
                self.contextMenuEvent(event)
                return True
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self.selection_requested.emit(self.bundle_id)
                event.accept()
                return True

            if event.type() == QEvent.Type.Wheel:
                delta = event.angleDelta().x()
                if delta == 0:
                    delta = event.angleDelta().y()

                if delta != 0:
                    bar = self.tiles_scroll.horizontalScrollBar()
                    bar.setValue(bar.value() - delta)
                    event.accept()
                    return True

        return super().eventFilter(watched, event)

    # ------------------------------------------------------------------ UI
    def _setup_widget(self):
        self.setObjectName("bundleCard")
        self.setProperty("bundle_id", self.bundle_id)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setProperty("hovered", False)
        self.setProperty("selected", False)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(12)

        left_widget = QWidget(self)
        left_widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        left_widget.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)

        left_col = QVBoxLayout(left_widget)
        left_col.setContentsMargins(0, 0, 0, 0)
        left_col.setSpacing(4)

        self.label_tag = QLabel(str(self._tag))
        self.label_tag.setObjectName("bundleTag")
        self.label_tag.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self.label_title = QLabel(str(self._title))
        self.label_title.setObjectName("bundleTitle")
        self.label_title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        left_col.addWidget(self.label_title)
        left_col.addStretch()

        self.tiles_container = QWidget()
        self.tiles_container.setObjectName("tilesContainer")
        self.tiles_container.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.tiles_container.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        self.tiles_layout = QHBoxLayout(self.tiles_container)
        self.tiles_layout.setContentsMargins(0, 0, 0, 0)
        self.tiles_layout.setSpacing(8)

        for parameter in self._parameters:
            self.tiles_layout.addWidget(self._make_parameter_tile(parameter))

        self.tiles_layout.addStretch()
        self.tiles_scroll = QScrollArea(self)
        self.tiles_scroll.setContentsMargins(0, 0, 0, 0)
        self.tiles_scroll.setObjectName("bundleTilesScroll")
        self.tiles_scroll.setWidget(self.tiles_container)
        self.tiles_scroll.setWidgetResizable(False)
        self.tiles_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.tiles_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.tiles_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tiles_scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.tiles_scroll.viewport().installEventFilter(self)

        header = QHBoxLayout()
        header.addWidget(left_widget)
        header.addStretch()
        header.addWidget(self.label_tag, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(header)
        body = QHBoxLayout()
        body.setSpacing(12)
        body.addWidget(self.tiles_scroll, 1)
        root.addLayout(body)
        self.btn_delete = QPushButton("Delete", self)
        self.btn_delete.setToolTip("Delete this bundle and all its plotted lines")
        self.btn_delete.clicked.connect(lambda: self.deletion_requested.emit(self.bundle_id))
        body.addWidget(self.btn_delete)

        self._apply_fonts()
        self.apply_stylesheet()
        self._sync_scroll_height()

    def _make_parameter_tile(self, parameter) -> QWidget:
        tile = QFrame()
        tile.setObjectName("paramTile")
        tile.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        tile.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        tile_layout = QVBoxLayout(tile)
        tile_layout.setContentsMargins(8, 6, 8, 6)
        tile_layout.setSpacing(4)

        label_name = QLabel(str(parameter.label_text))
        label_name.setObjectName("paramTileName")
        label_name.setWordWrap(False)
        label_name.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        mode_text = self.MODE_GAUSS if parameter.mode_gauss else self.MODE_STEPS
        label_mode = QLabel(f"Mode: {mode_text}")
        label_mode.setObjectName("paramTileMode")
        label_mode.setWordWrap(False)
        label_mode.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        info_widget = QWidget()
        info_widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        info_layout = QFormLayout(info_widget)
        info_layout.setContentsMargins(0, 0, 0, 0)
        info_layout.setHorizontalSpacing(12)
        info_layout.setVerticalSpacing(8)
        info_layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        info_layout.setFormAlignment(Qt.AlignmentFlag.AlignTop)

        mono_family = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()

        for field, val in parameter.active_fields.items():
            name_label = QLabel(str(field).capitalize())
            name_label.setObjectName("paramFieldName")
            name_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

            value_label = QLabel(self._format_value(val))
            value_label.setObjectName("paramFieldValue")
            value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            value_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

            font = value_label.font()
            font.setFamily(mono_family)
            value_label.setFont(font)

            info_layout.addRow(name_label, value_label)

        tile_layout.addWidget(label_name)
        tile_layout.addWidget(label_mode)
        tile_layout.addWidget(info_widget)

        tile.adjustSize()
        return tile

    def _sync_scroll_height(self):
        content_height = self.tiles_container.sizeHint().height()
        scrollbar_height = self.tiles_scroll.horizontalScrollBar().sizeHint().height()
        needs_scrollbar = self.tiles_scroll.horizontalScrollBarPolicy() != Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        viewport_height = content_height + (scrollbar_height if needs_scrollbar else 0)
        self.tiles_scroll.setFixedHeight(viewport_height + 2)

    def _apply_fonts(self):
        tag_font = self.label_tag.font()
        self.label_tag.setFont(tag_font)

        title_font = self.label_title.font()
        title_font.setBold(True)
        self.label_title.setFont(title_font)

    def apply_stylesheet(self):
        qss = get_qss_bundle_card(theme = self.THEME , bundle_color=self.bundle_color)
        self.setStyleSheet(qss)


    # ------------------------------------------------------------------ Helpers
    def _find_bundle_color(self) -> str:
        for model_line in self.bundle.model_lines:
            if model_line is not None:
                return to_hex(model_line.linestyle.color if model_line.linestyle is not None else model_line.line.get_color())
        return "#9CA3AF" # Default Color

    def _format_value(self, val) -> str:
        if isinstance(val, float):
            return f"{val:.2f}"
        if val is None:
            return "0"
        return str(val)

    def _refresh_style(self):
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()


#%%%
"""
--------------------------       --------------------------
-------------------------- TESTS --------------------------
--------------------------       --------------------------
"""

''' python -m app.utils.utils_panel.model_bundle_widget '''

if __name__ == "__main__":
    import sys

    from app.utils.utils_test.random_bundle import make_radom_bundle_line

    class TestPanel(QWidget):
        def __init__(self):
            super().__init__()

            self.setWindowTitle("ModelBundleWidgetItem test")
            self.resize(700, 550)

            self.widgets_by_id: dict[str, ModelBundleWidgetItem] = {}
            self.selected_bundle_id: str | None = None
            self.hovered_bundle_id: str | None = None

            root = QVBoxLayout(self)

            top_bar = QHBoxLayout()

            self.btn_add = QPushButton("Add random bundle widget")
            self.btn_add.clicked.connect(self.add_bundle_widget)
            top_bar.addWidget(self.btn_add)

            self.btn_clear = QPushButton("Clear selection")
            self.btn_clear.clicked.connect(self.clear_selection)
            top_bar.addWidget(self.btn_clear)

            top_bar.addStretch()

            root.addLayout(top_bar)

            self.label_selected = QLabel("Selected: None")
            self.label_hovered = QLabel("Hovered: None")
            root.addWidget(self.label_selected)
            root.addWidget(self.label_hovered)

            self.container = QWidget()
            self.container_layout = QVBoxLayout(self.container)
            self.container_layout.setContentsMargins(8, 8, 8, 8)
            self.container_layout.setSpacing(10)
            self.container_layout.addStretch()

            self.scroll = QScrollArea()
            self.scroll.setWidgetResizable(True)
            self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.scroll.setWidget(self.container)
            root.addWidget(self.scroll)

        def add_bundle_widget(self):
            bundle = make_radom_bundle_line()
            widget = ModelBundleWidgetItem(bundle)

            self.widgets_by_id[widget.bundle_id] = widget

            widget.selection_requested.connect(self.on_selection_requested)
            widget.hover_requested.connect(self.on_hover_requested)
            widget.hover_clear_requested.connect(self.on_hover_cleared)

            self.container_layout.insertWidget(self.container_layout.count() - 1, widget)

        def on_selection_requested(self, bundle_id: str):
            if self.selected_bundle_id == bundle_id:
                self.selected_bundle_id = None
                self._broadcast_selection(False, bundle_id)
                self._update_status_labels()
                return

            old_id = self.selected_bundle_id
            self.selected_bundle_id = bundle_id

            if old_id is not None:
                self._broadcast_selection(False, old_id)

            self._broadcast_selection(True, bundle_id)
            self._update_status_labels()

        def clear_selection(self):
            if self.selected_bundle_id is None:
                return

            old_id = self.selected_bundle_id
            self.selected_bundle_id = None
            self._broadcast_selection(False, old_id)
            self._update_status_labels()

        def _broadcast_selection(self, on: bool, bundle_id: str):
            for widget in self.widgets_by_id.values():
                widget.on_bundle_selected(on, bundle_id)

        def on_hover_requested(self, bundle_id: str):
            self.hovered_bundle_id = bundle_id
            self._update_status_labels()
            print(f"hover enter: {bundle_id}")

        def on_hover_cleared(self, bundle_id: str):
            if self.hovered_bundle_id == bundle_id:
                self.hovered_bundle_id = None
            self._update_status_labels()
            print(f"hover leave: {bundle_id}")

        def _update_status_labels(self):
            self.label_selected.setText(f"Selected: {self.selected_bundle_id or 'None'}")
            self.label_hovered.setText(f"Hovered: {self.hovered_bundle_id or 'None'}")

    app = QApplication(sys.argv)
    window = TestPanel()
    window.show()
    sys.exit(app.exec())
