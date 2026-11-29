class ConfigError(ValueError):
    """Base class for config-related failures."""

class ConfigValidationError(ConfigError):
    """Invalid config value or config shape."""

class ConfigIOError(ConfigError):
    """Config file read/write failure."""

class ConfigMigrationError(ConfigError):
    """Config migration failure."""