import unittest
from unittest.mock import Mock

from app.actions import ApplicationActions, LineAction, LineActions


class LineActionsTests(unittest.TestCase):
    def setUp(self):
        self.manager = Mock()
        self.manager.get_model_line.side_effect = lambda key: object() if key in {"a", "b"} else None
        self.actions = LineActions(self.manager)
        self.calls = []
        self.definition = LineAction("inspect", "Inspect", self.calls.append)
        self.actions.register(self.definition)

    def test_execution_filters_stale_targets_and_preserves_order(self):
        self.actions.execute("inspect", iter(["b", "missing", "a", "b"]))
        self.assertEqual(self.calls, [("b", "a")])

    def test_empty_selection_does_not_invoke_action(self):
        self.actions.execute("inspect", ["missing"])
        self.assertEqual(self.calls, [])

    def test_duplicate_registration_preserves_original_handler(self):
        with self.assertRaisesRegex(ValueError, "Duplicate line action"):
            self.actions.register(LineAction("inspect", "Replacement", Mock()))
        self.assertIs(self.actions.actions["inspect"], self.definition)
        self.actions.execute("inspect", ["a"])
        self.assertEqual(self.calls, [("a",)])

    def test_registry_is_read_only_and_reflects_removal(self):
        definitions = self.actions.actions
        with self.assertRaises(TypeError):
            definitions["new"] = self.definition
        self.actions.unregister("inspect")
        self.assertNotIn("inspect", definitions)
        self.actions.unregister("inspect")
        self.actions.execute("inspect", ["a"])
        self.assertEqual(self.calls, [])

    def test_legacy_imports_refer_to_the_same_implementations(self):
        from app.utils.line_actions import LineAction as LegacyAction, LineActions as LegacyActions
        self.assertIs(LegacyAction, LineAction)
        self.assertIs(LegacyActions, LineActions)


class ApplicationActionsTests(unittest.TestCase):
    def test_commands_execute_without_a_menu(self):
        commands = ApplicationActions()
        callback = Mock(return_value="saved")
        commands.bind("save", callback)
        self.assertEqual(commands.execute("save"), "saved")
        callback.assert_called_once_with()

    def test_checkable_commands_forward_state(self):
        commands = ApplicationActions()
        callback = Mock()
        commands.bind("sidebar", callback)
        commands.execute("sidebar", True)
        callback.assert_called_once_with(True)

    def test_rebinding_and_unbinding_release_previous_handlers(self):
        commands = ApplicationActions()
        old, new = Mock(), Mock()
        commands.bind("save", old)
        commands.bind("save", new)
        commands.execute("save")
        commands.unbind("save")
        commands.unbind("save")
        commands.execute("save")
        old.assert_not_called()
        new.assert_called_once_with()
