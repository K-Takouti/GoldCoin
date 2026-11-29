from PyQt6.QtWidgets import QApplication

from app.controllers.theme_appliers import apply_ui_theme
from app.config.models.model_app import AppConfig
from app.config.store import ConfigStore
from app.uis.main_gui import MainView


class ManagerTheme:
    def __init__(self, app: QApplication, store: ConfigStore, root: MainView):
        self._app = app
        self._store = store
        self._root = root
        self._applied_ui = None
        store.configChanged.connect(self._on_config_changed)
        self._on_config_changed(store.current())

    def _on_config_changed(self, cfg: AppConfig) -> None:
        if cfg.ui == self._applied_ui:
            return
        apply_ui_theme(self._app, self._root, cfg.ui.theme, cfg.ui)
        self._applied_ui = cfg.ui
