"""Exercise an installed release, from any working directory, with isolated user state."""
import argparse
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dev", action="store_true", help="Exercise developer-mode startup")
    parser.add_argument("--extension", action="append", default=[], help="Additional expected extension key")
    options = parser.parse_args()
    with TemporaryDirectory(prefix="goldcoin-smoke-") as directory:
        root = Path(directory)
        for variable, folder in (("XDG_CONFIG_HOME", "config"), ("XDG_DATA_HOME", "data"),
                                 ("XDG_CACHE_HOME", "cache"), ("MPLCONFIGDIR", "mpl")):
            os.environ[variable] = str(root / folder)
        from PyQt6.QtCore import QTimer
        from PyQt6.QtWidgets import QApplication, QFileDialog
        from app.config.paths import AppPaths, resource_path
        from app.controllers.main_controller import MainController
        from app.config.repo import TomlConfigRepository
        import app
        import main as entry
        errors = []
        application = QApplication([])
        application.setApplicationName("GoldCoin")
        paths = AppPaths(root / "settings.toml", root / "data", root / "cache")
        controller = MainController(application, paths)
        controller.show()
        application.processEvents()
        assert set(controller.extensions) == {"gaussian", "baseline", "fourier", *options.extension}
        assert not controller.extension_host.errors
        sample = resource_path("app/simulations/exp/exp_data/AuNP_13nm.dat")
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(sample), "")):
            controller.controller_exp.upload_path()
        assert controller.controller_exp.success_upload
        controller.controller_exp.plot_simulation()
        combo = controller.controller_lit.element_dropbox
        for index in range(combo.count()):
            combo.setCurrentIndex(index)
            controller.controller_lit.plot_simulation()
        manager = controller.view.main_figure.manager_lines
        assert len(manager.get_all_bundles()) >= combo.count() + 1
        line = next(manager.iter_lines())
        manager.set_selected_lines([line.id_line])
        controller.view.main_figure.draw()
        controller.view.main_figure.figure.savefig(root / "figure.png")
        assert (root / "figure.png").stat().st_size > 1000
        project = controller.controller_project
        assert project.save_to(root / "session.goldcoin")
        count = len(manager.get_all_bundles())
        assert project.new_project()
        assert project.load_from(root / "session.goldcoin")
        assert len(manager.get_all_bundles()) == count
        controller.store.set_section("ui", controller.store.current().ui.updated(font_size=13))
        assert TomlConfigRepository(paths.config_file).load().ui.font_size == 13
        project.dirty = False
        assert controller.view.close()
        application.processEvents()
        del controller
        closed = []
        def close_windows():
            for widget in QApplication.topLevelWidgets():
                closed.append(widget.close())
        path_factory = "build_app_paths_dev" if options.dev else "build_app_paths"
        unused_factory = "build_app_paths" if options.dev else "build_app_paths_dev"
        with patch.object(sys, "argv", ["goldcoin", *(["--dev"] if options.dev else [])]), \
             patch.object(entry, "QApplication", return_value=application), \
             patch.object(entry, path_factory, return_value=paths) as selected_paths, \
             patch.object(entry, unused_factory, side_effect=AssertionError("Wrong application data directory")), \
             patch.object(entry, "handle_exception", side_effect=lambda *args: errors.append(str(args[1]))):
            QTimer.singleShot(250, close_windows)
            QTimer.singleShot(5000, application.quit)
            assert entry.main() == 0
        selected_paths.assert_called_once_with()
        assert closed and all(closed), "A window refused clean shutdown"
        assert not errors, errors
        assert (paths.data_dir / "logs" / "app.log").exists()
        print(f"{'Developer' if options.dev else 'Installed release'} smoke passed: {app.__file__}")


if __name__ == "__main__":
    main()
