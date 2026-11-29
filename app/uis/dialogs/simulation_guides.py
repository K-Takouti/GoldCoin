from dataclasses import dataclass


@dataclass(frozen=True)
class SimulationGuide:
    summary: str
    steps: tuple[str, ...]
    equation: str
    reading: str
    limit: str
    details: tuple[tuple[str, str], ...]


MEASUREMENTS = (
    "Measurement and data",
    "<p>Import wavelength in nm and blank-corrected decadic absorbance, A = −log₁₀(I/I₀). "
    "Convert transmittance to absorbance before importing. Absorbance and the ratios are dimensionless.</p>"
    "<p>The measurement requires narrow spectral bandwidth relative to the features and negligible stray light. "
    "Scattering can contribute to apparent absorbance in colloids. Keep the collection geometry consistent "
    "and check that multiple scattering is negligible.</p>"
    "<p>The selected spline interpolates between measured wavelengths. Higher-order splines can overshoot. "
    "The bundled 5 nm and 13 nm spectra lack concentration, path length and uncertainty metadata "
    "needed for absolute concentration or particle-size inference.</p>",
)
IUPAC = (
    "References",
    '<p><a href="https://goldbook.iupac.org/terms/view/B00626">IUPAC Gold Book · Beer–Lambert law</a></p>'
    '<p><a href="https://old.iupac.org/reports/V/spectro/partVII.pdf">IUPAC recommendations on molecular '
    'absorption spectroscopy</a>, section 4.2 (1988).</p>',
)
MATERIALS = (
    "Material data and wavelength grid",
    "<p>The material table supplies the refractive index n + iκ. The calculation interpolates n and κ "
    "linearly across the supplied vacuum wavelengths in nm. Points sets the grid density. The host index "
    "is real and constant across this range.</p><p>Bulk optical constants omit size-dependent surface "
    "damping and quantum effects. The opening Au.dat values match the CRC Handbook (90th ed.) entry "
    "for electropolished Au(110). The complete material tables have not been independently audited. "
    "Default inputs are illustrative.</p>",
)

