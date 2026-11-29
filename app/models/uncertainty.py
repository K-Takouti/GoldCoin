from dataclasses import dataclass

import numpy as np


@dataclass
class EnsembleSpread:
    standard_deviation: np.ndarray
    sample_count: int
    method: str = "Gaussian ensemble sample SD (ddof=1); not SEM or a confidence interval"


def ensemble_spread(samples):
    samples = np.asarray(samples, dtype=float)
    if samples.ndim != 2 or len(samples) < 2:
        raise ValueError("Ensemble spread requires at least two curves on the same sample grid.")
    return samples.mean(axis=0), EnsembleSpread(samples.std(axis=0, ddof=1), len(samples))
