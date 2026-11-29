from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QAction, QIcon, QPalette
from PyQt6.QtWidgets import QAbstractButton, QListWidget, QListWidgetItem, QWidget

from app.config.config_enums import ThemeName
from .manager_resources import ResourceManager


class IconThemeManager:
    ICON_NAME = "iconName"
    CHECKED_ICON_NAME = "checkedIconName"
    WINDOW_ICON_NAME = "windowIconName"
    ICON_ROLE = Qt.ItemDataRole.UserRole.value + 1

    @staticmethod
    def bind(target, name: str | Path | QIcon, *, checked: str | None = None):
        if isinstance(target, QListWidgetItem):
            target.setData(IconThemeManager.ICON_ROLE, (name, checked))
        else:
            target.setProperty(IconThemeManager.ICON_NAME, name)
            target.setProperty(IconThemeManager.CHECKED_ICON_NAME, checked)
        IconThemeManager._update(target, name, checked)

    @staticmethod
    def _update(target, name, checked=None, *, window=False):
        widget = target.listWidget() if isinstance(target, QListWidgetItem) else target
        if isinstance(target, QAction):
            widget = target.parent()
        widget.ensurePolished()
        role = QPalette.ColorRole.ButtonText if isinstance(widget, QAbstractButton) else QPalette.ColorRole.Text
        color = widget.palette().color(QPalette.ColorGroup.Active, role)
        if isinstance(name, Path):
            source = QIcon(str(name))
        elif isinstance(name, QIcon):
            source = name
        else:
            source = ResourceManager.icon(name, checked=checked)
        icon = ResourceManager.tinted_icon(source, color)
        if window:
            target.setWindowIcon(icon)
        else:
            target.setIcon(icon)

    @staticmethod
    def register_icons(root):
        for action in root.findChildren(QAction):
            name = action.property(IconThemeManager.ICON_NAME)
            if name:
                IconThemeManager._update(action, name, action.property(IconThemeManager.CHECKED_ICON_NAME))
        for widget in (root, *root.findChildren(QWidget)):
            name = widget.property(IconThemeManager.ICON_NAME)
            if name:
                IconThemeManager._update(widget, name, widget.property(IconThemeManager.CHECKED_ICON_NAME))
            window_name = widget.property(IconThemeManager.WINDOW_ICON_NAME)
            if window_name:
                IconThemeManager._update(widget, window_name, window=True)
            if isinstance(widget, QListWidget):
                for row in range(widget.count()):
                    item = widget.item(row)
                    names = item.data(IconThemeManager.ICON_ROLE)
                    if names:
                        IconThemeManager._update(item, *names)

    @staticmethod
    def apply_theme(root, theme: ThemeName):
        IconThemeManager.register_icons(root)
