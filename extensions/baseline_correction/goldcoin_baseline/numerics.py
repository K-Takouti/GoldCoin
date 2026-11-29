import numpy as np


def fit_baseline(points, regions):
    x, y = np.asarray(points, dtype=float).T
    selected = np.zeros(x.shape, dtype=bool)
    for lower, upper in regions:
        selected |= (x >= lower) & (x <= upper)
    selected &= np.isfinite(x) & np.isfinite(y)
    if selected.sum() < 2:
        raise ValueError("Choose baseline regions containing at least two finite samples.")
    reference = float(x[selected].mean())
    centered = x[selected] - reference
    scale = float(np.max(np.abs(centered)))
    if scale == 0:
        raise ValueError("Baseline samples must include at least two different x values.")
    coefficients = np.linalg.lstsq(
        np.column_stack((centered / scale, np.ones(centered.size))), y[selected], rcond=None,
    )[0]
    slope, offset = float(coefficients[0] / scale), float(coefficients[1])
    baseline = offset + slope * (x - reference)
    return baseline, y - baseline, {"Slope": slope, "Offset": offset, "Reference x": reference}
