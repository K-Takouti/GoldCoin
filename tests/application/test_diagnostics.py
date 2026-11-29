import asyncio
import concurrent.futures
import logging
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
from zipfile import ZipFile

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('MPLCONFIGDIR', '/tmp/goldcoin-test-mpl')

from PyQt6.QtWidgets import QApplication, QMessageBox
from PyQt6.QtCore import QTimer
from app.diagnostics import Diagnostics, diagnostics, redact
from app.uis import error_handler
from app.uis.dialogs.report_dialog import ReportDialog


class DiagnosticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        diagnostics.configure(self.root / 'logs' / 'app.log')
        diagnostics.last_error = ''
        self.addCleanup(self.close_logging)

    def close_logging(self):
        logging.getLogger('goldcoin').removeHandler(diagnostics.handler)
        diagnostics.handler.close()
        diagnostics.handler = None
        diagnostics.log_path = None

    def error(self):
        try:
            raise RuntimeError('password=private-secret /home/alice/patient.csv dataset=[12345]')
        except RuntimeError as error:
            return error

    def test_capture_excludes_payload_and_keeps_traceback(self):
        text = diagnostics.capture(self.error())
        self.assertIn('RuntimeError', text)
        self.assertIn('test_diagnostics.py:', text)
        self.assertIn('in error', text)
        logging.getLogger('goldcoin').error('patient dataset %s', [12345])
        content = diagnostics.log_path.read_text()
        for secret in ('private-secret', '/home/alice', 'patient.csv', '12345'):
            self.assertNotIn(secret, content)
        for error in (KeyboardInterrupt(), SystemExit(), asyncio.CancelledError(), concurrent.futures.CancelledError()):
            self.assertIsNone(diagnostics.capture(error))
        self.assertEqual(diagnostics.last_error, text)

    def test_rotation_and_restart(self):
        diagnostics.handler.maxBytes = 250
        for i in range(40):
            diagnostics.event(f'Action: save_project {i}')
        self.assertEqual(len(list(diagnostics.log_path.parent.glob('app.log*'))), 4)
        self.assertTrue(all(p.stat().st_size < 400 for p in diagnostics.log_path.parent.iterdir()))
        before = diagnostics.log_path.read_text()
        diagnostics.handler.maxBytes = 256 * 1024
        diagnostics.configure(diagnostics.log_path)
        self.assertIn(before, diagnostics.log_path.read_text())

    def test_export_exact_review_and_metadata(self):
        diagnostics.capture(self.error())
        files = diagnostics.snapshot()
        files['description.txt'] = redact('Expected a plot. token=abc\n/home/user/private.csv\nalice@example.org')
        target = self.root / 'report.zip'
        diagnostics.export(target, files)
        with ZipFile(target) as archive:
            self.assertEqual(set(archive.namelist()), set(files))
            for name, content in files.items():
                self.assertEqual(archive.read(name).decode(), content)
            environment = archive.read('environment.json').decode()
            for key in ('timestamp_utc', 'os', 'python', 'goldcoin', 'PyQt6', 'numpy'):
                self.assertIn(key, environment)
        self.assertNotIn('abc', files['description.txt'])
        self.assertNotIn('alice@', files['description.txt'])

    def test_native_thread_capture_is_queued_to_ui(self):
        old_sys, old_thread = sys.excepthook, threading.excepthook
        error_handler.install_error_handling(self.app)
        self.addCleanup(setattr, sys, 'excepthook', old_sys)
        self.addCleanup(setattr, threading, 'excepthook', old_thread)
        self.addCleanup(setattr, error_handler, '_presenter', None)
        def fail():
            raise RuntimeError('secret')
        with patch.object(QMessageBox, 'exec', return_value=0) as show:
            thread = threading.Thread(target=fail)
            thread.start()
            thread.join()
            self.assertIn('in fail', diagnostics.last_error)
            show.assert_not_called()
            self.app.processEvents()
            show.assert_called_once()

    def test_dialog_review_save_cancel_and_export_failure(self):
        dialog = ReportDialog()
        dialog.show()
        self.app.processEvents()
        self.assertIn('app.glitchtip.com', dialog.instructions.text())
        self.assertNotIn('ZIP contact', dialog.instructions.text())
        dialog.editors['description.txt'].setPlainText('password=secret\nExpected a graph')
        self.assertFalse(dialog.save_button.isEnabled())
        dialog.review()
        self.assertNotIn('secret', dialog.editors['description.txt'].toPlainText())
        target = self.root / 'report.zip'
        with patch('app.uis.dialogs.report_dialog.QFileDialog.getSaveFileName', return_value=(str(target), '')):
            dialog.save_button.click()
        self.assertTrue(target.exists())
        with patch('app.uis.dialogs.report_dialog.QFileDialog.getSaveFileName', return_value=('', '')):
            dialog.save()
        original = diagnostics.capture(self.error())
        with patch('app.uis.dialogs.report_dialog.QFileDialog.getSaveFileName', return_value=(str(self.root / 'missing' / 'x.zip'), '')), patch.object(diagnostics, 'fallback'):
            dialog.save()
        self.assertIn('Could not save', dialog.status.text())
        self.assertEqual(diagnostics.last_error, original)
        dialog.close()

    def test_reporting_failure_preserves_original_log(self):
        original = diagnostics.capture(self.error())
        with patch('app.uis.dialogs.report_dialog.ReportDialog', side_effect=RuntimeError('UI failed')), patch.object(QMessageBox, 'warning'), patch.object(diagnostics, 'fallback') as fallback:
            error_handler.report_problem()
        self.assertIn(original, fallback.call_args.args[0])
        self.assertIn(original, diagnostics.log_path.read_text())

    def test_gaussian_worker_failure_and_cancellation(self):
        import numpy as np
        from goldcoin_gaussian.worker import GaussianWorker
        from goldcoin_gaussian.numerics import FitCancelled
        worker = GaussianWorker([('id', 'private label', np.array([[1, 2], [2, 3]]))], None)
        finished = []
        worker.signals.finished.connect(lambda *args: finished.append(args))
        with patch('goldcoin_gaussian.worker.fit_gaussian', side_effect=RuntimeError('private data')):
            worker.run()
        self.assertIn('RuntimeError', diagnostics.last_error)
        self.assertEqual(len(finished), 1)
        diagnostics.last_error = ''
        with patch('goldcoin_gaussian.worker.fit_gaussian', side_effect=FitCancelled()):
            worker.run()
        self.assertTrue(finished[-1][2])
        self.assertEqual(diagnostics.last_error, '')

    def test_qt_callback_and_error_dialog(self):
        old_sys, old_thread = sys.excepthook, threading.excepthook
        error_handler.install_error_handling(self.app)
        self.addCleanup(setattr, sys, 'excepthook', old_sys)
        self.addCleanup(setattr, threading, 'excepthook', old_thread)
        self.addCleanup(setattr, error_handler, '_presenter', None)
        def fail():
            raise RuntimeError('private callback payload')
        with patch.object(QMessageBox, 'exec', return_value=0) as show:
            QTimer.singleShot(0, fail)
            self.app.processEvents()
            self.app.processEvents()
            show.assert_called_once()
        self.assertIn('in fail', diagnostics.last_error)
        self.assertNotIn('private callback payload', diagnostics.log_path.read_text())

    def test_settings_destination_and_menu_entry(self):
        from app.config.models.model_app import AppConfig
        from app.config.repo import TomlConfigRepository
        from app.uis.dialogs.settings_dialog import SettingsDialog
        from app.uis.application_menu import ApplicationMenu
        from PyQt6.QtWidgets import QMenuBar
        dialog = SettingsDialog(AppConfig())
        self.assertFalse(hasattr(dialog, 'reportingDestinationEdit'))
        self.assertFalse(hasattr(dialog, 'reportingDsnEdit'))
        repository = TomlConfigRepository(self.root / 'config.toml')
        cfg = AppConfig()
        repository.save(cfg.updated(behavior=cfg.behavior.updated(reporting_dsn='https://test@example.com/1')))
        self.assertEqual(repository.load().behavior.reporting_dsn, 'https://test@example.com/1')
        menu_bar = QMenuBar()
        menu = ApplicationMenu(menu_bar)
        menu.bind('report_problem', error_handler.report_problem)
        with patch.object(ReportDialog, 'exec', return_value=0) as opened:
            menu.actions['report_problem'].trigger()
            opened.assert_called_once()
        dialog.close()

    def test_privacy_filter_windows_paths_and_bearer_credentials(self):
        content = redact('C:\\Users\\Alice\\data.csv\nhttps://user:pass@example.com?q=secret\nAuthorization: Bearer secret\napi_key=abc')
        for secret in ('Alice', 'data.csv', 'user:pass', 'Bearer', 'secret', 'abc'):
            self.assertNotIn(secret, content)

    def test_popup_report_keeps_its_traceback_when_another_error_occurs(self):
        original = diagnostics.capture(self.error())
        presenter = error_handler.ErrorPresenter(self.app)
        reports = []

        def click_report():
            diagnostics.capture(ValueError('A later error'))
            popup = self.app.activeModalWidget()
            for button in popup.buttons():
                if button.text() == 'Report a problem…':
                    button.click()
                    return
            popup.reject()

        def review_report(dialog):
            reports.append(dialog.editors['error.txt'].toPlainText())
            return 0

        QTimer.singleShot(0, click_report)
        with patch.object(ReportDialog, 'exec', review_report):
            presenter.show(original)
        self.assertEqual(reports, [original])
        self.assertIn('ValueError', diagnostics.last_error)
        presenter.deleteLater()

    def test_popup_report_failure_retains_the_selected_error(self):
        original = diagnostics.capture(self.error())
        diagnostics.capture(ValueError('Later error'))
        with patch('app.uis.dialogs.report_dialog.ReportDialog', side_effect=RuntimeError('UI failed')), patch.object(QMessageBox, 'warning'), patch.object(diagnostics, 'fallback') as fallback:
            error_handler.report_problem(error_details=original)
        self.assertIn(original, fallback.call_args.args[0])

    def test_reporting_ui_failure_is_written_to_log_without_replacing_original(self):
        original = diagnostics.capture(self.error())
        with patch('app.uis.dialogs.report_dialog.ReportDialog', side_effect=RuntimeError('UI failed')), patch.object(QMessageBox, 'warning'), patch('sys.__stderr__'):
            error_handler.report_problem(error_details=original)
        log = diagnostics.log_path.read_text()
        self.assertIn('Reporting UI failed:', log)
        self.assertIn('error_handler.py:', log)
        self.assertEqual(diagnostics.last_error, original)
