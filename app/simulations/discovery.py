from importlib import import_module
from inspect import isclass
from pkgutil import walk_packages

from app.simulations.base_simulation import BaseSimulation


def discover_simulations(package_name):
    package = import_module(package_name)
    found = {}
    for info in walk_packages(package.__path__, package.__name__ + "."):
        if not info.name.endswith(".model"):
            continue
        module = import_module(info.name)
        for model in vars(module).values():
            if (isclass(model) and issubclass(model, BaseSimulation)
                    and model.__module__ == module.__name__ and model.widget_name):
                if model.widget_name in found:
                    raise ValueError(f"Duplicate simulation identifier: {model.widget_name}")
                found[model.widget_name] = model
    return found
