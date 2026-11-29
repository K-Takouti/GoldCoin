import os
import unittest
import warnings

os.environ.setdefault("MPLCONFIGDIR", "/tmp/goldcoin-test-mpl")

import numpy as np
from matplotlib.lines import Line2D

from app.models.plot import ModelLine, ModelLineStyle
from app.models.uncertainty import EnsembleSpread
from app.utils.utils_figure.figure_custom import FigureCustom
from app.utils.utils_figure.manager_figure import ManagerFigure


class UncertaintyAutoscaleTests(unittest.TestCase):
    def setUp(self):
        self.figure = FigureCustom()
        self.manager = ManagerFigure(self.figure)

    def model(self, y, error, show_errors=True):
        return ModelLine(line=Line2D([1, 2], y),
                         linestyle=ModelLineStyle(show_errors=show_errors),
                         uncertainty=EnsembleSpread(np.array(error), 3))

    def test_log_limits_include_positive_centers_when_lower_error_crosses_zero(self):
        self.figure.ax.set_yscale("log")
        self.figure.ax.set_ylim(.5, 2)
        with warnings.catch_warnings(record=True) as caught:
            self.manager.autoscale_model_lines([self.model([1, 10], [2, 2])])
        lower, upper = self.figure.ax.get_ylim()
        self.assertTrue(np.isfinite([lower, upper]).all())
        self.assertGreater(lower, 0)
        self.assertLess(lower, 1)
        self.assertGreater(upper, 12)
        np.testing.assert_allclose([lower, upper], [12**-.05, 12**1.05])
        self.assertEqual(caught, [])

    def test_log_limits_include_positive_error_extent_of_nonpositive_center(self):
        self.figure.ax.set_yscale("log")
        self.manager.autoscale_model_lines([self.model([-1, 1], [101, .5])])
        self.assertGreater(self.figure.ax.get_ylim()[1], 100)

    def test_linear_limits_include_full_error_range(self):
        self.manager.autoscale_model_lines([self.model([1, 10], [2, 2])])
        np.testing.assert_allclose(self.figure.ax.get_ylim(), [-1.65, 12.65])

    def test_hidden_errors_do_not_expand_limits(self):
        self.manager.autoscale_model_lines([self.model([1, 10], [100, 100], False)])
        np.testing.assert_allclose(self.figure.ax.get_ylim(), [.55, 10.45])

    def test_log_error_limits_preserve_inversion(self):
        self.figure.ax.set_yscale("log")
        self.figure.ax.set_ylim(20, .1)
        self.manager.autoscale_model_lines([self.model([1, 10], [2, 2])])
        upper, lower = self.figure.ax.get_ylim()
        self.assertGreater(upper, 12)
        self.assertTrue(0 < lower < 1)
