from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from matplotlib import rc_context
from matplotlib.lines import Line2D
from PyQt6.QtCore import QCoreApplication, QEvent
from PyQt6.QtWidgets import QApplication

from app.models.plot import ModelLine, ModelLineBundle, ModelLineStyle
from app.projects.curves import deserialize_bundles, serialize_bundles
from app.projects.repository import ProjectRepository
from app.uis.dialogs.save_figure_dialog import SaveFigureDialog
from app.uis.figure.main_figure import MainFigure
from app.utils.utils_const import SimulationTag


class AxisUnitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.canvas = MainFigure()
        self.manager = self.canvas.manager_lines

    def tearDown(self):
        self.canvas.close()
        self.canvas.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def add_line(self, name, unit):
        model = ModelLine(id_line=name, line=Line2D([1, 2, 3], [2, 4, 3]),
                          x_unit=unit, linestyle=ModelLineStyle())
        bundle = ModelLineBundle(id_bundle=name, model=name, tag=SimulationTag.EXPERIMENTAL)
        bundle.add_model_line(model)
        self.canvas.add_line_bundle(bundle)
        return model

    def label(self):
        return self.canvas.figure._unit_label.get_text()

    def test_visible_units_follow_hiding_deletion_and_original_points(self):
        self.assertEqual(self.label(), "nm")
        self.add_line("source", "nm")
        self.add_line("spectrum", "cycles/nm")
        self.assertEqual(self.label(), "Mixed x units: nm, cycles/nm")
        self.manager.hide_model_line("source")
        self.assertEqual(self.label(), "cycles/nm")
        self.manager.show_model_line("source")
        self.assertEqual(self.label(), "Mixed x units: nm, cycles/nm")
        self.manager.hide_line_bundle("spectrum")
        self.assertEqual(self.label(), "nm")
        self.manager.show_line_bundle("spectrum")
        self.manager.remove_line_bundle("source")
        self.assertEqual(self.label(), "cycles/nm")
        self.manager.set_original_points(([400, 500], [.1, .2]))
        self.assertEqual(self.label(), "Mixed x units: cycles/nm, nm")
        self.manager.set_original_points(None)
        self.assertEqual(self.label(), "cycles/nm")
        self.manager.remove_model_line("spectrum")
        self.assertEqual(self.label(), "nm")

    def test_replacing_and_updating_existing_curve_refreshes_units(self):
        self.add_line("source", "nm")
        self.add_line("source", "s")
        self.assertEqual(self.label(), "s")
        self.manager.update_model_line("source", [1, 2], [4, 5], x_unit="cycles/s")
        self.assertEqual(self.label(), "cycles/s")
        self.manager.update_model_line("source", [1, 2], [6, 7])
        self.assertEqual(self.manager.get_model_line("source").x_unit, "cycles/s")

    def test_project_round_trip_preserves_units_and_legacy_curves_default_to_nm(self):
        self.add_line("source", "s")
        self.add_line("spectrum", "cycles/s")
        self.manager.hide_model_line("source")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "units.goldcoin"
            repository = ProjectRepository()
            repository.save(path, {"bundles": serialize_bundles(self.manager.get_all_bundles())})
            saved = repository.load(path)
        bundles, lines = deserialize_bundles(saved["bundles"])
        self.assertEqual(lines["source"].x_unit, "s")
        self.assertEqual(lines["spectrum"].x_unit, "cycles/s")
        with self.manager.batch_updates():
            for identifier in self.manager.get_all_bundle_ids():
                self.manager.remove_line_bundle(identifier)
            for bundle in bundles:
                self.canvas.add_line_bundle(bundle, restoring=True)
        self.assertEqual(self.label(), "cycles/s")
        for bundle in saved["bundles"]:
            for line in bundle["lines"]:
                line.pop("x_unit")
        _, lines = deserialize_bundles(saved["bundles"])
        self.assertTrue(all(line.x_unit == "nm" for line in lines.values()))

    def test_legacy_fourier_metadata_preserves_frequency_units(self):
        model = self.add_line("spectrum", "cycles/nm")
        model.parameters = {"Frequency units": "cycles per source x unit"}
        records = serialize_bundles(self.manager.get_all_bundles())
        records[0]["lines"][0].pop("x_unit")
        _, lines = deserialize_bundles(records)
        self.assertEqual(lines["spectrum"].x_unit, "cycles per source x unit")

    def test_export_preserves_single_and_mixed_unit_annotations(self):
        self.add_line("spectrum", "cycles/nm")
        with TemporaryDirectory() as directory, rc_context({"svg.fonttype": "none"}):
            for name, expected in (("frequency", "cycles/nm"),
                                   ("mixed", "Mixed x units: cycles/nm, nm")):
                if name == "mixed":
                    self.add_line("source", "nm")
                with self.subTest(name=name):
                    dialog = SaveFigureDialog(self.canvas)
                    self.assertIn(expected, [text.get_text() for text in dialog.preview.ax.texts])
                    path = Path(directory) / f"{name}.svg"
                    with patch.object(dialog, "_choose_save_path", return_value=str(path)):
                        dialog.save_figure()
                    self.assertEqual(dialog.result(), dialog.DialogCode.Accepted, dialog.status_label.text())
                    text = " ".join(ElementTree.parse(path).getroot().itertext())
                    self.assertIn(expected, text)
                    dialog.deleteLater()

    def test_export_visibility_recalculates_units_without_changing_the_main_plot(self):
        source = self.add_line("source", "nm")
        self.add_line("spectrum", "cycles/nm")
        dialog = SaveFigureDialog(self.canvas)
        try:
            mixed = "Mixed x units: nm, cycles/nm"
            self.assertIn(mixed, [text.get_text() for text in dialog.preview.ax.texts])
            dialog.combo_line.setCurrentIndex(0)
            dialog.check_line_visible.setChecked(False)
            self.assertIn("cycles/nm", [text.get_text() for text in dialog.preview.ax.texts])
            self.assertNotIn(mixed, [text.get_text() for text in dialog.preview.ax.texts])
            self.assertEqual(self.label(), mixed)
            self.assertTrue(source.line.get_visible())
            dialog.check_line_visible.setChecked(True)
            self.assertIn(mixed, [text.get_text() for text in dialog.preview.ax.texts])
        finally:
            dialog.deleteLater()


if __name__ == "__main__":
    unittest.main()
