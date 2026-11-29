import unittest

import numpy as np

from app.models.simulation import Parameter
from app.simulations.parameters import sample_steps, sample_normal, parameter_combinations


class ParameterSamplingTests(unittest.TestCase):
    def parameter(self, **values):
        return Parameter("radius", "Radius", 10, **values)

    def test_steps_are_half_open_and_support_fractional_spacing(self):
        np.testing.assert_allclose(sample_steps(self.parameter(min=.1, max=.5, step=.1), 4), [.1, .2, .3, .4])

    def test_decimal_roundoff_does_not_include_the_exclusive_upper_bound(self):
        for lower, upper, expected in ((.1, .4, [.1, .2, .3]), (.7, 1., [.7, .8, .9])):
            with self.subTest(lower=lower, upper=upper):
                values = sample_steps(self.parameter(min=lower, max=upper, step=.1), 3)
                np.testing.assert_allclose(values, expected)
                self.assertTrue(np.all(values < upper))

    def test_incomplete_range_remains_a_single_value(self):
        for values in ({}, {"max": 20}, {"step": 2}):
            np.testing.assert_array_equal(sample_steps(self.parameter(**values), 1), [10])

    def test_invalid_ranges_are_rejected(self):
        for values in ({"step": 0}, {"step": -1}, {"max": 10}, {"max": 5},
                       {"min": float("nan")}, {"max": float("inf")}, {"step": float("nan")}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                sample_steps(self.parameter(**({"max": 20, "step": 1} | values)), 100)

    def test_range_limit_is_checked_before_allocation(self):
        with self.assertRaisesRegex(ValueError, "limit"):
            sample_steps(self.parameter(min=0, max=1e12, step=.001), 100)

    def test_gaussian_sampling_can_be_reproduced(self):
        parameter = self.parameter(mean=25, sigma=2, num=10000)
        first = sample_normal(parameter, 10000, rng=np.random.default_rng(42))
        second = sample_normal(parameter, 10000, rng=np.random.default_rng(42))
        np.testing.assert_array_equal(first, second)
        self.assertAlmostEqual(first.mean(), 25, delta=.1)
        self.assertAlmostEqual(first.std(), 2, delta=.1)

    def test_gaussian_defaults_and_zero_variance(self):
        np.testing.assert_array_equal(sample_normal(self.parameter(), 10), [10])
        np.testing.assert_array_equal(sample_normal(self.parameter(mean=20, sigma=0, num=3), 3), [20]*3)

    def test_invalid_gaussian_parameters(self):
        for values in ({"num": 0}, {"num": -1}, {"num": 1.5}, {"num": True},
                       {"sigma": -1}, {"sigma": float("nan")}, {"mean": float("inf")}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                sample_normal(self.parameter(**({"sigma": 2, "num": 3} | values)), 10)

    def test_gaussian_limit(self):
        with self.assertRaisesRegex(ValueError, "limit"):
            sample_normal(self.parameter(sigma=1, num=1000000000), 100)

    def test_multiple_ranges_form_cartesian_product(self):
        combinations = list(parameter_combinations({"a": [1, 2], "b": [3, 4, 5], "c": [6]}, 6))
        self.assertEqual([tuple(value.item() for value in item.values()) for item in combinations],
                         [(1, 3, 6), (1, 4, 6), (1, 5, 6), (2, 3, 6), (2, 4, 6), (2, 5, 6)])
        combinations[0]["a"][0] = 99
        self.assertEqual(combinations[1]["a"].item(), 1)

    def test_combined_limit_is_enforced_before_first_result(self):
        combinations = parameter_combinations({"a": range(10000), "b": range(10000)}, 10000)
        with self.assertRaisesRegex(ValueError, "limit"):
            next(combinations)

    def test_parameterless_model_has_one_combination(self):
        self.assertEqual(list(parameter_combinations({}, 1)), [{}])


class SimulationSweepTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_widget_pipeline_generates_one_curve_per_combination(self):
        from app.simulations.base_simulation import BaseSimulation
        from app.utils.utils_const import SimulationTag

        class SumSimulation(BaseSimulation):
            widget_name = "sum"
            title_label = "Sum"
            tag = SimulationTag.EXPERIMENTAL
            parameters = [Parameter("a", "A", 1, max=3, step=1),
                          Parameter("b", "B", 10, max=13, step=1)]

            def calculate(self, parameters):
                return [0, 1], np.repeat((parameters["a"] + parameters["b"]).item(), 2)

        simulation = SumSimulation()
        try:
            bundle = simulation.get_sim_lines()
            self.assertEqual(len(bundle.model_lines), 6)
            self.assertEqual([line.line.get_ydata()[0] for line in bundle.model_lines], [11, 12, 13, 12, 13, 14])
            self.assertEqual(len({line.id_line for line in bundle.model_lines}), 6)
            simulation._max_parameter_combinations = 5
            with self.assertRaisesRegex(ValueError, "limit"):
                simulation.get_sim_lines()
        finally:
            simulation.deleteLater()
            self.app.processEvents()
