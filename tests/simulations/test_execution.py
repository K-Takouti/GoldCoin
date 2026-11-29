from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, get_ident
import unittest
from unittest.mock import patch

import numpy as np
from PyQt6.QtCore import QCoreApplication, QEvent, QTimer
from PyQt6.QtWidgets import QApplication, QMessageBox

from app.config.paths import AppPaths
from app.controllers.main_controller import MainController
from app.simulations.execution import CalculationRunner
from app.simulations.lit.optics import sphere_efficiencies


class ExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.directory = TemporaryDirectory()
        root = Path(self.directory.name)
        self.controller = MainController(self.app, AppPaths(root / "config.toml", root / "data", root / "cache"))
        self.manager = self.controller.sim_manager
        self.canvas = self.controller.view.main_figure

    def tearDown(self):
        self.controller.controller_project.dirty = False
        self.controller.view.close()
        self.controller.view.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        self.directory.cleanup()

    def test_numerical_work_uses_worker_thread_while_ui_timer_runs(self):
        release = Event()
        ticks = []
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: (ticks.append(True), release.set()))
        timer.start(30)
        gui_thread = get_ident()

        def calculate():
            self.assertTrue(release.wait(2))
            return get_ident()

        with CalculationRunner(self.controller.view, 1) as runner:
            self.assertNotEqual(runner.execute(calculate), gui_thread)
        self.assertEqual(ticks, [True])

    def test_worker_exception_is_returned_to_the_caller(self):
        with CalculationRunner(self.controller.view, 1) as runner:
            with self.assertRaisesRegex(ValueError, "invalid optical data"):
                runner.execute(lambda: (_ for _ in ()).throw(ValueError("invalid optical data")))

    def test_cancel_discards_partial_batch_and_allows_next_plot(self):
        simulations = self.controller.controller_lit.sims_list
        mie = next(sim for sim in simulations if sim.widget_name == "mie_modell")
        mie.spline.num_pts = 100000
        heartbeat = []
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: (heartbeat.append(self.manager.busy), self.manager.cancel()))
        timer.start(30)
        self.manager.plot_simulations(simulations, self.canvas)
        self.assertEqual(heartbeat, [True])
        self.assertFalse(self.manager.busy)
        self.assertEqual(self.canvas.manager_lines.get_all_bundles(), [])
        mie.spline.num_pts = 20
        self.manager.plot_simulations([mie], self.canvas)
        self.assertEqual(len(self.canvas.manager_lines.get_all_bundles()), 1)

    def test_closing_window_cancels_work_and_finishes_shutdown(self):
        self.controller.show()
        self.app.processEvents()
        self.controller.controller_project.dirty = False
        mie = next(sim for sim in self.controller.controller_lit.sims_list if sim.widget_name == "mie_modell")
        mie.spline.num_pts = 100000
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(self.controller.view.close)
        timer.start(30)
        with patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Discard):
            self.manager.plot_simulations([mie], self.canvas)
            self.app.processEvents()
        self.assertFalse(self.manager.busy)
        self.assertFalse(self.controller.view.isVisible())
        self.assertEqual(self.canvas.manager_lines.get_all_bundles(), [])

    def test_project_switch_is_blocked_during_calculation(self):
        mie = next(sim for sim in self.controller.controller_lit.sims_list if sim.widget_name == "mie_modell")
        mie.spline.num_pts = 100000
        replaced = []
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: (replaced.append(self.controller.controller_project.new_project()), self.manager.cancel()))
        timer.start(30)
        with patch.object(QMessageBox, "information"):
            self.manager.plot_simulations([mie], self.canvas)
        self.assertEqual(replaced, [False])


class CancellableOpticsTests(unittest.TestCase):
    def test_chunked_mie_matches_normal_calculation(self):
        wavelength = np.linspace(400, 800, 2057)
        normal = sphere_efficiencies(wavelength, 30, 1.8 + .2j, 1.33)
        chunked = sphere_efficiencies(wavelength, 30, 1.8 + .2j, 1.33, cancelled=lambda: False)
        np.testing.assert_array_equal(chunked, normal)

    def test_cancellation_is_checked_between_chunks(self):
        calls = []

        def cancelled():
            calls.append(True)
            return len(calls) == 2

        with self.assertRaises(InterruptedError):
            sphere_efficiencies(np.linspace(400, 800, 2057), 30, 1.8 + .2j, cancelled=cancelled)
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
