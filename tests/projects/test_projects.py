import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from matplotlib.lines import Line2D
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QMessageBox, QLineEdit

from goldcoin_gaussian.numerics import GaussianOptions, fit_gaussian
from app.controllers.controller_project import ControllerProject
from app.models.plot import ModelLine, ModelLineBundle, ModelLineStyle
from tests.simulations import test_workflows as workflows
from app.utils.utils_const import SimulationTag


class ProjectTests(unittest.TestCase):
    setUpClass = classmethod(workflows.ApplicationWorkflowTests.setUpClass.__func__)
    upload = workflows.ApplicationWorkflowTests.upload
    edit = workflows.ApplicationWorkflowTests.edit

    def setUp(self):
        workflows.ApplicationWorkflowTests.setUp(self)
        self.project = ControllerProject(self.view, self.store, self.exp, self.lit, self.extensions,
                                         Path(self.directory.name) / "recovery.goldcoin")
        self.path = Path(self.directory.name) / "project.goldcoin"
        self.messages = patch.object(QMessageBox, "critical")
        self.error_message = self.messages.start()
        self.discard = patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Discard)
        self.discard.start()

    def tearDown(self):
        self.project.timer.stop()
        self.project.dirty = False
        workflows.ApplicationWorkflowTests.tearDown(self)
        self.messages.stop()
        self.discard.stop()

    def test_mixture_second_stock_survives_project_round_trip(self):
        first = Path(self.directory.name) / "first.dat"
        second = Path(self.directory.name) / "second.dat"
        first.write_text("400 .1\n500 .2\n600 .3\n")
        second.write_text("400 .3\n500 .4\n600 .5\n")
        self.upload(first)
        sim = next(sim for sim in self.exp.sims_list if sim.widget_name == "spectral_mixture")
        sim.set_second_source(second)
        expected = sim.get_sim_lines().model_lines[0].line.get_xydata().copy()
        self.assertTrue(self.project.save_to(self.path))
        first.unlink()
        second.unlink()
        self.assertTrue(self.project.new_project())
        self.assertIsNone(sim.second_source)
        self.assertTrue(self.project.load_from(self.path), self.error_message.call_args)
        np.testing.assert_allclose(sim.get_sim_lines().model_lines[0].line.get_xydata(), expected)

    def test_v3_retired_models_migrate_without_rewriting_old_curves(self):
        from copy import deepcopy
        sim = next(sim for sim in self.lit.sims_list if sim.widget_name == "mie_modell")
        bundle = sim.get_sim_lines()
        bundle.model_lines[0].line.set_ydata(-np.ones_like(bundle.model_lines[0].line.get_ydata()))
        bundle.provenance["model_version"] = 1
        bundle.provenance["output_units"] = {"scaled_extinction": "nm"}
        self.view.main_figure.add_line_bundle(bundle)
        snapshot = self.project._snapshot()
        models = snapshot["state"]["simulations"]
        old_mie = models["mie_modell"]
        old_mie["parameters"] = old_mie["parameters"][:2]
        for name in ("simple_exp_modell", "simple_exp_modell_2"):
            models[name] = deepcopy(models["beer_lambert_scaling"])
        del models["beer_lambert_scaling"]
        del models["spectral_mixture"]
        del models["maxwell_garnett"]
        with patch.object(self.project.repository, "VERSION", 3):
            self.project.repository.save(self.path, snapshot)
        original_file = self.path.read_bytes()
        self.assertTrue(self.project.load_from(self.path), self.error_message.call_args)
        self.assertEqual(self.path.read_bytes(), original_file)
        restored = self.project.session.manager.get_all_bundles()[0]
        np.testing.assert_array_equal(restored.model_lines[0].line.get_ydata(), -1)
        self.assertEqual(restored.provenance["model_version"], 1)
        self.assertEqual(restored.provenance["output_units"], {"scaled_extinction": "nm"})
        self.assertEqual(len(sim.parameters), 4)
        self.assertTrue(np.all(sim.get_sim_lines().model_lines[0].line.get_ydata() >= 0))

    def test_selected_models_and_empty_selection(self):
        for sim in self.exp.sims_list:
            sim.setChecked(False)
        with patch.object(self.exp, "upload_path") as upload:
            self.view.exp_plot_button.click()
            upload.assert_not_called()
        self.upload(Path(__file__).parents[2] / "app/simulations/exp/exp_data/AuNP_5nm.dat")
        self.exp.sims_list[1].set_second_source(Path(__file__).parents[2] / "app/simulations/exp/exp_data/AuNP_13nm.dat")
        self.exp.sims_list[1].setChecked(True)
        self.view.exp_plot_button.click()
        bundles = self.project.session.manager.get_all_bundles()
        self.assertEqual([bundle.model for bundle in bundles], [self.exp.sims_list[1].widget_name])
        for sim in self.lit.sims_list:
            sim.setChecked(False)
        self.view.lit_plot_button.click()
        self.assertEqual(len(self.project.session.manager.get_all_bundles()), 1)

    def test_self_contained_round_trip_and_new_results_keep_old_curves(self):
        source = Path(self.directory.name) / "input.dat"
        source.write_text("400 1\n500 2\n600 1\n")
        self.upload(source)
        self.exp.sims_list[1].setChecked(False)
        sim = self.exp.sims_list[0]
        self.edit(sim, "min_concentration_ratio", "23")
        self.view.exp_plot_button.click()
        manager = self.project.session.manager
        ids = manager.get_all_line_ids()
        points = manager.get_model_line(ids[0]).line.get_xydata().copy()
        manager.set_selected_lines(ids)
        self.view.main_figure.ax.set_xlim(420, 580)
        self.assertTrue(self.project.save_to(self.path), self.error_message.call_args)
        source.unlink()
        self.assertTrue(self.project.new_project())
        self.assertTrue(self.project.load_from(self.path), self.error_message.call_args)
        self.assertFalse(self.project.dirty)
        np.testing.assert_array_equal(manager.get_model_line(ids[0]).line.get_xydata(), points)
        self.assertEqual(manager.get_selected_line_ids(), set(ids))
        self.assertEqual(self.view.main_figure.ax.get_xlim(), (420, 580))
        self.assertFalse(self.exp.sims_list[1].isChecked())
        self.assertEqual(sim.parameters[0].min, 23)
        self.assertEqual(sim.findChild(type(self.view.extension_views["gaussian"].xmin), "min_concentration_ratio").text(), "23")
        self.view.exp_plot_button.click()
        self.assertEqual(len(manager.get_all_line_ids()), 2)
        self.assertIsNotNone(manager.get_model_line(ids[0]))
        self.assertTrue(self.project.dirty)

    def test_gaussian_results_visibility_and_orphan_source_round_trip(self):
        analysis = self.extensions.controllers["gaussian"]
        x = np.linspace(-4, 4, 100)
        y = 2 * np.exp(-x*x / 2) + .3
        style = ModelLineStyle()
        bundle = ModelLineBundle(id_bundle="source", tag=SimulationTag.EXPERIMENTAL, model="source")
        bundle.add_model_line(ModelLine(id_line="source", parameters={}, linestyle=style,
                                       line=Line2D(x, y, **style.mpl_line_style())))
        self.view.main_figure.add_line_bundle(bundle)
        result = fit_gaussian(x, y, GaussianOptions(-4, 4))
        analysis.finish_fit([("source", "source", np.column_stack((x, y)), result)], [], False)
        record = analysis.current_record()
        manager = self.project.session.manager
        manager.hide_model_line(record.line_id)
        manager.remove_line_bundle("source")
        self.assertTrue(self.project.save_to(self.path))
        self.project.new_project()
        self.assertTrue(self.project.load_from(self.path), self.error_message.call_args)
        restored = analysis.current_record()
        self.assertEqual(restored.id, record.id)
        np.testing.assert_array_equal(restored.result.residuals, result.residuals)
        self.assertFalse(manager.get_model_line(record.line_id).line.get_visible())
        self.assertFalse(analysis.ui.update_button.isEnabled())
        self.assertIn("Source removed", analysis.ui.result_context.text())

    def test_gaussian_project_survives_save_without_extension_and_reinstallation(self):
        from app.config.paths import AppPaths
        from app.controllers.main_controller import MainController

        analysis = self.extensions.controllers["gaussian"]
        x = np.linspace(-4, 4, 100)
        y = 2 * np.exp(-x*x / 2) + .3
        style = ModelLineStyle()
        bundle = ModelLineBundle(id_bundle="source", tag=SimulationTag.EXPERIMENTAL, model="source")
        bundle.add_model_line(ModelLine(id_line="source", parameters={}, linestyle=style,
                                       line=Line2D(x, y, **style.mpl_line_style())))
        self.view.main_figure.add_line_bundle(bundle)
        result = fit_gaussian(x, y, GaussianOptions(-4, 4))
        analysis.finish_fit([("source", "source", np.column_stack((x, y)), result)], [], False)
        record = analysis.current_record()
        self.assertTrue(self.project.save_to(self.path))

        root = Path(self.directory.name) / "without-extension"
        with patch("app.extensions.registry.entry_points", return_value=[]):
            controller = MainController(self.app, AppPaths(root / "config.toml", root / "data", root / "cache"))
        try:
            self.assertEqual(controller.extensions, {})
            self.assertTrue(controller.controller_project.load_from(self.path))
            self.assertIsNotNone(controller.view.main_figure.manager_lines.get_model_line(record.line_id))
            self.assertTrue(controller.controller_project.save_to(self.path))
        finally:
            controller.controller_project.dirty = False
            controller.view.close()
            controller.view.deleteLater()

        self.assertTrue(self.project.new_project())
        self.assertTrue(self.project.load_from(self.path))
        restored = analysis.current_record()
        self.assertEqual(restored.id, record.id)
        np.testing.assert_array_equal(restored.result.residuals, result.residuals)
        self.assertTrue(analysis.ui.update_button.isEnabled())

    def test_autosave_untitled_recovery_and_timer_preferences(self):
        config = self.store.current()
        self.store.set_section("saving", config.saving.updated(autosave_enabled=True, autosave_interval_seconds=1))
        self.assertTrue(self.project.timer.isActive())
        self.view.lit_plot_button.click()
        ids = self.project.session.manager.get_all_line_ids()
        QTest.qWait(1200)
        self.assertTrue(self.project.recovery_path.exists())
        self.assertIsNone(self.project.path)
        self.assertTrue(self.project.dirty)
        before = self.project.recovery_path.stat().st_mtime_ns
        self.project.autosave()
        self.assertEqual(self.project.recovery_path.stat().st_mtime_ns, before)
        self.project.session.manager.remove_line_bundle(self.project.session.manager.get_all_bundle_ids()[0])
        self.assertTrue(self.project.recover(), self.error_message.call_args)
        self.assertEqual(self.project.session.manager.get_all_line_ids(), ids)
        self.assertTrue(self.project.dirty)
        self.assertTrue(self.project.save_to(self.path))
        self.assertFalse(self.project.recovery_path.exists())
        self.store.set_section("saving", self.store.current().saving.updated(autosave_enabled=False))
        self.assertFalse(self.project.timer.isActive())

    def test_saving_current_work_before_recovery_retains_recovery_copy(self):
        self.store.set_section("saving", self.store.current().saving.updated(autosave_enabled=True))
        self.view.lit_plot_button.click()
        self.project.autosave()
        recovery = self.project.recovery_path.read_bytes()
        self.view.lit_plot_button.click()
        self.project.path = self.path
        with patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Save):
            self.assertTrue(self.project.recover())
        self.assertEqual(self.project.recovery_path.read_bytes(), recovery)
        self.assertEqual(len(self.project.session.manager.get_all_bundles()), 2)
        self.assertTrue(self.project.dirty)
        saved = self.project.repository.load(self.path)
        self.assertEqual(len(saved["state"]["bundles"]), 4)

    def test_legacy_recovery_survives_failed_save_then_is_removed_after_success(self):
        self.view.lit_plot_button.click()
        legacy = self.project.recovery_files.legacy_path
        self.project.repository.save(legacy, self.project._snapshot())
        before = legacy.read_bytes()
        self.assertTrue(self.project.new_project())
        self.assertTrue(self.project.recover())
        self.assertTrue(self.project.dirty)
        with patch("app.projects.repository.os.replace", side_effect=OSError("disk full")):
            self.assertFalse(self.project.save_to(self.path))
        self.assertEqual(legacy.read_bytes(), before)
        self.assertTrue(self.project.save_to(self.path))
        self.assertFalse(legacy.exists())

    def test_invalid_recovery_releases_claim_and_keeps_current_session(self):
        from app.projects.recovery import RecoveryFiles

        self.view.lit_plot_button.click()
        ids = self.project.session.manager.get_all_line_ids()
        legacy = self.project.recovery_files.legacy_path
        legacy.write_bytes(b"invalid archive")
        self.assertFalse(self.project.recover())
        self.assertEqual(self.project.session.manager.get_all_line_ids(), ids)
        other = RecoveryFiles(legacy)
        try:
            self.assertTrue(other.acquire(legacy))
            self.assertEqual(legacy.read_bytes(), b"invalid archive")
        finally:
            other.close()

    def test_backups_and_failed_save_preserve_disk_and_dirty_state(self):
        self.view.lit_plot_button.click()
        self.assertTrue(self.project.save_to(self.path))
        first = self.path.read_bytes()
        self.view.lit_plot_button.click()
        self.assertTrue(self.project.save_to(self.path))
        self.assertEqual(Path(f"{self.path}.bak1").read_bytes(), first)
        previous = self.path.read_bytes()
        self.view.lit_plot_button.click()
        with patch("app.projects.repository.os.replace", side_effect=OSError("disk full")):
            self.assertFalse(self.project.save_to(self.path))
        self.assertEqual(self.path.read_bytes(), previous)
        self.assertTrue(self.project.dirty)
        self.error_message.assert_called_once()
        self.assertEqual(list(self.path.parent.glob("*.tmp")), [])

    def test_corrupt_and_future_projects_leave_session_unchanged(self):
        self.view.lit_plot_button.click()
        ids = self.project.session.manager.get_all_line_ids()
        self.path.write_text("broken")
        self.assertFalse(self.project.load_from(self.path))
        self.assertEqual(self.project.session.manager.get_all_line_ids(), ids)
        with patch.object(self.project.repository, "VERSION", 100):
            self.project.repository.save(self.path, self.project._snapshot())
        self.assertFalse(self.project.load_from(self.path))
        self.assertEqual(self.project.session.manager.get_all_line_ids(), ids)

    def test_unavailable_material_does_not_replace_current_session(self):
        self.view.lit_plot_button.click()
        ids = self.project.session.manager.get_all_line_ids()
        snapshot = self.project._snapshot()
        for material in ("Ga", "Ge", "Si"):
            with self.subTest(material=material):
                snapshot["state"]["material"] = material
                self.project.repository.save(self.path, snapshot)
                self.assertFalse(self.project.load_from(self.path))
                self.assertEqual(self.project.session.manager.get_all_line_ids(), ids)
                self.assertIn("requires verification", self.error_message.call_args.args[2])

    def test_cancelled_save_prevents_close_and_new_project(self):
        self.view.lit_plot_button.click()
        with patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Save), \
             patch.object(self.project, "save_as", return_value=False):
            self.assertFalse(self.project.new_project())
            self.assertFalse(self.view.close())
        self.assertTrue(self.project.session.manager.get_all_line_ids())

    def test_autosave_does_not_replace_explicit_save_and_failure_keeps_recovery(self):
        self.view.lit_plot_button.click()
        self.assertTrue(self.project.save_to(self.path))
        saved = self.path.read_bytes()
        self.store.set_section("saving", self.store.current().saving.updated(autosave_enabled=True))
        self.view.lit_plot_button.click()
        self.project.autosave()
        recovered = self.project.recovery_path.read_bytes()
        self.assertEqual(self.path.read_bytes(), saved)
        self.view.lit_plot_button.click()
        with patch("app.projects.repository.os.replace", side_effect=OSError("disk full")):
            self.project.autosave()
        self.assertEqual(self.project.recovery_path.read_bytes(), recovered)
        self.assertFalse(self.project.timer.isActive())
        self.assertIn("Autosave failed", self.view.statusBar().currentMessage())
        self.assertTrue(self.project.dirty)

    def test_failed_restore_rolls_back_and_declined_recovery_is_retained(self):
        self.view.lit_plot_button.click()
        manager = self.project.session.manager
        ids = manager.get_all_line_ids()
        state = self.project._snapshot()
        state["state"]["view"]["xscale"] = "invalid scale"
        self.project.repository.save(self.path, state)
        self.assertFalse(self.project.load_from(self.path))
        self.assertEqual(manager.get_all_line_ids(), ids)
        self.assertEqual(self.view.main_figure.ax.get_xscale(), "linear")
        self.project.repository.save(self.project.recovery_path, self.project._snapshot())
        self.project.dirty = False
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            self.project.offer_recovery()
        self.view.close()
        self.assertTrue(self.project.recovery_path.exists())

    def test_restored_axis_scales_survive_theme_changes_and_can_return_to_defaults(self):
        from app.config.config_enums import AxisScale, ThemeName
        from PyQt6.QtWidgets import QMenu

        canvas = self.view.main_figure
        canvas.ax.set_xscale("log")
        canvas.ax.set_xlim(400, 800)
        self.assertTrue(self.project.save_to(self.path))
        self.assertTrue(self.project.new_project())
        self.assertTrue(self.project.load_from(self.path))
        self.store.set_section("ui", self.store.current().ui.updated(theme=ThemeName.DARK))
        self.assertEqual(canvas.ax.get_xscale(), "log")
        self.assertEqual(canvas.ax.get_xlim(), (400, 800))
        menu = QMenu(self.view)
        self.panel.line_menu.figure_menu.populate(menu)
        submenu = next(action.menu() for action in menu.actions() if action.text() == "X axis scale")
        self.assertTrue(next(action for action in submenu.actions() if action.text() == "Log").isChecked())
        self.panel.line_menu.figure_menu.update(default_y_scale=AxisScale.LOG)
        self.assertEqual(canvas.ax.get_xscale(), "log")
        next(action for action in submenu.actions() if action.text() == "Linear").trigger()
        self.assertEqual(canvas.ax.get_xscale(), "linear")
        self.assertEqual(canvas.ax.get_yscale(), "log")

    def test_autosave_keeps_editing_focus_and_captures_uncommitted_input(self):
        self.view.show_section("experimental")
        self.view.collapse_icon.setChecked(True)
        self.app.processEvents()
        sim = self.exp.sims_list[0]
        edit = sim.findChild(QLineEdit, "min_concentration_ratio")
        edit.setFocus()
        QTest.keyClicks(edit, "24")
        self.assertTrue(edit.hasFocus())
        self.store.set_section("saving", self.store.current().saving.updated(autosave_enabled=True))
        self.project.autosave()
        self.assertTrue(edit.hasFocus())
        state = self.project.repository.load(self.project.recovery_path)["state"]
        self.assertEqual(state["simulations"][sim.widget_name]["parameters"][0]["min"], 24)

    def test_measure_mode_round_trip_and_legacy_toolbar_indices(self):
        self.figure.change_btn_fig(2)
        self.assertTrue(self.project.save_to(self.path))
        self.project.new_project()
        self.assertTrue(self.project.load_from(self.path))
        self.assertTrue(self.view.main_figure.manager_tools.is_active("measure"))
        self.assertTrue(self.view.figure_btns.item(2).isSelected())
        self.assertEqual(self.view.zoom_btns.currentRow(), -1)
        snapshot = self.project._snapshot()
        for old_index, expected in ((3, "pan"), (4, "measure")):
            snapshot["state"]["view"]["tool"] = old_index
            self.project.repository.save(self.path, snapshot)
            self.assertTrue(self.project.load_from(self.path))
            self.assertTrue(self.view.main_figure.manager_tools.is_active(expected))

    def test_provenance_survives_dataset_switch_and_project_round_trip(self):
        source = Path(self.directory.name) / "original.dat"
        source.write_text("400 1\n500 2\n600 1\n")
        self.upload(source)
        sim = self.exp.sims_list[0]
        sim._flag_mode = True
        sim.parameters[0].mean, sim.parameters[0].sigma, sim.parameters[0].num = 15, 1, 3
        sim.spline.name, sim.spline.num_pts = "cubic", 21
        original = sim.get_sim_lines()
        self.view.main_figure.add_line_bundle(original)
        sampled = sim._concentration_ratio.copy()
        sim.spline.name = "linear"
        source.write_text("450 10\n550 20\n650 10\n")
        self.upload(source)
        source.unlink()
        self.assertTrue(self.project.save_to(self.path))
        self.assertTrue(self.project.new_project())
        self.assertTrue(self.project.load_from(self.path))
        bundle = self.project.session.manager.get_all_bundles()[0]
        provenance = bundle.provenance
        np.testing.assert_array_equal(provenance["source"]["wavelengths"], [400, 500, 600])
        np.testing.assert_array_equal(provenance["source"]["absorbance"], [1, 2, 1])
        np.testing.assert_array_equal(provenance["sampling"]["concentration_ratio"]["values"], sampled)
        self.assertEqual(provenance["sampling"]["concentration_ratio"]["mode"], "normal")
        self.assertEqual(provenance["interpolation"], {"name": "cubic", "num_pts": 21})
        self.assertEqual(provenance["parameter_units"]["concentration_ratio"], "dimensionless")
        self.assertEqual(provenance["model_version"], 1)
        self.assertIn("numpy", provenance["runtime_versions"])
        draws = [model for model in bundle.model_lines if model.uncertainty is None]
        summaries = [model for model in bundle.model_lines if model.uncertainty is not None]
        self.assertEqual(len(draws), len(sampled))
        self.assertEqual(len(summaries), 1)
        for model, ratio in zip(draws, sampled, strict=True):
            self.assertEqual(model.spline.name, "cubic")
            x = model.line.get_xdata()
            interpolated = model.spline.get_spline([400, 500, 600], [1, 2, 1])(x)
            expected = interpolated * ratio
            np.testing.assert_allclose(model.line.get_ydata(), expected)
        summary = summaries[0]
        values = np.array([model.line.get_ydata() for model in draws])
        np.testing.assert_array_equal(summary.line.get_xdata(), draws[0].line.get_xdata())
        np.testing.assert_allclose(summary.line.get_ydata(), values.mean(axis=0))
        np.testing.assert_allclose(summary.uncertainty.standard_deviation, values.std(axis=0, ddof=1))
        self.assertEqual(summary.uncertainty.sample_count, len(sampled))
        self.assertEqual(summary.uncertainty.method, original.model_lines[-1].uncertainty.method)

    def test_material_provenance_remains_attached_to_earlier_curves(self):
        sim = self.lit.sims_list[0]
        original = sim.get_sim_lines()
        source = original.provenance["source"]
        material = self.lit.element_dropbox.currentData()
        indices = source["refractive_index"].copy()
        self.lit.element_dropbox.setCurrentIndex((self.lit.element_dropbox.currentIndex() + 1) % self.lit.element_dropbox.count())
        self.assertEqual(source["material"], material)
        np.testing.assert_array_equal(source["refractive_index"], indices)
        self.assertNotEqual(sim.get_sim_lines().provenance["source"]["material"], material)
        self.view.main_figure.add_line_bundle(original)
        self.assertTrue(self.project.save_to(self.path))
        self.assertTrue(self.project.new_project())
        self.assertTrue(self.project.load_from(self.path))
        restored = self.project.session.manager.get_all_bundles()[0].provenance["source"]
        self.assertEqual(restored["material"], material)
        np.testing.assert_array_equal(restored["refractive_index"], indices)

    def test_v1_project_migrates_gaussian_results_and_toolbar_state(self):
        analysis = self.extensions.controllers["gaussian"]
        x = np.linspace(-4, 4, 100)
        y = 2 * np.exp(-x*x / 2) + .3
        style = ModelLineStyle()
        bundle = ModelLineBundle(id_bundle="source", tag=SimulationTag.EXPERIMENTAL, model="source")
        bundle.add_model_line(ModelLine(id_line="source", parameters={}, linestyle=style,
                                       line=Line2D(x, y, **style.mpl_line_style())))
        self.view.main_figure.add_line_bundle(bundle)
        result = fit_gaussian(x, y, GaussianOptions(-4, 4))
        analysis.finish_fit([("source", "source", np.column_stack((x, y)), result)], [], False)
        record_id = analysis.current_record().id
        snapshot = self.project._snapshot()
        state = snapshot["state"]
        state.update(state.pop("extensions")["gaussian"])
        state["view"].update(section=2, tool=4)
        state["view"].pop("compact_sidebar")
        for bundle in state["bundles"]:
            bundle.pop("provenance")
            for line in bundle["lines"]:
                line.pop("extension_key")
                line.pop("segments")
        with patch.object(self.project.repository, "VERSION", 1):
            self.project.repository.save(self.path, snapshot)
        original_file = self.path.read_bytes()
        self.assertTrue(self.project.new_project())
        self.assertTrue(self.project.load_from(self.path), self.error_message.call_args)
        self.assertEqual(self.path.read_bytes(), original_file)
        self.assertEqual(analysis.current_record().id, record_id)
        np.testing.assert_array_equal(analysis.current_record().result.residuals, result.residuals)
        self.assertEqual(self.view.current_section(), "gaussian")
        self.assertTrue(self.view.main_figure.manager_tools.is_active("measure"))
        self.assertTrue(all(bundle.provenance is None for bundle in self.project.session.manager.get_all_bundles()))
        self.assertTrue(self.project.save_to(self.path))
        self.assertTrue(self.project.load_from(self.path))
        self.assertEqual(analysis.current_record().id, record_id)
