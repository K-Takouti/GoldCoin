from collections.abc import Callable

from PyQt6.QtGui import QAction, QKeySequence

from app.actions import ApplicationActions
from app.resources.icon_theme_manager import IconThemeManager
from app.uis.menu_definitions import APPLICATION_MENUS, MenuDefinition


class ApplicationMenu:
    def __init__(self, menu_bar, definitions=APPLICATION_MENUS):
        self.actions: dict[str, QAction] = {}
        self.menus = {}
        self.commands = ApplicationActions()
        self._populate(menu_bar, definitions)

    def _populate(self, parent, definitions):
        for definition in definitions:
            if definition is None:
                parent.addSeparator()
            elif isinstance(definition, MenuDefinition):
                menu = parent.addMenu(definition.text)
                menu.setObjectName(definition.key)
                self.menus[definition.key] = menu
                self._populate(menu, definition.items)
            else:
                action = QAction(definition.text, parent)
                action.setObjectName(definition.key)
                action.setData(definition.key)
                action.setCheckable(definition.checkable)
                action.setEnabled(False)
                if definition.shortcut is not None:
                    action.setShortcut(QKeySequence(definition.shortcut))
                if definition.icon is not None:
                    IconThemeManager.bind(action, definition.icon)
                action.triggered.connect(
                    lambda checked=False, key=definition.key: self._trigger(key, checked)
                )
                self.actions[definition.key] = action
                parent.addAction(action)

    def bind(self, key: str, handler: Callable):
        action = self.actions[key]
        self.commands.bind(key, handler)
        action.setEnabled(True)

    def unbind(self, key: str):
        action = self.actions[key]
        self.commands.unbind(key)
        action.setEnabled(False)

    def _trigger(self, key: str, checked: bool):
        if self.actions[key].isCheckable():
            self.commands.execute(key, checked)
        else:
            self.commands.execute(key)