MODEL_GUIDES = {
    "spectral_mixture": SimulationGuide(
        "Predict the absorbance of a mixture from two measured stock spectra. The stocks can have different concentrations.",
        ("Upload stock 1 in <b>Experimental</b>. Use <b>Load stock 2 spectrum</b> for the other stock.",
         "Set <b>Stock 1 volume fraction</b>. A value of 0.25 assigns 25% of the total volume to stock 1.",
         "Set <b>Mixture / reference path</b> to the ratio of the two path lengths and press <b>Plot</b>."),
        r"A_{\mathrm{mix}}(\lambda)=\left[v A_1(\lambda)+(1-v)A_2(\lambda)\right]\frac{L_{\mathrm{mix}}}{L_{\mathrm{ref}}}",
        "At each shared wavelength, weight each stock’s absorbance by its volume fraction, then multiply "
        "by the path ratio. At equal path lengths, v = 1 reproduces stock 1 and v = 0 reproduces stock 2.",
        "Both stocks need the same reference path length and compatible blanks and solvents. Volumes must add, "
        "and mixing must preserve the absorbing species and particle environment. Reaction or aggregation invalidates the prediction.",
        (("What is saved", "<p>The curve covers only the overlapping wavelengths. Both source spectra are saved "
          "with the result. You supply the composition. The model cannot determine it from an unknown mixture.</p>"),
         MEASUREMENTS, IUPAC),
    ),
    "beer_lambert_scaling": SimulationGuide(
        "Predict how a measured absorbance spectrum changes with concentration or cuvette path length.",
        ("Upload the blank-corrected reference spectrum in <b>Experimental</b>.",
         "Set <b>Target / reference concentration</b> and <b>Target / reference path</b>. Use matching units within each ratio.",
         "Press <b>Plot</b> to calculate the target spectrum."),
        r"A_{\mathrm{target}}(\lambda)=A_{\mathrm{ref}}(\lambda)\frac{c_{\mathrm{target}}}{c_{\mathrm{ref}}}\frac{L_{\mathrm{target}}}{L_{\mathrm{ref}}}",
        "Multiply the reference absorbance by both ratios. Two ratios of one reproduce the reference. "
        "A zero concentration or path ratio gives zero absorbance.",
        "Use this scaling when dilution preserves the species, solvent and particle size. A concentration-dependent "
        "change in aggregation can change the spectrum’s shape. Predicting absorbance requires a known concentration ratio.",
        (("Gaussian sampling", "<p>Each draw represents a concentration-ratio scenario. Ratios must be nonnegative. "
          "The spread describes variation across the simulated scenarios.</p>"), MEASUREMENTS, IUPAC),
    ),
    "mie_modell": SimulationGuide(
        "Calculate how much direct-beam light a dilute suspension of spheres removes by absorption and scattering.",
        ("Choose the particle material in <b>Literature</b>.",
         "Set <b>Sphere radius (nm)</b> and <b>Host refractive index</b>.",
         "Set <b>Number density (particles/µm³)</b> and <b>Optical path (mm)</b>, then press <b>Plot</b>."),
        r"A(\lambda)=\frac{N\,C_{\mathrm{ext}}(\lambda)\,L}{\ln 10}",
        "The extinction cross section C<sub>ext</sub> describes one sphere. Multiplying by the number density N and "
        "path length L gives the optical depth. Dividing by ln 10 gives dimensionless decadic absorbance.",
        "Use isolated, homogeneous, nonmagnetic spheres in a nonabsorbing host. The suspension must be dilute enough "
        "for independent scattering, and the detector must exclude scattered light.",
        (("Single-sphere calculation", "<p>The size parameter is x = 2π nₕ r / λ₀, and the relative index is "
          "m = (n + iκ) / nₕ. Mie’s multipole sum gives the extinction efficiency Q<sub>ext</sub> from the electric and "
          "magnetic scattering coefficients. The cross section is πr² Q<sub>ext</sub>. With the panel units, the product "
          "of density, cross section in nm² and path in mm carries a factor of 10⁻³.</p><p>The single-sphere "
          "solution extends beyond the small-particle limit. Coatings, nonspherical shapes and aggregation "
          "require a different particle model.</p>"), MATERIALS,
         ("References", '<p><a href="https://doi.org/10.1002/andp.19083300302">Mie (1908)</a></p>'
          '<p><a href="https://doi.org/10.1088/1361-648X/aa60f3">Amendola et al. (2017)</a>, section 3.2.1.</p>'
          '<p>Further reading: Mie_Streung.pdf, chapter 2, and Trügler (2016), section 4.1.2.</p>')),
    ),
    "maxwell_garnett": SimulationGuide(
        "Estimate bulk optical attenuation when small spherical inclusions occupy a dilute fraction of a host material.",
        ("Choose the inclusion material in <b>Literature</b>.",
         "Set <b>Host refractive index</b> and <b>Particle volume fraction</b>, the share of the total volume occupied by inclusions.",
         "Set <b>Optical path (mm)</b> and press <b>Plot</b>."),
        r"A(\lambda_0)=\frac{4\pi\,\kappa_{\mathrm{eff}}\,L}{\lambda_0\,\ln 10}",
        "The mixture’s effective extinction coefficient κ<sub>eff</sub> sets how rapidly light decays through the bulk. "
        "The calculation converts path length L to nm to match the vacuum wavelength λ₀. The result is dimensionless.",
        "Use well-separated inclusions much smaller than the wavelength, with volume fraction well below one. "
        "The result excludes interface reflection, thin-film interference and finite-size particle scattering.",
        (("Effective-medium calculation", "<p>With particle permittivity εₚ = (n + iκ)² and host permittivity "
          "εₕ = nₕ², the inclusion contrast is β = (εₚ − εₕ)/(εₚ + 2εₕ). For volume fraction f, the effective "
          "permittivity is ε<sub>eff</sub> = εₕ(1 + 2fβ)/(1 − fβ). The imaginary part of its passive square root gives κ<sub>eff</sub>.</p>"
          "<p>The accepted range 0 ≤ f &lt; 1 is an algebraic bound. There is no universal dilution cutoff. "
          "Radius does not enter this approximation. A lossless pole has no finite result. In a lossless medium "
          "with negative permittivity, attenuation describes evanescent decay rather than absorbed energy.</p>"),
         MATERIALS, ("References", '<p><a href="https://doi.org/10.1364/JOSAA.33.001244">Markel (2016) · '
          'Introduction to the Maxwell Garnett approximation</a></p><p><a href="https://doi.org/10.1098/rsta.1904.0024">'
          'Maxwell Garnett (1904)</a></p><p><a href="https://doi.org/10.1088/1361-648X/aa60f3">Amendola et al. '
          '(2017)</a>, section 3.2.3.</p>')),
    ),
}
