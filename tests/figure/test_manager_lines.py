import unittest
from unittest.mock import Mock

from matplotlib.lines import Line2D

from app.models.plot import ModelLine, ModelLineBundle, ModelLineStyle
from app.utils.line_actions import LineActions
from app.utils.utils_figure.manager_lines import ManagerLines


class LineRegistryTests(unittest.TestCase):
    def setUp(self):
        self.figure = Mock()
        self.figure.autoscale_model_lines.return_value = True
        self.manager = ManagerLines(self.figure)
        self.redraws = Mock()
        self.manager.redraw_requested.connect(self.redraws)

    def bundle(self, name, *identifiers):
        return ModelLineBundle(id_bundle=name, model_lines=[
            ModelLine(id_line=identifier, line=Line2D([0, 1], [1, 2]), linestyle=ModelLineStyle())
            for identifier in identifiers])

    def test_cross_bundle_collision_preserves_registry_and_artists(self):
        original = self.bundle("first", "line")
        self.manager.add_line_bundle(original)
        self.figure.reset_mock()
        with self.assertRaises(ValueError):
            self.manager.add_line_bundle(self.bundle("second", "line"))
        self.assertEqual(self.manager.get_all_bundles(), [original])
        self.assertIs(self.manager.get_model_line("line"), original.model_lines[0])
        self.figure.add_line_bundle.assert_not_called()

    def test_duplicate_identifiers_cannot_replace_existing_bundle(self):
        original = self.bundle("bundle", "line")
        self.manager.add_line_bundle(original)
        self.manager.select_model_line("line")
        with self.assertRaises(ValueError):
            self.manager.add_line_bundle(self.bundle("bundle", "new", "new"))
        self.assertIs(self.manager.get_line_bundle("bundle"), original)
        self.assertEqual(self.manager.get_selected_line_ids(), {"line"})

    def test_valid_replacement_removes_old_identifiers_and_selection(self):
        original = self.bundle("bundle", "old")
        replacement = self.bundle("bundle", "new")
        self.manager.add_line_bundle(original)
        self.manager.select_model_line("old")
        self.manager.add_line_bundle(replacement)
        self.assertEqual(self.manager.get_all_line_ids(), ["new"])
        self.assertEqual(self.manager.get_selected_line_ids(), set())
        self.figure.remove_model_line.assert_called_once_with(original.model_lines[0])

    def test_bulk_registration_autoscales_and_redraws_once(self):
        added = []
        self.manager.line_added.connect(added.append)
        with self.manager.batch_updates():
            for index in range(500):
                self.manager.add_line_bundle(self.bundle(str(index), str(index)))
            self.figure.autoscale_model_lines.assert_not_called()
            self.redraws.assert_not_called()
        self.assertEqual(len(added), 500)
        self.figure.autoscale_model_lines.assert_called_once()
        self.assertEqual(len(self.figure.autoscale_model_lines.call_args.args[0]), 500)
        self.redraws.assert_called_once_with()

    def test_nested_batch_flushes_after_exception_and_remains_usable(self):
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            with self.manager.batch_updates():
                self.manager.add_line_bundle(self.bundle("a", "a"))
                with self.manager.batch_updates():
                    self.manager.add_line_bundle(self.bundle("b", "b"))
                self.redraws.assert_not_called()
                raise RuntimeError("interrupted")
        self.redraws.assert_called_once_with()
        self.manager.add_line_bundle(self.bundle("c", "c"))
        self.assertEqual(self.redraws.call_count, 2)

    def test_empty_batch_does_no_work(self):
        with self.manager.batch_updates():
            pass
        self.figure.autoscale_model_lines.assert_not_called()
        self.redraws.assert_not_called()

    def test_bulk_delete_preserves_unselected_lines_and_emits_removals(self):
        self.manager.add_line_bundle(self.bundle("bundle", "a", "b", "c"))
        self.manager.set_selected_lines(["a", "b"])
        removed = []
        self.manager.line_removed.connect(removed.append)
        self.figure.reset_mock()
        self.redraws.reset_mock()
        LineActions(self.manager).delete_selected(["a", "b", "c"])
        self.assertCountEqual(removed, ["a", "b"])
        self.assertEqual(self.manager.get_all_line_ids(), ["c"])
        self.assertEqual(self.manager.get_selected_line_ids(), set())
        self.figure.autoscale_model_lines.assert_called_once()
        self.redraws.assert_called_once_with()

    def test_replacement_retains_ids_and_notifies_with_complete_registry(self):
        self.manager.add_line_bundle(self.bundle("bundle", "keep", "remove"))
        self.manager.set_single_selected_line("keep")
        removed, changed, snapshots = [], [], []
        self.manager.line_removed.connect(removed.append)
        self.manager.line_changed.connect(changed.append)
        self.manager.bundle_removed.connect(lambda _: snapshots.append(set(self.manager.get_all_line_ids())))
        replacement = self.bundle("bundle", "keep", "add")
        self.figure.reset_mock()
        self.manager.add_line_bundle(replacement)
        self.assertEqual(removed, ["remove"])
        self.assertEqual(changed, ["keep"])
        self.assertEqual(snapshots, [{"keep", "add"}])
        self.assertEqual(self.manager.get_selected_line_ids(), {"keep"})
        self.assertIs(self.manager.get_model_line("keep"), replacement.model_lines[0])
        self.figure.autoscale_model_lines.assert_not_called()
