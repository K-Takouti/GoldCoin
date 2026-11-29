import unittest
from unittest.mock import Mock

from PyQt6.QtWidgets import QApplication, QMenuBar, QWidget

from app.actions import LineAction, LineActions
from app.models.plot import ModelLine, ModelLineStyle
from app.uis.application_menu import ApplicationMenu
from app.uis.line_actions_menu import LineActionsMenu
from app.uis.menu_definitions import ActionDefinition, MenuDefinition


class ActionMenuTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_application_menu_dispatches_and_disables_unbound_commands(self):
        bar = QMenuBar()
        menu = ApplicationMenu(bar, (MenuDefinition("file", "File", (
            ActionDefinition("save", "Save"), ActionDefinition("sidebar", "Sidebar", checkable=True),
        )),))
        self.addCleanup(bar.deleteLater)
        save, sidebar = Mock(), Mock()
        self.assertFalse(menu.actions["save"].isEnabled())
        menu.bind("save", save)
        menu.bind("sidebar", sidebar)
        menu.actions["save"].trigger()
        menu.actions["sidebar"].trigger()
        save.assert_called_once_with()
        sidebar.assert_called_once_with(True)
        menu.unbind("save")
        self.assertFalse(menu.actions["save"].isEnabled())
        menu.actions["save"].trigger()
        save.assert_called_once_with()

    def test_open_line_menu_survives_extension_action_removal(self):
        parent = QWidget()
        self.addCleanup(parent.deleteLater)
        manager = Mock()
        manager.get_all_line_ids.return_value = ["a"]
        manager.get_selected_line_ids.return_value = {"a"}
        manager.get_model_line.return_value = ModelLine(id_line="a", linestyle=ModelLineStyle())
        actions = LineActions(manager)
        callback = Mock()
        actions.register(LineAction("extension.inspect", "Inspect", callback))
        menu = LineActionsMenu(actions, parent)
        menu.show_selection(parent.pos())
        try:
            pending = next(action for action in menu.menu.actions() if action.data() == "extension.inspect")
            actions.unregister("extension.inspect")
            pending.trigger()
            callback.assert_not_called()
        finally:
            menu.menu.close()
            menu.menu.deleteLater()
