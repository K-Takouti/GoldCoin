from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget, QWidgetAction


def add_menu_section(menu, title):
    widget = QWidget(menu)
    widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    layout = QHBoxLayout(widget)
    layout.setContentsMargins(8, 2, 8, 2)
    layout.setSpacing(6)
    line = QFrame(widget)
    line.setFrameShape(QFrame.Shape.HLine)
    layout.addWidget(line, 1)
    label = QLabel(title, widget)
    font = label.font()
    font.setPointSizeF(7)
    label.setFont(font)
    label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    layout.addWidget(label)
    action = QWidgetAction(menu)
    action.setDefaultWidget(widget)
    action.setEnabled(False)
    menu.addAction(action)
