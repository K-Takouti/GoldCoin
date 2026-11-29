# --- Entrancy point of the application
from __future__ import annotations
import argparse
from pathlib import Path
import sys

from PyQt6.QtWidgets import QApplication

from app.config.paths import build_app_paths, build_app_paths_dev
from app.controllers.main_controller import MainController

from app.uis.error_handler import handle_exception, install_error_handling
from app.uis.config_recovery import StartupCancelled
from app.version import APP_VERSION
from app.diagnostics import diagnostics



def main() -> int:

    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--dev", action="store_true", help="Use isolated source-development settings and data")
    options, qt_args = parser.parse_known_args()
    if options.dev and (getattr(sys, "frozen", False)
                        or not (Path(__file__).resolve().parent / "pyproject.toml").is_file()):
        parser.error("Developer mode requires a source installation.")

    app = QApplication([sys.argv[0], *qt_args])
    app.setApplicationName("GoldCoin")
    app.setApplicationVersion(APP_VERSION)
    install_error_handling(app)

    try:
        if sys.platform == "win32" and getattr(sys, "frozen", False):
            from app.windows import register_installer_mutex
            register_installer_mutex()
        paths = build_app_paths_dev() if options.dev else build_app_paths()
        diagnostics.configure(paths.data_dir / "logs" / "app.log")
        paths.ensure_dirs()
        controller = MainController(app, paths)
        controller.show()
        return app.exec()

    except StartupCancelled:
        return 0
    except Exception as e:
        handle_exception(type(e), e, e.__traceback__)
        app.processEvents()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
