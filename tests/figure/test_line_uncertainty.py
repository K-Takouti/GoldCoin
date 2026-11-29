import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLCONFIGDIR", "/tmp/goldcoin-mpl-tests")

import unittest
from dataclasses import replace
from itertools import product

import numpy as np
from matplotlib.backend_bases import MouseEvent
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.lines import Line2D
from PyQt6.QtWidgets import QApplication

from app.models.plot import ModelLine, ModelLineBundle, ModelLineStyle, ModelErrorBarStyle
from app.models.uncertainty import ensemble_spread
from app.projects.curves import serialize_bundles, deserialize_bundles
from app.utils.utils_const import SimulationTag
from app.utils.utils_figure.figure_custom import FigureCustom
from app.utils.utils_figure.manager_figure import ManagerFigure
from app.utils.utils_figure.manager_lines import ManagerLines


class LineTests(unittest.TestCase):
    def setUp(self):
        self.fig = FigureCustom()
        self.canvas = FigureCanvasAgg(self.fig)
        self.manager = ManagerLines(ManagerFigure(self.fig))
        x = np.arange(2000.)
        y, uncertainty = ensemble_spread([x * 0, x * 0 + 2, x * 0 + 4])
        self.model = ModelLine(id_line="original", line=Line2D(x, y), parameters={},
                               linestyle=ModelLineStyle(show_errors=True),
                               errorstyle=ModelErrorBarStyle(), uncertainty=uncertainty)
        self.bundle = ModelLineBundle(id_bundle="bundle", tag=SimulationTag.EXPERIMENTAL,
                                      model_lines=[self.model])
        self.manager.add_line_bundle(self.bundle)
        self.fig.ax.set(xlim=(200, 1800), ylim=(-2, 6))
        self.canvas.draw()

    def event(self, x, y=2, button=1):
        px, py = self.fig.ax.transData.transform((x, y))
        return MouseEvent("button_press_event", self.canvas, px, py, button=button)

    def test_sd(self):
        mean, spread = ensemble_spread([[1, 3], [3, 7], [5, 11]])
        np.testing.assert_allclose(mean, [3, 7])
        np.testing.assert_allclose(spread.standard_deviation, [2, 4])
        self.assertEqual(spread.sample_count, 3)
        with self.assertRaises(ValueError):
            ensemble_spread([[1, 2]])

    def test_cuts_selection_and_restore(self):
        self.manager.set_single_selected_line("original")
        for lower, upper in ((700, 900), (1100, 1300)):
            self.manager.set_hovered_line("original")
            self.assertTrue(self.manager.edit_line_segment("original", "remove", lower, upper))
            self.assertIsNone(self.manager.get_hovered_line_id())
            for button in (1, 3):
                self.assertIsNone(self.manager.find_line_at(self.event((lower + upper) / 2, button=button)))
                self.assertIs(self.manager.find_line_at(self.event(500, button=button)), self.model)
            self.canvas.draw()
            self.assertIs(self.manager.find_line_at(self.event(1500)), self.model)
        self.assertEqual(self.manager.get_selected_line_ids(), {"original"})
        self.manager.undo_line_segment("original")
        self.assertIs(self.manager.find_line_at(self.event(1200)), self.model)
        self.assertIsNone(self.manager.find_line_at(self.event(800)))
        self.manager.restore_line_segments("original")
        self.assertIs(self.manager.find_line_at(self.event(800)), self.model)
        self.assertEqual(self.model.line.get_gid(), "original")

    def test_gap_rectangle_and_stale_zoom_path(self):
        from matplotlib.transforms import Bbox
        from app.utils.utils_figure.tools_mpl.select_lines import intersects_visible_path
        self.manager.edit_line_segment("original", "remove", 700, 900)
        self.canvas.draw()
        corners = self.fig.ax.transData.transform([[780, 1.9], [820, 2.1]])
        bounds = Bbox.from_extents(*corners[0], *corners[1])
        path = self.model.line.get_transform().transform_path(self.model.line.get_path())
        self.assertFalse(intersects_visible_path(path, bounds))
        self.fig.ax.set_xlim(900, 1800)
        self.canvas.draw()
        self.fig.ax.set_xlim(200, 1800)
        self.assertIs(self.manager.find_line_at(self.event(400)), self.model)

    def test_alignment_roundtrip_and_updates(self):
        self.model.uncertainty.standard_deviation = np.arange(2000) / 1000 + 1
        self.manager.edit_line_segment("original", "remove", 700, 900)
        bars = self.model.errorbars.lines[2][0].get_segments()
        self.assertEqual(len(bars[800]), 0)
        np.testing.assert_allclose(bars[500], [[500, .5], [500, 3.5]])
        bundles, models = deserialize_bundles(serialize_bundles([self.bundle]))
        restored = models["original"]
        self.manager.add_line_bundle(bundles[0])
        self.manager.restore_line_segments("original")
        np.testing.assert_allclose(restored.errorbars.lines[2][0].get_segments()[800], [[800, .2], [800, 3.8]])
        self.manager.update_model_line("original", [1, 2], [3, 4])
        self.assertIsNone(restored.uncertainty)
        self.assertFalse(restored.errorbars.lines[2][0].get_visible())

    def test_independent_appearance(self):
        for line, markers, errors in product((False, True), repeat=3):
            style = replace(self.model.linestyle, show_line=line, show_markers=markers,
                            show_errors=errors, color="#ff0000")
            self.manager.set_bundle_style("bundle", style, self.model.errorstyle)
            self.manager.select_model_line("original")
            self.manager.deselect_model_line("original")
            self.assertEqual(self.model.line.get_linestyle() != "None", line)
            self.assertEqual(self.model.line.get_marker() != "None", markers)
            self.assertEqual(self.model.errorbars.lines[2][0].get_visible(), errors)
            self.assertEqual(self.model.errorstyle.ecolor, "#ff0000")
            if not any((line, markers, errors)):
                self.assertIsNone(self.manager.find_line_at(self.event(500)))
        np.testing.assert_allclose(self.model.errorbars.lines[2][0].get_colors()[0], [1, 0, 0, 1])
        self.manager.hide_model_line("original")
        self.assertFalse(self.model.errorbars.lines[2][0].get_visible())
        self.manager.show_model_line("original")
        self.assertTrue(self.model.errorbars.lines[2][0].get_visible())
        self.manager.remove_model_line("original")
        self.assertEqual(len(self.fig.ax.collections), 0)


class SimulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_gaussian_and_deterministic(self):
        from app.simulations.exp.beer_lambert.model import BeerLambertSimulation
        sim = BeerLambertSimulation()
        sim.wave_lengths = np.array([400., 500., 600.])
        sim.absorbance = np.array([1., 2., 1.])
        self.assertTrue(all(m.uncertainty is None for m in sim.get_sim_lines().model_lines))
        sim._flag_mode = True
        sim._set_parameters = lambda: None
        sim._concentration_ratio = np.array([1., 2., 3.])
        sim._path_ratio = np.array([1., 2.])
        models = sim.get_sim_lines().model_lines
        summaries = [m for m in models if m.uncertainty is not None]
        self.assertEqual(len(summaries), 2)
        for summary, scale in zip(summaries, (1, 2)):
            np.testing.assert_allclose(summary.line.get_ydata()[0], 2 * scale)
            np.testing.assert_allclose(summary.uncertainty.standard_deviation[0], scale)
        sim.close()

    def test_cut_tool_and_context_callbacks(self):
        from app.utils.utils_figure.figure_widget import AppFigureCanvas
        canvas = AppFigureCanvas(FigureCustom())
        canvas.resize(900, 600)
        model = ModelLine(id_line="line", line=Line2D(np.arange(100), np.ones(100)),
                          parameters={}, linestyle=ModelLineStyle(), errorstyle=ModelErrorBarStyle())
        canvas.add_line_bundle(ModelLineBundle(id_bundle="bundle", model_lines=[model]))
        canvas.manager_lines.set_single_selected_line("line")
        canvas.draw()
        def event(name, x, y=1, button=1):
            px, py = canvas.ax.transData.transform((x, y))
            return MouseEvent(name, canvas, px, py, button=button)
        canvas.set_interaction_tool("remove_portion")
        tool = canvas.manager_tools.get_tool("remove_portion")
        for lower, upper in ((30, 40), (60, 70)):
            tool.on_press(event("button_press_event", lower))
            tool.on_span_selector(lower, upper)
        canvas.set_interaction_tool("pan")
        hover = canvas.manager_tools.get_tool("highlight")
        hover.on_motion(event("motion_notify_event", 20))
        self.assertEqual(canvas.manager_lines.get_hovered_line_id(), "line")
        hover.on_motion(event("motion_notify_event", 35))
        self.assertIsNone(canvas.manager_lines.get_hovered_line_id())
        received = []
        canvas.line_context_requested.connect(lambda line_id, position: received.append(line_id))
        selection = canvas.manager_tools.get_tool("selectlines")
        for x in (20, 35, 65):
            selection.on_press(event("button_press_event", x, button=3))
            selection.on_release(event("button_release_event", x, button=3))
        self.assertEqual(received, ["line", None, None])
        selection._on_rectangle(event("button_press_event", 33, .99, 3),
                                event("button_release_event", 37, 1.01, 3))
        self.assertEqual(canvas.manager_lines.get_selected_line_ids(), set())
        canvas.manager_lines.restore_line_segments("line")
        pick = canvas.manager_tools.get_tool("pickline")
        pick.select_at(event("button_release_event", 35), set())
        self.assertEqual(canvas.manager_lines.get_selected_line_ids(), {"line"})
        canvas.close()

    def test_simulation_controls_update_existing_curves(self):
        from app.uis.main_gui import MainView
        from app.controllers.controller_exp import ControllerExp
        from app.simulations.manager_simulations import ManagerSimulation
        from app.config.models.model_app import AppConfig
        from PyQt6.QtWidgets import QPushButton
        from app.uis.line_actions_menu import LineActionsMenu
        from PyQt6.QtCore import QPoint
        saved = []
        manager = ManagerSimulation(config_provider=AppConfig, config_setter=saved.append)
        view = MainView()
        controller = ControllerExp(view, manager)
        sim = next(sim for sim in controller.sims_list if sim.widget_name == "beer_lambert_scaling")
        sim.wave_lengths = np.array([400., 500., 600.])
        sim.absorbance = np.array([1., 2., 1.])
        sim.spline.num_pts = 20
        mode = next(button for button in sim.findChildren(QPushButton) if button.property("mode_widget_name"))
        mode.click()
        parameter = next(parameter for parameter in sim.parameters if parameter.mode_gauss)
        parameter.mean, parameter.sigma, parameter.num = 2., .2, 4
        bundle = sim.get_sim_lines()
        view.main_figure.add_line_bundle(bundle)
        sim.appearance.buttons["show_line"].click()
        sim.appearance.buttons["show_markers"].click()
        sim.appearance.buttons["show_errors"].click()
        self.assertTrue(saved[-1].simulation.line_styles[sim.widget_name]["line"]["show_errors"])
        summary = next(model for model in bundle.model_lines if model.uncertainty is not None)
        self.assertEqual(summary.line.get_linestyle(), "None")
        self.assertEqual(summary.line.get_marker(), "o")
        self.assertTrue(summary.errorbars.lines[2][0].get_visible())
        self.assertIsNone(bundle.model_lines[0].errorbars)
        sim.randomize_color()
        from matplotlib.colors import to_rgba
        np.testing.assert_allclose(summary.errorbars.lines[2][0].get_colors()[0], to_rgba(sim.line_style.color))
        self.assertEqual(summary.line.get_color(), sim.line_style.color)
        menu = LineActionsMenu(view.main_figure.line_actions, view)
        menu.show(summary.id_line, QPoint(0, 0))
        toggle = next(action for action in menu.menu.actions() if action.objectName() == "show_markers")
        toggle.trigger()
        self.assertEqual(summary.line.get_marker(), "None")
        menu.menu.close()
        menu.show(bundle.model_lines[0].id_line, QPoint(0, 0))
        error = next(action for action in menu.menu.actions() if action.objectName() == "show_errors")
        self.assertFalse(error.isEnabled())
        menu.menu.close()
        view.close()

    def test_dialog(self):
        from app.uis.dialogs.linestyle_dialog import LineStyleSelector
        dialog = LineStyleSelector(ModelLineStyle(), ModelErrorBarStyle())
        dialog.update_visibility("show_errors", True)
        dialog.update_visibility("show_line", False)
        dialog.update_visibility("show_markers", True)
        dialog.ls.color = "#ff0000"
        dialog.preview.apply(dialog.ls)
        self.assertEqual(dialog.es.ecolor, "#ff0000")
        self.assertEqual(dialog.preview.line.get_linestyle(), "None")
        self.assertEqual(dialog.preview.line.get_marker(), "o")
        dialog.close()
        unavailable = LineStyleSelector(ModelLineStyle(), ModelErrorBarStyle(), uncertainty_available=False)
        self.assertFalse(unavailable.toggles.buttons["show_errors"].isEnabled())
        unavailable.close()


if __name__ == "__main__":
    unittest.main()
