import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLCONFIGDIR", "/tmp/goldcoin-test-mpl")

from PyQt6.QtCore import QCoreApplication, QEvent, Qt
from PyQt6.QtGui import QContextMenuEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLineEdit, QMenu

from app.config.paths import AppPaths
from app.controllers.main_controller import MainController
from app.uis.dialogs.linestyle_dialog import LineStyleSelector


class HelpAndBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.errors = []
        hook = patch.object(sys, "excepthook", lambda *error: self.errors.append(error))
        hook.start()
        self.addCleanup(hook.stop)
        self.directory = TemporaryDirectory()
        root = Path(self.directory.name)
        self.controller = MainController(self.app, AppPaths(root / "config.toml", root / "data", root / "cache"))
        for sim in self.controller.controller_lit.sims_list:
            sim.setChecked(sim.widget_name == "mie_modell")
        self.view = self.controller.view
        self.manager = self.view.main_figure.manager_lines
        self.menu = self.controller.controller_panel.bundle_menu

    def tearDown(self):
        self.controller.controller_project.dirty = False
        self.view.close()
        self.view.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        self.app.setStyleSheet("")
        self.directory.cleanup()
        self.assertEqual([str(error[1]) for error in self.errors], [])

    def plot(self):
        self.controller.controller_lit.plot_simulation()
        return self.manager.get_all_bundles()[-1]

    def test_help_sections_are_available_from_menu(self):
        menu = self.view.application_menu.menus["help"]
        sections = {action.text(): action.menu() for action in menu.actions() if action.menu()}
        self.assertEqual(set(sections), {"Getting Started", "Simulations", "Figure Tools", "Extensions", "Troubleshooting"})
        sections["Figure Tools"].actions()[-1].trigger()
        self.assertIn("Right-clicking a selected curve preserves", self.controller.controller_menu.help_dialog.content.toPlainText())
        self.controller.controller_menu.help_dialog.close()

    def test_help_navigation_and_every_simulation_info_button(self):
        dialog = self.controller.controller_menu.help_dialog
        self.view.application_menu.actions["help"].trigger()
        self.assertTrue(dialog.isVisible())
        self.assertIn("Plot your first spectrum", dialog.content.toPlainText())
        for sim in self.controller.controller_exp.sims_list + self.controller.controller_lit.sims_list:
            sim.setChecked(False)
            self.assertTrue(sim.info_button.isEnabled())
            sim.info_button.click()
            self.assertEqual(dialog.sections.currentItem().data(Qt.ItemDataRole.UserRole), sim.widget_name)
            self.assertIn(sim.title_label, dialog.content.toPlainText())
            for parameter in sim.parameters:
                self.assertIn(parameter.label_text, dialog.content.toPlainText())
            dialog.close()
        self.view.application_menu.actions["help"].trigger()
        self.assertEqual(dialog.sections.currentItem().data(Qt.ItemDataRole.UserRole), "start")

    def test_help_search_and_context_navigation(self):
        dialog = self.controller.controller_menu.help_dialog
        dialog.show_section("start")
        dialog.search.setText("standard deviation")
        self.assertFalse(dialog.sections.currentItem().isHidden())
        self.assertIn("standard deviation", dialog.content.toPlainText())
        dialog.search.setText("no-such-help-topic")
        self.assertTrue(dialog.empty.isVisible())
        self.assertEqual(dialog.content.toPlainText(), "")
        dialog.search.clear()
        self.assertTrue(dialog.content.toPlainText())
        dialog.search.setText("baseline")
        dialog.show_section("parameters")
        self.assertEqual(dialog.search.text(), "")
        self.assertEqual(dialog.sections.currentItem().data(Qt.ItemDataRole.UserRole), "parameters")
        dialog.close()

    def test_top_bar_plot_selection_and_navigation(self):
        menu = self.view.application_menu
        menu.actions["plot_literature"].trigger()
        self.assertTrue(self.manager.get_all_line_ids())
        menu.actions["select_all"].trigger()
        self.assertEqual(self.manager.get_selected_line_ids(), set(self.manager.get_all_line_ids()))
        menu.actions["clear_selection"].trigger()
        self.assertFalse(self.manager.get_selected_line_ids())
        for action, key in zip(menu.menus["sections"].actions(), self.view._section_items):
            action.trigger()
            self.assertEqual(self.view.current_section(), key)
            self.assertTrue(self.view.collapse_icon.isChecked())
        menu.actions["select_all"].trigger()
        menu.actions["delete_selected"].trigger()
        self.assertFalse(self.manager.get_all_bundles())

    def test_bundle_visibility_selection_fit_and_stale_menu(self):
        first, second = self.plot(), self.plot()
        self.menu.execute("hide", first.id_bundle)
        self.assertTrue(all(not line.line.get_visible() for line in first.model_lines))
        self.assertTrue(all(line.line.get_visible() for line in second.model_lines))
        self.menu.execute("show", first.id_bundle)
        self.menu.execute("select", first.id_bundle)
        self.assertEqual(self.manager.get_selected_line_ids(), {line.id_line for line in first.model_lines})
        self.view.main_figure.ax.set_xlim(0, 1)
        self.menu.execute("fit", first.id_bundle)
        self.assertNotEqual(self.view.main_figure.ax.get_xlim(), (0, 1))
        self.menu.show(first.id_bundle, self.view.pos())
        pending = self.menu.menu.actions()[0]
        self.menu.execute("delete", first.id_bundle)
        with patch.object(LineStyleSelector, "exec") as dialog:
            pending.trigger()
            dialog.assert_not_called()
        self.assertEqual(self.manager.get_all_bundle_ids(), [second.id_bundle])

    def test_bundle_style_cancel_accept_and_project_roundtrip(self):
        parameter = next(sim for sim in self.controller.controller_lit.sims_list if sim.widget_name == "mie_modell").parameters[0]
        parameter.min = 10
        parameter.max = 30
        parameter.step = 10
        bundle = self.plot()
        self.assertEqual(len(bundle.model_lines), 2)
        other = self.plot()
        self.view.panel_section.open_bundle(bundle.id_bundle)
        original = bundle.model_lines[0].linestyle.color

        def edit(dialog, result):
            dialog.ls.color = "#cc3366"
            dialog.ls.linewidth = 3.5
            return result

        with patch.object(LineStyleSelector, "exec", lambda dialog: edit(dialog, 0)):
            self.menu.execute("style", bundle.id_bundle)
        self.assertEqual(bundle.model_lines[0].linestyle.color, original)
        with patch.object(LineStyleSelector, "exec", lambda dialog: edit(dialog, 1)):
            self.menu.execute("style", bundle.id_bundle)
        self.assertTrue(all(line.line.get_color() == "#cc3366" for line in bundle.model_lines))
        self.assertIsNot(bundle.model_lines[0].linestyle, bundle.model_lines[1].linestyle)
        self.assertEqual(other.model_lines[0].linestyle.color, original)
        self.assertEqual(self.view.panel_section.copy_widget_bundle.bundle_color, "#cc3366")
        self.assertTrue(self.controller.controller_project.dirty)
        project = self.controller.controller_project
        state = project.session.capture()
        project._restore(state)
        self.assertEqual(self.manager.get_line_bundle(bundle.id_bundle).model_lines[0].linestyle.color, "#cc3366")

    def test_right_click_cards_and_figure_line_share_bundle_options(self):
        bundle = self.plot()
        panel = self.view.panel_section
        for card in (panel.widgets_bundle_by_id[bundle.id_bundle],):
            event = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, card.rect().center(), card.mapToGlobal(card.rect().center()))
            QApplication.sendEvent(card, event)
            self.assertIsNotNone(self.menu.menu)
            self.assertCountEqual([a.data() for a in self.menu.menu.actions() if a.data() is not None], list(self.menu.actions))
            self.menu.menu.close()
        panel.open_bundle(bundle.id_bundle)
        card = panel.copy_widget_bundle
        event = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, card.rect().center(), card.mapToGlobal(card.rect().center()))
        QApplication.sendEvent(card.tiles_scroll.viewport(), event)
        self.assertTrue(self.menu.menu.isVisible())
        self.menu.menu.close()
        self.view.main_figure.line_context_requested.emit(bundle.model_lines[0].id_line, self.view.pos())
        line_menu = self.controller.controller_panel.line_menu.menu
        submenus = [a.menu() for a in line_menu.actions() if a.menu() and "Bundle:" in a.text()]
        self.assertEqual(len(submenus), 1)
        self.assertCountEqual([a.data() for a in submenus[0].actions() if a.data() is not None], list(self.menu.actions))
        next(a for a in submenus[0].actions() if a.data() == "hide").trigger()
        self.assertFalse(bundle.model_lines[0].line.get_visible())

    def test_plot_menu_commits_focused_parameter(self):
        self.view.show()
        self.view.show_section("literature")
        self.app.processEvents()
        sim = next(sim for sim in self.controller.controller_lit.sims_list if sim.widget_name == "mie_modell")
        edit = sim.findChild(QLineEdit, "min_mie_radius_nm")
        edit.setFocus()
        QTest.keyClicks(edit, "27")
        self.view.application_menu.actions["plot_literature"].trigger()
        bundle = self.manager.get_all_bundles()[0]
        self.assertEqual(bundle.model_lines[0].parameters["Sphere radius (nm)"].item(), 27)

    def test_multiple_selected_bundles_have_independent_menu_targets(self):
        first, second = self.plot(), self.plot()
        self.manager.set_selected_lines(self.manager.get_all_line_ids())
        menus = self.controller.controller_panel.line_menu
        menus.show(first.model_lines[0].id_line, self.view.pos())
        submenus = [a.menu() for a in menus.menu.actions() if a.menu() and "Bundle:" in a.text()]
        self.assertEqual(len(submenus), 2)
        next(a for a in submenus[1].actions() if a.data() == "delete").trigger()
        self.assertEqual(self.manager.get_all_bundle_ids(), [first.id_bundle])
        self.assertEqual(self.manager.get_selected_line_ids(), {first.model_lines[0].id_line})
        next(a for a in submenus[0].actions() if a.data() == "hide").trigger()
        self.assertFalse(first.model_lines[0].line.get_visible())

    def test_style_preserves_hidden_selection_and_hover_state(self):
        bundle = self.plot()
        line = bundle.model_lines[0]
        self.manager.set_selected_lines([line.id_line])
        self.manager.set_hovered_line(line.id_line)
        self.menu.execute("hide", bundle.id_bundle)
        def accept(dialog):
            dialog.ls.color = "#00aa66"
            dialog.ls.linewidth = 4
            return 1
        with patch.object(LineStyleSelector, "exec", accept):
            self.menu.execute("style", bundle.id_bundle)
        self.assertFalse(line.line.get_visible())
        self.assertEqual(self.manager.get_selected_line_ids(), {line.id_line})
        self.assertEqual(self.manager.get_hovered_line_id(), line.id_line)
        self.manager.clear_selected_lines()
        self.manager.set_hovered_line(None)
        self.assertEqual(line.line.get_linewidth(), 4)
        self.assertEqual(line.line.get_color(), "#00aa66")
        self.menu.execute("show", bundle.id_bundle)
        self.assertEqual(line.line.get_linewidth(), 4)

    def test_hidden_bundle_roundtrip_and_deleting_final_line(self):
        bundle = self.plot()
        self.menu.execute("hide", bundle.id_bundle)
        project = self.controller.controller_project
        state = project.session.capture()
        project._restore(state)
        self.assertFalse(self.manager.get_line_bundle(bundle.id_bundle).model_lines[0].line.get_visible())
        self.view.panel_section.open_bundle(bundle.id_bundle)
        self.manager.remove_model_line(bundle.model_lines[0].id_line)
        self.assertFalse(self.manager.get_all_bundles())
        self.assertFalse(self.view.panel_section.widgets_bundle_by_id)
        self.assertIsNone(self.view.panel_section.copy_widget_bundle)

    def test_repeated_menus_and_style_dialogs_release_widgets(self):
        bundle = self.plot()
        menus = self.controller.controller_panel.line_menu
        for _ in range(4):
            self.menu.show(bundle.id_bundle, self.view.pos())
            self.menu.menu.close()
            menus.show(bundle.model_lines[0].id_line, self.view.pos())
            menus.menu.close()
            with patch.object(LineStyleSelector, "exec", return_value=0):
                self.menu.execute("style", bundle.id_bundle)
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertFalse(self.view.findChildren(LineStyleSelector))
        self.assertEqual(len([m for m in self.view.findChildren(QMenu) if m.parent() is self.view]), 2)

    def test_help_f1_escape_and_section_keyboard_navigation(self):
        self.view.show()
        self.view.activateWindow()
        self.app.processEvents()
        QTest.keyClick(self.view, Qt.Key.Key_F1)
        dialog = self.controller.controller_menu.help_dialog
        self.assertTrue(dialog.isVisible())
        dialog.sections.setFocus()
        QTest.keyClick(dialog.sections, Qt.Key.Key_Down)
        self.assertIn("Import a measured spectrum", dialog.content.toPlainText())
        QTest.keyClick(dialog, Qt.Key.Key_Escape)
        self.assertFalse(dialog.isVisible())
        self.view.application_menu.actions["help"].trigger()
        self.assertIn("Plot your first spectrum", dialog.content.toPlainText())

    def test_plot_experimental_menu_commits_input_and_cancel_import_is_safe(self):
        experimental = self.controller.controller_exp
        experimental.success_upload = False
        with patch("app.simulations.exp.base_experimental_simulation.QFileDialog.getOpenFileName", return_value=("", "")):
            self.view.application_menu.actions["plot_experimental"].trigger()
        self.assertFalse(self.manager.get_all_bundles())
        data = Path(self.directory.name) / "spectrum.dat"
        data.write_text("400 0.1\n500 0.2\n600 0.3\n700 0.2\n")
        with patch("app.simulations.exp.base_experimental_simulation.QFileDialog.getOpenFileName", return_value=(str(data), "")):
            experimental.upload_path()
        self.view.show()
        self.view.show_section("experimental")
        self.app.processEvents()
        edit = experimental.sims_list[0].findChild(QLineEdit, "min_concentration_ratio")
        edit.setFocus()
        QTest.keyClicks(edit, "31")
        self.view.application_menu.actions["plot_experimental"].trigger()
        bundles = self.manager.get_all_bundles()
        self.assertEqual(len(bundles), sum(sim.isChecked() for sim in experimental.sims_list))
        self.assertEqual(bundles[0].model_lines[0].parameters["Target / reference concentration"].item(), 31)

    def test_select_all_shortcut_in_parameter_field_does_not_select_curves(self):
        self.plot()
        self.view.show()
        self.view.activateWindow()
        self.view.show_section("literature")
        self.app.processEvents()
        edit = next(sim for sim in self.controller.controller_lit.sims_list if sim.widget_name == "mie_modell").findChild(QLineEdit, "min_mie_radius_nm")
        edit.setText("23")
        edit.setFocus()
        QTest.keyClick(edit, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(edit.selectedText(), "23")
        self.assertFalse(self.manager.get_selected_line_ids())
