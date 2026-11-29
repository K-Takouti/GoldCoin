import numpy as np
import miepython


def sphere_efficiencies(wavelength_nm, radius_nm, refractive_index, medium_index=1.0, *, cancelled=None):
    wavelength_nm = np.asarray(wavelength_nm, dtype=float)
    refractive_index = np.asarray(refractive_index, dtype=complex)
    if not np.isfinite(radius_nm) or radius_nm <= 0:
        raise ValueError("Particle radius must be finite and positive.")
    if not np.isfinite(medium_index) or medium_index <= 0:
        raise ValueError("The nonabsorbing medium must have a finite, positive refractive index.")
    if not np.isfinite(wavelength_nm).all() or np.any(wavelength_nm <= 0):
        raise ValueError("Vacuum wavelengths must be finite and positive.")
    if not np.isfinite(refractive_index).all() or np.any(refractive_index.real < 0) or np.any(refractive_index.imag < 0):
        raise ValueError("Passive optical constants must use n + i*k with finite, nonnegative n and k.")
    relative_index = np.conjugate(refractive_index) / medium_index
    size_parameter = 2 * np.pi * radius_nm * medium_index / wavelength_nm
    if cancelled is not None:
        relative_index, size_parameter = np.broadcast_arrays(relative_index, size_parameter)
        output = np.empty((4, size_parameter.size))
        for start in range(0, size_parameter.size, 1024):
            if cancelled():
                raise InterruptedError("Simulation cancelled")
            stop = start + 1024
            output[:, start:stop] = miepython.efficiencies_mx(
                relative_index.ravel()[start:stop], size_parameter.ravel()[start:stop])
        return tuple(output.reshape((4, *size_parameter.shape)))
    return miepython.efficiencies_mx(relative_index, size_parameter)
