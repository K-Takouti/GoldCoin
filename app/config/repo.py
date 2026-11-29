'''
The repo is the part that knows:

where the config file is
how to read TOML
how to write TOML
how to migrate old file versions
how to turn file data into AppConfig
how to turn AppConfig back into file data

TOML file <-> Repository <-> AppConfig <-> ConfigStore <-> Managers/Controllers/View


On load
It should:

open the file
read TOML
migrate old format if needed
build AppConfig
return AppConfig

On save
It should:

take AppConfig
validate it
convert it to dict
write TOML safely


'''

# =========================
# config/repo.py
# =========================
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Protocol, Callable
import os
import shutil
import tempfile
import time
from uuid import uuid4

import tomli_w

from .errors import ConfigIOError

# stdlib TOML reader on 3.11+, tomli fallback for older
try:
    import tomllib  # py>=3.11
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib  # type: ignore

from .models.model_app import AppConfig
from .defaults import CONFIG_VERSION, default_config
from .migrate import migrate, read_version, migrate_v0_to_v1, migrate_v1_to_v2, migrate_v2_to_v3, migrate_v3_to_v4


''' 
Protocol : we are telling the type checker:
any object is acceptable as a Configrepository
as long as it has load() and save() with the right signatures
'''

MIGRATION_STEPS = {
    0: migrate_v0_to_v1,
    1: migrate_v1_to_v2,
    2: migrate_v2_to_v3,
    3: migrate_v3_to_v4,
}

class ConfigRepository(Protocol):
    ''' Any class that acts like a config repository should provide these two methods '''
    def load(self) -> AppConfig: ...            # Ellipsis (instead of pass)
    def save(self, cfg: AppConfig) -> None: ...


@dataclass(slots=True)
class TomlConfigRepository(ConfigRepository):
    path                    : Path
    defaults_factory        : Callable[[], AppConfig]   = default_config
    autosave_after_migrate  : bool                      = True
    backup_on_migrate       : bool                      = True
    _ENCODING               : str                       = "utf-8"

    def __post_init__(self) -> None:
        self.path = Path(self.path)

    def load(self) -> AppConfig:
        defaults = self.defaults_factory()

        # First run : Materialize defaults on disk
        if not self.path.exists():
            self.save(defaults)
            return defaults

        raw = self._read_toml(self.path)


        from_version = read_version(raw)
        migrated_raw, changed = migrate(
            raw, from_version=from_version, to_version=CONFIG_VERSION,
            steps=MIGRATION_STEPS,
        )
        cfg = AppConfig.from_mapping(migrated_raw)
        if changed and self.autosave_after_migrate:
            if self.backup_on_migrate:
                self._backup_existing_file(self.path, from_version=from_version)
            self.save(cfg)
        return cfg

    def save(self, cfg: AppConfig) -> None:
        self._write_raw_toml(self.path, cfg.to_dict())

    def reset_with_backup(self) -> AppConfig:
        if self.path.exists():
            backup = self.path.with_name(f"{self.path.name}.recovery-{uuid4().hex}.bak")
            shutil.copy2(self.path, backup)
        cfg = self.defaults_factory()
        self.save(cfg)
        return cfg


    # -------------------------------------------------- Internals
    def _read_toml(self, path: Path) -> Mapping[str, Any]:
        try:
            with path.open("rb") as f:
                data = tomllib.load(f)
        except FileNotFoundError:
            return {}
        except Exception as e:
            raise ConfigIOError(f"Failed to read TOML: {path} ({e})") from e

        if not isinstance(data, Mapping):
            raise ConfigIOError(f"Root of {path} must be a TOML table/object")
        return data
    
    def _atomic_write(self, path: Path, payload: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)

        tmp_name = None
        try:
            fd, tmp_name = tempfile.mkstemp(
                prefix=path.name + ".",
                suffix=".tmp",
                dir=str(path.parent),
            )

            with os.fdopen(fd, "wb") as f:
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())

            os.replace(tmp_name, path)

            # Do not fsync the directory on Windows.
            if os.name != "nt":
                dir_fd = os.open(str(path.parent), os.O_RDONLY)
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)

        except Exception as e:
            if tmp_name:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
            raise ConfigIOError(f"Failed to write config atomically: {path} ({e})") from e

    def _write_raw_toml(self, path: Path, raw: Mapping[str, Any]) -> None:
        data = _strip_none(dict(raw))
        payload = tomli_w.dumps(data).encode(self._ENCODING)
        self._atomic_write(path, payload)

    def _backup_existing_file(self, path: Path, *, from_version: int) -> Path | None:
        if not path.exists():
            return None

        stamp = time.strftime("%Y%m%d-%H%M%S")
        backup_path = path.with_name(
            f"{path.stem}.v{from_version}.bak.{stamp}{path.suffix}"
        )

        try:
            shutil.copy2(path, backup_path)
        except Exception as e:
            raise ConfigIOError(f"Failed to create migration backup: {backup_path} ({e})") from e

        return backup_path

def _strip_none(v: Any) -> Any:
    """ clean nested dict/list data by deleting all None values before writing to TOML """
    if isinstance(v, Mapping):
        out: dict[str, Any] = {}
        for k, val in v.items():
            if val is None:
                continue
            out[k] = _strip_none(val)
        return out
    if isinstance(v, list):
        return [_strip_none(x) for x in v if x is not None]
    return v
