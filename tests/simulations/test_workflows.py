import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PyQt6.QtCore import QCoreApplication, QEvent, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QDoubleSpinBox, QFormLayout, QLineEdit, QPushButton, QToolButton

from app.config.repo import TomlConfigRepository
from app.config.store import ConfigStore
from app.controllers.controller_config import ControllerConfig
from app.controllers.controller_exp import ControllerExp
from app.controllers.controller_fig import ControllerFigure
from app.controllers.controller_lit import ControllerLit
from app.controllers.controller_menu import ControllerMenu
from app.controllers.controller_panel import ControllerPanel
from app.simulations.exp.base_experimental_simulation import BaseExperimentalSimulation
from app.simulations.manager_simulations import ManagerSimulation
from app.uis.main_gui import MainView
from app.extensions.host import ExtensionHost
from app.uis.dialogs.save_figure_dialog import SaveFigureDialog
from app.uis.dialogs.gauss_dialog import GaussianDialog


class ApplicationWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.directory = TemporaryDirectory()
        self.store = ConfigStore(TomlConfigRepository(Path(self.directory.name) / "config.toml"))
        self.store.bootstrap()
        self.view = MainView()
        self.extensions = ExtensionHost(self.view, self.store)
        self.simulations = ManagerSimulation(config_provider=self.store.current, config_changed=self.store.configChanged)
        self.config = ControllerConfig(self.store, self.view)
        self.exp = ControllerExp(self.view, self.simulations)
        self.lit = ControllerLit(self.view, self.simulations)
        self.figure = ControllerFigure(self.store, self.view)
        self.panel = ControllerPanel(self.view, self.store)
        self.menu = ControllerMenu(self.view, self.config, self.exp, self.figure, self.lit)
        self.errors = []
        self.hook = patch.object(sys, "excepthook", lambda *error: self.errors.append(error))
        self.hook.start()
        self.view.show()
        self.app.processEvents()

    def tearDown(self):
        self.extensions.shutdown()
        self.view.close()
        self.view.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        self.hook.stop()
        self.directory.cleanup()
        self.assertEqual([str(error[1]) for error in self.errors], [])

    def upload(self, path):
        with patch("app.simulations.exp.base_experimental_simulation.QFileDialog.getOpenFileName",
                   return_value=(str(path), "")):
            self.view.application_menu.actions["import_data"].trigger()

    def edit(self, sim, name, text):
        widget = sim.findChild(QLineEdit, name)
        widget.setFocus()
        widget.selectAll()
        QTest.keyClicks(widget, text)
        QTest.keyClick(widget, Qt.Key.Key_Tab)
        return widget

    def test_cancel_import_preserves_data_and_does_not_grow_stylesheet(self):
        path = Path(__file__).parents[2] / "app/simulations/exp/exp_data/AuNP_5nm.dat"
        self.upload(path)
        style = self.view.upload_button.styleSheet()
        self.upload(path)
        self.assertEqual(self.view.upload_button.styleSheet(), style)
        self.upload("")
        self.assertTrue(self.exp.success_upload)
        self.assertEqual(self.view.status_upload.text(), "AuNP_5nm")
        self.view.exp_plot_button.click()
        self.assertEqual(len(self.view.main_figure.manager_lines.get_all_bundles()), 1)

    def test_invalid_import_preserves_previous_dataset(self):
        self.upload(Path(__file__).parents[2] / "app/simulations/exp/exp_data/AuNP_5nm.dat")
        previous = BaseExperimentalSimulation.wave_lengths.copy()
        invalid = Path(self.directory.name) / "invalid.dat"
        invalid.write_text("500 1\n500 2\n400 nan\n")
        with patch("app.simulations.exp.base_experimental_simulation.show_error_popup") as error:
            self.upload(invalid)
        error.assert_called_once()
        np.testing.assert_array_equal(BaseExperimentalSimulation.wave_lengths, previous)
        self.assertTrue(self.exp.success_upload)

    def test_ambiguous_numbers_are_rejected_without_changing_data(self):
        valid = Path(self.directory.name) / "valid.dat"
        valid.write_text("4.00125e2 0.123456789\n5.005e2 -1.25e-4\n")
        self.upload(valid)
        previous_x = BaseExperimentalSimulation.wave_lengths.copy()
        previous_y = BaseExperimentalSimulation.absorbance.copy()
        np.testing.assert_array_equal(previous_x, [400.125, 500.5])
        np.testing.assert_array_equal(previous_y, [0.123456789, -0.000125])
        invalid = Path(self.directory.name) / "invalid.dat"
        for text in ("400.123.456 1\n500 2\n", "400 0.123.456\n500 2\n", "400,125 1\n500 2\n"):
            with self.subTest(text=text):
                invalid.write_text(text)
                with patch("app.simulations.exp.base_experimental_simulation.show_error_popup") as error:
                    self.upload(invalid)
                error.assert_called_once()
                self.assertIn("single decimal point", error.call_args.args[0])
                np.testing.assert_array_equal(BaseExperimentalSimulation.wave_lengths, previous_x)
                np.testing.assert_array_equal(BaseExperimentalSimulation.absorbance, previous_y)
                self.assertEqual(BaseExperimentalSimulation.id_name, "valid")

    def test_mode_switch_enables_active_fields_and_ignores_hidden_ranges(self):
        sim = self.exp.sims_list[0]
        self.edit(sim, "max_concentration_ratio", "20")
        self.edit(sim, "step_concentration_ratio", "1")
        toggle = next(b for b in sim.findChildren(QPushButton) if b.isCheckable())
        toggle.click()
        self.assertTrue(sim.findChild(QLineEdit, "sigma_concentration_ratio").isEnabled())
        self.edit(sim, "sigma_concentration_ratio", "2")
        self.edit(sim, "num_concentration_ratio", "3")
        toggle.click()
        self.assertTrue(sim.findChild(QLineEdit, "step_concentration_ratio").isEnabled())
        sim._set_parameters()
        np.testing.assert_array_equal(sim._concentration_ratio, np.arange(1, 20))

    def test_gaussian_dialog_reopens_with_current_values(self):
        sim = self.exp.sims_list[0]
        par = sim.parameters[0]
        par.mean, par.sigma, par.num = 25, 3, 7
        values = []
        def reject(dialog):
            values.append((dialog.mean_spin.value(), dialog.sigma_spin.value(), dialog.num_spin.value()))
            return 0
        with patch.object(GaussianDialog, "exec", reject):
            sim.findChild(QToolButton, "concentration_ratio_gauss_confi_btn").click()
        self.assertEqual(values, [(25, 3, 7)])

    def test_gaussian_dialog_values_are_displayed_without_truncation(self):
        sim = self.exp.sims_list[0]
        values = {"mean": 12345.6789, "sigma": 1000.1234, "num": 100}
        with patch.object(GaussianDialog, "exec", return_value=1), \
             patch.object(GaussianDialog, "get_values", return_value=values):
            sim.open_dlg_mode_gauss()
        for field, value in values.items():
            editor = sim.findChild(QLineEdit, f"{field}_concentration_ratio")
            self.assertEqual(float(editor.text()), value)
            self.assertEqual(getattr(sim.parameters[0], field), value)

    def test_delete_multiline_simulation_keeps_all_listeners_consistent(self):
        for model in self.lit.sims_list:
            model.setChecked(model.widget_name == "mie_modell")
        sim = next(sim for sim in self.lit.sims_list if sim.widget_name == "mie_modell")
        self.edit(sim, "max_mie_radius_nm", "18")
        self.edit(sim, "step_mie_radius_nm", "1")
        self.view.lit_plot_button.click()
        manager = self.view.main_figure.manager_lines
        bundle = manager.get_all_bundles()[0]
        self.assertEqual(len(bundle.model_lines), 3)
        manager.set_selected_lines(manager.get_all_line_ids())
        manager.remove_line_bundle(bundle.id_bundle)
        self.assertEqual(manager.get_all_line_ids(), [])
        self.assertEqual(self.view.extension_views["gaussian"].sources.count(), 0)
        self.assertEqual(self.view.panel_section.widgets_bundle_by_id, {})

    def test_gaussian_escape_keeps_toolbar_and_active_tool_consistent(self):
        for row in (1, 2, 0) * 2:
            self.view.zoom_btns.setCurrentRow(row)
            self.view.extension_views["gaussian"].gaussian_button.click()
            self.extensions.controllers["gaussian"].tool.disable()
            self.app.processEvents()
            name = self.view.main_figure.interaction_tools[self.view.zoom_btns.currentRow()]
            self.assertTrue(self.view.main_figure.manager_tools.is_active(name), name)

    def test_export_all_formats_leaves_source_unchanged(self):
        self.view.lit_plot_button.click()
        canvas = self.view.main_figure
        limits = canvas.ax.get_xlim(), canvas.ax.get_ylim()
        for extension in ("png", "svg", "pdf"):
            dialog = SaveFigureDialog(canvas)
            dialog.edit_title.setText("Exported spectrum")
            path = Path(self.directory.name) / f"spectrum.{extension}"
            with patch.object(dialog, "_choose_save_path", return_value=str(path)):
                dialog.save_figure()
            self.assertTrue(path.is_file(), dialog.status_label.text())
            self.assertGreater(path.stat().st_size, 1000)
        self.assertEqual(canvas.ax.get_title(), "")
        self.assertEqual((canvas.ax.get_xlim(), canvas.ax.get_ylim()), limits)

    def test_material_switches_and_menu_sidebar_round_trip(self):
        combo = self.view.lit_section.element_dropbox
        for index in range(combo.count()):
            combo.setCurrentIndex(index)
            with self.subTest(material=combo.currentData()):
                bundle = next(sim for sim in self.lit.sims_list if sim.widget_name == "mie_modell").get_sim_lines()
                self.assertTrue(np.isfinite(bundle.model_lines[0].line.get_xydata()).all())
        action = self.view.application_menu.actions["sidebar"]
        for _ in range(6):
            action.trigger()
            self.assertEqual(action.isChecked(), self.view.collapse_icon.isChecked())

    def test_invalid_step_range_reports_error_without_adding_results(self):
        for model in self.lit.sims_list:
            model.setChecked(model.widget_name == "mie_modell")
        sim = next(sim for sim in self.lit.sims_list if sim.widget_name == "mie_modell")
        self.edit(sim, "max_mie_radius_nm", "20")
        self.edit(sim, "step_mie_radius_nm", "0")
        with patch("app.controllers.controller_lit.show_error_popup") as error:
            self.view.lit_plot_button.click()
        error.assert_called_once()
        self.assertEqual(self.view.main_figure.manager_lines.get_all_line_ids(), [])

    def test_repeated_tool_switches_do_not_accumulate_callbacks(self):
        canvas = self.view.main_figure
        def counts():
            return {event: len(callbacks) for event, callbacks in canvas.callbacks.callbacks.items()}
        initial = counts()
        for _ in range(5):
            for row in (1, 2, 0):
                self.view.zoom_btns.setCurrentRow(row)
                self.view.extension_views["gaussian"].gaussian_button.click()
                self.extensions.controllers["gaussian"].tool.disable()
            self.app.processEvents()
        self.assertEqual(counts(), initial)

    def test_configured_limit_rejects_large_ranges_before_allocating(self):
        config = self.store.current()
        config = config.updated(simulation=config.simulation.updated(max_parameter_combinations=5))
        sim = type(self.exp.sims_list[0])(config=config)
        par = sim.parameters[0]
        par.min, par.max, par.step = 1, 1000000, 0.0001
        with patch("app.simulations.parameters.np.arange") as allocate:
            with self.assertRaisesRegex(ValueError, "configured limit"):
                sim._set_parameters()
            allocate.assert_not_called()
        sim._flag_mode = True
        par.mean, par.sigma, par.num = 15, 2, 6
        with self.assertRaisesRegex(ValueError, "configured limit"):
            sim._set_parameters()
        sim.deleteLater()

    def test_live_preferences_update_defaults_without_restyling_existing_curves(self):
        sim = next(sim for sim in self.lit.sims_list if sim.widget_name == "mie_modell")
        first = sim.get_sim_lines().model_lines[0]
        old_width = first.linestyle.linewidth
        self.store.set_section("figure", self.store.current().figure.updated(line_width=4, antialias=False))
        second = sim.get_sim_lines().model_lines[0]
        self.assertEqual(first.linestyle.linewidth, old_width)
        self.assertEqual(first.line.get_linewidth(), old_width)
        self.assertEqual(second.line.get_linewidth(), 4)
        self.assertFalse(second.line.get_antialiased())
        self.store.set_section("simulation", self.store.current().simulation.updated(
            spline_points=120, max_parameter_combinations=2))
        self.assertEqual(len(sim.get_sim_lines().model_lines[0].line.get_xdata()), 120)
        par = sim.parameters[0]
        par.min, par.max, par.step = 15, 18, 1
        with self.assertRaisesRegex(ValueError, "limit"):
            sim.get_sim_lines()

    def test_preferences_preserve_custom_and_uncommitted_simulation_inputs(self):
        sim = next(sim for sim in self.lit.sims_list if sim.widget_name == "mie_modell")
        sim.line_style.linewidth = 7
        sim.spline.num_pts = 321
        sim.edit_num_spline_pts.setText("321")
        self.store.set_section("figure", self.store.current().figure.updated(line_width=4))
        self.store.set_section("simulation", self.store.current().simulation.updated(spline_points=120))
        self.assertEqual(sim.line_style.linewidth, 7)
        self.assertEqual(sim.spline.num_pts, 321)
        sim.edit_num_spline_pts.setText("456")
        self.store.set_section("saving", self.store.current().saving.updated(autosave_interval_seconds=123))
        self.assertEqual(sim.edit_num_spline_pts.text(), "456")

    def test_generated_curves_own_their_style_models(self):
        sim = next(sim for sim in self.lit.sims_list if sim.widget_name == "mie_modell")
        par = sim.parameters[0]
        par.min, par.max, par.step = 15, 18, 1
        lines = sim.get_sim_lines().model_lines
        lines[0].linestyle.color = "red"
        lines[0].errorstyle.alpha = 0.2
        self.assertNotEqual(lines[1].linestyle.color, "red")
        self.assertNotEqual(sim.line_style.color, "red")
        self.assertEqual(lines[1].errorstyle.alpha, 1)

    def test_repeated_style_preview_changes_release_errorbar_containers(self):
        from app.uis.dialogs.linestyle_dialog import LineStyleSelector
        sim = self.exp.sims_list[0]
        original_capsize = sim.error_style.capsize
        dialog = LineStyleSelector(sim.line_style, sim.error_style, self.view)
        try:
            dialog.toggles.buttons["show_errors"].setChecked(True)
            capsize = next(editor for form in dialog.findChildren(QFormLayout)
                           for editor in form.parentWidget().findChildren(QDoubleSpinBox)
                           if form.labelForField(editor).text() == "Cap size")
            for value in range(1, 13):
                capsize.setValue(value)
                self.assertEqual(dialog.es.capsize, value)
                self.assertEqual(len(dialog.preview.ax.containers), 1)
                self.assertEqual(len(dialog.preview.ax.collections), 1)
            dialog.toggles.buttons["show_errors"].setChecked(False)
            self.assertEqual(len(dialog.preview.ax.containers), 0)
            self.assertEqual(len(dialog.preview.ax.collections), 0)
            self.assertEqual(sim.error_style.capsize, original_capsize)
            self.assertFalse(sim.line_style.show_errors)
        finally:
            dialog.deleteLater()
