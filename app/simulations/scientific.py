import numpy as np

from app.simulations.lit.optics import sphere_efficiencies


def material_grid(wavelengths, index, count):
    if not np.all(np.diff(wavelengths) > 0):
        raise ValueError("Material wavelengths must be strictly increasing.")
    grid = np.linspace(wavelengths[0], wavelengths[-1], count)
    return grid, np.interp(grid, wavelengths, index)


def extinction_absorbance(wavelength_nm, radius_nm, index, medium_index, number_density_um3, path_mm, *, cancelled=None):
    if number_density_um3 < 0 or path_mm < 0:
        raise ValueError("Number density and path length must be nonnegative.")
    qext = sphere_efficiencies(wavelength_nm, radius_nm, index, medium_index, cancelled=cancelled)[0]
    return qext * np.pi * radius_nm**2 * number_density_um3 * path_mm * 1e-3 / np.log(10)


def maxwell_garnett_permittivity(index, medium_index, fraction):
    if medium_index <= 0 or not 0 <= fraction < 1:
        raise ValueError("Require positive host index and volume fraction 0 <= f < 1; scientifically use f << 1.")
    host = medium_index**2
    index = np.asarray(index, dtype=complex)
    if not np.isfinite(index).all() or np.any(index.real < 0) or np.any(index.imag < 0):
        raise ValueError("Passive optical constants must use finite n+i*k with n, k >= 0.")
    epsilon = index**2
    if fraction == 0:
        return np.full_like(epsilon, host)
    denominator = epsilon + 2*host - fraction*(epsilon-host)
    if np.any(denominator == 0):
        raise ValueError("The lossless Maxwell–Garnett pole has no finite effective permittivity.")
    return host * (epsilon + 2*host + 2*fraction*(epsilon-host)) / denominator


def effective_absorbance(wavelength_nm, index, medium_index, fraction, path_mm):
    if path_mm < 0:
        raise ValueError("Path length must be nonnegative.")
    epsilon = maxwell_garnett_permittivity(index, medium_index, fraction)
    return 4*np.pi*np.sqrt(epsilon).imag / np.asarray(wavelength_nm) * path_mm*1e6 / np.log(10)


def scale_absorbance(absorbance, concentration_ratio, path_ratio):
    if concentration_ratio < 0 or path_ratio < 0:
        raise ValueError("Concentration and path ratios must be nonnegative.")
    return np.asarray(absorbance) * concentration_ratio * path_ratio


def mix_absorbance(first, second, volume_fraction, path_ratio):
    if not 0 <= volume_fraction <= 1 or path_ratio < 0:
        raise ValueError("Require mixing fraction between 0 and 1 and nonnegative path ratio.")
    return (volume_fraction*np.asarray(first) + (1-volume_fraction)*np.asarray(second))*path_ratio
