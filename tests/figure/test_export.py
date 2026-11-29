from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
from PyQt6.QtCore import QCoreApplication, QEvent
from PyQt6.QtWidgets import QApplication

from app.uis.dialogs.save_figure_dialog import SaveFigureDialog
from app.uis.figure.main_figure import MainFigure


class FigureExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_original_points_survive_preview_and_all_export_formats(self):
        canvas = MainFigure()
        points = np.array([[400., .1], [500., .3], [600., .2]])
        canvas.manager_lines.set_original_points(points.T)
        source = next(canvas.manager_lines.iter_lines(include_original=True)).line
        original_style = source.get_linestyle(), source.get_marker(), source.get_fillstyle()
        try:
            with TemporaryDirectory() as directory:
                for suffix, signature in (("png", b"\x89PNG"), ("pdf", b"%PDF"), ("svg", b"<?xml")):
                    with self.subTest(format=suffix):
                        dialog = SaveFigureDialog(canvas)
                        self.assertEqual(len(dialog.preview.data_lines), 1)
                        preview = dialog.preview.data_lines[0]
                        np.testing.assert_array_equal(preview.get_xydata(), points)
                        self.assertEqual((preview.get_linestyle(), preview.get_marker(), preview.get_fillstyle()), original_style)
                        path = Path(directory) / f"points.{suffix}"
                        with patch.object(dialog, "_choose_save_path", return_value=str(path)):
                            dialog.save_figure()
                        self.assertEqual(dialog.result(), dialog.DialogCode.Accepted, dialog.status_label.text())
                        self.assertTrue(path.read_bytes().startswith(signature))
                        self.assertGreater(path.stat().st_size, 1000)
                        dialog.deleteLater()
                canvas.manager_lines.set_original_points(None)
                dialog = SaveFigureDialog(canvas)
                self.assertEqual(dialog.preview.data_lines, [])
                dialog.deleteLater()
        finally:
            canvas.close()
            canvas.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
