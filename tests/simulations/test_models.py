import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLCONFIGDIR", "/tmp/goldcoin-test-mpl")

import numpy as np
from PyQt6.QtWidgets import QApplication

from app.simulations.discovery import discover_simulations
from app.simulations.scientific import (
    effective_absorbance, extinction_absorbance, material_grid,
    maxwell_garnett_permittivity, mix_absorbance, scale_absorbance,
)


class ScientificModelTests(unittest.TestCase):
    def test_mie_absorbing_rayleigh_limit_and_si_dimensions(self):
        radius, wavelength, host, index = 0.01, 550., 1.33, 0.3+2j
        k_m = 2*np.pi*host/(wavelength*1e-9)
        beta = (index**2-host**2)/(index**2+2*host**2)
        cross_section_m2 = 4*np.pi*k_m*(radius*1e-9)**3*beta.imag
        expected = 2e18*cross_section_m2*3e-3/np.log(10)
        actual = extinction_absorbance(wavelength, radius, index, host, 2, 3)
        np.testing.assert_allclose(actual, expected, rtol=1e-6)
        self.assertEqual(extinction_absorbance(wavelength, radius, index, host, 0, 3), 0)
        self.assertEqual(extinction_absorbance(wavelength, radius, index, host, 2, 0), 0)

    def test_maxwell_garnett_algebraic_limits(self):
        index, host = np.array([0.2+3j, 1.8+0.1j]), 1.33
        np.testing.assert_allclose(maxwell_garnett_permittivity(index, host, 0), host**2)
        np.testing.assert_allclose(maxwell_garnett_permittivity(host, host, .1), host**2)
        np.testing.assert_allclose(effective_absorbance([400, 700], [1.5, 1.7], host, .01, 1), 0)
        np.testing.assert_allclose(effective_absorbance([400, 700], index, host, .01, 0), 0)
        epsilon = maxwell_garnett_permittivity(index, host, .01)
        np.testing.assert_allclose((epsilon-host**2)/(epsilon+2*host**2),
                                  .01*(index**2-host**2)/(index**2+2*host**2), rtol=1e-12)
        self.assertTrue(np.all(epsilon.imag > 0))

    def test_dilute_quasistatic_mg_agrees_with_independent_sphere_absorption(self):
        radius, host, fraction = .01, 1.33, 1e-8
        wavelength = np.array([400., 550., 800.])
        index = np.array([1.5+.1j, .3+2j, .2+4j])
        density = fraction / (4*np.pi/3*(radius*1e-3)**3)
        mie = extinction_absorbance(wavelength, radius, index, host, density, 1)
        mg = effective_absorbance(wavelength, index, host, fraction, 1)
        np.testing.assert_allclose(mg, mie, rtol=2e-6)
        np.testing.assert_allclose(effective_absorbance(wavelength, index, host, fraction, 2), 2*mg)

    def test_beer_scaling_and_mixture_against_transmission(self):
        a = np.array([0., .2, 1.])
        b = np.array([.5, .3, 0.])
        np.testing.assert_allclose(scale_absorbance(a, 1, 1), a)
        np.testing.assert_allclose(scale_absorbance(a, 0, 3), 0)
        np.testing.assert_allclose(10**(-scale_absorbance(a, 2, 3)), (10**(-a))**6)
        np.testing.assert_allclose(mix_absorbance(a, b, 1, 1), a)
        np.testing.assert_allclose(mix_absorbance(a, b, 0, 1), b)
        np.testing.assert_allclose(10**(-mix_absorbance(a, b, .4, 2)),
                                  (10**(-a))**.8*(10**(-b))**1.2)

    def test_invalid_fraction_and_ratios(self):
        for fraction in (-.1, 1.1):
            with self.assertRaises(ValueError):
                mix_absorbance([1], [2], fraction, 1)
            with self.assertRaises(ValueError):
                maxwell_garnett_permittivity(1.5+.1j, 1.33, fraction)
        with self.assertRaises(ValueError):
            scale_absorbance([1], -1, 1)

    def test_material_interpolation_preserves_passivity_and_endpoints(self):
        grid, index = material_grid(np.array([400., 700.]), np.array([.2+3j, 1+.1j]), 31)
        np.testing.assert_allclose(index[[0, -1]], [.2+3j, 1+.1j])
        self.assertTrue(np.all(index.imag >= 0))
        np.testing.assert_allclose(grid[[0, -1]], [400, 700])


class SimulationIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_discovery_help_and_literature_pipeline(self):
        from app.simulations.lit.base_literatur_simulation import BaseLiteraturSimulation
        from app.uis.dialogs.help_dialog import HelpDialog
        lit = discover_simulations("app.simulations.lit")
        exp = discover_simulations("app.simulations.exp")
        self.assertEqual(set(lit), {"mie_modell", "maxwell_garnett"})
        self.assertEqual(set(exp), {"beer_lambert_scaling", "spectral_mixture"})
        BaseLiteraturSimulation.upload_data("Au")
        sims = [model() for model in (*lit.values(), *exp.values())]
        dialog = HelpDialog(sims)
        try:
            for sim in sims:
                self.assertIn("References:", dialog.pages[sim.widget_name][1])
                if sim.widget_name in lit:
                    bundle = sim.get_sim_lines()
                    output = "decadic_attenuation" if sim.widget_name == "maxwell_garnett" else "absorbance"
                    self.assertEqual(bundle.provenance["output_units"][output], "dimensionless")
                    x, y = sim.calculate({p.name: np.array([p.init_val]) for p in sim.parameters})
                    self.assertTrue(np.all(np.isfinite(y)))
                    self.assertTrue(np.all(y >= 0))
        finally:
            dialog.deleteLater()
            for sim in sims:
                sim.deleteLater()
            self.app.processEvents()

    def test_uploaded_mixture_overlap_and_provenance(self):
        from app.simulations.exp.spectral_mixture.model import SpectralMixtureSimulation
        sim = SpectralMixtureSimulation()
        sim.wave_lengths = np.array([400., 500., 600., 700.])
        sim.absorbance = .001*sim.wave_lengths
        sim.spline.name = "linear"
        params = {"stock_fraction": np.array([.25]), "path_ratio": np.array([2.])}
        try:
            with self.assertRaises(ValueError):
                sim.calculate(params)
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory)/"stock.dat"
                np.savetxt(path, [[800, .8], [600, .6], [500, .5]])
                sim.set_second_source(path)
                x, y = sim.calculate(params)
                np.testing.assert_allclose(x[[0, -1]], [500, 700])
                np.testing.assert_allclose(y, .002*x)
                bundle = sim.get_sim_lines()
                self.assertEqual(bundle.provenance["source"]["stock_2"]["path"], str(path))
                np.savetxt(path, [[800, .8], [900, .9]])
                sim.set_second_source(path)
                with self.assertRaises(ValueError):
                    sim.calculate(params)
        finally:
            sim.deleteLater()
            self.app.processEvents()


class ScientificReviewTests(unittest.TestCase):
    def test_published_miepython_reference_all_four_outputs(self):
        from app.simulations.lit.optics import sphere_efficiencies
        actual = sphere_efficiencies(np.pi, 1, 1.5+.01j)
        np.testing.assert_allclose(actual, [1.812597, 1.724396, .266214, .630214], atol=5e-7, rtol=0)

    def test_maxwell_garnett_exact_dielectric_case_and_zero_inclusion_resonance(self):
        np.testing.assert_allclose(maxwell_garnett_permittivity(2, 1, .1), 22/19, rtol=1e-15)
        with np.errstate(all="raise"):
            np.testing.assert_allclose(maxwell_garnett_permittivity(1j*np.sqrt(2), 1, 0), 1)
        with self.assertRaisesRegex(ValueError, "pole"):
            maxwell_garnett_permittivity(2j, 1, .4)

    def test_lossless_evanescence_is_not_mislabeled_as_absorption(self):
        from app.simulations.lit.maxwell_garnett.metadata import DESCRIPTION, TITLE
        epsilon = maxwell_garnett_permittivity(2j, 1, .5)
        self.assertLess(epsilon.real, 0)
        self.assertEqual(epsilon.imag, 0)
        self.assertGreater(effective_absorbance(500, 2j, 1, .5, 1), 0)
        self.assertIn("Attenuation", TITLE)
        self.assertIn("evanescent decay, not dissipative absorption", DESCRIPTION)

    def test_passivity_across_lossy_materials_and_dilute_fractions(self):
        indices = np.array([.01+.01j, .2+3j, 1.5+.2j, 4+8j])
        for host in (1., 1.33, 2.):
            for fraction in (1e-8, 1e-4, .01):
                epsilon = maxwell_garnett_permittivity(indices, host, fraction)
                self.assertTrue(np.all(np.isfinite(epsilon)))
                self.assertTrue(np.all(epsilon.imag >= 0))
        for index in (1-.1j, -1+.1j, complex(np.nan, 0)):
            with self.assertRaises(ValueError):
                maxwell_garnett_permittivity(index, 1, .01)

    def test_mixture_is_linear_commutative_and_preserves_signed_measurements(self):
        first = np.array([-.01, .2, .5])
        second = np.array([.3, .1, .4])
        np.testing.assert_allclose(mix_absorbance(first, second, .3, 2),
                                  mix_absorbance(second, first, .7, 2))
        np.testing.assert_allclose(mix_absorbance(first, first, .3, 1), first)
        np.testing.assert_allclose(mix_absorbance(first, second, .3, 0), 0)


class InterfaceReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_initially_unchecked_mixture_can_be_enabled_and_load_stock_two(self):
        from unittest.mock import patch
        from PyQt6.QtCore import Qt
        from PyQt6.QtTest import QTest
        from app.simulations.exp.spectral_mixture.model import SpectralMixtureSimulation
        sim = SpectralMixtureSimulation()
        try:
            for _ in range(2):
                sim.show()
                self.app.processEvents()
                self.assertFalse(sim.isChecked())
                self.assertTrue(sim.heading.isEnabled())
                self.assertTrue(sim.info_button.isEnabled())
                QTest.mouseClick(sim.heading, Qt.MouseButton.LeftButton)
                self.assertTrue(sim.isChecked())
                self.assertTrue(sim.load_second_button.isEnabled())
                QTest.mouseClick(sim.heading, Qt.MouseButton.LeftButton)
                self.assertFalse(sim.isChecked())
                self.assertTrue(sim.heading.isEnabled())
                sim.hide()
            sim.show()
            self.app.processEvents()
            QTest.mouseClick(sim.heading, Qt.MouseButton.LeftButton)
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory)/"stock.dat"
                path.write_text("400 .1\n500 .2\n")
                with patch("app.simulations.exp.spectral_mixture.model.QFileDialog.getOpenFileName",
                           return_value=(str(path), "")) as picker:
                    QTest.mouseClick(sim.load_second_button, Qt.MouseButton.LeftButton)
                    picker.assert_called_once()
                np.testing.assert_array_equal(sim.second_source["absorbance"], [.1, .2])
        finally:
            sim.close()
            sim.deleteLater()
            self.app.processEvents()

    def test_no_long_model_tooltips_and_truthful_interpolation_provenance(self):
        from app.simulations.lit.base_literatur_simulation import BaseLiteraturSimulation
        from app.uis.dialogs.help_dialog import HelpDialog
        BaseLiteraturSimulation.upload_data("Au")
        models = [model() for section in ("lit", "exp")
                  for model in discover_simulations(f"app.simulations.{section}").values()]
        guide = HelpDialog(models)
        try:
            for model in models:
                self.assertEqual(model.toolTip(), "")
                guide.content.setHtml(guide.pages[model.widget_name][1])
                self.assertIn(model.description, guide.content.toPlainText())
                if isinstance(model, BaseLiteraturSimulation):
                    model.spline.name = "cubic"
                    first = model.get_sim_lines()
                    self.assertEqual(first.provenance["interpolation"]["name"], "linear")
                    model.spline.name = "linear"
                    second = model.get_sim_lines()
                    np.testing.assert_array_equal(first.model_lines[0].line.get_ydata(),
                                                  second.model_lines[0].line.get_ydata())
        finally:
            guide.deleteLater()
            for model in models:
                model.deleteLater()
            self.app.processEvents()

    def test_stock_two_rejects_bad_imports_without_overwriting_previous_data(self):
        from app.simulations.exp.spectral_mixture.model import SpectralMixtureSimulation
        sim = SpectralMixtureSimulation()
        try:
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory)/"stock.dat"
                path.write_text("400 .1\n500 .2\n")
                sim.set_second_source(path)
                previous = sim.second_source
                for bad in ("400 .1\n400 .2\n", "400 nan\n500 .2\n", "400 .1\n",
                            "400 0.123.456\n500 .2\n", "400 .1 2\n500 .2 3\n"):
                    path.write_text(bad)
                    with self.assertRaises(ValueError):
                        sim.set_second_source(path)
                    self.assertIs(sim.second_source, previous)
                saved = sim.capture_state()
                sim.second_source["absorbance"][0] = 99
                self.assertEqual(saved["stock_2"]["absorbance"][0], .1)
                sim.restore_state(saved)
                sim.second_source["absorbance"][0] = 88
                self.assertEqual(saved["stock_2"]["absorbance"][0], .1)
        finally:
            sim.deleteLater()
            self.app.processEvents()


class DiscoveryReviewTests(unittest.TestCase):
    def test_new_model_folder_is_discovered_without_registration(self):
        import importlib
        import sys
        with tempfile.TemporaryDirectory() as directory:
            package = Path(directory)/"review_models"
            model = package/"new_model"
            model.mkdir(parents=True)
            (package/"__init__.py").write_text("")
            (model/"__init__.py").write_text("")
            (model/"metadata.py").write_text('TITLE = "Discovery fixture"\n')
            (model/"model.py").write_text(
                'from app.simulations.base_simulation import BaseSimulation\n'
                'from .metadata import TITLE\n'
                'class AddedSimulation(BaseSimulation):\n'
                '    widget_name = "added_simulation"\n'
                '    title_label = TITLE\n')
            sys.path.insert(0, directory)
            try:
                importlib.invalidate_caches()
                discovered = discover_simulations("review_models")
                self.assertEqual(set(discovered), {"added_simulation"})
                self.assertEqual(discovered["added_simulation"].title_label, "Discovery fixture")
            finally:
                sys.path.remove(directory)
                for name in list(sys.modules):
                    if name == "review_models" or name.startswith("review_models."):
                        del sys.modules[name]
