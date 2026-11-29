from app.config.config_enums import ThemeName
from app.models.plot import ModelLine
from matplotlib.colors import to_hex
import numpy as np


from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QFormLayout, QHBoxLayout, QLabel, QSizePolicy, QWidget
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFontDatabase
from PyQt6.QtWidgets import QLabel, QFormLayout, QSizePolicy

from app.utils.utils_panel.theme_model_widgets import get_qss_line_card


class ModelLineWidgetItem(QWidget):

    # --- Theme Flag
    THEME = ThemeName.LIGHT  # Default

    # --- Widget Related
    selection_requested     = pyqtSignal(str)       # Clicking will toggle selecting
    context_requested       = pyqtSignal(str, object)
    hover_requested         = pyqtSignal(str)       # Entering will additionally trigger highlight mode
    hover_clear_requested   = pyqtSignal(str)       # Exiting will additionally trigger highlight mode

    def __init__(self, line : ModelLine, parent = None, *, bundle_color=None):
        super().__init__(parent)

        # --- Line Information
        self.line         = line
        self.line_id      = line.id_line
        self.line_color   = bundle_color or to_hex(line.linestyle.color if line.linestyle is not None else line.line.get_color())
        self.parameters   = line.parameters

        # --- Setup Widget
        self._hovered = False
        self._selected = False
        self._setup_widget()

    # --- Class Methodes 
    @classmethod 
    def set_theme(cls, theme :ThemeName):
        cls.THEME = theme

    # --- Connection Functions 
    def on_line_selected(self, on: bool, selected_line_id: str):
        if selected_line_id != self.line_id:
            return
        self.set_selected(on)                    

    def set_selected(self, on: bool):
        self._selected = on
        self.setProperty("selected", on)
        if on:
            self.setProperty("hovered", False)
            self._hovered = False
        self._refresh_style()

    def set_hovered(self, on: bool):
        if self._selected:
            on = False
        if self._hovered == on:
            return
        self._hovered = on
        self.setProperty("hovered", on)
        self._refresh_style()

    # --- Mouse Events
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.selection_requested.emit(self.line_id)
            event.accept()
            return
        super().mousePressEvent(event)

    def enterEvent(self, event):
        self.hover_requested.emit(self.line_id)     # Highlight Event 
        super().enterEvent(event)

    def contextMenuEvent(self, event):
        self.context_requested.emit(self.line_id, event.globalPos())
        event.accept()

    def leaveEvent(self, event):
        self.hover_clear_requested.emit(self.line_id)      # Cancel Highlight 
        super().leaveEvent(event)


    # ------------------------------------------ Widget Related 
    def _setup_widget(self):
            self.setObjectName("lineCard")
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

            self.main_layout = QFormLayout(self)
            self.main_layout.setContentsMargins(10, 8, 10, 8)
            self.main_layout.setHorizontalSpacing(16)
            self.main_layout.setVerticalSpacing(4)
            self.main_layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            self.main_layout.setFormAlignment(Qt.AlignmentFlag.AlignTop)

            if self.line.uncertainty is not None:
                uncertainty = self.line.uncertainty
                label = QLabel(f"Ensemble mean ±1 SD (n={uncertainty.sample_count})")
                label.setToolTip(uncertainty.method)
                self.main_layout.addRow(label)

            mono_family = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()

            for key, val in self.parameters.items():
                label_left = QLabel(str(key))
                label_left.setObjectName("paramName")
                label_left.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

                label_right = QLabel(self._format_value(val))
                label_right.setObjectName("paramValue")
                label_right.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                label_right.setMinimumWidth(90)
                label_right.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

                font = label_right.font()
                font.setFamily(mono_family)
                label_right.setFont(font)

                self.main_layout.addRow(label_left, label_right)

            # --- Initial state properties
            self.setProperty("hovered", False)
            self.setProperty("selected", False)

            # --- Apply StyleSheet
            self.apply_stylesheet()


    # --- Styling 
    def apply_stylesheet(self):
        qss = get_qss_line_card(theme = self.THEME , line_color = self.line_color)
        self.setStyleSheet(qss)


    # --- Helpers 
    def _format_value(self, val) -> str:
        if isinstance(val, (list, tuple, np.ndarray)) and np.size(val) == 1:
            val = np.asarray(val).item()
        if isinstance(val, float):
            return f"{val:g}"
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

''' python -m app.utils.utils_panel.model_line_widget '''


if __name__ == "__main__":
    import sys
    from random import choice

    from PyQt6.QtWidgets import (
        QApplication,
        QWidget,
        QPushButton,
        QVBoxLayout,
        QScrollArea,
    )

    from app.utils.utils_test.random_bundle import make_radom_bundle_line


    class TestPanel(QWidget):
        def __init__(self):
            super().__init__()

            self.setWindowTitle("ModelLineWidgetItem test")

            self.widgets_by_id: dict[str, ModelLineWidgetItem] = {}
            self.selected_line_id: str | None = None

            root = QVBoxLayout(self)

            self.btn_add = QPushButton("Add random line widget")
            self.btn_add.clicked.connect(self.add_model_line_widget)
            root.addWidget(self.btn_add)

            self.container = QWidget()
            self.container_layout = QVBoxLayout(self.container)
            self.container_layout.setContentsMargins(8, 8, 8, 8)
            self.container_layout.setSpacing(8)
            self.container_layout.addStretch()

            self.scroll = QScrollArea()
            self.scroll.setWidgetResizable(True)
            self.scroll.setWidget(self.container)
            root.addWidget(self.scroll)

        def add_model_line_widget(self):
            bundle = make_radom_bundle_line()
            model_line = choice(bundle.model_lines)

            widget = ModelLineWidgetItem(model_line)
            self.widgets_by_id[widget.line_id] = widget

            # --- wire test interactions
            widget.selection_requested.connect(self.on_selection_requested)
            widget.hover_requested.connect(self.on_hover_requested)
            widget.hover_clear_requested.connect(self.on_hover_cleared)

            # insert above stretch
            self.container_layout.insertWidget(self.container_layout.count() - 1, widget)

        def on_selection_requested(self, line_id: str):
            # toggle single selection
            if self.selected_line_id == line_id:
                self.selected_line_id = None
                self._broadcast_selection(False, line_id)
                return

            old_id = self.selected_line_id
            self.selected_line_id = line_id

            if old_id is not None:
                self._broadcast_selection(False, old_id)

            self._broadcast_selection(True, line_id)

        def _broadcast_selection(self, on: bool, line_id: str):
            for widget in self.widgets_by_id.values():
                widget.on_line_selected(on, line_id)

        def on_hover_requested(self, line_id: str):
            print(f"hover enter: {line_id}")

        def on_hover_cleared(self, line_id: str):
            print(f"hover leave: {line_id}")


    app = QApplication(sys.argv)
    window = TestPanel()
    window.resize(420, 500)
    window.show()
    sys.exit(app.exec())