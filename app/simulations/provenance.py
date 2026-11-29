from copy import deepcopy
from dataclasses import asdict
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version
from platform import python_version

from app.version import APP_VERSION


@lru_cache(maxsize=1)
def runtime_versions():
    versions = {"python": python_version(), "goldcoin": APP_VERSION}
    for package in ("numpy", "scipy", "miepython"):
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            versions[package] = None
    return versions


def capture_provenance(simulation, samples):
    return {
        "model": simulation.widget_name,
        "model_version": simulation.model_version,
        "implementation": f"{type(simulation).__module__}.{type(simulation).__qualname__}",
        "runtime_versions": dict(runtime_versions()),
        "description": simulation.description,
        "source": deepcopy(simulation.source_data()),
        "output_units": dict(simulation.output_units),
        "parameter_units": dict(simulation.parameter_units),
        "interpolation": {**asdict(simulation.spline),
                          "name": getattr(simulation, "interpolation_method", simulation.spline.name)},
        "sampling": {
            parameter.name: {
                "mode": "normal" if simulation._flag_mode and parameter.mode_gauss else "steps",
                "values": samples[parameter.name].copy(),
            }
            for parameter in simulation.parameters
        },
    }
