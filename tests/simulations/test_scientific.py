import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLCONFIGDIR", "/tmp/goldcoin-test-mpl")

import numpy as np
from scipy.special import spherical_jn, spherical_yn

from goldcoin_gaussian.numerics import GaussianOptions, fit_gaussian
from app.simulations.lit.optics import sphere_efficiencies
from app.utils.utils_const import EV_TO_LAMBDA_FACTOR


MIE_REFERENCE = "https://miepython.readthedocs.io/en/latest/07_algorithm.html#calculating-a-n-and-b-n"


def bessel_reference(m, x):
    n = np.arange(1, int(np.ceil(x + 4 * x ** (1 / 3) + 2)) + 8)
    psi = x * spherical_jn(n, x)
    dpsi = spherical_jn(n, x) + x * spherical_jn(n, x, derivative=True)
    internal = m * x * spherical_jn(n, m * x)
    dinternal = spherical_jn(n, m * x) + m * x * spherical_jn(n, m * x, derivative=True)
    xi = psi + 1j * x * spherical_yn(n, x)
    dxi = dpsi + 1j * (spherical_yn(n, x) + x * spherical_yn(n, x, derivative=True))
    a = (m * internal * dpsi - psi * dinternal) / (m * internal * dxi - xi * dinternal)
    b = (internal * dpsi - m * psi * dinternal) / (internal * dxi - m * xi * dinternal)
    return (2 / x**2 * np.sum((2*n + 1) * (a + b).real),
            2 / x**2 * np.sum((2*n + 1) * (abs(a)**2 + abs(b)**2)))


