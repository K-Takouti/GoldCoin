import unittest

import numpy as np

from goldcoin_baseline.numerics import fit_baseline


class BaselineNumericsTests(unittest.TestCase):
    def test_affine_background_is_removed_without_changing_input(self):
        x = np.linspace(400, 700, 301)
        peak = np.zeros_like(x)
        peak[100:201] = np.sin(np.linspace(0, np.pi, 101))
        expected = 3 + .02*(x-550)
        points = np.column_stack((x, expected+peak))
        before = points.copy()
        baseline, corrected, parameters = fit_baseline(points, [(400, 450), (650, 700)])
        np.testing.assert_allclose(baseline, expected, atol=1e-12)
        np.testing.assert_allclose(corrected, peak, atol=1e-12)
        np.testing.assert_array_equal(points, before)
        self.assertAlmostEqual(parameters["Slope"], .02)

    def test_overlapping_regions_do_not_double_weight_samples(self):
        x = np.arange(10.)
        points = np.column_stack((x, x*x))
        actual = fit_baseline(points, [(0, 6), (3, 9)])
        expected = fit_baseline(points, [(0, 9)])
        np.testing.assert_allclose(actual[0], expected[0])
        self.assertEqual(actual[2], expected[2])

    def test_nonfinite_samples_do_not_contaminate_fit(self):
        points = np.array([[0, 1], [1, 3], [2, np.nan], [3, 7], [np.nan, 8]])
        baseline, corrected, parameters = fit_baseline(points, [(0, 3)])
        np.testing.assert_allclose(baseline[:4], [1, 3, 5, 7])
        np.testing.assert_allclose(corrected[[0, 1, 3]], 0, atol=1e-12)
        self.assertAlmostEqual(parameters["Slope"], 2)

    def test_invalid_sample_sets_fail(self):
        for points, regions in (([[0, 1], [1, 2]], []),
                                ([[0, 1], [1, 2]], [(0, .5)]),
                                ([[1, 2], [1, 3]], [(0, 2)])):
            with self.subTest(points=points, regions=regions), self.assertRaises(ValueError):
                fit_baseline(points, regions)

    def test_large_x_offset_retains_small_slope(self):
        x = 1e12 + np.arange(100.)
        y = 2 + .001*(x-x[0])
        baseline, corrected, parameters = fit_baseline(np.column_stack((x, y)), [(x[0], x[-1])])
        np.testing.assert_allclose(baseline, y, atol=1e-12)
        np.testing.assert_allclose(corrected, 0, atol=1e-12)
        self.assertAlmostEqual(parameters["Slope"], .001, places=12)
