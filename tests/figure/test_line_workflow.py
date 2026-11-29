import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLCONFIGDIR", "/tmp/goldcoin-test-mpl")

import numpy as np
from matplotlib.backend_bases import KeyEvent, MouseButton, MouseEvent
from matplotlib.lines import Line2D
from PyQt6.QtCore import QCoreApplication, QEvent, QPoint, Qt
from PyQt6.QtGui import QContextMenuEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel

from app.config.config_enums import ThemeName, AxisScale
from app.config.repo import TomlConfigRepository
from app.config.store import ConfigStore
from app.uis.dialogs.settings_dialog import SettingsDialog
from app.controllers.controller_panel import ControllerPanel
from app.controllers.controller_fig import ControllerFigure
from app.controllers.theme_appliers import apply_ui_theme
from app.models.plot import ModelErrorBarStyle, ModelLine, ModelLineBundle, ModelLineStyle
from app.uis.main_gui import MainView
from app.extensions.host import ExtensionHost
from app.utils.utils_const import SimulationTag
from app.utils.line_actions import LineAction


class LineWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.view = MainView()
        self.config_directory = TemporaryDirectory()
        self.repo = TomlConfigRepository(Path(self.config_directory.name) / "config.toml")
        self.store = ConfigStore(self.repo)
        self.store.bootstrap()
        self.extensions = ExtensionHost(self.view, self.store)
        self.controller = ControllerPanel(self.view, store=self.store)
        self.canvas = self.view.main_figure
        self.manager = self.canvas.manager_lines
        self.panel = self.view.panel_section
        self.view.show()
        self.lit = self.add_bundle("lit", SimulationTag.LITERATURE, [1, 2])
        self.exp = self.add_bundle("exp", SimulationTag.EXPERIMENTAL, [3, 4])
        self.flush()

    def tearDown(self):
        self.config_directory.cleanup()
        self.extensions.shutdown()
        self.view.close()
        self.view.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def add_bundle(self, name, tag, levels):
        bundle = ModelLineBundle(id_bundle=name, tag=tag, model=name)
        for index, level in enumerate(levels):
            style = ModelLineStyle(color="tab:blue" if tag == SimulationTag.LITERATURE else "tab:red")
            bundle.add_model_line(ModelLine(
                id_line=f"{name}-{index}", line=Line2D([0, 1, 2], [level] * 3, **style.mpl_line_style()),
                linestyle=style, parameters={"level": level},
            ))
        self.canvas.add_line_bundle(bundle)
        return bundle

    def flush(self):
        self.app.processEvents()
        self.canvas.draw()

    def event(self, name, x, y, key=None, button=MouseButton.LEFT):
        event = MouseEvent(name, self.canvas, x, y, button=button, key=key,
                           modifiers=key.split("+") if key else ())
        self.canvas.callbacks.process(name, event)

    def click_plot(self, level, key=None):
        x, y = self.canvas.ax.transData.transform((1, level))
        self.event("button_press_event", x, y, key)
        self.event("button_release_event", x, y, key)
        self.flush()

    def assert_synced(self, selected):
        self.assertEqual(self.manager.get_selected_line_ids(), set(selected))
        for line_id, widget in self.panel.widgets_line_by_id.items():
            self.assertEqual(widget.property("selected"), line_id in selected)
        self.assertEqual(set(self.panel.widgets_bundle_by_id), set(self.manager.get_all_bundle_ids()))
        self.assertEqual(set(self.canvas.ax.lines), {line.line for line in self.manager.get_all_lines()})

    def assert_blit_matches_full(self):
        self.flush()
        blitted = np.asarray(self.canvas.buffer_rgba()).copy()
        self.canvas._invalidate_line_background()
        self.canvas.draw()
        np.testing.assert_array_equal(blitted, np.asarray(self.canvas.buffer_rgba()))

    def context_menu(self, widget, point):
        event = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, point, widget.mapToGlobal(point))
        QApplication.sendEvent(widget, event)
        self.app.processEvents()
        return self.controller.line_menu.menu

    def plot_context_menu(self, level, key=None):
        x, y = self.canvas.ax.transData.transform((1, level))
        self.event("button_press_event", x, y, key, MouseButton.RIGHT)
        self.event("button_release_event", x, y, key, MouseButton.RIGHT)
        self.flush()
        return self.controller.line_menu.menu

    def select_rectangle(self, start, end, key=None):
        self.flush()
        x0, y0 = self.canvas.ax.transData.transform(start)
        x1, y1 = self.canvas.ax.transData.transform(end)
        self.event("button_press_event", x0, y0, key, MouseButton.RIGHT)
        self.event("motion_notify_event", x1, y1, key, MouseButton.RIGHT)
        self.event("button_release_event", x1, y1, key, MouseButton.RIGHT)
        self.flush()
        if self.controller.line_menu.menu is not None:
            self.controller.line_menu.menu.close()

    def test_empty_figure_menu_and_tooltip(self):
        self.assertFalse(self.canvas.toolTip())
        menu = self.plot_context_menu(2.5)
        self.assertFalse(any(action.data() in self.canvas.line_actions.actions for action in menu.actions()))
        self.assertIn("Figure", [label.text() for label in menu.findChildren(QLabel)])
        self.assertIn("Fit visible data", [action.text() for action in menu.actions()])
        self.assertFalse(next(action for action in menu.actions() if action.text() == "Fit selected lines").isEnabled())
        menu.close()

    def test_figure_scales_settings_persistence_and_repeated_restoration(self):
        controller = ControllerFigure(self.store, self.view)
        line = self.lit.model_lines[0].line
        line.set_data([-1, 0, 2], [-3, 0, 4])
        original = tuple(np.array(values, copy=True) for values in line.get_data())
        for _ in range(3):
            menu = self.plot_context_menu(2.5)
            submenu = next(action.menu() for action in menu.actions() if action.text() == "X axis scale")
            next(action for action in submenu.actions() if action.text() == "Log").trigger()
            menu.close()
            self.assertEqual(self.canvas.ax.get_xscale(), "log")
            self.assertEqual(self.canvas.ax.get_yscale(), "linear")
            self.assertGreater(min(self.canvas.ax.get_xlim()), 0)
            dialog = SettingsDialog(self.store.current(), self.view)
            self.assertEqual(dialog.xScaleComboBox.currentData(), AxisScale.LOG)
            dialog.yScaleComboBox.setCurrentIndex(dialog.yScaleComboBox.findData(AxisScale.LOG))
            dialog.gridCheckBox.setChecked(False)
            self.store.replace_all(dialog.result_config())
            dialog.deleteLater()
            self.assertEqual(self.canvas.ax.get_yscale(), "log")
            self.assertGreater(min(self.canvas.ax.get_ylim()), 0)
            self.assertFalse(any(grid.get_visible() for grid in self.canvas.ax.get_xgridlines()))
            self.store.set_section("ui", self.store.current().ui.updated(theme=ThemeName.DARK))
            self.assertEqual(self.canvas.ax.get_xscale(), "log")
            self.assertEqual(self.repo.load().figure.default_y_scale, AxisScale.LOG)
            self.controller.line_menu.figure_menu.update(default_x_scale=AxisScale.LINEAR, default_y_scale=AxisScale.LINEAR)
            self.assertEqual(self.canvas.ax.get_xscale(), "linear")
            for actual, expected in zip(line.get_data(), original):
                np.testing.assert_array_equal(actual, expected)
            self.flush()

    def test_log_scale_without_positive_visible_data(self):
        controller = ControllerFigure(self.store, self.view)
        for model in self.manager.iter_visible_lines():
            model.line.set_data([-3, -2, 0], [-1, -1, 0])
        self.controller.line_menu.figure_menu.update(default_x_scale=AxisScale.LOG, default_y_scale=AxisScale.LOG)
        self.flush()
        self.assertGreater(min(self.canvas.ax.get_xlim()), 0)
        self.assertGreater(min(self.canvas.ax.get_ylim()), 0)

    def test_bundle_hover_over_children_preserves_geometry_and_selection(self):
        self.view.resize(1200, 800)
        self.view._resize_sidebar()
        self.view.show_section("lines")
        self.flush()
        card = self.panel.widgets_bundle_by_id["lit"]
        geometry = card.geometry()
        for child in (card.label_title, card.tiles_scroll.viewport(), card.btn_delete):
            QTest.mouseMove(child, child.rect().center())
            self.app.processEvents()
            self.assertTrue(card._hovered)
            self.assertEqual(card.geometry(), geometry)
        card.set_selected(True)
        QTest.mouseMove(card.btn_delete, card.btn_delete.rect().center())
        self.assertTrue(card._selected)
        self.assertFalse(card._hovered)

    def test_figure_context_delete_updates_cards_and_selection(self):
        self.panel.open_bundle("lit")
        menu = self.plot_context_menu(1)
        self.assert_synced({"lit-0"})
        self.assertCountEqual([action.text() for action in menu.actions() if action.data() in self.canvas.line_actions.actions], [action.label for action in self.canvas.line_actions.actions.values()])
        next(action for action in menu.actions() if action.data() == "delete").trigger()
        menu.close()
        self.flush()
        self.assert_synced(set())
        self.assertEqual(set(self.panel.widgets_line_by_id), {"lit-1"})
        self.assertIsNone(self.manager.get_model_line("lit-0"))
        self.assert_blit_matches_full()

    def test_native_right_click_preserves_selection_and_opens_one_menu(self):
        positions = []
        self.canvas.line_context_requested.connect(lambda line_id, pos: positions.append(pos))
        def click(level, modifiers=Qt.KeyboardModifier.NoModifier):
            x, y = self.canvas.ax.transData.transform((1, level))
            ratio = self.canvas.device_pixel_ratio
            point = QPoint(round(x / ratio), round((self.canvas.figure.bbox.height - y) / ratio))
            QTest.mousePress(self.canvas, Qt.MouseButton.RightButton, modifiers, point)
            event = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, point, self.canvas.mapToGlobal(point))
            QApplication.sendEvent(self.canvas, event)
            count = len(positions)
            QTest.mouseRelease(self.canvas, Qt.MouseButton.RightButton, modifiers, point)
            QApplication.sendEvent(self.canvas, event)
            self.flush()
            self.assertEqual(len(positions), count + 1)
            self.controller.line_menu.menu.close()
        click(1)
        self.assert_synced({"lit-0"})
        self.manager.set_selected_lines({"lit-0", "exp-0"})
        click(3, Qt.KeyboardModifier.ShiftModifier)
        self.assert_synced({"lit-0", "exp-0"})
        click(3, Qt.KeyboardModifier.ControlModifier)
        self.assert_synced({"lit-0", "exp-0"})
        click(1)
        self.assert_synced({"lit-0", "exp-0"})
        self.click_plot(2)
        self.assert_synced({"lit-1"})

    def test_native_right_drag_menu_targets_all_selected_lines(self):
        self.panel.open_bundle("lit")
        limits = self.canvas.ax.get_xlim(), self.canvas.ax.get_ylim()
        points = []
        for data in ((0.25, 0.9), (0.75, 3.2)):
            x, y = self.canvas.ax.transData.transform(data)
            ratio = self.canvas.device_pixel_ratio
            points.append(QPoint(round(x / ratio), round((self.canvas.figure.bbox.height - y) / ratio)))
        QTest.mousePress(self.canvas, Qt.MouseButton.RightButton, pos=points[0])
        QTest.mouseMove(self.canvas, points[1])
        self.assert_blit_matches_full()
        self.assertIsNone(self.controller.line_menu.menu)
        QTest.mouseRelease(self.canvas, Qt.MouseButton.RightButton, pos=points[1])
        self.flush()
        self.assert_synced({"lit-0", "lit-1", "exp-0"})
        self.assertEqual(limits, (self.canvas.ax.get_xlim(), self.canvas.ax.get_ylim()))
        self.assertTrue(self.controller.line_menu.menu.isVisible())
        next(action for action in self.controller.line_menu.menu.actions() if action.data() == "delete").trigger()
        self.controller.line_menu.menu.close()
        self.flush()
        self.assert_synced(set())
        self.assertEqual(self.manager.get_all_line_ids(), ["exp-1"])
        self.assert_blit_matches_full()

    def test_right_drag_escape_leave_scroll_and_no_blit(self):
        self.canvas.supports_blit = False
        start = self.canvas.ax.transData.transform((0.25, 0.9))
        end = self.canvas.ax.transData.transform((0.75, 3.2))
        limits = self.canvas.ax.get_xlim(), self.canvas.ax.get_ylim()
        for cancel in ("key_press_event", "figure_leave_event"):
            self.event("button_press_event", *start, button=MouseButton.RIGHT)
            self.event("motion_notify_event", *end, button=MouseButton.RIGHT)
            self.canvas.callbacks.process("scroll_event", MouseEvent("scroll_event", self.canvas, *end, step=1))
            self.assertEqual(limits, (self.canvas.ax.get_xlim(), self.canvas.ax.get_ylim()))
            event = KeyEvent(cancel, self.canvas, "escape") if cancel == "key_press_event" else MouseEvent(cancel, self.canvas, *end)
            self.canvas.callbacks.process(cancel, event)
            self.event("button_release_event", *end, button=MouseButton.RIGHT)
            self.assert_synced(set())
            self.assertIsNone(self.controller.line_menu.menu)
        self.select_rectangle((0.25, 0.9), (0.75, 2.2))
        self.assert_synced({"lit-0", "lit-1"})
        self.canvas.supports_blit = True
        self.assert_blit_matches_full()

    def test_measure_left_toolbar_and_right_selection_coexist(self):
        controller = ControllerFigure(self.store, self.view)
        item = self.view.figure_btns.item(2)
        QTest.mouseClick(self.view.figure_btns.viewport(), Qt.MouseButton.LeftButton,
                         pos=self.view.figure_btns.visualItemRect(item).center())
        self.assertTrue(self.canvas.manager_tools.is_active("measure"))
        self.assertEqual(self.view.zoom_btns.currentRow(), -1)
        self.select_rectangle((0.25, 0.9), (0.75, 2.2))
        self.assertEqual(self.manager.get_selected_line_ids(), {"lit-0", "lit-1"})
        self.assertTrue(self.canvas.manager_tools.is_active("measure"))
        self.assertIsNone(self.canvas.manager_tools.get_tool("measure")._start)
        self.view.zoom_btns.setCurrentRow(1)
        self.assertFalse(item.isSelected())
        self.assertTrue(self.canvas.manager_tools.is_active("zoom"))

    def test_card_context_targets_selection_or_clicked_line(self):
        self.manager.set_selected_lines({"lit-0", "exp-0"})
        self.panel.open_bundle("lit")
        card = self.panel.widgets_line_by_id["lit-1"]
        menu = self.context_menu(card, card.rect().center())
        self.assert_synced({"lit-1"})
        menu.close()
        self.manager.set_selected_lines({"lit-0", "exp-0"})
        card = self.panel.widgets_line_by_id["lit-0"]
        menu = self.context_menu(card, card.rect().center())
        self.assert_synced({"lit-0", "exp-0"})
        next(action for action in menu.actions() if action.data() == "delete").trigger()
        menu.close()
        self.flush()
        self.assert_synced(set())
        self.assertEqual(set(self.manager.get_all_line_ids()), {"lit-1", "exp-1"})
        self.panel.open_bundle("exp")
        self.assertEqual(set(self.panel.widgets_line_by_id), {"exp-1"})

    def test_rectangle_selects_crossing_segments_and_deletes_across_bundles(self):
        self.panel.open_bundle("lit")
        limits = self.canvas.ax.get_xlim(), self.canvas.ax.get_ylim()
        self.select_rectangle((0.25, 0.9), (0.75, 3.2))
        self.assert_synced({"lit-0", "lit-1", "exp-0"})
        self.assertEqual(limits, (self.canvas.ax.get_xlim(), self.canvas.ax.get_ylim()))
        self.assertEqual(self.panel.label_selected_num.text(), "2")
        self.panel.open_bundle("exp")
        self.assert_synced({"lit-0", "lit-1", "exp-0"})
        menu = self.plot_context_menu(2.5)
        next(action for action in menu.actions() if action.data() == "delete").trigger()
        menu.close()
        self.flush()
        self.assert_synced(set())
        self.assertEqual(self.manager.get_all_line_ids(), ["exp-1"])
        self.assert_blit_matches_full()

    def test_rectangle_modifiers_visibility_empty_region_and_pan_restore(self):
        self.manager.hide_model_line("lit-1")
        self.select_rectangle((0.75, 2.2), (0.25, 0.9))
        self.assert_synced({"lit-0"})
        self.select_rectangle((0.25, 2.8), (0.75, 3.2), "shift")
        self.assert_synced({"lit-0", "exp-0"})
        self.select_rectangle((0.25, 0.9), (0.75, 1.2), "control")
        self.assert_synced({"exp-0"})
        self.select_rectangle((0.25, 2.3), (0.75, 2.6))
        self.assert_synced(set())
        self.canvas.change_btn_zoom(0)
        self.assertTrue(self.canvas.manager_tools.is_active("pan"))
        self.assertTrue(self.canvas.manager_tools.is_active("pickline"))
        self.assertTrue(self.canvas.manager_tools.is_active("scrollzoom"))
        self.click_plot(3)
        self.assert_synced({"exp-0"})

    def test_new_action_is_shared_and_stale_menu_targets_are_filtered(self):
        calls = []
        self.canvas.line_actions.register(LineAction("inspect", "Inspect", calls.append))
        self.manager.set_selected_lines({"lit-0", "exp-0"})
        menu = self.plot_context_menu(1)
        self.assertCountEqual([action.data() for action in menu.actions() if action.data() is not None], list(self.canvas.line_actions.actions))
        self.manager.remove_model_line("lit-0")
        next(action for action in menu.actions() if action.data() == "inspect").trigger()
        menu.close()
        self.assertEqual(calls, [("exp-0",)])
        self.panel.open_bundle("exp")
        card = self.panel.widgets_line_by_id["exp-0"]
        menu = self.context_menu(card, card.rect().center())
        self.assertCountEqual([action.data() for action in menu.actions() if action.data() is not None], list(self.canvas.line_actions.actions))
        next(action for action in menu.actions() if action.data() == "inspect").trigger()
        menu.close()
        self.assertEqual(calls, [("exp-0",), ("exp-0",)])

    def test_background_context_preserves_rectangle_selection(self):
        self.select_rectangle((0.25, 0.9), (0.75, 2.2))
        menu = self.plot_context_menu(2.5)
        self.assert_synced({"lit-0", "lit-1"})
        next(action for action in menu.actions() if action.data() == "delete").trigger()
        menu.close()
        self.assert_synced(set())
        self.assertNotIn("lit", self.panel.widgets_bundle_by_id)

    def test_right_selection_stays_available_across_navigation_and_gaussian(self):
        controller = ControllerFigure(self.store, self.view)
        for row in (0, 1, 2):
            self.view.zoom_btns.setCurrentRow(row)
            self.select_rectangle((0.25, 0.9), (0.75, 2.2))
            self.assert_synced({"lit-0", "lit-1"})
            self.assertTrue(self.canvas.manager_tools.is_active(self.canvas.navigation_tools[row]))
            self.manager.clear_selected_lines()
        self.view.extension_views["gaussian"].gaussian_button.click()
        self.select_rectangle((0.25, 0.9), (0.75, 2.2))
        self.assert_synced({"lit-0", "lit-1"})
        self.assertTrue(self.canvas.manager_tools.is_active("gaussian"))
        self.view.zoom_btns.setCurrentRow(0)
        self.assertTrue(self.canvas.manager_tools.is_active("pan"))
        self.assertTrue(self.canvas.manager_tools.is_active("pickline"))

    def test_measure_drag_redraw_clear_and_theme(self):
        self.canvas.set_interaction_tool("measure")
        tool = self.canvas.manager_tools.get_tool("measure")
        self.flush()
        start = self.canvas.ax.transData.transform((0.5, 1.5))
        end = self.canvas.ax.transData.transform((1.5, 3.5))
        self.event("button_press_event", *start)
        self.event("motion_notify_event", *end)
        self.assert_blit_matches_full()
        self.event("button_release_event", *end)
        np.testing.assert_allclose(tool.line.get_xydata(), [(0.5, 1.5), (1.5, 3.5)])
        self.assertEqual(tool.label.get_text(), "Δx = 1   Δy = 2")
        self.assertEqual(self.manager.get_selected_line_ids(), set())
        for theme in (ThemeName.DARK, ThemeName.LIGHT):
            self.canvas.setup_axes(theme)
            self.assertEqual(tool.line.get_color(), self.canvas.fig.fig_style.selection_color)
            self.assert_blit_matches_full()
        self.canvas.callbacks.process("key_press_event", KeyEvent("key_press_event", self.canvas, "escape"))
        self.assertEqual(tool.label.get_text(), "")
        self.assert_blit_matches_full()

    def test_measure_switches_all_modes_and_restores_default(self):
        controller = ControllerFigure(self.store, self.view)
        tm = self.canvas.manager_tools
        for row in (1, 2, 0):
            controller.change_btn_fig(2)
            tool = tm.get_tool("measure")
            self.flush()
            point = self.canvas.ax.transData.transform((1, 2))
            self.event("button_press_event", *point)
            self.assertFalse(tm.is_active("pan"))
            self.assertFalse(tm.is_active("scrollzoom"))
            self.view.zoom_btns.setCurrentRow(row)
            self.assertIsNone(tool.line)
            self.assertIsNone(tool._start)
            self.assertFalse(tm.is_connected("measure"))
            self.assert_blit_matches_full()
        for name in ("pan", "pickline", "highlight", "scrollzoom", "autoscale"):
            self.assertTrue(tm.is_active(name), name)
        self.click_plot(1)
        self.assertEqual(self.manager.get_selected_line_ids(), {"lit-0"})
        controller.change_btn_fig(2)
        self.view.extension_views["gaussian"].gaussian_button.click()
        self.assertFalse(tm.is_active("measure"))
        self.assertTrue(tm.is_active("gaussian"))
        controller.change_btn_fig(2)
        self.assertTrue(tm.is_active("measure"))
        self.assertFalse(tm.is_active("gaussian"))
        self.view.zoom_btns.setCurrentRow(0)
        self.assert_blit_matches_full()

    def test_fit_selected_toolbar_preserves_selection_and_mode(self):
        controller = ControllerFigure(self.store, self.view)
        self.manager.set_selected_lines({"lit-0", "exp-1"})
        self.manager.hide_model_line("exp-1")
        self.view.zoom_btns.setCurrentRow(1)
        self.view.zoom_btns.itemClicked.emit(self.view.zoom_btns.item(4))
        np.testing.assert_allclose(self.canvas.ax.get_xlim(), (-0.1, 2.1))
        np.testing.assert_allclose(self.canvas.ax.get_ylim(), (0.95, 1.05))
        self.assertEqual(self.manager.get_selected_line_ids(), {"lit-0", "exp-1"})
        self.assertTrue(self.canvas.manager_tools.is_active("selectlines"))
        self.assert_blit_matches_full()
        self.manager.clear_selected_lines()
        limits = self.canvas.ax.get_xlim(), self.canvas.ax.get_ylim()
        self.assertFalse(self.canvas.fit_selected_lines())
        self.assertEqual(limits, (self.canvas.ax.get_xlim(), self.canvas.ax.get_ylim()))
        self.manager.set_single_selected_line("lit-0")
        self.canvas.ax.invert_xaxis()
        self.canvas.ax.invert_yaxis()
        self.canvas.fit_selected_lines()
        self.assertTrue(self.canvas.ax.xaxis_inverted())
        self.assertTrue(self.canvas.ax.yaxis_inverted())
        self.view.zoom_btns.setCurrentRow(0)
        self.assertTrue(self.canvas.manager_tools.is_active("pan"))

    def test_measure_after_scroll_and_pan_on_log_axes_without_blitting(self):
        ax = self.canvas.ax
        ax.set_yscale("log")
        ax.invert_xaxis()
        self.flush()
        point = ax.transData.transform((1, 2))
        self.canvas.callbacks.process("scroll_event", MouseEvent(
            "scroll_event", self.canvas, *point, step=1))
        self.assertTrue(self.canvas._scroll_active)
        self.canvas.set_interaction_tool("measure")
        self.assertFalse(self.canvas._scroll_active)
        self.canvas.supports_blit = False
        self.flush()
        start = ax.transData.transform((0.5, 1.5))
        end = ax.transData.transform((1.5, 3))
        self.event("button_press_event", *start)
        self.event("motion_notify_event", *end)
        self.event("button_release_event", *end)
        tool = self.canvas.manager_tools.get_tool("measure")
        np.testing.assert_allclose(tool.line.get_xydata(), [(0.5, 1.5), (1.5, 3)])
        self.assertEqual(tool.label.get_text(), "Δx = 1   Δy = 1.5")
        self.flush()
        self.canvas.change_btn_zoom(0)
        before = ax.get_xlim()
        self.event("button_press_event", *point)
        self.canvas.callbacks.process("motion_notify_event", MouseEvent(
            "motion_notify_event", self.canvas, point[0] + 30, point[1], buttons={MouseButton.LEFT}))
        self.event("button_release_event", point[0] + 30, point[1])
        self.assertNotEqual(ax.get_xlim(), before)
        self.assertFalse(self.canvas._pan_active)
        self.canvas.supports_blit = True
        self.assert_blit_matches_full()

    def test_rectangle_uses_visible_geometry_on_inverted_log_axes(self):
        self.lit.model_lines[0].line.set_linestyle("None")
        self.lit.model_lines[0].line.set_marker("o")
        self.canvas.ax.set_yscale("log")
        self.canvas.ax.invert_xaxis()
        self.canvas.ax.invert_yaxis()
        self.flush()
        self.select_rectangle((0.25, 0.9), (0.75, 2.2))
        self.assert_synced({"lit-1"})
        self.select_rectangle((0.9, 0.9), (1.1, 1.2))
        self.assert_synced({"lit-0"})

    def test_plot_opens_correct_ui_and_repeated_click_deselects(self):
        self.view.collapse_icon.setChecked(False)
        self.click_plot(3)
        self.assertIs(self.view.menu_stacked.currentWidget(), self.panel)
        self.assertTrue(self.view.collapse_icon.isChecked())
        self.assertEqual(self.panel._selected_bundle, "exp")
        self.assertEqual(self.panel.tabs_bundles.currentIndex(), 1)
        self.assert_synced({"exp-0"})
        self.panel.toggle_bundle_widget("exp")
        self.click_plot(3)
        self.assertIsNone(self.panel._selected_bundle)
        self.assert_synced(set())
        self.assert_blit_matches_full()
        self.click_plot(3)
        self.assert_synced({"exp-0"})
        self.click_plot(1)
        self.assertEqual(self.panel._selected_bundle, "lit")
        self.assert_synced({"lit-0"})
        self.assert_blit_matches_full()

    def test_ui_selection_persists_across_bundle_navigation(self):
        changes = []
        self.canvas.selection_changed.connect(lambda: changes.append(True))
        self.panel.open_bundle("lit")
        QTest.mouseClick(self.panel.widgets_line_by_id["lit-0"], Qt.MouseButton.LeftButton)
        self.assert_synced({"lit-0"})
        self.panel.open_bundle("exp")
        self.panel.open_bundle("lit")
        self.assert_synced({"lit-0"})
        QTest.mouseClick(self.panel.widgets_line_by_id["lit-0"], Qt.MouseButton.LeftButton)
        self.assert_synced(set())
        self.assertEqual(len(changes), 2)
        self.assert_blit_matches_full()

    def test_bulk_selection_notifies_once_with_complete_state(self):
        self.panel.open_bundle("lit")
        changes = []
        self.canvas.selection_changed.connect(lambda: changes.append(self.manager.get_selected_line_ids()))
        self.manager.set_selected_lines({"lit-0", "exp-0"})
        self.assertEqual(changes, [{"lit-0", "exp-0"}])
        self.assert_synced({"lit-0", "exp-0"})
        self.panel.btn_delete_selected.click()
        self.assert_synced({"exp-0"})
        self.assertIsNone(self.manager.get_model_line("lit-0"))
        self.assertIsNotNone(self.manager.get_model_line("lit-1"))

    def test_modifiers_empty_space_and_drag(self):
        self.click_plot(1)
        self.click_plot(3, "shift")
        self.assert_synced({"lit-0", "exp-0"})
        self.click_plot(3, "control")
        self.assert_synced({"lit-0"})
        self.click_plot(2.5, "shift")
        self.assert_synced({"lit-0"})
        x, y = self.canvas.ax.transData.transform((1, 2))
        self.event("button_press_event", x, y)
        self.event("motion_notify_event", x + 30, y)
        self.event("button_release_event", x + 30, y)
        self.assert_synced({"lit-0"})
        self.flush()
        self.click_plot(2.5)
        self.assert_synced(set())
        self.assert_blit_matches_full()

    def test_overlap_selects_one_visible_line_and_matches_hover(self):
        self.add_bundle("overlap", SimulationTag.EXPERIMENTAL, [1])
        self.flush()
        x, y = self.canvas.ax.transData.transform((1, 1))
        self.event("motion_notify_event", x, y)
        self.click_plot(1)
        self.assert_synced({"overlap-0"})
        self.assertEqual(self.manager.get_hovered_line_id(), "overlap-0")
        self.canvas.hide_line_bundle("overlap")
        self.flush()
        self.click_plot(1)
        self.assert_synced({"lit-0"})
        self.assert_blit_matches_full()

    def test_delete_selected_bundle_from_detail_and_overview(self):
        self.click_plot(1)
        removed_lines = [model.line for model in self.lit.model_lines]
        self.manager.set_hovered_line("lit-0")
        QTest.mouseClick(self.panel.copy_widget_bundle.btn_delete, Qt.MouseButton.LeftButton)
        self.flush()
        self.assertIsNone(self.panel._selected_bundle)
        self.assertEqual(self.panel.panel_stacked.currentIndex(), 0)
        self.assertIsNone(self.manager.get_hovered_line_id())
        self.assertTrue(all(line.axes is None for line in removed_lines))
        self.assert_synced(set())
        self.assert_blit_matches_full()
        QTest.mouseClick(self.panel.widgets_bundle_by_id["exp"].btn_delete, Qt.MouseButton.LeftButton)
        self.flush()
        self.assert_synced(set())
        self.assertEqual(self.manager.get_all_lines(), [])
        self.assert_blit_matches_full()

    def test_line_deletion_keep_selected_and_last_line_cleanup(self):
        self.click_plot(1)
        self.panel.btn_keep_selected.click()
        self.assertEqual(self.manager.get_all_line_ids(), ["lit-0", "exp-0", "exp-1"])
        self.assertEqual(list(self.panel.widgets_line_by_id), ["lit-0"])
        self.panel.btn_delete_selected.click()
        self.assertNotIn("lit", self.panel.widgets_bundle_by_id)
        self.assertIsNone(self.panel._selected_bundle)
        self.assert_synced(set())
        self.canvas.remove_model_line("exp-0")
        self.panel.open_bundle("exp")
        self.assertEqual(list(self.panel.widgets_line_by_id), ["exp-1"])
        self.canvas.remove_line_bundle("exp")
        self.assert_synced(set())
        self.assert_blit_matches_full()

    def test_manager_addition_and_bundle_replacement(self):
        self.click_plot(1)
        old_artists = [line.line for line in self.lit.model_lines]
        replacement = ModelLineBundle(id_bundle="lit", tag=SimulationTag.LITERATURE, model="replacement")
        style = ModelLineStyle()
        replacement.add_model_line(ModelLine(id_line="replacement", line=Line2D([0, 2], [5, 5]),
                                              linestyle=style, parameters={"level": 5}))
        self.manager.add_line_bundle(replacement)
        self.assertIs(self.panel.widgets_bundle_by_id["lit"].bundle, replacement)
        self.assertTrue(all(line.axes is None for line in old_artists))
        self.assert_synced(set())
        self.click_plot(5)
        self.assert_synced({"replacement"})
        self.assert_blit_matches_full()

    def test_reopening_long_bundle_scrolls_to_clicked_line(self):
        apply_ui_theme(self.app, self.view, ThemeName.LIGHT)
        self.add_bundle("many", SimulationTag.LITERATURE, list(range(10, 50)))
        self.flush()
        for _ in range(2):
            self.click_plot(49, "shift")
            for _ in range(3):
                self.app.processEvents()
            widget = self.panel.widgets_line_by_id["many-39"]
            scroll = self.panel.scroll_lines
            top = scroll.verticalScrollBar().value()
            self.assertGreaterEqual(widget.y(), top)
            self.assertLessEqual(widget.y() + widget.height(), top + scroll.viewport().height())
            self.assert_synced({"many-39"})
            self.panel.open_bundle(None)
            self.flush()

    def test_exclusive_tools_suspend_selection(self):
        self.canvas.manager_tools.activate_exclusive("zoom")
        self.click_plot(1)
        self.assert_synced(set())
        self.canvas.manager_tools.deactivate("zoom")
        self.click_plot(1)
        self.assert_synced({"lit-0"})

    def test_native_canvas_clicks_and_modifiers(self):
        def click(level, modifier=Qt.KeyboardModifier.NoModifier):
            x, y = self.canvas.ax.transData.transform((1, level))
            ratio = self.canvas.device_pixel_ratio
            point = QPoint(round(x / ratio), round((self.canvas.figure.bbox.height - y) / ratio))
            QTest.mouseClick(self.canvas, Qt.MouseButton.LeftButton, modifier, point)
            self.flush()

        click(1)
        self.assert_synced({"lit-0"})
        click(3, Qt.KeyboardModifier.ShiftModifier)
        self.assert_synced({"lit-0", "exp-0"})
        click(1)
        self.assert_synced({"exp-0"})
        click(3)
        self.assert_synced(set())
        self.assert_blit_matches_full()
        click(1)
        click(3, Qt.KeyboardModifier.ControlModifier)
        self.assert_synced({"lit-0", "exp-0"})
        click(1, Qt.KeyboardModifier.ControlModifier)
        self.assert_synced({"exp-0"})

    def test_readding_bundle_resets_artist_selection_and_hover(self):
        self.click_plot(1)
        self.manager.set_hovered_line("lit-0")
        self.canvas.remove_line_bundle("lit")
        self.flush()
        self.canvas.add_line_bundle(self.lit)
        self.flush()
        self.assert_synced(set())
        line = self.lit.model_lines[0]
        self.assertEqual(line.line.get_linestyle(), line.linestyle.linestyle)
        self.assertEqual(line.line.get_linewidth(), line.linestyle.linewidth)
        self.assertEqual(line.line.get_zorder(), line.linestyle.zorder)
        self.assert_blit_matches_full()

    def test_ui_hover_is_cleared_when_bundle_is_closed(self):
        self.panel.open_bundle("lit")
        self.panel.entered_line_widget("lit-0")
        self.assertEqual(self.manager.get_hovered_line_id(), "lit-0")
        self.panel.open_bundle(None)
        self.assertIsNone(self.manager.get_hovered_line_id())

    def test_delayed_hover_leave_does_not_clear_new_hover(self):
        self.panel.open_bundle("lit")
        self.panel.entered_line_widget("lit-0")
        self.panel.entered_line_widget("lit-1")
        self.panel.exited_line_widget("lit-0")
        self.assertEqual(self.manager.get_hovered_line_id(), "lit-1")
        self.assertFalse(self.panel.widgets_line_by_id["lit-0"]._hovered)
        self.assertTrue(self.panel.widgets_line_by_id["lit-1"]._hovered)
        self.assert_blit_matches_full()

    def test_deleting_one_bundle_preserves_other_bundle_selection(self):
        self.click_plot(1)
        self.click_plot(3, "shift")
        self.canvas.remove_line_bundle("lit")
        self.assert_synced({"exp-0"})
        self.assertEqual(self.panel._selected_bundle, "exp")
        self.assertEqual(self.panel.label_selected_num.text(), "1")
        self.assert_blit_matches_full()

    def test_crosshair_tracks_ui_selection_and_bundle_deletion(self):
        self.canvas.toggle_crosshair_selected()
        self.panel.open_bundle("lit")
        self.panel.toggle_line_widget("lit-0")
        tool = self.canvas.crosshair_tool
        self.assertEqual(tool._selected_line_id, "lit-0")
        x, y = self.canvas.ax.transData.transform((1, 1))
        self.event("motion_notify_event", x, y)
        self.assertTrue(tool._point.get_visible())
        self.assert_blit_matches_full()
        self.panel.toggle_line_widget("lit-1")
        self.assertIsNone(tool._selected_line_id)
        self.assertFalse(tool._point.get_visible())
        self.panel.toggle_line_widget("lit-0")
        self.assertEqual(tool._selected_line_id, "lit-1")
        self.canvas.remove_line_bundle("lit")
        self.assertIsNone(tool._selected_line_id)
        self.assertFalse(tool._point.get_visible())
        self.assert_blit_matches_full()

    def test_leaving_figure_finishes_pan_before_ui_interaction(self):
        x, y = self.canvas.ax.transData.transform((1, 1))
        self.event("button_press_event", x, y)
        self.canvas.callbacks.process("motion_notify_event", MouseEvent(
            "motion_notify_event", self.canvas, x + 30, y, buttons={MouseButton.LEFT}))
        self.assertTrue(self.canvas.manager_tools.get_tool("pan")._is_panning)
        self.canvas.callbacks.process("figure_leave_event", MouseEvent("figure_leave_event", self.canvas, x, y))
        self.panel.open_bundle("lit")
        self.panel.toggle_line_widget("lit-1")
        pan = self.canvas.manager_tools.get_tool("pan")
        self.assertFalse(pan._is_panning)
        self.assertFalse(self.canvas._pan_active)
        self.flush()
        x, y = self.canvas.ax.transData.transform((1, 3))
        self.event("motion_notify_event", x, y)
        self.assertEqual(self.manager.get_hovered_line_id(), "exp-0")
        self.click_plot(3)
        self.assert_synced({"exp-0"})
        self.assert_blit_matches_full()

    def test_deselecting_ui_line_restores_current_hover(self):
        self.panel.open_bundle("lit")
        self.panel.entered_line_widget("lit-0")
        self.panel.toggle_line_widget("lit-0")
        self.panel.toggle_line_widget("lit-0")
        self.assertEqual(self.manager.get_hovered_line_id(), "lit-0")
        self.assertTrue(self.panel.widgets_line_by_id["lit-0"]._hovered)

    def test_auto_open_setting_persists_and_applies_without_restart(self):
        self.assertTrue(self.store.current().interaction.auto_open_line_panel)
        dialog = SettingsDialog(self.store.current(), self.view)
        dialog.autoOpenLinePanelCheckBox.setChecked(False)
        self.store.replace_all(dialog.result_config())
        self.assertFalse(self.repo.load().interaction.auto_open_line_panel)
        self.panel.open_bundle("lit")
        self.view.show_section("literature")
        self.click_plot(3)
        self.assertEqual(self.view.current_section(), "literature")
        self.assertEqual(self.panel._selected_bundle, "lit")
        self.assert_synced({"exp-0"})
        self.panel.open_bundle("exp")
        self.assert_synced({"exp-0"})
        dialog.autoOpenLinePanelCheckBox.setChecked(True)
        self.store.replace_all(dialog.result_config())
        self.click_plot(1)
        self.assertIs(self.view.menu_stacked.currentWidget(), self.panel)
        self.assertEqual(self.panel._selected_bundle, "lit")
        self.assert_synced({"lit-0"})
        dialog.reset_to_original()
        self.assertTrue(dialog.autoOpenLinePanelCheckBox.isChecked())
        dialog.deleteLater()

    def test_repeated_native_ui_and_figure_interaction(self):
        for auto_open in (False, True):
            self.store.set_section("interaction", self.store.current().interaction.updated(
                auto_open_line_panel=auto_open))
            for _ in range(4):
                self.manager.clear_selected_lines()
                self.view.show_section("lines")
                self.panel.open_bundle("lit")
                self.flush()
                widget = self.panel.widgets_line_by_id["lit-1"]
                QTest.mouseMove(widget, widget.rect().center())
                QTest.mouseClick(widget, Qt.MouseButton.LeftButton)
                self.assert_synced({"lit-1"})
                x, y = self.canvas.ax.transData.transform((1, 3))
                ratio = self.canvas.device_pixel_ratio
                point = QPoint(round(x / ratio), round((self.canvas.figure.bbox.height - y) / ratio))
                QTest.mouseMove(self.canvas, point)
                self.flush()
                self.assertEqual(self.manager.get_hovered_line_id(), "exp-0")
                QTest.mouseClick(self.canvas, Qt.MouseButton.LeftButton, pos=point)
                self.flush()
                self.assert_synced({"exp-0"})
                self.assertEqual(self.panel._selected_bundle, "exp" if auto_open else "lit")
                QTest.mouseClick(self.canvas, Qt.MouseButton.LeftButton, pos=point)
                self.flush()
                self.assert_synced(set())
                self.assert_blit_matches_full()

    def test_tab_widths_and_selection_render_in_both_themes(self):
        self.view.show_section("lines")
        for theme in (ThemeName.LIGHT, ThemeName.DARK):
            apply_ui_theme(self.app, self.view, theme)
            for width in (1000, 1600):
                self.view.resize(width, 760)
                self.flush()
                tabs = self.panel.tabs_bundles
                widths = [tabs.tabBar().tabRect(i).width() for i in range(2)]
                self.assertLessEqual(abs(widths[0] - widths[1]), 1)
                self.assertLessEqual(abs(sum(widths) - tabs.width()), 2)
            self.click_plot(1, "shift")
            self.assert_synced({"lit-0"})
            self.assert_blit_matches_full()
            self.panel.open_bundle(None)


    def test_toggling_suspended_overlay_does_not_restore_it(self):
        tm = self.canvas.manager_tools
        for overlay in ("crosshair", "extrema"):
            tm.toggle_active(overlay, exclusive=overlay == "crosshair")
            self.canvas.set_interaction_tool("zoom")
            self.assertTrue(tm.is_suspended(overlay))
            tm.toggle_active(overlay, exclusive=overlay == "crosshair")
            self.canvas.set_interaction_tool("pan")
            self.assertFalse(tm.is_active(overlay))
            self.assertFalse(tm.is_suspended(overlay))
        self.assertTrue(tm.is_active("highlight"))

    def test_bundle_style_visibility_and_deletion_match_full_render(self):
        self.panel.open_bundle("lit")
        self.manager.set_selected_lines(["lit-0"])
        self.manager.set_hovered_line("lit-1")
        style = ModelLineStyle(color="#cc3366", linewidth=3.5, linestyle="--")
        self.manager.set_bundle_style("lit", style, ModelErrorBarStyle())
        self.assert_blit_matches_full()
        self.assertEqual(self.panel.copy_widget_bundle.bundle_color, "#cc3366")
        self.assertTrue(all(widget.line_color == "#cc3366" for widget in self.panel.widgets_line_by_id.values()))
        self.controller.bundle_menu.execute("hide", "lit")
        self.assert_blit_matches_full()
        self.controller.bundle_menu.execute("show", "lit")
        self.assert_blit_matches_full()
        self.controller.bundle_menu.execute("delete", "lit")
        self.assert_blit_matches_full()
        self.assert_synced(set())

    def test_fit_all_log_axes_ignores_invalid_data_and_preserves_inversion(self):
        self.canvas.ax.set_xscale("log")
        self.canvas.ax.set_yscale("log")
        line = self.manager.get_model_line("lit-0").line
        line.set_data([-2, 0, 1, 1000], [-10, 0, 1, 1000])
        self.canvas.ax.set_xlim(100, 1)
        self.canvas.autoscale_to_data()
        xlim, ylim = self.canvas.ax.get_xlim(), self.canvas.ax.get_ylim()
        self.assertGreater(xlim[0], 1000)
        self.assertGreater(xlim[1], 0)
        self.assertLess(xlim[1], 1)
        self.assertGreater(ylim[0], 0)
        self.assertLess(ylim[0], 1)
        self.assertGreater(ylim[1], 1000)


if __name__ == "__main__":
    unittest.main()
