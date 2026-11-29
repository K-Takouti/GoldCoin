import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLCONFIGDIR", "/tmp/goldcoin-test-mpl")

import numpy as np

from goldcoin_fourier.numerics import fourier_transform


class FourierNumericsTests(unittest.TestCase):
    def test_peak_amplitude_frequency_and_dc_for_odd_and_even_lengths(self):
        for n in (63, 64):
            for window in ("none", "hann"):
                with self.subTest(n=n, window=window):
                    x = np.arange(n) * .25
                    y = 3 + 2.5*np.cos(2*np.pi*7*np.arange(n)/n + .37)
                    frequency, amplitude, metadata = fourier_transform(
                        np.column_stack((x, y)), window=window)
                    self.assertAlmostEqual(frequency[7], 7/(n*.25))
                    self.assertAlmostEqual(amplitude[7], 2.5)
                    self.assertAlmostEqual(amplitude[0], 3)
                    self.assertEqual(metadata["Samples"], n)

    def test_nyquist_and_last_odd_bin_have_different_normalization(self):
        for n in (63, 64):
            with self.subTest(n=n):
                x = np.arange(n)
                _, amplitude, _ = fourier_transform(np.column_stack((x, 4*np.cos(2*np.pi*(n//2)*x/n))))
                self.assertAlmostEqual(amplitude[-1], 4)

    def test_parseval_energy_for_unwindowed_real_samples(self):
        for n in (17, 32, 101):
            with self.subTest(n=n):
                y = np.random.default_rng(n).normal(size=n)
                _, amplitude, _ = fourier_transform(np.column_stack((np.arange(n), y)))
                energy = amplitude[0]**2 + np.sum(amplitude[1:]**2)/2
                if n % 2 == 0:
                    energy += amplitude[-1]**2/2
                self.assertAlmostEqual(energy, np.mean(y*y), places=12)

    def test_descending_and_translated_coordinates_preserve_spectrum_and_input(self):
        points = np.column_stack((np.arange(64)*.5, np.random.default_rng(3).normal(size=64)))
        expected = fourier_transform(points)
        points[:, 0] += 1e9
        points = points[::-1]
        before = points.copy()
        actual = fourier_transform(points)
        np.testing.assert_allclose(actual[0], expected[0])
        np.testing.assert_allclose(actual[1], expected[1])
        np.testing.assert_array_equal(points, before)

    def test_mean_removal_eliminates_constant_before_windowing(self):
        points = np.column_stack((np.arange(32), np.full(32, 7.)))
        for window in ("none", "hann"):
            with self.subTest(window=window):
                _, amplitude, _ = fourier_transform(points, window=window, remove_mean=True)
                np.testing.assert_array_equal(amplitude, 0)

    def test_two_sample_transform(self):
        frequency, amplitude, _ = fourier_transform([[0, 5], [.5, 1]])
        np.testing.assert_allclose(frequency, [0, 1])
        np.testing.assert_allclose(amplitude, [3, 2])

    def test_invalid_sampling_and_options_are_rejected(self):
        cases = [([], {}), ([[0, 1]], {}), ([[0, 1], [0, 2]], {}),
                 ([[0, 1], [2, 2], [1, 3]], {}),
                 ([[0, 1], [1, 2], [2.1, 3]], {}),
                 ([[0, 1], [1, np.nan]], {}), ([[0, 1j], [1, 2]], {}),
                 ([[0, 1], [1, 2]], {"window": "unknown"}),
                 ([[0, 1], [1, 2]], {"remove_mean": 1})]
        for points, options in cases:
            with self.subTest(points=points, options=options), self.assertRaises(ValueError):
                fourier_transform(points, **options)

    def test_large_coordinate_offset_does_not_hide_irregular_spacing(self):
        with self.assertRaisesRegex(ValueError, "uniformly"):
            fourier_transform([[1e9, 1], [1e9+1, 2], [1e9+2.01, 3]])
