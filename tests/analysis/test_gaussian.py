import os
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLCONFIGDIR", "/tmp/goldcoin-test-mpl")

import numpy as np
from matplotlib.backend_bases import MouseButton, MouseEvent, KeyEvent
from matplotlib.lines import Line2D
from PyQt6.QtCore import QCoreApplication, QEvent, Qt, QThreadPool
from PyQt6.QtWidgets import QApplication

from goldcoin_gaussian.numerics import GaussianOptions, FitCancelled, PARAMETERS, evaluate_gaussian, fit_gaussian
from app.config.repo import TomlConfigRepository
from app.config.store import ConfigStore
from app.controllers.controller_fig import ControllerFigure
from app.controllers.controller_panel import ControllerPanel
from app.models.plot import ModelLine, ModelLineBundle, ModelLineStyle
from app.uis.main_gui import MainView
from app.extensions.host import ExtensionHost
from app.utils.utils_const import SimulationTag


def data(amplitude=3., center=0.3, sigma=0.7, baseline=0.2, slope=0.):
    x = np.linspace(-4, 4, 401)
    values = dict(zip(PARAMETERS, (amplitude, center, sigma, baseline, slope)))
    return x, evaluate_gaussian(x, values, 0), values


class GaussianNumericsTests(unittest.TestCase):
    def test_peak_dip_baselines_and_fixed_parameters(self):
        for sign in (1, -1):
            for baseline_mode in ("none", "constant", "linear"):
                with self.subTest(sign=sign, baseline=baseline_mode):
                    x, y, values = data(amplitude=sign * 3, baseline=0 if baseline_mode == "none" else .2,
                                        slope=.06 if baseline_mode == "linear" else 0)
                    options = GaussianOptions(-4, 4, baseline_mode, "peak" if sign > 0 else "dip",
                                              fixed={"center": .3})
                    result = fit_gaussian(x, y, options)
                    for name in PARAMETERS:
                        self.assertAlmostEqual(result.values[name], values[name], places=7)
                    self.assertEqual(result.errors["center"], 0)
                    self.assertGreater(result.r_squared, .999999)
                    self.assertLess(result.rmse, 1e-8)

    def test_small_and_large_units(self):
        x, y, _ = data()
        for xs, ys in ((1e-9, 1e-12), (1e8, 1e9)):
            result = fit_gaussian(x * xs, y * ys, GaussianOptions(-4 * xs, 4 * xs))
            self.assertAlmostEqual(result.values["center"] / xs, .3, places=6)
            self.assertAlmostEqual(result.values["sigma"] / xs, .7, places=6)
            self.assertAlmostEqual(result.values["amplitude"] / ys, 3, places=6)

    def test_uncertainties_and_derived_area(self):
        x, y, _ = data()
        y += np.random.default_rng(123).normal(0, .03, x.size)
        result = fit_gaussian(x, y, GaussianOptions(-4, 4))
        self.assertGreater(result.errors["center"], 0)
        self.assertGreater(result.errors["area"], 0)
        self.assertAlmostEqual(result.values["area"], 3 * .7 * np.sqrt(2 * np.pi), delta=.05)
        self.assertEqual(result.dof, 397)
        self.assertAlmostEqual(result.rmse, .03, delta=.005)

    def test_large_baseline_does_not_dominate_optimizer_scaling(self):
        x, y, _ = data(baseline=1e9)
        result = fit_gaussian(x, y, GaussianOptions(-4, 4))
        self.assertAlmostEqual(result.values["center"], .3, places=6)
        self.assertAlmostEqual(result.values["sigma"], .7, places=6)

    def test_mask_sort_and_no_arbitrary_width_cap(self):
        x, y, _ = data(sigma=3)
        x, y = np.append(x[::-1], np.nan), np.append(y[::-1], np.nan)
        options = GaussianOptions(-1, 1, fixed={"baseline": .2})
        result = fit_gaussian(x, y, options)
        self.assertAlmostEqual(result.values["sigma"], 3, places=5)
        self.assertTrue(result.warnings)
        self.assertTrue(np.all(np.diff(result.x) > 0))

    def test_invalid_inputs_and_cancellation(self):
        x, y, _ = data()
        for options in (GaussianOptions(2, 1), GaussianOptions(-4, 4, fixed={"sigma": 0}),
                        GaussianOptions(-4, 4, initial={"amplitude": -1}),
                        GaussianOptions(-4, 4, fixed={"center": 10})):
            with self.assertRaises(ValueError):
                fit_gaussian(x, y, options)
        with self.assertRaises(ValueError):
            fit_gaussian(x[:3], y[:3], GaussianOptions(-4, 4))
        with self.assertRaises(ValueError):
            fit_gaussian(x, np.ones_like(x), GaussianOptions(-4, 4))
        with self.assertRaises(FitCancelled):
            fit_gaussian(x, y, GaussianOptions(-4, 4), lambda: True)

    def test_all_parameters_fixed(self):
        x, y, values = data()
        result = fit_gaussian(x, y, GaussianOptions(-4, 4, fixed=values))
        self.assertEqual(result.dof, x.size)
        self.assertLess(result.rmse, 1e-12)


class GaussianWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.directory = TemporaryDirectory()
        self.store = ConfigStore(TomlConfigRepository(Path(self.directory.name) / "config.toml"))
        self.store.bootstrap()
        self.view = MainView()
        self.extensions = ExtensionHost(self.view, self.store)
        self.figure_controller = ControllerFigure(self.store, self.view)
        self.panel_controller = ControllerPanel(self.view, self.store)
        self.analysis = self.extensions.controllers["gaussian"]
        self.ui = self.view.extension_views["gaussian"]
        self.canvas = self.view.main_figure
        self.manager = self.canvas.manager_lines
        self.panel = self.view.panel_section
        self.view.show()
        self.add_source("a")
        self.add_source("b", center=1)
        self.analysis.set_sources({"a"})
        self.analysis.set_region(-4, 4)
        self.flush()

    def tearDown(self):
        self.analysis.cancel()
        QThreadPool.globalInstance().waitForDone(5000)
        self.flush()
        self.extensions.shutdown()
        self.view.close()
        self.view.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        self.directory.cleanup()

    def flush(self):
        self.app.processEvents()

    def add_source(self, name, **kwargs):
        x, y, _ = data(**kwargs)
        style = ModelLineStyle(color="tab:blue")
        bundle = ModelLineBundle(id_bundle=name, tag=SimulationTag.EXPERIMENTAL, model=name)
        bundle.add_model_line(ModelLine(id_line=name, line=Line2D(x, y, **style.mpl_line_style()),
                                       linestyle=style, parameters={"source": name}))
        self.canvas.add_line_bundle(bundle)

    def wait_fit(self):
        deadline = time.monotonic() + 10
        while self.analysis.worker is not None and time.monotonic() < deadline:
            self.flush()
            time.sleep(.005)
        self.assertIsNone(self.analysis.worker)
        self.flush()

    def fit(self):
        self.ui.fit_button.click()
        self.wait_fit()
        self.assertTrue(self.analysis.records, self.ui.gaussian_result.toPlainText())
        return self.analysis.current_record()

    def test_create_render_results_and_plot_card_selection(self):
        limits = self.canvas.ax.get_xlim(), self.canvas.ax.get_ylim()
        record = self.fit()
        model = self.manager.get_model_line(record.line_id)
        self.assertEqual(model.source_line_id, "a")
        self.assertEqual(model.fit_id, record.id)
        self.assertEqual(model.linestyle.linestyle, "--")
        self.assertEqual(limits, (self.canvas.ax.get_xlim(), self.canvas.ax.get_ylim()))
        self.assertEqual(self.manager.get_selected_line_ids(), {record.line_id})
        self.assertEqual(self.ui.result_table.item(1, 1).text(), "0.3")
        self.assertIn("RMSE", self.ui.statistics.text())
        self.panel.open_line(record.line_id)
        self.assertTrue(self.panel.widgets_line_by_id[record.line_id].property("selected"))
        self.manager.set_single_selected_line("a")
        self.panel.toggle_line_widget(record.line_id)
        self.assertEqual(self.analysis.current_record().id, record.id)
        self.assertIn(record.line_id, self.manager.get_selected_line_ids())
        self.canvas.line_activated.emit(record.line_id)
        self.assertIs(self.view.menu_stacked.currentWidget(), self.ui)

    def test_update_preserves_identity_and_refreshes_line_card(self):
        record = self.fit()
        model = self.manager.get_model_line(record.line_id)
        artist = model.line
        self.panel.open_line(record.line_id)
        self.ui.edit_button.click()
        self.ui.parameters.item(1, 1).setText("0.4")
        self.ui.parameters.item(1, 2).setCheckState(Qt.CheckState.Checked)
        self.ui.update_setup_button.click()
        self.wait_fit()
        self.assertEqual(len(self.analysis.records), 1)
        self.assertIs(self.manager.get_model_line(record.line_id).line, artist)
        self.assertEqual(model.parameters["Center"], .4)
        self.assertEqual(self.panel.widgets_line_by_id[record.line_id].parameters["Center"], .4)
        self.assertEqual(self.ui.result_table.item(1, 2).text(), "fixed")
        self.assertEqual(self.manager.get_selected_line_ids(), {record.line_id})
        self.ui.fit_button.click()
        self.wait_fit()
        self.assertEqual(len(self.analysis.records), 2)
        self.analysis.focus_record(record.id)
        self.assertEqual(self.ui.parameters.item(1, 1).text(), "0.4")

    def test_batch_partial_failure_and_source_exclusion(self):
        x = np.linspace(-4, 4, 401)
        self.manager.update_model_line("b", x, np.ones_like(x))
        self.analysis.set_sources({"a", "b"})
        self.fit()
        self.assertEqual(len(self.analysis.records), 1)
        self.assertIn("constant data", self.ui.gaussian_result.toPlainText())
        self.assertEqual(self.ui.sources.count(), 2)
        x, y, _ = data(center=1)
        self.manager.update_model_line("b", x, y)
        self.analysis.set_sources({"a", "b"})
        self.fit()
        self.assertEqual(len(self.analysis.records), 3)

    def test_visibility_delete_and_source_removed_retains_result(self):
        record = self.fit()
        self.ui.show_curve.setChecked(False)
        self.assertFalse(self.manager.get_model_line(record.line_id).line.get_visible())
        self.manager.show_model_line(record.line_id)
        self.assertTrue(self.ui.show_curve.isChecked())
        self.manager.remove_line_bundle("a")
        self.assertIn(record.id, self.analysis.records)
        self.assertIn("Source removed", self.ui.result_context.text())
        self.assertFalse(self.ui.update_button.isEnabled())
        self.canvas.line_actions.execute("delete", [record.line_id])
        self.assertEqual(self.analysis.records, {})
        self.assertEqual(self.ui.history.count(), 0)
        self.assertFalse(self.ui.remove_button.isEnabled())

    def test_stale_source_update_and_refit(self):
        record = self.fit()
        x, y, _ = data(center=.8)
        self.manager.update_model_line("a", x, y)
        self.assertIn("Source changed", self.ui.result_context.text())
        self.ui.update_button.click()
        self.wait_fit()
        self.assertAlmostEqual(record.result.values["center"], .8, places=5)
        self.assertNotIn("Source changed", self.ui.result_context.text())

    def test_cancel_and_delete_during_fit_does_not_resurrect(self):
        record = self.fit()
        original = record.result
        with patch("goldcoin_gaussian.controller.QThreadPool.globalInstance") as pool:
            self.ui.update_button.click()
            worker = self.analysis.worker
            self.ui.cancel_button.click()
            worker.run()
            self.flush()
        self.assertIs(record.result, original)
        self.assertIsNone(self.analysis.worker)
        self.assertIn("cancelled", self.ui.gaussian_result.toPlainText())
        with patch("goldcoin_gaussian.controller.QThreadPool.globalInstance"):
            self.ui.update_button.click()
            worker = self.analysis.worker
            self.canvas.line_actions.execute("delete", [record.line_id])
            worker.run()
            self.flush()
        self.assertEqual(self.analysis.records, {})
        self.assertIsNone(self.manager.get_model_line(record.line_id))

    def test_source_changed_during_fit_discards_snapshot(self):
        with patch("goldcoin_gaussian.controller.QThreadPool.globalInstance"):
            self.ui.fit_button.click()
            worker = self.analysis.worker
            x, y, _ = data(center=.9)
            self.manager.update_model_line("a", x, y)
            worker.run()
            self.flush()
        self.assertEqual(self.analysis.records, {})
        self.assertIn("discarded", self.ui.gaussian_result.toPlainText())

    def test_region_is_separate_from_fit_and_escape_restores_tools(self):
        self.ui.gaussian_button.click()
        self.canvas.draw()
        for name, point in (("button_press_event", (-2, 1)), ("motion_notify_event", (2, 1)),
                            ("button_release_event", (2, 1))):
            x, y = self.canvas.ax.transData.transform(point)
            event = MouseEvent(name, self.canvas, x, y, button=MouseButton.LEFT)
            self.canvas.callbacks.process(name, event)
        self.flush()
        self.assertEqual(self.analysis.records, {})
        self.assertAlmostEqual(float(self.ui.xmin.text()), -2, places=2)
        self.assertAlmostEqual(float(self.ui.xmax.text()), 2, places=2)
        self.assertFalse(self.ui.gaussian_button.isChecked())
        self.assertTrue(self.canvas.manager_tools.is_active("pan"))
        self.ui.gaussian_button.click()
        self.canvas.callbacks.process("key_press_event", KeyEvent("key_press_event", self.canvas, "escape"))
        self.assertFalse(self.ui.gaussian_button.isChecked())

    def test_shared_action_opens_sources_and_existing_fit(self):
        self.canvas.line_actions.execute("gaussian.analyse", ["a", "b"])
        self.assertEqual(set(self.analysis.source_ids()), {"a", "b"})
        self.assertIs(self.view.menu_stacked.currentWidget(), self.ui)
        record = self.fit()
        self.canvas.line_actions.execute("gaussian.analyse", [record.line_id])
        self.assertEqual(self.analysis.current_record().id, record.id)
        self.assertEqual(self.ui.tabs.currentIndex(), 1)

    def test_selection_notification_preserves_pending_edits(self):
        record = self.fit()
        self.ui.edit_button.click()
        self.ui.xmin.setText("-2")
        self.manager.select_model_line("b")
        self.assertEqual(self.ui.xmin.text(), "-2")
        self.assertEqual(self.ui.tabs.currentIndex(), 0)
        self.assertIs(self.analysis.current_record(), record)

    def test_replaced_source_refreshes_staleness_and_refit_controls(self):
        record = self.fit()
        self.add_source("a", center=.9)
        self.assertIn("Source changed", self.ui.result_context.text())
        self.assertTrue(self.ui.update_button.isEnabled())
        self.ui.update_button.click()
        self.wait_fit()
        self.assertAlmostEqual(record.result.values["center"], .9, places=5)
        self.manager.remove_line_bundle("a")
        self.add_source("a")
        self.assertTrue(self.ui.update_button.isEnabled())
        self.assertNotIn("Source removed", self.ui.result_context.text())

    def test_restore_records_is_idempotent_and_delete_clears_visibility(self):
        record = self.fit()
        self.analysis.restore_records([record], 1, record.id)
        self.assertEqual(self.ui.history.count(), 1)
        self.ui.remove_button.click()
        self.assertFalse(self.ui.show_curve.isChecked())
        self.assertFalse(self.ui.show_curve.isEnabled())

    def test_baseline_output_updates_propagate_to_gaussian_results(self):
        baseline = self.extensions.controllers["baseline"]
        baseline.open_lines(["a"])
        baseline.add_region(-4, -3)
        baseline.add_region(3, 4)
        baseline.ui.create.click()
        corrected_id = baseline.ui.history.currentData()
        self.analysis.open_lines([corrected_id])
        record = self.fit()
        self.assertAlmostEqual(record.result.values["center"], .3, places=3)
        x, y, _ = data(center=.8)
        self.manager.update_model_line("a", x, y)
        baseline.ui.update.click()
        self.assertIn("Source changed", self.ui.result_context.text())
        self.ui.update_button.click()
        self.wait_fit()
        self.assertAlmostEqual(record.result.values["center"], .8, places=2)

    def test_clear_session_cancels_pending_fit_without_recreating_results(self):
        with patch("goldcoin_gaussian.controller.QThreadPool.globalInstance"):
            self.ui.fit_button.click()
            worker = self.analysis.worker
            self.analysis.clear_session()
            worker.run()
            self.flush()
        self.assertEqual(self.analysis.records, {})
        self.assertEqual(self.ui.history.count(), 0)
        self.assertFalse(self.analysis.busy)


if __name__ == "__main__":
    unittest.main()
