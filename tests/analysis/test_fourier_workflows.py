import os
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLCONFIGDIR", "/tmp/goldcoin-test-mpl")

import numpy as np
from matplotlib.lines import Line2D
from PyQt6.QtCore import QCoreApplication, QEvent
from PyQt6.QtWidgets import QApplication

from app.extensions.host import ExtensionHost
from app.models.plot import ModelLine, ModelLineBundle, ModelLineStyle
from app.projects.curves import serialize_bundles, deserialize_bundles
from app.projects.repository import ProjectRepository
from app.uis.main_gui import MainView
from app.utils.utils_const import SimulationTag
from goldcoin_fourier import extension


class FourierWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.view = MainView()
        with patch("app.extensions.host.load_extensions", return_value=[extension]):
            self.host = ExtensionHost(self.view, None)
        self.controller = self.host.controllers["fourier"]
        self.ui = self.controller.ui
        self.canvas = self.view.main_figure
        self.manager = self.canvas.manager_lines
        self.x = np.arange(64)*.25
        self.y = 3 + 2*np.cos(2*np.pi*8*np.arange(64)/64)
        self.add_source()
        self.controller.open_lines(["source"])

    def tearDown(self):
        self.host.shutdown()
        self.view.close()
        self.view.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        self.assertEqual(self.host.errors, [])

    def add_source(self):
        self.canvas.add_line_bundle(ModelLineBundle(
            id_bundle="source", model="Source", tag=SimulationTag.EXPERIMENTAL,
            model_lines=[ModelLine(id_line="source", line=Line2D(self.x, self.y),
                                  linestyle=ModelLineStyle())]))

    def create(self):
        self.assertTrue(self.ui.create.isEnabled())
        self.ui.create.click()
        return self.ui.history.currentData()

    def test_create_update_delete_preserves_source_and_viewport(self):
        self.canvas.ax.set(xlim=(1, 10), ylim=(-1, 8))
        line_id = self.create()
        model = self.manager.get_model_line(line_id)
        self.assertEqual(model.extension_key, "fourier")
        self.assertEqual(model.x_unit, "cycles/nm")
        self.assertEqual(self.canvas.figure._unit_label.get_text(), "Mixed x units: nm, cycles/nm")
        self.assertEqual(self.ui.source.findData(line_id), -1)
        self.assertEqual(self.canvas.ax.get_xlim(), (1, 10))
        self.assertEqual(self.canvas.ax.get_ylim(), (-1, 8))
        self.assertAlmostEqual(model.line.get_ydata()[8], 2)
        np.testing.assert_array_equal(self.manager.get_model_line("source").line.get_ydata(), self.y)
        self.manager.update_model_line("source", self.x, self.y*2)
        self.ui.update.click()
        self.assertIs(self.manager.get_model_line(line_id), model)
        self.assertAlmostEqual(model.line.get_ydata()[8], 4)
        self.ui.delete.click()
        self.assertIsNone(self.manager.get_model_line(line_id))
        self.assertEqual(self.controller.records, {})
        self.assertIsNotNone(self.manager.get_model_line("source"))
        self.assertEqual(self.canvas.figure._unit_label.get_text(), "nm")

    def test_units_follow_source_units_on_create_and_explicit_update(self):
        self.manager.update_model_line("source", self.x, self.y, x_unit="s")
        line_id = self.create()
        model = self.manager.get_model_line(line_id)
        self.assertEqual(model.x_unit, "cycles/s")
        self.manager.hide_model_line("source")
        self.assertEqual(self.canvas.figure._unit_label.get_text(), "cycles/s")
        self.manager.update_model_line("source", self.x, self.y, x_unit="ms")
        self.assertEqual(model.x_unit, "cycles/s")
        self.ui.update.click()
        self.assertEqual(model.x_unit, "cycles/ms")
        self.assertEqual(self.canvas.figure._unit_label.get_text(), "cycles/ms")

    def test_cut_source_disables_transform_without_overwriting_saved_result(self):
        line_id = self.create()
        before = self.manager.get_model_line(line_id).line.get_xydata().copy()
        self.manager.edit_line_segment("source", "remove", 2, 3)
        self.assertFalse(self.ui.create.isEnabled())
        self.assertFalse(self.ui.update.isEnabled())
        self.assertIn("finite", self.ui.status.text())
        np.testing.assert_array_equal(self.manager.get_model_line(line_id).line.get_xydata(), before)
        self.manager.undo_line_segment("source")
        self.assertTrue(self.ui.update.isEnabled())

    def test_source_replacement_then_removal_retains_saved_result(self):
        line_id = self.create()
        self.y *= 2
        self.add_source()
        self.assertEqual(self.ui.source.currentData(), "source")
        self.assertTrue(self.ui.update.isEnabled())
        self.ui.update.click()
        self.assertAlmostEqual(self.manager.get_model_line(line_id).line.get_ydata()[8], 4)
        self.manager.remove_line_bundle("source")
        self.assertFalse(self.ui.update.isEnabled())
        self.assertTrue(self.ui.delete.isEnabled())
        self.assertIn("retained", self.ui.status.text())
        self.assertIn(line_id, self.controller.records)

    def test_disk_round_trip_preserves_options_records_and_orphan_spectrum(self):
        self.ui.window.setCurrentIndex(self.ui.window.findData("hann"))
        self.ui.remove_mean.setChecked(True)
        line_id = self.create()
        self.manager.remove_line_bundle("source")
        expected = self.manager.get_model_line(line_id).line.get_xydata().copy()
        with TemporaryDirectory() as directory:
            path = Path(directory) / "fourier.goldcoin"
            repo = ProjectRepository()
            repo.save(path, {"bundles": serialize_bundles(self.manager.get_all_bundles()),
                             "extensions": self.host.capture_state()})
            saved = repo.load(path)
        bundles, lines = deserialize_bundles(saved["bundles"])
        prepared = self.host.prepare_state(saved["extensions"], lines)
        self.host.clear_session()
        for bundle_id in self.manager.get_all_bundle_ids():
            self.manager.remove_line_bundle(bundle_id)
        for bundle in bundles:
            self.canvas.add_line_bundle(bundle)
        self.host.restore_state(prepared)
        self.assertEqual(self.ui.history.currentData(), line_id)
        self.assertEqual(self.controller.options(), {"window": "hann", "remove_mean": True})
        np.testing.assert_array_equal(self.manager.get_model_line(line_id).line.get_xydata(), expected)
        self.assertEqual(self.manager.get_model_line(line_id).x_unit, "cycles/nm")
        self.assertEqual(self.canvas.figure._unit_label.get_text(), "cycles/nm")
        self.assertFalse(self.ui.update.isEnabled())
        self.assertTrue(self.ui.delete.isEnabled())

    def test_invalid_saved_record_is_rejected_without_mutating_current_state(self):
        line_id = self.create()
        original = self.controller.capture_state()
        invalid = deepcopy(original)
        invalid["records"][0]["line_id"] = "missing"
        with self.assertRaisesRegex(ValueError, "records"):
            self.controller.prepare_state(invalid, {line.id_line: line for line in self.manager.iter_lines()})
        self.assertEqual(self.controller.capture_state(), original)
        self.assertIsNotNone(self.manager.get_model_line(line_id))
