from itertools import product
from math import ceil, prod

import numpy as np


def step_count(parameter):
    lower, upper, step = parameter.min, parameter.max, parameter.step
    if not np.isfinite(lower):
        raise ValueError(f"{parameter.label_text}: minimum must be finite.")
    if upper is None or step is None:
        return 1
    if not np.isfinite([upper, step]).all() or step <= 0 or upper <= lower:
        raise ValueError(f"{parameter.label_text}: step must be positive and max must exceed min.")
    count = (upper - lower) / step
    if not np.isfinite(count):
        raise ValueError(f"{parameter.label_text}: range is too large.")
    return max(1, ceil(np.nextafter(count, -np.inf)))


def sample_steps(parameter, limit):
    count = step_count(parameter)
    if count > limit:
        raise ValueError(f"{parameter.label_text}: range exceeds the configured limit of {limit} curves.")
    if parameter.max is None or parameter.step is None:
        return np.array([parameter.min])
    return parameter.min + parameter.step * np.arange(count)


def normal_count(parameter):
    mean = parameter.mean if parameter.mean is not None else parameter.init_val
    if not np.isfinite(mean):
        raise ValueError(f"{parameter.label_text}: mean must be finite.")
    if parameter.sigma is None or parameter.num is None:
        return 1
    if type(parameter.num) is not int or parameter.num < 1:
        raise ValueError(f"{parameter.label_text}: sample count must be a positive integer.")
    if not np.isfinite(parameter.sigma) or parameter.sigma < 0:
        raise ValueError(f"{parameter.label_text}: sigma must be finite and nonnegative.")
    return parameter.num


def sample_normal(parameter, limit, *, rng=None):
    if normal_count(parameter) > limit:
        raise ValueError(f"{parameter.label_text}: sample count exceeds the configured limit of {limit} curves.")
    mean = parameter.mean if parameter.mean is not None else parameter.init_val
    if parameter.sigma is None or parameter.num is None:
        return np.array([mean])
    normal = np.random.normal if rng is None else rng.normal
    return normal(loc=mean, scale=parameter.sigma, size=parameter.num)


def parameter_combinations(parameters, limit):
    if prod(map(len, parameters.values())) > limit:
        raise ValueError(f"Parameter combinations exceed the configured limit of {limit} curves.")
    for values in product(*parameters.values()):
        yield {name: np.array([value]) for name, value in zip(parameters, values)}
