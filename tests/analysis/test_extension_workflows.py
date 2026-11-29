import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLCONFIGDIR", "/tmp/goldcoin-test-mpl")

import numpy as np
from matplotlib.backend_bases import KeyEvent, MouseButton, MouseEvent
from matplotlib.lines import Line2D
from PyQt6.QtCore import QCoreApplication, QEvent, QThreadPool
from PyQt6.QtWidgets import QApplication

from app.config.repo import TomlConfigRepository
from app.config.store import ConfigStore
from app.controllers.controller_fig import ControllerFigure
from app.controllers.controller_panel import ControllerPanel
from app.extensions.host import ExtensionHost
from app.models.plot import ModelLine, ModelLineBundle, ModelLineStyle
from app.uis.main_gui import MainView
from app.utils.utils_const import SimulationTag


class ExtensionWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.directory = TemporaryDirectory()
        self.store = ConfigStore(TomlConfigRepository(Path(self.directory.name) / "config.toml"))
        self.store.bootstrap()
        self.view = MainView()
        self.host = ExtensionHost(self.view, self.store)
        self.figure = ControllerFigure(self.store, self.view)
        self.panel = ControllerPanel(self.view, self.store)
        self.canvas = self.view.main_figure
        self.manager = self.canvas.manager_lines
        self.baseline = self.host.controllers["baseline"]
        self.ui = self.baseline.ui
        self.view.show()
        self.host.open_panel("baseline")
        self.x = np.arange(11.)
        self.replace_source()
        self.baseline.open_lines(["source"])
        self.app.processEvents()

    def tearDown(self):
        self.host.shutdown()
        QThreadPool.globalInstance().waitForDone(5000)
        self.app.processEvents()
        self.assertEqual(self.host.errors, [])
        self.view.close()
        self.view.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        self.directory.cleanup()

    def replace_source(self, offset=2):
        self.y = offset + .5 * self.x
        self.y[4:7] += [1, 2, 1]
        bundle = ModelLineBundle(id_bundle="source", model="Source", tag=SimulationTag.EXPERIMENTAL)
        bundle.add_model_line(ModelLine(id_line="source", line=Line2D(self.x, self.y), linestyle=ModelLineStyle()))
        self.canvas.add_line_bundle(bundle)

    def regions(self):
        for lower, upper in ((0, 3), (7, 10)):
            self.ui.lower.setText(str(lower))
            self.ui.upper.setText(str(upper))
            self.ui.add_region.click()

    def create(self):
        self.regions()
        self.ui.create.click()
        return self.ui.history.currentData()

    def test_source_and_saved_correction_selection_highlight_the_plot(self):
        line_id = self.create()
        self.ui.source.setCurrentIndex(0)
        self.assertEqual(self.manager.get_selected_line_ids(), set())
        self.ui.source.setCurrentIndex(self.ui.source.findData("source"))
        self.assertEqual(self.manager.get_selected_line_ids(), {"source"})
        self.assertEqual(self.ui.history.currentIndex(), 0)
        self.ui.history.setCurrentIndex(self.ui.history.findData(line_id))
        self.assertEqual(self.manager.get_selected_line_ids(), {line_id})
        self.assertEqual(self.ui.source.currentData(), "source")
        self.assertEqual(self.view.current_section(), "baseline")

    def test_create_update_delete_preserves_source_identity_and_viewport(self):
        before = self.manager.get_model_line("source").line.get_xydata().copy()
        self.canvas.ax.set_xlim(2, 8)
        self.canvas.ax.set_ylim(1, 6)
        line_id = self.create()
        model = self.manager.get_model_line(line_id)
        np.testing.assert_allclose(model.line.get_ydata(), [0, 0, 0, 0, 1, 2, 1, 0, 0, 0, 0], atol=1e-12)
        np.testing.assert_array_equal(self.manager.get_model_line("source").line.get_xydata(), before)
        self.assertEqual(self.canvas.ax.get_xlim(), (2, 8))
        self.assertEqual(self.canvas.ax.get_ylim(), (1, 6))
        self.manager.update_model_line("source", self.x, self.y + 4)
        saved = model.line.get_ydata().copy()
        self.ui.update.click()
        self.assertIs(self.manager.get_model_line(line_id), model)
        np.testing.assert_allclose(model.line.get_ydata(), saved, atol=1e-12)
        self.ui.delete.click()
        self.assertEqual(self.baseline.records, {})
        self.assertIsNone(self.manager.get_model_line(line_id))

    def test_baseline_correction_preserves_source_units_on_create_and_update(self):
        self.manager.update_model_line("source", self.x, self.y, x_unit="cycles/nm")
        line_id = self.create()
        model = self.manager.get_model_line(line_id)
        self.assertEqual(model.x_unit, "cycles/nm")
        self.assertEqual(self.ui.axes.get_xlabel(), "x (cycles/nm)")
        self.manager.update_model_line("source", self.x, self.y, x_unit="cycles/s")
        self.assertEqual(model.x_unit, "cycles/nm")
        self.assertEqual(self.ui.axes.get_xlabel(), "x (cycles/s)")
        self.ui.update.click()
        self.assertEqual(model.x_unit, "cycles/s")

    def test_gaussian_fit_preserves_source_units_on_create_and_update(self):
        analysis = self.host.controllers["gaussian"]
        x = np.linspace(-4, 4, 101)
        y = .2 + 3 * np.exp(-.5 * ((x - .3) / .7) ** 2)
        self.manager.update_model_line("source", x, y, x_unit="cycles/nm")
        analysis.set_sources({"source"})
        analysis.set_region(-4, 4)
        with patch("goldcoin_gaussian.controller.QThreadPool.globalInstance"):
            analysis.start_fit()
            analysis.worker.run()
        record = analysis.current_record()
        self.assertIsNotNone(record, analysis.ui.gaussian_result.toPlainText())
        model = self.manager.get_model_line(record.line_id)
        self.assertEqual(model.x_unit, "cycles/nm")
        self.assertEqual(analysis.ui.residual_axes.get_xlabel(), "x (cycles/nm)")
        self.manager.update_model_line("source", x, y, x_unit="cycles/s")
        self.assertEqual(model.x_unit, "cycles/nm")
        self.assertEqual(analysis.ui.residual_axes.get_xlabel(), "x (cycles/nm)")
        with patch("goldcoin_gaussian.controller.QThreadPool.globalInstance"):
            analysis.start_fit(update=True)
            analysis.worker.run()
        self.assertEqual(model.x_unit, "cycles/s")
        self.assertEqual(analysis.ui.residual_axes.get_xlabel(), "x (cycles/s)")
        self.manager.remove_model_line("source")
        self.assertEqual(analysis.ui.residual_axes.get_xlabel(), "x (cycles/s)")

    def test_source_replacement_preserves_selection_settings_and_preview(self):
        line_id = self.create()
        self.manager.set_single_selected_line("source")
        self.canvas.ax.set_xlim(2, 8)
        self.replace_source(5)
        self.assertEqual(self.ui.source.currentData(), "source")
        self.assertEqual(self.manager.get_selected_line_ids(), {"source"})
        self.assertEqual(self.baseline.regions(), [(0, 3), (7, 10)])
        self.assertTrue(self.ui.update.isEnabled())
        self.assertEqual(self.canvas.ax.get_xlim(), (2, 8))
        self.ui.update.click()
        self.assertAlmostEqual(self.manager.get_model_line(line_id).parameters["Offset"], 7.5)
        self.manager.remove_line_bundle("source")
        self.assertFalse(self.ui.create.isEnabled())
        self.assertFalse(self.ui.update.isEnabled())
        self.assertIn("retained", self.ui.status.text())
        self.assertIn(line_id, self.baseline.records)

    def test_empty_invalid_and_region_selection_states(self):
        self.assertFalse(self.ui.create.isEnabled())
        self.assertFalse(self.ui.remove_region.isEnabled())
        self.ui.lower.setText("nan")
        self.ui.upper.setText("3")
        self.ui.add_region.click()
        self.assertEqual(self.baseline.regions(), [])
        self.assertIn("finite", self.ui.status.text())
        self.regions()
        self.assertFalse(self.ui.remove_region.isEnabled())
        self.ui.regions.setCurrentRow(0)
        self.assertTrue(self.ui.remove_region.isEnabled())
        self.ui.remove_region.click()
        self.assertEqual(self.baseline.regions(), [(7, 10)])
        self.ui.clear_regions.click()
        self.assertFalse(self.ui.create.isEnabled())
        self.manager.clear_selected_lines()
        self.ui.use_selection.click()
        self.assertIn("Select one", self.ui.status.text())

    def test_range_drag_escape_switch_and_shutdown_cleanup(self):
        self.ui.choose_region.click()
        self.canvas.draw()
        for name, point in (("button_press_event", (1, 3)), ("motion_notify_event", (3, 3)),
                            ("button_release_event", (3, 3))):
            x, y = self.canvas.ax.transData.transform(point)
            self.canvas.callbacks.process(name, MouseEvent(name, self.canvas, x, y, button=MouseButton.LEFT))
        self.app.processEvents()
        self.assertEqual(len(self.baseline.regions()), 1)
        self.assertFalse(self.ui.choose_region.isChecked())
        for key, button in (("baseline", self.ui.choose_region),
                            ("gaussian", self.host.controllers["gaussian"].ui.gaussian_button)):
            self.host.open_panel(key)
            for _ in range(3):
                button.click()
                self.assertTrue(button.isChecked())
                self.canvas.callbacks.process("key_press_event", KeyEvent("key_press_event", self.canvas, "escape"))
                self.assertFalse(button.isChecked())
            button.click()
            self.view.show_section("lines")
            self.assertFalse(button.isChecked())
            tool = self.host.controllers[key].tool
            self.assertIsNone(tool.span_selector)
            self.assertFalse(self.canvas.manager_tools.is_connected(tool.name_tool))
        self.host.shutdown()
        self.ui.add_region.click()
        self.assertEqual(len(self.baseline.regions()), 1)

    def test_saved_state_restores_regions_and_results(self):
        line_id = self.create()
        saved = self.host.capture_state()
        prepared = self.host.prepare_state(saved, {m.id_line: m for m in self.manager.iter_lines()})
        self.host.clear_session()
        self.host.restore_state(prepared)
        self.assertEqual(self.ui.history.currentData(), line_id)
        self.assertEqual(self.baseline.regions(), [(0, 3), (7, 10)])
        self.assertTrue(self.ui.update.isEnabled())
