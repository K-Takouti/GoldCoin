# config/store.py
from PyQt6.QtCore import QObject, pyqtSignal

from .models.model_app import AppConfig
from .repo import ConfigRepository


class ConfigStore(QObject):
    """ Single source of truth in memory + Qt event publisher. """

    configChanged   = pyqtSignal(object)                # AppConfig
    saveFailed      = pyqtSignal(str, object)           # message, exception

    def __init__(self, repo: ConfigRepository, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._repo = repo
        self._cfg: AppConfig | None = None


    def bootstrap(self) -> AppConfig:
        cfg = self._repo.load()
        self._cfg = cfg
        return cfg

    def current(self) -> AppConfig:
        ''' Get current AppConfig '''
        if self._cfg is None:
            raise RuntimeError("ConfigStore not bootstrapped. Call bootstrap() first.")
        return self._cfg

    def set_section(self, name: str, section: object) -> AppConfig:
        current = self.current()
        current_section = getattr(current, name)

        if not isinstance(section, type(current_section)):
            raise TypeError(
                f"{name} must be {type(current_section).__name__}, "
                f"got {type(section).__name__}"
            )

        if section == current_section:
            return current

        new_cfg = current.updated(**{name: section})
        self._commit(new_cfg)
        return new_cfg

    def reload_from_disk(self, *, emit: bool = True) -> AppConfig:
        cfg = self._repo.load()
        self._cfg = cfg
        if emit:
            self._emit(cfg)
        return cfg

    def replace_all(self, cfg: AppConfig, *, persist: bool = True, emit: bool = True) -> AppConfig:
        if persist:
            self._save_or_raise(cfg)
        self._cfg = cfg
        if emit:
            self._emit(cfg)
        return cfg

    def _commit(self, new_cfg: AppConfig) -> None:
        self._save_or_raise(new_cfg)
        self._cfg = new_cfg
        self._emit(new_cfg)

    def _emit(self, cfg: AppConfig) -> None:
        self.configChanged.emit(cfg)


    def _save_or_raise(self, cfg: AppConfig) -> None:
        try:
            self._repo.save(cfg)
        except Exception as e:
            self.saveFailed.emit("Failed to save configuration", e)
            raise
