# Fourier transform

Included in GoldCoin's development setup and release builds. Select one curve,
then choose **Fourier transform…** from its actions (or use the Fourier sidebar).
Choose a rectangular or periodic Hann window, optionally remove the mean, and
click **Create amplitude spectrum**. Saved spectra support normal curve styling,
selection, export and deletion. **Update selected spectrum** explicitly recomputes
a result; editing or deleting a source never silently changes saved results.
Settings and results are retained in `.goldcoin` projects, including when the
extension is unavailable.

The transform requires at least two finite, real, uniformly spaced samples.
Strictly descending samples are accepted. Duplicate x values, gaps, nonmonotonic
and uneven spacing are rejected; no implicit interpolation occurs. Spacing is
checked with relative tolerance `1e-5` against the average sample interval.

The output is a one-sided **peak amplitude** spectrum, not a power spectral
density. For N samples separated by dx, frequency bins are k/(N*dx). Magnitudes
are divided by the sum of window weights and doubled except for DC and the
Nyquist bin when N is even. Hann uses the periodic definition and coherent-gain
correction. Mean removal happens before windowing. Off-bin tones exhibit leakage;
windowing trades frequency resolution for reduced leakage and does not guarantee
exact amplitude recovery for arbitrary signals.

Frequency is cycles per source x unit: wavelength data in nm produces cycles/nm,
not optical frequency in Hz. The extension preview labels these axes. GoldCoin's
main figure shares axes among all curves: adjust its limits and labels when
plotting/exporting frequency-domain results alongside wavelength-domain data.
The source curve and current main-figure viewport are preserved on creation.
