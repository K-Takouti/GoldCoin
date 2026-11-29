''' This is the one place that defines “what should exist” and “what are the initial config values”.'''
''' It prevents “missing key” bugs and makes config evolution (new fields, renamed fields) manageable. '''

# =========================
# config/defaults.py
# =========================

from typing import Final
from app.config.models.model_app import AppConfig, CURRENT_CONFIG_VERSION

# Single source of truth: re-export the model's current schema version.
CONFIG_VERSION: Final[int] = CURRENT_CONFIG_VERSION


def default_config() -> AppConfig:
    """ Factory defaults (policy defaults) for your app. """
    return AppConfig()

