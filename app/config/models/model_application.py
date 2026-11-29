from dataclasses import dataclass

from app.config.config_enums import LogLevel
from app.config.errors import ConfigValidationError
from .base import ConfigBase


@dataclass(frozen=True, slots=True, kw_only=True)
class SavingConfig(ConfigBase):
    confirm_overwrite: bool = True
    autosave_enabled: bool = False
    autosave_interval_seconds: int = 300
    backup_on_save: bool = True
    backup_count: int = 5

    def __post_init__(self) -> None:
        ConfigBase.__post_init__(self)
        if self.autosave_interval_seconds < 1 or self.backup_count < 1:
            raise ConfigValidationError("saving interval and backup count must be positive")


@dataclass(frozen=True, slots=True, kw_only=True)
class PathsConfig(ConfigBase):
    # TODO: Resolve empty dialog directories from remembered locations or platform defaults.
    # TODO: Resolve an empty literature directory from the bundled catalog path.
    import_directory: str = ""
    export_directory: str = ""
    project_directory: str = ""
    literature_data_directory: str = ""
    remember_last_directory: bool = True


@dataclass(frozen=True, slots=True, kw_only=True)
class BehaviorConfig(ConfigBase):
    reporting_dsn: str = "https://e590e1be4c1e4e17919374cb93cc3be8@app.glitchtip.com/29198"
    confirm_exit_with_unsaved_changes: bool = True
    confirm_remove_results: bool = True
    recent_file_limit: int = 10
    log_level: LogLevel = LogLevel.INFO
    log_retention_days: int = 14

    def __post_init__(self) -> None:
        ConfigBase.__post_init__(self)
        if self.recent_file_limit < 0 or self.log_retention_days < 1:
            raise ConfigValidationError("behavior requires a nonnegative recent-file limit and positive log retention")