class ScientificValidationTests(unittest.TestCase):
    def test_mie_against_independent_bessel_series(self):
        for index in (1.5 + 0j, 1.5 + 0.1j, 0.2 + 3j):
            for x in (0.1, 1.0, 5.0, 20.0):
                with self.subTest(index=index, x=x):
                    actual = sphere_efficiencies(2*np.pi / x, 1.0, index)
                    expected = bessel_reference(index, x)
                    np.testing.assert_allclose(actual[:2], expected, rtol=2e-8, atol=1e-12)
                    self.assertGreaterEqual(actual[0] - actual[1], -1e-12)

    def test_rayleigh_limit_and_fourth_power_scaling(self):
        m = 1.5
        x = np.array([0.001, 0.002, 0.004])
        expected = 8/3 * x**4 * abs((m*m - 1)/(m*m + 2))**2
        qext, qsca, _, _ = sphere_efficiencies(2*np.pi / x, 1.0, m)
        np.testing.assert_allclose(qsca, expected, rtol=2e-5)
        np.testing.assert_allclose(qext, qsca, rtol=1e-12)
        self.assertAlmostEqual(qsca[1] / qsca[0], 16, delta=1e-4)

    def test_medium_scaling_and_index_matching(self):
        wavelengths = np.array([400., 550., 700.])
        medium = 1.33
        actual = sphere_efficiencies(wavelengths, 30., 1.8 + .2j, medium)
        expected = [bessel_reference((1.8 + .2j)/medium, 2*np.pi*30*medium/w) for w in wavelengths]
        np.testing.assert_allclose(actual[:2], np.asarray(expected).T, rtol=2e-8)
        matched = sphere_efficiencies(wavelengths, 30., medium, medium)
        np.testing.assert_allclose(matched[:2], 0, atol=1e-12)
        scaled = sphere_efficiencies(wavelengths*1000, 30000., 1.8 + .2j, medium)
        np.testing.assert_allclose(actual, scaled, rtol=1e-12)

    def test_invalid_physical_inputs_are_rejected(self):
        for wavelength, radius, index, medium in (
            (0, 15, 1.5, 1), (500, 0, 1.5, 1), (500, 15, 1.5, 0),
            (500, 15, np.nan, 1), (500, 15, 1.5 - .1j, 1),
        ):
            with self.subTest(values=(wavelength, radius, index, medium)), self.assertRaises(ValueError):
                sphere_efficiencies(wavelength, radius, index, medium)

    def test_photon_energy_conversion(self):
        self.assertAlmostEqual(EV_TO_LAMBDA_FACTOR, 1239.8419843320026, places=9)
        np.testing.assert_allclose(EV_TO_LAMBDA_FACTOR / np.array([1., 2., 4.]),
                                   [1239.8419843320026, 619.9209921660013, 309.96049608300065])

    def test_gaussian_against_independently_generated_peak_and_dip(self):
        x = np.linspace(400, 700, 601)
        for sign in (1, -1):
            y = .4 + .002*(x - 550) + sign*2.5*np.exp(-(x - 535)**2/(2*18**2))
            result = fit_gaussian(x, y, GaussianOptions(400, 700, "linear", "peak" if sign == 1 else "dip"))
            for name, expected in dict(amplitude=sign*2.5, center=535, sigma=18, baseline=.4, slope=.002).items():
                self.assertAlmostEqual(result.values[name], expected, places=7)
            self.assertAlmostEqual(result.values["fwhm"], 42.38676081055709, places=7)
            self.assertAlmostEqual(result.values["area"], sign*112.79827235839501, places=7)
            self.assertLess(result.rmse, 1e-9)

    def test_gaussian_covariance_against_analytic_jacobian(self):
        x = np.linspace(-5, 5, 501)
        y = .2 + 3*np.exp(-.5*((x - .3)/.7)**2)
        y += np.random.default_rng(714).normal(0, .02, x.size)
        result = fit_gaussian(x, y, GaussianOptions(-5, 5))
        amplitude, center, sigma = (result.values[key] for key in ("amplitude", "center", "sigma"))
        exponential = np.exp(-.5*((x - center)/sigma)**2)
        jacobian = np.column_stack((exponential, amplitude*exponential*(x-center)/sigma**2,
                                    amplitude*exponential*(x-center)**2/sigma**3, np.ones(x.size)))
        expected = np.linalg.inv(jacobian.T @ jacobian) * np.sum(result.residuals**2) / (x.size - 4)
        np.testing.assert_allclose(result.covariance[:4, :4], expected, rtol=1e-4, atol=1e-12)
        for key, true_value in dict(amplitude=3., center=.3, sigma=.7, baseline=.2).items():
            self.assertLess(abs(result.values[key] - true_value), 4*result.errors[key])

    def test_linear_and_cubic_interpolation_preserve_affine_spectrum(self):
        from app.models.plot import ModelSpline
        x = np.array([350., 410., 550., 700.])
        target = np.linspace(x[0], x[-1], 101)
        for method in ("linear", "cubic"):
            with self.subTest(method=method):
                spline = ModelSpline(name=method).get_spline(x, .01*x + .2)
                np.testing.assert_allclose(spline(target), .01*target + .2, rtol=1e-12)

    def test_mie_model_pipeline_preserves_reference_extinction(self):
        from PyQt6.QtWidgets import QApplication
        from app.simulations.lit.mie import MieModell
        app = QApplication.instance() or QApplication([])
        sim = MieModell()
        try:
            sim.wave_lengths = np.array([400., 550., 700.])
            sim.n_element = np.full(3, 1.8 + .2j)
            sim.spline.num_pts = 3
            radius, medium = 30., 1.33
            wavelengths, absorbance = sim.calculate({"mie_radius_nm": np.array([radius]), "n_medium": np.array([medium]), "number_density_um3": np.array([2.]), "path_mm": np.array([3.])})
            recovered_efficiency = absorbance*np.log(10)/(np.pi*radius**2 * 2 * 3 * 1e-3)
            expected = [bessel_reference((1.8 + .2j)/medium, 2*np.pi*radius*medium/w)[0] for w in wavelengths]
            np.testing.assert_allclose(recovered_efficiency, expected, rtol=2e-8)
        finally:
            sim.deleteLater()
            app.processEvents()
