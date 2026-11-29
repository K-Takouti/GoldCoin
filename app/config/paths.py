from pathlib import Path
import os
import re
import sys
from dataclasses import dataclass, fields

from PyQt6.QtCore import QStandardPaths


def _safe_dir_name(name: str) -> str:
    ''' Turn a string into a safe folder name. '''
    name = name.strip()
    name = re.sub(r"[^\w.-]+", "_", name)
    return name or "app"

def resource_path(path_from_root: str):
    """ Returns the path to a resource, whether running as a script or PyInstaller bundle. """
    if hasattr(sys, "_MEIPASS"):
        base_path = Path(sys._MEIPASS)                  # PyInstaller sets  _MEIPASS to the temp folder with bundled files
    else:
        base_path = Path(__file__).resolve().parents[2]  # go up to project root: app/config/paths.py → project root
    return base_path / path_from_root

def user_config_dir(*, app_name: str) -> Path:
    """ Returns the per-user config directory path (not the file). """
    # --- Windows
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA")  # Roaming
        if base:
            return Path(base) / _safe_dir_name(app_name)
        return Path.home() / "AppData" / "Roaming" / _safe_dir_name(app_name)
    # --- Apple
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / _safe_dir_name(app_name)
    # --- Linux
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg) / _safe_dir_name(app_name)
    return Path.home() / ".config" / _safe_dir_name(app_name)

def user_settings_path(
    *,
    app_name: str,
    filename: str = "config.toml",
    env_override: str | None = None,
) -> Path:
    """
    Returns full path to settings TOML.
    env_override: if set and that env var exists, it can point to a file path.
    """
    if env_override:
        p = os.environ.get(env_override)
        if p:
            return Path(p).expanduser()
    return user_config_dir(app_name=app_name) / filename


@dataclass(frozen=True, slots=True)
class AppPaths:
    # --- App config
    config_file     : Path
    data_dir        : Path
    cache_dir       : Path

    def ensure_dirs(self) -> None:
        self.config_file.parent.mkdir(parents=True, exist_ok=True)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def __repr__(self) -> str:
        pos_break = 20

        return "\n".join(
            f"{field.name}{ (pos_break - len(field.name))*" "}: {getattr(self, field.name)}"
            for field in fields(self))


def documents_directory() -> str:
    return QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)


def build_app_paths(*, filename: str = "config.toml") -> AppPaths:
    return AppPaths(
        config_file=Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation)) / filename,
        data_dir=Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)),
        cache_dir=Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)),
    )


def build_app_paths_dev(*, filename: str = "config.toml") -> AppPaths:
    """
    Development paths:
    GoldCoin/
        └─ app/
           └─ .dev/
                ├─ config/
                ├─ data/
                └─ cache/
        
    """
    app_root        = Path(__file__).resolve().parents[1]
    dev_root        = app_root / ".dev"

    return AppPaths(
        # --- App config
        config_file = dev_root / "config" / filename,
        data_dir    = dev_root / "data",
        cache_dir   = dev_root / "cache",
    )
