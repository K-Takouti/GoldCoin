import os
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import Mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('MPLCONFIGDIR', '/tmp/goldcoin-test-mpl')

import numpy as np
from matplotlib.backend_bases import MouseEvent, KeyEvent
from matplotlib.lines import Line2D
from PyQt6.QtWidgets import QApplication

from app.models.line_segments import LineSegments
from app.models.plot import ModelLine, ModelLineBundle, ModelLineStyle
from app.projects.curves import serialize_bundles, deserialize_bundles
from app.projects.repository import ProjectRepository
from app.utils.utils_const import SimulationTag
from app.utils.utils_figure.manager_lines import ManagerLines
from app.uis.figure.main_figure import MainFigure
from app.uis.dialogs.save_figure_dialog import PreviewCanvas


class SegmentTests(unittest.TestCase):
    def setUp(self):
        self.original = np.column_stack((np.arange(1., 10.), np.arange(1., 10.)))
        self.state = LineSegments(self.original)

    def test_keep_remove_repeated_boundaries_order_original(self):
        self.assertTrue(self.state.edit('keep', 8, 2))
        self.assertTrue(self.state.edit('remove', 4, 6))
        np.testing.assert_array_equal(self.state.points()[self.state.active, 0], [2, 3, 7, 8])
        self.assertTrue(np.isnan(self.state.points()[3:6]).all())
        self.assertTrue(self.state.edit('keep', 3, 7))
        np.testing.assert_array_equal(self.state.points()[self.state.active, 0], [3, 7])
        self.state.undo()
        np.testing.assert_array_equal(self.state.points()[self.state.active, 0], [2, 3, 7, 8])
        np.testing.assert_array_equal(self.state.original, self.original)
        self.assertFalse(self.state.original.flags.writeable)

    def test_empty_interval_and_empty_result_are_noops(self):
        for operation, bounds in [('keep', (20, 30)), ('remove', (20, 30)), ('remove', (1, 9)), ('keep', (1, 9))]:
            self.assertFalse(self.state.edit(operation, *bounds))
        self.assertEqual(len(self.state.history), 0)
        self.state.edit('remove', 4, 6)
        for operation in ('keep', 'remove'):
            self.assertFalse(self.state.edit(operation, 4, 6))
        self.assertEqual(len(self.state.history), 1)

    def test_unsorted_duplicate_x_and_existing_gaps(self):
        points = np.array([[3, 3], [1, 1], [2, np.nan], [2, 2], [1, 4]])
        state = LineSegments(points)
        state.edit('keep', 1, 2)
        np.testing.assert_array_equal(state.points()[1:], points[1:])
        state.undo()
        np.testing.assert_array_equal(state.points(), points)

    def test_manager_restore_identity_replacement_and_persistence(self):
        figure = Mock()
        manager = ManagerLines(figure)
        line = Line2D(*self.original.T, label='original')
        model = ModelLine(id_line='one', line=line, linestyle=ModelLineStyle())
        bundle = ModelLineBundle(id_bundle='bundle', tag=SimulationTag.EXPERIMENTAL, model='test')
        bundle.add_model_line(model)
        manager.add_line_bundle(bundle)
        manager.select_model_line('one')
        figure.reset_mock()
        manager.edit_line_segment('one', 'remove', 4, 6)
        manager.edit_line_segment('one', 'keep', 2, 8)
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'test.goldcoin'
            repository = ProjectRepository()
            repository.save(path, serialize_bundles([bundle]))
            restored, lines = deserialize_bundles(repository.load(path))
        np.testing.assert_array_equal(lines['one'].segments.original, self.original)
        np.testing.assert_array_equal(lines['one'].line.get_xydata(), line.get_xydata())
        self.assertEqual(len(lines['one'].segments.history), 2)
        manager.undo_line_segment('one')
        self.assertEqual(len(model.segments.history), 1)
        manager.restore_line_segments('one')
        np.testing.assert_array_equal(line.get_xydata(), self.original)
        self.assertIsNone(model.segments)
        self.assertIs(model.line, line)
        self.assertEqual(line.get_label(), 'original')
        self.assertEqual(model.id_bundle, 'bundle')
        self.assertEqual(manager.get_selected_line_ids(), {'one'})
        figure.autoscale_model_lines.assert_not_called()
        manager.edit_line_segment('one', 'remove', 4, 6)
        manager.update_model_line('one', [20, 30], [1, 2])
        self.assertIsNone(model.segments)
        manager.restore_line_segments('one')
        np.testing.assert_array_equal(line.get_xdata(), [20, 30])


class SegmentInteractionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.canvas = MainFigure()
        self.canvas.resize(700, 450)
        self.model = ModelLine(id_line='one', line=Line2D(np.arange(1., 10.), np.arange(1., 10.)), linestyle=ModelLineStyle())
        self.other = ModelLine(id_line='two', line=Line2D([1, 9], [2, 2]), linestyle=ModelLineStyle())
        self.canvas.add_line_bundle(ModelLineBundle(id_bundle='bundle', model='test', model_lines=[self.model, self.other]))
        self.manager = self.canvas.manager_lines
        self.manager.set_single_selected_line('one')
        self.canvas.show()
        self.app.processEvents()
        self.canvas.draw()

    def tearDown(self):
        self.canvas.close()
        self.canvas.deleteLater()
        self.app.processEvents()

    def event(self, name, x, y=3):
        px, py = self.canvas.ax.transData.transform((x, y))
        self.canvas.callbacks.process(name, MouseEvent(name, self.canvas, px, py, button=1))

    def test_drag_preview_escape_log_axes_and_viewport(self):
        for scale in ('linear', 'log'):
            with self.subTest(scale=scale):
                self.manager.restore_line_segments('one')
                self.canvas.ax.set_xscale(scale)
                self.canvas.ax.set_yscale(scale)
                self.canvas.ax.set_xlim(1, 10)
                self.canvas.ax.set_ylim(1, 10)
                self.canvas.draw()
                self.canvas.set_interaction_tool('remove_portion')
                self.event('button_press_event', 3.5)
                self.event('motion_notify_event', 6.5)
                selector = self.canvas.manager_tools.get_tool('remove_portion').span_selector
                self.assertTrue(any(artist.get_visible() for artist in selector.artists))
                self.canvas.callbacks.process('key_press_event', KeyEvent('key_press_event', self.canvas, key='escape'))
                self.event('button_release_event', 6.5)
                self.assertIsNone(self.model.segments)
                self.event('button_press_event', 3.5)
                self.event('motion_notify_event', 6.5)
                self.event('button_release_event', 6.5)
                self.assertTrue(np.isnan(self.model.line.get_xydata()[3:6]).all())
                np.testing.assert_array_equal(self.other.line.get_xdata(), [1, 9])
                self.assertEqual(self.canvas.ax.get_xlim(), (1, 10))
                self.assertEqual(self.canvas.ax.get_ylim(), (1, 10))
                self.assertEqual(self.canvas.ax.get_xscale(), scale)
                self.assertEqual(self.manager.get_selected_line_ids(), {'one'})

    def test_replacement_during_drag_and_ambiguous_selection(self):
        self.canvas.set_interaction_tool('keep_portion')
        self.event('button_press_event', 2)
        self.manager.update_model_line('one', [1, 2, 3], [1, 2, 3])
        self.event('motion_notify_event', 5)
        self.event('button_release_event', 5)
        self.assertIsNone(self.model.segments)
        self.manager.set_selected_lines({'one', 'two'})
        self.event('button_press_event', 1.5)
        self.event('motion_notify_event', 2.5)
        self.event('button_release_event', 2.5)
        self.assertIsNone(self.model.segments)

    def test_export_uses_gaps_and_context_actions_enable(self):
        actions = self.canvas.line_actions
        self.assertFalse(actions.actions['undo_segment'].enabled(('one',)))
        self.manager.edit_line_segment('one', 'remove', 4, 6)
        self.assertTrue(actions.actions['undo_segment'].enabled(('one',)))
        self.assertFalse(actions.actions['restore_segments'].enabled(('one', 'two')))
        preview = PreviewCanvas()
        preview.load_from_axes(self.canvas.ax, [self.model.line])
        np.testing.assert_array_equal(preview.ax.lines[0].get_xydata(), self.model.line.get_xydata())
        preview.close()
        actions.execute('undo_segment', ['one'])
        self.assertIsNone(self.model.segments)
        self.assertFalse(actions.actions['restore_segments'].enabled(('one',)))

    def test_extrema_do_not_compare_across_gaps(self):
        self.model.line.set_data([1, 2, 3, 4, 5], [1, 5, np.nan, 2, 3])
        minima, maxima = self.canvas.extrema_tool._find_extrema_points(self.model.line)
        self.assertEqual(len(minima), 0)
        self.assertEqual(len(maxima), 0)

    def test_analysis_uses_edited_samples_and_preserves_residual_gaps(self):
        from goldcoin_baseline.numerics import fit_baseline
        from goldcoin_gaussian.numerics import GaussianOptions, fit_gaussian, evaluate_gaussian
        from goldcoin_gaussian.renderer import GaussianRenderer
        x = np.linspace(1, 9, 81)
        values = dict(amplitude=3, center=5, sigma=1, baseline=2, slope=0)
        y = evaluate_gaussian(x, values, 5)
        self.manager.update_model_line('one', x, y)
        self.manager.edit_line_segment('one', 'remove', 4, 5)
        points = self.model.line.get_xydata()
        result = fit_gaussian(*points.T, GaussianOptions(1, 9))
        self.assertEqual(result.x.size, np.isfinite(points[:, 0]).sum())
        self.assertFalse(np.any((result.x >= 4) & (result.x <= 5)))
        self.assertAlmostEqual(result.values['center'], 5, places=6)
        baseline, corrected, _ = fit_baseline(points, [(1, 9)])
        self.assertTrue(np.isnan(corrected[30:41]).all())
        preview = PreviewCanvas()
        renderer = GaussianRenderer(self.canvas, preview, preview.ax, add_bundle=Mock())
        renderer.draw_residuals(result, 'white', 'black', source_points=points)
        self.assertTrue(np.isnan(preview.ax.lines[0].get_ydata()[30:41]).all())
        preview.close()

    def test_tool_group_and_targeted_context_menu(self):
        from app.config.repo import TomlConfigRepository
        from app.config.store import ConfigStore
        from app.controllers.controller_fig import ControllerFigure
        from app.uis.main_gui import MainView
        from app.uis.line_actions_menu import LineActionsMenu
        view = MainView()
        with TemporaryDirectory() as folder:
            store = ConfigStore(TomlConfigRepository(Path(folder) / 'config.toml'))
            store.bootstrap()
            controller = ControllerFigure(store, view)
            self.assertEqual(view.figure_btns.count(), 3)
            self.assertEqual(view.zoom_btns.count(), 5)
            self.assertEqual(view.line_editing_btns.count(), 1)
            self.assertEqual([action.text() for action in controller.line_editing_menu.actions()],
                             ['Keep selected portion', 'Remove selected portion', 'Turn off line editing'])
            item = view.line_editing_btns.item(0)
            self.assertFalse(item.icon().isNull())
            self.assertEqual(item.text(), 'Editing: Off')
            view.show()
            self.app.processEvents()
            for index in range(view.figure_btns.count()):
                self.assertTrue(view.figure_btns.viewport().rect().contains(
                    view.figure_btns.visualItemRect(view.figure_btns.item(index))))
            controller._show_line_editing(view.line_editing_btns.item(0))
            self.assertTrue(all(not action.isEnabled() for action in controller.line_editing_menu.actions()))
            controller.line_editing_menu.close()
            model = ModelLine(id_line='source', line=Line2D([1, 2, 3], [1, 2, 3]), linestyle=ModelLineStyle())
            view.main_figure.add_line_bundle(ModelLineBundle(id_bundle='source', model_lines=[model]))
            view.main_figure.manager_lines.set_single_selected_line('source')
            controller._show_line_editing(view.line_editing_btns.item(0))
            self.assertTrue(all(action.isEnabled() for action in controller.line_editing_menu.actions()[:2]))
            self.assertFalse(controller.stop_line_editing.isEnabled())
            controller.line_editing_menu.actions()[0].trigger()
            self.assertTrue(view.main_figure.manager_tools.is_active('keep_portion'))
            self.assertTrue(item.isSelected())
            self.assertEqual(item.text(), 'Editing: Keep')
            controller._show_line_editing(item)
            controller.line_editing_menu.close()
            self.assertTrue(item.isSelected())
            controller.line_editing_menu.actions()[0].trigger()
            self.assertTrue(view.main_figure.manager_tools.is_active('pan'))
            self.assertFalse(item.isSelected())
            self.assertEqual(item.text(), 'Editing: Off')
            controller.line_editing_menu.actions()[1].trigger()
            self.assertEqual(item.text(), 'Editing: Remove')
            view.main_figure.manager_lines.clear_selected_lines()
            controller._show_line_editing(item)
            self.assertTrue(controller.stop_line_editing.isEnabled())
            controller.stop_line_editing.trigger()
            self.assertFalse(item.isSelected())
            self.assertEqual(item.text(), 'Editing: Off')
            view.main_figure.manager_lines.set_single_selected_line('source')
            controller._show_line_editing(item)
            controller.line_editing_menu.actions()[0].trigger()
            view.main_figure.set_interaction_tool('zoom')
            self.assertFalse(item.isSelected())
            self.assertEqual(item.text(), 'Editing: Off')
            controller.line_editing_menu.close()
            view.close()
            view.deleteLater()
        self.manager.edit_line_segment('one', 'remove', 4, 6)
        self.manager.set_selected_lines({'one', 'two'})
        menu = LineActionsMenu(self.canvas.line_actions, self.canvas, bundle_menu=Mock())
        menu.show('one', self.canvas.pos())
        undo = next(action for action in menu.menu.actions() if action.data() == 'undo_segment')
        self.assertTrue(undo.isEnabled())
        undo.trigger()
        self.assertIsNone(self.model.segments)
        self.assertEqual(self.manager.get_selected_line_ids(), {'one', 'two'})
        menu.menu.close()


if __name__ == '__main__':
    unittest.main()
