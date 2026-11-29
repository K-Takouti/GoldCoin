from collections.abc import Callable
from dataclasses import dataclass
from importlib.metadata import entry_points
from pathlib import Path

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QWidget

from app.extensions.api import ExtensionContext, ExtensionController


@dataclass(frozen=True)
class ExtensionDefinition:
    key: str
    title: str
    icon: str | Path | QIcon
    create_view: Callable[[], QWidget]
    create_controller: Callable[[ExtensionContext, QWidget], ExtensionController]


def load_extensions(report_error):
    definitions = []
    keys = set()
    for entry in sorted(entry_points(group="goldcoin.extensions"), key=lambda entry: entry.name):
        try:
            definition = entry.load()
            if not isinstance(definition, ExtensionDefinition):
                raise TypeError("Entry point must export an ExtensionDefinition instance.")
            if not definition.key or definition.key in keys:
                raise ValueError(f"Duplicate or empty extension key: {definition.key!r}")
            keys.add(definition.key)
            definitions.append(definition)
        except Exception as error:
            report_error(entry.name, error)
    return tuple(definitions)
