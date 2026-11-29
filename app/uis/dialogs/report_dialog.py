from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QLabel,
                            QPlainTextEdit, QPushButton, QTabWidget, QVBoxLayout)
from urllib.parse import urlsplit

from PyQt6.QtCore import Qt, QObject, QRunnable, QThreadPool, pyqtSignal

from app.diagnostics import diagnostics, redact


class DeliverySignals(QObject):
    finished = pyqtSignal(str, str)


class ReportWorker(QRunnable):
    def __init__(self, dsn, files):
        super().__init__()
        self.dsn, self.files = dsn, files
        self.signals = DeliverySignals()

    def run(self):
        try:
            from app.reporting import send_report, ReportDeliveryError
        except ImportError as error:
            from app.diagnostics import exception_details
            diagnostics.fallback(exception_details(error))
            self.signals.finished.emit('', 'Online reporting dependencies are missing. Update or reinstall GoldCoin. You can still save a ZIP.')
            return
        try:
            report_id = send_report(self.dsn, self.files)
        except ReportDeliveryError as error:
            self.signals.finished.emit('', str(error))
        except Exception as error:
            from app.diagnostics import exception_details
            diagnostics.fallback(exception_details(error))
            self.signals.finished.emit('', 'Could not send the report. Please restart GoldCoin and try again, or save a ZIP.')
        else:
            self.signals.finished.emit(report_id, '')


class ReportDialog(QDialog):
    def __init__(self, parent=None, *, error_details=None):
        super().__init__(parent)
        self.setWindowTitle('Report a problem')
        self.resize(740, 650)
        layout = QVBoxLayout(self)
        self.dsn = diagnostics.reporting_dsn
        self.worker = None
        self.sent = False
        host = urlsplit(self.dsn).hostname if self.dsn else None
        self.instructions = QLabel(
            (f'Reports go to GoldCoin’s maintainers via {host}.' if host else
             'Online reporting is unavailable. You can still save diagnostics locally.')
            + '\nDescribe the problem, review the tabs, then click Send report. '
            'Nothing is uploaded before you click Send. Avoid names, credentials and private data.'
            + '\nYour description and the reviewed diagnostics are sent with a report ID and timestamp. '
            'The service also receives your network IP address. Automatic filtering is not a guarantee.'
            + f'\nLocal logs: {diagnostics.log_path or "unavailable"}')
        self.instructions.setTextFormat(Qt.TextFormat.PlainText)
        self.instructions.setWordWrap(True)
        self.instructions.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.instructions)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        self.editors = {}
        files = {'description.txt': 'What happened?\n\nExpected behavior:\n\nSteps to reproduce:\n'} | diagnostics.snapshot()
        if error_details is not None:
            files["error.txt"] = error_details
        for name, text in files.items():
            editor = QPlainTextEdit(text)
            editor.setAccessibleName(name)
            self.editors[name] = editor
            self.tabs.addTab(editor, name)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        self.review_button = QPushButton('Review report')
        self.review_button.clicked.connect(self.review)
        buttons.addButton(self.review_button, QDialogButtonBox.ButtonRole.ActionRole)
        self.send_button = QPushButton('Send report')
        self.send_button.setEnabled(False)
        self.send_button.clicked.connect(self.send)
        buttons.addButton(self.send_button, QDialogButtonBox.ButtonRole.ActionRole)
        self.save_button = QPushButton('Save diagnostic ZIP…')
        self.save_button.setEnabled(False)
        self.save_button.clicked.connect(self.save)
        buttons.addButton(self.save_button, QDialogButtonBox.ButtonRole.ActionRole)
        layout.addWidget(buttons)
        for editor in self.editors.values():
            editor.textChanged.connect(self.invalidate_review)

    def invalidate_review(self):
        self.save_button.setEnabled(False)
        self.send_button.setEnabled(False)

    def review(self):
        for editor in self.editors.values():
            editor.setPlainText(redact(editor.toPlainText()))
        self.save_button.setEnabled(True)
        self.send_button.setEnabled(bool(self.dsn) and not self.sent)
        self.status.setText('These tabs show the report contents. Review them before sending or saving; edits require another review.')

    def send(self):
        if self.worker is not None or self.sent or not self.send_button.isEnabled():
            return
        files = {name: editor.toPlainText() for name, editor in self.editors.items()}
        self.send_button.setEnabled(False)
        self.review_button.setEnabled(False)
        for editor in self.editors.values():
            editor.setReadOnly(True)
        self.status.setText('Sending report… You can close this dialog; sending will continue.')
        self.worker = ReportWorker(self.dsn, files)
        self.worker.signals.finished.connect(self.delivery_finished)
        QThreadPool.globalInstance().start(self.worker)

    def delivery_finished(self, report_id, error):
        self.worker = None
        if error:
            self.status.setText(error)
            self.review_button.setEnabled(True)
            for editor in self.editors.values():
                editor.setReadOnly(False)
        else:
            self.sent = True
            self.status.setText(f'Report accepted by the reporting service. Thank you. Reference: {report_id}')

    def save(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Save diagnostic bundle', 'goldcoin-diagnostics.zip', 'ZIP bundles (*.zip)')
        if not path:
            return
        try:
            diagnostics.export(path, {name: editor.toPlainText() for name, editor in self.editors.items()})
        except Exception as error:
            from app.diagnostics import exception_details
            diagnostics.fallback(exception_details(error))
            self.status.setText('Could not save the bundle. Choose another writable location. Local logs remain available.')
            return
        self.status.setText('Diagnostics saved locally. Nothing was sent.')
