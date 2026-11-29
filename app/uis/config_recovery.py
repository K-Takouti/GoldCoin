from PyQt6.QtWidgets import QMessageBox

from app.config.errors import ConfigError


class StartupCancelled(Exception):
    pass


def bootstrap_config(store, repository):
    try:
        return store.bootstrap()
    except ConfigError as error:
        buttons = QMessageBox.StandardButton
        answer = QMessageBox.warning(
            None, "Preferences could not be loaded",
            f"{error}\n\nStart with default preferences? Your current preferences file will be "
            "preserved in a separate backup before defaults are saved.",
            buttons.Yes | buttons.Cancel, buttons.Cancel)
        if answer != buttons.Yes:
            raise StartupCancelled() from error
        config = repository.reset_with_backup()
        return store.replace_all(config, persist=False, emit=False)
