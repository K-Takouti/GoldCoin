from app.diagnostics import diagnostics
################################################################
#                          Setting                             #
################################################################
from PyQt6.QtWidgets import QMessageBox

from app.config.store import ConfigStore
from app.uis.dialogs.settings_dialog import SettingsDialog



class ControllerConfig:
    ''' Coordinates user actions with the App State'''
    def __init__(self, store: ConfigStore, view):
        self._store = store
        self._view = view

        # ---- connecting
        self._view.settings_icon.clicked.connect(self.open_settings)


    # --------------------------------------- Methodes
    def open_settings(self) -> None:
        dialog = SettingsDialog(    initial_config  = self._store.current(),
                                    parent          = self._view)

        result = dialog.exec()
        dialog.deleteLater()
        if result:
            cfg_updated = dialog.result_config()
            try:
                if cfg_updated != self._store.current():
                    self._store.replace_all(cfg_updated)
            except Exception as e:
                diagnostics.capture(e)
                QMessageBox.critical(self._view, "Save failed", str(e))
 



