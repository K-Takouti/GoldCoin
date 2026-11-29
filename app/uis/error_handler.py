import sys
import threading

from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtWidgets import QApplication, QMessageBox

from app.diagnostics import diagnostics, exception_details


class ErrorPresenter(QObject):
    requested = pyqtSignal(str)

    def __init__(self, app):
        super().__init__(app)
        self.active = False
        self.requested.connect(self.show, Qt.ConnectionType.QueuedConnection)

    def show(self, details):
        if self.active:
            return
        self.active = True
        try:
            msg = QMessageBox(QApplication.activeWindow())
            msg.setIcon(QMessageBox.Icon.Critical)
            msg.setWindowTitle('Unexpected error')
            msg.setText('GoldCoin could not complete an operation.')
            msg.setInformativeText(f'Use Report a problem to review and send diagnostics, or save a ZIP.\nLocal logs: {diagnostics.log_path or "unavailable"}')
            msg.setDetailedText(details)
            report = msg.addButton('Report a problem…', QMessageBox.ButtonRole.ActionRole)
            msg.addButton(QMessageBox.StandardButton.Close)
            msg.exec()
            if msg.clickedButton() is report:
                report_problem(error_details=details)
        except Exception as error:
            diagnostics.fallback(details + '\nReporting UI failed:\n' + exception_details(error))
        finally:
            self.active = False


_presenter = None


def install_error_handling(app):
    global _presenter
    _presenter = ErrorPresenter(app)
    sys.excepthook = handle_exception
    threading.excepthook = lambda args: handle_exception(args.exc_type, args.exc_value, args.exc_traceback)


def handle_exception(exc_type, exc_value, exc_tb):
    details = diagnostics.capture(exc_value)
    if details is not None and _presenter is not None:
        _presenter.requested.emit(details)


def report_problem(parent=None, *, error_details=None):
    try:
        from app.uis.dialogs.report_dialog import ReportDialog
        ReportDialog(parent, error_details=error_details).exec()
    except Exception as error:
        original = diagnostics.last_error if error_details is None else error_details
        diagnostics.fallback(original + '\nReporting UI failed:\n' + exception_details(error))
        try:
            QMessageBox.warning(parent, 'Reporting unavailable', f'The reporting dialog could not open ({type(error).__name__}). Restart GoldCoin and try again. Details were recorded in the local log:\n{diagnostics.log_path or "logging unavailable"}')
        except Exception:
            pass
