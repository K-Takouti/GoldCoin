from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from app.diagnostics import diagnostics
from app.config.paths import AppPaths
from app.config.repo import TomlConfigRepository
from app.config.store import ConfigStore
from app.extensions.host import ExtensionHost
from app.controllers.controller_config import ControllerConfig
from app.controllers.controller_exp import ControllerExp
from app.controllers.controller_fig import ControllerFigure
from app.controllers.controller_lit import ControllerLit
from app.controllers.controller_menu import ControllerMenu
from app.controllers.controller_panel import ControllerPanel
from app.controllers.controller_project import ControllerProject
from app.controllers.theme_manager import ManagerTheme
from app.simulations.manager_simulations import ManagerSimulation
from app.uis.main_gui import MainView
from app.uis.config_recovery import bootstrap_config


class MainController:
    def __init__(self, app: QApplication, paths: AppPaths):
        self.app = app
        self.paths = paths
        paths.ensure_dirs()
        self.repository = TomlConfigRepository(
            paths.config_file,
            autosave_after_migrate=True,
            backup_on_migrate=True,
        )
        self.store = ConfigStore(self.repository)
        bootstrap_config(self.store, self.repository)
        self._configure_diagnostics(self.store.current())
        self.store.configChanged.connect(self._configure_diagnostics)

        self.sim_manager = ManagerSimulation(config_provider=self.store.current, config_changed=self.store.configChanged, config_setter=self.store.replace_all)
        self.view = MainView()
        self.controller_config = ControllerConfig(store=self.store, view=self.view)
        self.controller_exp = ControllerExp(self.view, self.sim_manager)
        self.controller_lit = ControllerLit(self.view, self.sim_manager)
        self.extension_host = ExtensionHost(self.view, self.store)
        self.extensions = self.extension_host.controllers
        self.controller_fig = ControllerFigure(self.store, self.view)
        self.controller_panel = ControllerPanel(self.view, store=self.store)
        self.controller_menu = ControllerMenu(
            self.view, self.controller_config, self.controller_exp, self.controller_fig, self.controller_lit,
        )
        self.controller_project = ControllerProject(
            self.view, self.store, self.controller_exp, self.controller_lit,
            self.extension_host, paths.data_dir / "session.autosave.goldcoin",
            simulation_manager=self.sim_manager,
        )
        self.theme_manager = ManagerTheme(app=app, store=self.store, root=self.view)

    def _configure_diagnostics(self, config):
        diagnostics.reporting_dsn = config.behavior.reporting_dsn

    def show(self):
        self.view.show()
        QTimer.singleShot(0, self.controller_project.offer_recovery)
