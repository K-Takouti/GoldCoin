from dataclasses import dataclass, field
from typing import Callable

import numpy as np
from scipy.optimize import least_squares


PARAMETERS = ("amplitude", "center", "sigma", "baseline", "slope")
FWHM_FACTOR = 2 * np.sqrt(2 * np.log(2))


@dataclass(frozen=True)
class GaussianOptions:
    xmin: float
    xmax: float
    baseline: str = "constant"
    polarity: str = "peak"
    initial: dict[str, float] = field(default_factory=dict)
    fixed: dict[str, float] = field(default_factory=dict)


@dataclass
class GaussianResult:
    options: GaussianOptions
    values: dict[str, float]
    errors: dict[str, float | None]
    covariance: np.ndarray
    x: np.ndarray
    y: np.ndarray
    residuals: np.ndarray
    reference: float
    rmse: float
    r_squared: float
    dof: int
    warnings: list[str]


class FitCancelled(Exception):
    pass


def evaluate_gaussian(x, values, reference):
    return (values["baseline"] + values["slope"] * (x - reference)
            + values["amplitude"] * np.exp(-0.5 * ((x - values["center"]) / values["sigma"]) ** 2))


def fit_gaussian(x, y, options: GaussianOptions, cancelled: Callable[[], bool] = lambda: False):
    if not np.isfinite([options.xmin, options.xmax]).all() or options.xmin >= options.xmax:
        raise ValueError("Enter finite range bounds with minimum smaller than maximum.")
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    valid = np.isfinite(x) & np.isfinite(y) & (x >= options.xmin) & (x <= options.xmax)
    x, y = x[valid], y[valid]
    order = np.argsort(x)
    x, y = x[order], y[order]
    fixed = dict(options.fixed)
    if options.baseline == "none":
        fixed.update(baseline=0., slope=0.)
    elif options.baseline == "constant":
        fixed["slope"] = 0.
    free = [name for name in PARAMETERS if name not in fixed]
    if x.size <= len(free) or np.unique(x).size < max(3, len(free) + 1):
        raise ValueError("The range needs more distinct data points than free parameters.")
    if np.ptp(y) == 0:
        raise ValueError("A Gaussian peak cannot be identified in constant data.")
    reference = (options.xmin + options.xmax) / 2
    xscale, yscale = np.ptp(x), np.ptp(y)
    yoffset = float(np.median(y)) if options.baseline != "none" else 0.
    scales = np.array([yscale, xscale, xscale, yscale, yscale / xscale])
    offsets = np.array([0., reference, 0., yoffset, 0.])
    slope = (y[-1] - y[0]) / xscale if options.baseline == "linear" else 0.
    baseline = (y[0] + y[-1]) / 2 if options.baseline != "none" else 0.
    corrected = y - (baseline + slope * (x - reference))
    peak = np.argmax(corrected) if options.polarity == "peak" else np.argmin(corrected)
    amplitude = corrected[peak]
    sign = 1 if options.polarity == "peak" else -1
    if amplitude * sign <= 0:
        amplitude = sign * yscale
    half = sign * corrected >= abs(amplitude) / 2
    left = peak
    right = peak
    while left > 0 and half[left - 1]:
        left -= 1
    while right < x.size - 1 and half[right + 1]:
        right += 1
    sigma = max((x[right] - x[left]) / FWHM_FACTOR, xscale / (2 * x.size))
    guesses = dict(zip(PARAMETERS, (amplitude, x[peak], sigma, baseline, slope)))
    guesses.update(options.initial)
    guesses.update(fixed)
    physical = np.array([guesses[name] for name in PARAMETERS], dtype=float)
    lower = np.array([0. if sign > 0 else -np.inf, options.xmin, np.finfo(float).eps * xscale, -np.inf, -np.inf])
    upper = np.array([np.inf if sign > 0 else 0., options.xmax, np.inf, np.inf, np.inf])
    if not np.isfinite(physical).all() or np.any(physical < lower) or np.any(physical > upper):
        raise ValueError("Parameter values must be finite, sigma positive, center in range, and amplitude match peak/dip.")
    indices = [PARAMETERS.index(name) for name in free]
    normalized = (physical - offsets) / scales

    def unpack(parameters):
        current = normalized.copy()
        current[indices] = parameters
        return dict(zip(PARAMETERS, current * scales + offsets))

    def residual(parameters):
        if cancelled():
            raise FitCancelled()
        current = normalized.copy()
        current[indices] = parameters
        amplitude, center, sigma, baseline, slope = current
        z = (x - reference) / xscale
        return baseline + slope * z + amplitude * np.exp(-0.5 * ((z - center) / sigma) ** 2) - (y - yoffset) / yscale

    warnings = []
    covariance = np.zeros((5, 5))
    dof = x.size - len(free)
    if free:
        solution = least_squares(residual, normalized[indices],
                                 bounds=((lower - offsets)[indices] / scales[indices],
                                         (upper - offsets)[indices] / scales[indices]),
                                 max_nfev=3000, ftol=1e-10, xtol=1e-10, gtol=1e-10)
        if not solution.success:
            raise ValueError(f"Fit did not converge: {solution.message}")
        values = unpack(solution.x)
        _, singular, vectors = np.linalg.svd(solution.jac, full_matrices=False)
        reliable = singular[-1] > singular[0] * 1e-10
        if reliable:
            cov = (vectors.T / singular ** 2) @ vectors * np.sum(solution.fun ** 2) / dof
            covariance[np.ix_(indices, indices)] = cov * np.outer(scales[indices], scales[indices])
        else:
            covariance[np.ix_(indices, indices)] = np.nan
            warnings.append("Parameters are poorly identified; standard errors are unavailable. Widen the range or fix a parameter.")
        if np.any(solution.active_mask):
            warnings.append("A parameter reached a bound; local standard errors may be misleading.")
    else:
        residual(np.array([]))
        values = dict(zip(PARAMETERS, physical))
    residuals = y - evaluate_gaussian(x, values, reference)
    errors = {name: (float(np.sqrt(max(covariance[i, i], 0))) if np.isfinite(covariance[i, i]) else None)
              for i, name in enumerate(PARAMETERS)}
    values["fwhm"] = FWHM_FACTOR * values["sigma"]
    values["area"] = np.sqrt(2 * np.pi) * values["amplitude"] * values["sigma"]
    errors["fwhm"] = FWHM_FACTOR * errors["sigma"] if errors["sigma"] is not None else None
    gradient = np.array([values["sigma"], values["amplitude"]]) * np.sqrt(2 * np.pi)
    area_cov = covariance[np.ix_([0, 2], [0, 2])]
    errors["area"] = float(np.sqrt(max(gradient @ area_cov @ gradient, 0))) if np.isfinite(area_cov).all() else None
    if min(values["center"] - x.min(), x.max() - values["center"]) < 2 * values["sigma"]:
        warnings.append("The range does not cover both tails to 2 sigma; width and baseline may be correlated.")
    return GaussianResult(options, values, errors, covariance, x, y, residuals, reference,
                          float(np.sqrt(np.mean(residuals ** 2))),
                          float(1 - np.sum(residuals ** 2) / np.sum((y - y.mean()) ** 2)),
                          dof, warnings)
