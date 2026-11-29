"""One-sided, peak-amplitude spectra of uniformly sampled real curves."""
import numpy as np


def fourier_transform(points, *, window="none", remove_mean=False):
    """Return frequency, amplitude and serializable transform metadata.

    Frequency is cycles per source-x unit (not angular frequency). Descending
    input is reversed. No samples are dropped, sorted or interpolated. The
    periodic Hann window is normalized by its coherent gain. DC and the even-N
    Nyquist bin are not doubled; all other positive-frequency bins are doubled.
    """
    if window not in ("none", "hann"):
        raise ValueError("Choose a supported window: none or hann.")
    if type(remove_mean) is not bool:
        raise ValueError("Mean removal must be a boolean.")
    if np.iscomplexobj(points):
        raise ValueError("Fourier transform requires real samples.")
    try:
        points = np.asarray(points, dtype=float)
    except (TypeError, ValueError) as error:
        raise ValueError("Provide numeric x/y samples.") from error
    if points.ndim != 2 or points.shape[1] != 2 or len(points) < 2:
        raise ValueError("Select a curve containing at least two x/y samples.")
    if not np.isfinite(points).all():
        raise ValueError("All x/y samples must be finite; gaps cannot be transformed.")
    x, y = points.T
    if x[-1] < x[0]:
        x, y = x[::-1], y[::-1]
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        steps = np.diff(x)
        spacing = (x[-1] - x[0]) / (len(x) - 1)
        if not np.isfinite(spacing) or spacing <= 0 or np.any(steps <= 0):
            raise ValueError("X values must be strictly monotonic with no duplicates.")
        # Relative to the sample interval, never the absolute coordinate offset.
        if not np.allclose(steps, spacing, rtol=1e-5, atol=0):
            raise ValueError("X samples must be uniformly spaced (relative tolerance 1e-5).")
        values = y.copy()
        if remove_mean:
            values -= np.mean(values)
        n = len(values)
        weights = np.ones(n) if window == "none" else .5 - .5*np.cos(2*np.pi*np.arange(n)/n)
        amplitude = np.abs(np.fft.rfft(values * weights)) / weights.sum()
        amplitude[1:-1 if n % 2 == 0 else None] *= 2
        frequency = np.fft.rfftfreq(n, d=spacing)
    if not np.isfinite(amplitude).all() or not np.isfinite(frequency).all() or frequency[1] <= 0:
        raise ValueError("Sample magnitudes or spacing exceed the supported numeric range.")
    return frequency, amplitude, {
        "Samples": n, "Sample spacing": float(spacing), "Window": window,
        "Remove mean": remove_mean, "Frequency units": "cycles per source x unit",
        "Amplitude normalization": "one-sided peak amplitude",
    }
