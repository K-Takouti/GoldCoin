import os
import sys
import unittest
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLCONFIGDIR", "/tmp/goldcoin-test-mpl")

from PyQt6.QtCore import QCoreApplication, QEvent, QStandardPaths, Qt, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication, QLabel, QLineEdit, QMessageBox

from app.config.paths import AppPaths, build_app_paths, resource_path
from app.controllers.main_controller import MainController
from app.extensions.registry import ExtensionDefinition
from app.extensions.api import ExtensionController
from app.uis.dialogs.settings_dialog import SettingsDialog
from app.uis.dialogs.save_figure_dialog import SaveFigureDialog
from app.uis.dialogs.linestyle_dialog import LineStyleSelector


class ApplicationIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setApplicationName("GoldCoin")

    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.errors = []
        hook = patch.object(sys, "excepthook", lambda *error: self.errors.append(error))
        hook.start()
        self.addCleanup(hook.stop)
        self.controllers = []

    def tearDown(self):
        for controller in self.controllers:
            controller.controller_project.dirty = False
            controller.view.close()
            controller.view.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        self.app.setStyleSheet("")
        self.app.setFont(QFont())
        self.assertEqual([str(error[1]) for error in self.errors], [])

    def build(self):
        controller = MainController(self.app, AppPaths(self.root / "config.toml", self.root / "data", self.root / "cache"))
        self.controllers.append(controller)
        controller.show()
        self.app.processEvents()
        return controller

    def test_startup_and_dialog_resources_are_independent_of_working_directory(self):
        with chdir(self.root):
            controller = self.build()
            dialog = SettingsDialog(controller.store.current(), controller.view)
            self.assertTrue(controller.controller_lit.sims_list)
            self.assertGreater(len(next(sim for sim in controller.controller_lit.sims_list if sim.widget_name == "mie_modell").wave_lengths), 0)
            self.assertEqual(dialog.fontSizeSpinBox.value(), controller.store.current().ui.font_size)
            self.assertTrue(resource_path("app/uis/dialogs/SettingsDialog.ui").is_file())
            self.assertFalse((self.root / "app.log").exists())
            dialog.deleteLater()

    def test_startup_recovers_invalid_preferences_and_builds_usable_window(self):
        path = self.root / "config.toml"
        path.write_bytes(b"invalid [")
        with patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Yes):
            controller = self.build()
        controller.view.lit_plot_button.click()
        self.assertTrue(controller.view.main_figure.manager_lines.get_all_line_ids())
        self.assertEqual(next(self.root.glob("config.toml.recovery-*.bak")).read_bytes(), b"invalid [")

    def test_two_instances_keep_recovery_files_independent(self):
        first, second = self.build(), self.build()
        for controller in (first, second):
            controller.store.set_section("saving", controller.store.current().saving.updated(autosave_enabled=True))
            controller.view.lit_plot_button.click()
            controller.controller_project.autosave()
        first_project, second_project = first.controller_project, second.controller_project
        self.assertNotEqual(first_project.recovery_path, second_project.recovery_path)
        second_data = second_project.recovery_path.read_bytes()
        self.assertEqual(first_project.recovery_files.available(), [first_project.recovery_path])
        self.assertTrue(first_project.save_to(self.root / "first.goldcoin"))
        self.assertEqual(second_project.recovery_path.read_bytes(), second_data)

    def test_runtime_paths_use_platform_locations_without_cwd_dependency(self):
        before = build_app_paths()
        with chdir(self.root):
            self.assertEqual(build_app_paths(), before)
        self.assertEqual(before.config_file.parent, Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation)))
        self.assertEqual(before.data_dir, Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)))
        self.assertEqual(before.cache_dir, Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)))
        self.assertNotIn(".dev", before.config_file.parts)

    def test_installed_extension_builds_its_panel_and_controller(self):
        created = []
        definition = ExtensionDefinition("custom-fit", "Custom fit", "manager_icon", QLabel,
                                         lambda context, panel: created.append((context, panel)) or ExtensionController(panel))
        entry = Mock()
        entry.load.return_value = definition
        with patch("app.extensions.registry.entry_points", return_value=[entry]) as discover:
            controller = self.build()
        discover.assert_called_once_with(group="goldcoin.extensions")
        controller.view.show_section("custom-fit")
        self.assertIs(controller.view.menu_stacked.currentWidget(), controller.view.extension_views["custom-fit"])
        self.assertEqual(created, [(controller.extension_host.contexts["custom-fit"], controller.view.extension_views["custom-fit"])])
        self.assertEqual(set(controller.extensions), {"custom-fit"})

    def test_named_sections_restore_with_project_state(self):
        controller = self.build()
        project = controller.controller_project
        for key in ("experimental", "literature", "gaussian", "lines"):
            with self.subTest(key=key):
                controller.view.show_section(key)
                state = project.session.capture()
                self.assertEqual(state["view"]["section"], key)
                controller.view.show_section("experimental")
                project._restore(state)
                self.assertEqual(controller.view.current_section(), key)

    def test_font_changes_resize_controls_and_preserve_simulation_inputs(self):
        controller = self.build()
        sim = controller.controller_exp.sims_list[0]
        edit = sim.findChild(QLineEdit, "min_concentration_ratio")
        edit.setText("23")
        controller.view.resize(1800, 1000)
        controller.view._resize_sidebar()
        self.app.processEvents()
        original_width = controller.view.menu_pane.width()
        controller.store.set_section("ui", controller.store.current().ui.updated(font_size=16))
        for _ in range(3):
            self.app.processEvents()
        self.assertGreater(controller.view.menu_pane.width(), original_width)
        self.assertEqual(edit.text(), "23")
        self.assertEqual(sim.heading.text(), sim.title_label)
        self.assertTrue(sim.isCheckable())
        table = controller.view.extension_views["gaussian"].parameters
        self.assertTrue(all(table.rowHeight(row) >= table.fontMetrics().height() for row in range(table.rowCount())))
        self.assertGreaterEqual(sim.line_config_btn.height(), sim.line_config_btn.iconSize().height() + 8)
        for key, item in controller.view._section_items.items():
            controller.view.show_section(key)
            self.assertEqual(item.data(Qt.ItemDataRole.UserRole), key)
            self.assertFalse(item.icon().isNull())

    def test_unrelated_settings_do_not_reapply_appearance(self):
        controller = self.build()
        controller.view.main_figure.ax.set_xlim(100, 200)
        with patch("app.controllers.theme_manager.apply_ui_theme") as apply_theme, patch.object(controller.view.main_figure, "setup_axes") as setup_axes:
            controller.store.set_section("saving", controller.store.current().saving.updated(autosave_interval_seconds=120))
        apply_theme.assert_not_called()
        setup_axes.assert_not_called()
        self.assertEqual(controller.view.main_figure.ax.get_xlim(), (100, 200))

    def test_pending_font_updates_are_cancelled_when_window_is_destroyed(self):
        controller = self.build()
        dialog = SettingsDialog(controller.store.current(), controller.view)
        controller.store.set_section("ui", controller.store.current().ui.updated(font_size=16))
        self.assertTrue(controller.view.extension_views["gaussian"]._layout_timer.isActive())
        dialog.deleteLater()
        controller.controller_project.dirty = False
        controller.view.close()
        controller.view.deleteLater()
        self.controllers.remove(controller)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def test_repeated_settings_and_style_dialogs_release_parented_widgets(self):
        from app.uis.dialogs.linestyle_dialog import LineStyleSelector
        controller = self.build()
        sim = controller.controller_exp.sims_list[0]
        with patch.object(SettingsDialog, "exec", return_value=0), patch.object(LineStyleSelector, "exec", return_value=0):
            for _ in range(4):
                controller.controller_config.open_settings()
                sim.open_line_style_selector()
                QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertEqual(controller.view.findChildren(SettingsDialog), [])
        self.assertEqual(sim.findChildren(LineStyleSelector), [])

    def test_render_dpi_preserves_logical_geometry_and_axis_limits(self):
        controller = self.build()
        canvas = controller.view.main_figure
        for _ in range(3):
            self.app.processEvents()
        canvas.ax.set_xlim(400, 800)
        canvas.ax.set_ylim(-2, 3)
        canvas.draw()
        size = canvas.size()
        bounds = canvas.ax.bbox.bounds
        logical_bounds = tuple(value / canvas.device_pixel_ratio for value in bounds)
        text_scale = canvas.figure.dpi / canvas.device_pixel_ratio
        for dpi in (50, 250, 120):
            with self.subTest(dpi=dpi):
                controller.store.set_section("figure", controller.store.current().figure.updated(dpi=dpi))
                self.app.processEvents()
                canvas.draw()
                self.assertEqual(canvas.size(), size)
                for actual, expected in zip(canvas.ax.bbox.bounds, logical_bounds):
                    self.assertAlmostEqual(actual / canvas.device_pixel_ratio, expected)
                self.assertAlmostEqual(canvas.figure.dpi / canvas.device_pixel_ratio, text_scale)
                self.assertEqual(canvas.ax.get_xlim(), (400, 800))
                self.assertEqual(canvas.ax.get_ylim(), (-2, 3))

    def test_simulation_styles_survive_restart_and_default_width_changes(self):
        controller = self.build()
        sim = next(sim for sim in controller.controller_lit.sims_list if sim.widget_name == "mie_modell")

        def accept_style(dialog):
            dialog.ls.color = "#cc3366"
            dialog.ls.linestyle = "--"
            dialog.ls.linewidth = 2.7
            dialog.es.elinewidth = 1.3
            return 1

        with patch.object(LineStyleSelector, "exec", accept_style):
            sim.open_line_style_selector()
        controller.store.set_section("figure", controller.store.current().figure.updated(line_width=4.0))
        restarted = self.build()
        restored = next(sim for sim in restarted.controller_lit.sims_list if sim.widget_name == "mie_modell")
        self.assertEqual(restored.line_style, sim.line_style)
        self.assertEqual(restored.error_style, sim.error_style)
        self.assertEqual(restored.line_style.linewidth, 2.7)
        self.assertEqual(restarted.controller_exp.sims_list[0].line_style.linewidth, 4.0)

    def test_enter_commits_input_and_plots_without_toggling_simulation(self):
        controller = self.build()
        view = controller.view
        view.show_section("literature")
        for model in controller.controller_lit.sims_list:
            model.setChecked(model.widget_name == "mie_modell")
        sim = next(sim for sim in controller.controller_lit.sims_list if sim.widget_name == "mie_modell")
        edit = sim.findChild(QLineEdit, "min_mie_radius_nm")
        edit.setFocus()
        edit.selectAll()
        QTest.keyClicks(edit, "23")
        QTest.keyClick(edit, Qt.Key.Key_Return)
        bundles = view.main_figure.manager_lines.get_all_bundles()
        self.assertEqual(len(bundles), 1)
        self.assertEqual(bundles[0].model_lines[0].parameters["Sphere radius (nm)"].item(), 23)
        self.assertTrue(sim.isChecked())
        sim.setFocus()
        QTest.keyClick(sim, Qt.Key.Key_Enter)
        self.assertTrue(sim.isChecked())
        self.assertEqual(len(view.main_figure.manager_lines.get_all_bundles()), 2)

    def test_save_controller_releases_dialog_after_success(self):
        controller = self.build()
        controller.view.lit_plot_button.click()
        path = self.root / "figure.png"

        def save_open_dialog():
            dialog = controller.view.findChild(SaveFigureDialog)
            dialog.save_figure()

        with patch.object(SaveFigureDialog, "_choose_save_path", return_value=str(path)):
            QTimer.singleShot(0, save_open_dialog)
            controller.controller_fig.save_figure()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertTrue(path.is_file())
        self.assertEqual(controller.view.findChildren(SaveFigureDialog), [])

    def test_restore_limits_discards_uncommitted_text_and_selection_style(self):
        controller = self.build()
        controller.view.lit_plot_button.click()
        canvas = controller.view.main_figure
        model = next(canvas.manager_lines.iter_lines())
        canvas.manager_lines.set_selected_lines([model.id_line])
        original = (401.12345678901234, 799.9876543210987, -2.345678901234567, 3.456789012345678)
        canvas.ax.set_xlim(original[:2])
        canvas.ax.set_ylim(original[2:])
        dialog = SaveFigureDialog(canvas)
        dialog.show()
        self.app.processEvents()
        self.assertEqual(dialog.preview.ax.lines[0].get_linewidth(), model.linestyle.linewidth)
        for spin in dialog._limit_spins():
            spin.lineEdit().setText("12")
        dialog.btn_reset_limits.click()
        self.assertEqual((*dialog.preview.ax.get_xlim(), *dialog.preview.ax.get_ylim()), original)
        self.assertFalse(dialog.btn_reset_limits.isEnabled())
        dialog.deleteLater()

    def test_invalid_extension_reports_one_error_and_keeps_core_available(self):
        definition = ExtensionDefinition("invalid", "Invalid", "manager_icon", QLabel,
                                         lambda context, panel: panel)
        entry = Mock()
        entry.load.return_value = definition
        with patch("app.extensions.registry.entry_points", return_value=[entry]):
            controller = self.build()
        self.assertEqual(len(controller.extension_host.errors), 1)
        self.assertNotIn("invalid", controller.extensions)
        self.assertEqual(controller.extensions, {})
        self.assertEqual(controller.view.current_section(), "experimental")


if __name__ == "__main__":
    unittest.main()
