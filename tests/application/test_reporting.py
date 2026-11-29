import json
import os
from threading import Event
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('MPLCONFIGDIR', '/tmp/goldcoin-test-mpl')

import sentry_sdk
import urllib3
from PyQt6.QtCore import QThreadPool
from PyQt6.QtWidgets import QApplication

from app.diagnostics import diagnostics
from app.reporting import ReportDeliveryError, send_report
from app.uis.dialogs.report_dialog import ReportDialog


class ReportingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.pool_patch = patch('app.reporting.urllib3.PoolManager')
        self.pool = self.pool_patch.start()
        self.addCleanup(self.pool_patch.stop)
        self.request = self.pool.return_value.__enter__.return_value.request
        self.request.return_value.status = 200

    def tearDown(self):
        QThreadPool.globalInstance().waitForDone(3000)
        self.app.processEvents()

    def test_only_reviewed_content_is_sent_without_binding_global_sdk(self):
        original_client = sentry_sdk.get_global_scope().client
        files = {'description.txt': 'Plot did not appear', 'events.log': 'Simulation requested'}
        report_id = send_report('https://test@example.com/1', files)
        self.assertIs(sentry_sdk.get_global_scope().client, original_client)
        self.request.assert_called_once()
        args = self.request.call_args
        self.assertEqual(args.args[:2], ('POST', 'https://example.com/api/1/envelope/'))
        self.assertFalse(args.kwargs['retries'])
        self.assertFalse(args.kwargs['redirect'])
        lines = args.kwargs['body'].decode().splitlines()
        event = json.loads(lines[2])
        self.assertEqual(event['extra'], {'reviewed_report': files})
        self.assertEqual(event['event_id'], report_id)
        self.assertEqual(set(event), {'event_id', 'timestamp', 'platform', 'level', 'message', 'fingerprint', 'extra'})
        self.assertEqual(len(lines), 3)

    def test_http_failure_and_quota_never_claim_success(self):
        for status in (403, 429, 500, 302):
            with self.subTest(status=status):
                self.request.return_value.status = status
                with self.assertRaises(ReportDeliveryError):
                    send_report('https://test@example.com/1', {'description.txt': 'test'})

    def test_timeout_and_missing_or_large_reports(self):
        self.request.side_effect = urllib3.exceptions.TimeoutError('private network details')
        with self.assertRaisesRegex(ReportDeliveryError, 'Delivery could not be confirmed'):
            send_report('https://test@example.com/1', {})
        self.request.reset_mock()
        for dsn, files in (('', {}), ('https://test@example.com/1', {'text': 'x' * 200_001}), ('http://test@example.com/1', {})):
            with self.assertRaises(ReportDeliveryError):
                send_report(dsn, files)
        self.request.assert_not_called()

    def test_review_then_send_runs_in_background_and_prevents_duplicates(self):
        started, release = Event(), Event()
        def receive(*args, **kwargs):
            started.set()
            release.wait(3)
            return type('Response', (), {'status': 200})()
        self.request.side_effect = receive
        dialog = ReportDialog()
        self.addCleanup(dialog.close)
        self.assertFalse(dialog.send_button.isEnabled())
        diagnostics.capture(ValueError('private exception text'))
        self.request.assert_not_called()
        dialog.editors['description.txt'].setPlainText('What happened: no graph\npassword=secret')
        dialog.review()
        self.request.assert_not_called()
        self.assertTrue(dialog.send_button.isEnabled())
        dialog.send_button.click()
        self.assertTrue(started.wait(2))
        self.assertFalse(dialog.send_button.isEnabled())
        self.assertTrue(dialog.editors['description.txt'].isReadOnly())
        self.app.processEvents()
        dialog.send()
        release.set()
        QThreadPool.globalInstance().waitForDone(3000)
        self.app.processEvents()
        self.assertTrue(dialog.sent)
        self.assertIn('accepted', dialog.status.text())
        self.assertNotIn('password=secret', self.request.call_args.kwargs['body'].decode())
        self.request.assert_called_once()
        self.assertFalse(dialog.send_button.isEnabled())

    def test_delivery_failure_keeps_original_error_and_report_editable(self):
        original = diagnostics.last_error
        self.request.return_value.status = 429
        dialog = ReportDialog()
        self.addCleanup(dialog.close)
        dialog.review()
        dialog.send()
        QThreadPool.globalInstance().waitForDone(3000)
        self.app.processEvents()
        self.assertFalse(dialog.sent)
        self.assertIn('limit', dialog.status.text())
        self.assertFalse(dialog.editors['description.txt'].isReadOnly())
        self.assertTrue(dialog.save_button.isEnabled())
        self.assertEqual(diagnostics.last_error, original)
        self.request.return_value.status = 200
        dialog.review()
        dialog.send()
        QThreadPool.globalInstance().waitForDone(3000)
        self.app.processEvents()
        self.assertTrue(dialog.sent)

    def test_closing_dialog_during_send_is_safe(self):
        dialog = ReportDialog()
        dialog.review()
        dialog.send()
        dialog.close()
        QThreadPool.globalInstance().waitForDone(3000)
        self.app.processEvents()
        self.request.assert_called_once()

    def test_missing_sdk_does_not_prevent_opening_or_exporting_report(self):
        import builtins
        real_import = builtins.__import__

        def missing_sdk(name, *args, **kwargs):
            if name == 'app.reporting':
                raise ModuleNotFoundError('sentry_sdk')
            return real_import(name, *args, **kwargs)

        with patch('builtins.__import__', side_effect=missing_sdk), patch.object(diagnostics, 'fallback'):
            dialog = ReportDialog()
            self.addCleanup(dialog.close)
            dialog.review()
            dialog.send()
            QThreadPool.globalInstance().waitForDone(3000)
            self.app.processEvents()
        self.assertIn('dependencies are missing', dialog.status.text())
        self.assertTrue(dialog.save_button.isEnabled())
        self.request.assert_not_called()

    def test_reviewed_traceback_is_sent_as_structured_exception(self):
        from app.diagnostics import exception_details
        try:
            1 / 0
        except ZeroDivisionError as error:
            reviewed = exception_details(error)
        send_report('https://test@example.com/1', {'error.txt': reviewed})
        event = json.loads(self.request.call_args.kwargs['body'].decode().splitlines()[2])
        self.assertEqual(event['message'], 'ZeroDivisionError')
        exception = event['exception']['values'][0]
        self.assertEqual(exception['type'], 'ZeroDivisionError')
        frame = exception['stacktrace']['frames'][-1]
        self.assertEqual(frame['filename'], 'test_reporting.py')
        self.assertEqual(frame['function'], 'test_reviewed_traceback_is_sent_as_structured_exception')
        self.assertGreater(frame['lineno'], 0)
        self.assertEqual(set(frame), {'filename', 'function', 'lineno'})
        self.assertEqual(event['extra']['reviewed_report']['error.txt'], reviewed)

    def test_exception_chain_order_and_user_removed_traceback(self):
        from app.diagnostics import exception_details
        try:
            try:
                1 / 0
            except ZeroDivisionError as error:
                raise RuntimeError('private data') from error
        except RuntimeError as error:
            reviewed = exception_details(error)
        send_report('https://test@example.com/1', {'error.txt': reviewed})
        event = json.loads(self.request.call_args.kwargs['body'].decode().splitlines()[2])
        self.assertEqual([value['type'] for value in event['exception']['values']],
                         ['ZeroDivisionError', 'RuntimeError'])
        self.assertNotIn('private data', json.dumps(event))
        send_report('https://test@example.com/1', {'error.txt': ''})
        event = json.loads(self.request.call_args.kwargs['body'].decode().splitlines()[2])
        self.assertNotIn('exception', event)
