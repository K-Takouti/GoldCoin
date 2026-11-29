import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import sys
from threading import Thread
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from packaging.version import Version
from PyQt6.QtCore import QByteArray, QCoreApplication, QEvent, QObject, QTimer, pyqtSignal
from PyQt6.QtNetwork import QNetworkReply
from PyQt6.QtTest import QSignalSpy, QTest
from PyQt6.QtWidgets import QApplication, QWidget

from app.updates import RELEASES_API_URL, RELEASES_URL, UpdateChecker, release_version
from app.uis.dialogs.update_dialog import UpdateDialog


class Reply(QObject):
    finished = pyqtSignal()

    def __init__(self, status=200, body=None, error=QNetworkReply.NetworkError.NoError):
        super().__init__()
        self.status, self.body, self.failure = status, body, error
        self.aborted = False

    def attribute(self, attribute):
        return self.status

    def error(self):
        return self.failure

    def readAll(self):
        return QByteArray(self.body)

    def abort(self):
        self.aborted = True
        self.failure = QNetworkReply.NetworkError.OperationCanceledError
        self.finished.emit()


class UpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def release(self, tag="v0.2.0", **changes):
        return {"tag_name": tag, "draft": False, "prerelease": False} | changes

    def check_reply(self, reply, *, installed_version="0.1.0"):
        checker = UpdateChecker(installed_version=installed_version)
        results = []
        checker.finished.connect(lambda version, error: results.append((version, error)))
        with patch.object(checker.network, "get", return_value=reply) as get:
            checker.check()
            checker.check()
            get.assert_called_once()
            reply.finished.emit()
        self.assertIsNone(checker.reply)
        self.assertEqual(len(results), 1)
        return results[0]

    def test_version_order_and_v_prefix(self):
        self.assertGreater(release_version(self.release("v0.10.0")), Version("0.9.0"))
        self.assertGreater(release_version(self.release("0.1.0")), Version("0.1.0a1"))

    def test_unpublished_and_preview_releases_are_excluded(self):
        for release in (self.release(draft=True), self.release(prerelease=True),
                        self.release("v0.2.0rc1"), self.release("0.2.0.dev1")):
            self.assertIsNone(release_version(release))

    def test_success_and_duplicate_requests(self):
        version, error = self.check_reply(Reply(body=json.dumps([self.release()]).encode()))
        self.assertEqual(version, Version("0.2.0"))
        self.assertEqual(error, "")

    def test_missing_release_and_rate_limits(self):
        for status, message in ((404, "repository is unavailable"), (403, "request limit"), (429, "request limit")):
            version, error = self.check_reply(Reply(status=status))
            self.assertIsNone(version)
            self.assertIn(message, error)

    def test_network_failure(self):
        version, error = self.check_reply(Reply(status=None, error=QNetworkReply.NetworkError.TimeoutError))
        self.assertIsNone(version)
        self.assertIn("internet connection", error)

    def test_bad_release_information(self):
        for body in (b"not json", b"null", b"[{}]", json.dumps(self.release()).encode()):
            version, error = self.check_reply(Reply(body=body))
            self.assertIsNone(version)
            self.assertIn("could not be read", error)

    def test_no_matching_release_reports_the_selected_channel(self):
        for installed, message in (("0.1.0", "No stable release"), ("0.1.0a1", "No public release")):
            for releases in ([], [self.release("not-a-version")], [self.release(draft=True)]):
                with self.subTest(installed=installed, releases=releases):
                    version, error = self.check_reply(Reply(body=json.dumps(releases).encode()),
                                                      installed_version=installed)
                    self.assertIsNone(version)
                    self.assertIn(message, error)

    def test_stable_and_preview_channels_choose_the_highest_eligible_version(self):
        releases = [self.release("v0.2.0"), self.release("v1.0.0rc1", prerelease=True),
                    self.release("v0.10.0"), self.release("v2.0.0", draft=True),
                    self.release("v1.1.0.dev1"), self.release("not-a-version")]
        for installed, expected in (("0.1.0", "0.10.0"), ("0.1.0a1", "1.1.0.dev1")):
            with self.subTest(installed=installed):
                version, error = self.check_reply(Reply(body=json.dumps(releases).encode()),
                                                  installed_version=installed)
                self.assertEqual(version, Version(expected))
                self.assertEqual(error, "")

    def test_pagination_finds_newest_release_and_retry_resets_previous_result(self):
        checker = UpdateChecker(installed_version="0.1.0")
        first = Reply(body=json.dumps([self.release("v0.2.0")] * 100).encode())
        second = Reply(body=json.dumps([self.release("v0.10.0")]).encode())
        retry = Reply(body=b"[]")
        results = []
        checker.finished.connect(lambda version, error: results.append((version, error)))
        with patch.object(checker.network, "get", side_effect=[first, second, retry]) as get:
            checker.check()
            first.finished.emit()
            self.assertEqual(results, [])
            self.assertIs(checker.reply, second)
            checker.check()
            self.assertEqual(get.call_count, 2)
            second.finished.emit()
            self.assertEqual(results, [(Version("0.10.0"), "")])
            checker.check()
            retry.finished.emit()
        self.assertIsNone(results[-1][0])
        self.assertIn("No stable release", results[-1][1])
        self.assertEqual([call.args[0].url().toString() for call in get.call_args_list],
                         [f"{RELEASES_API_URL}?per_page=100&page={page}" for page in (1, 2, 1)])

    def test_failed_later_page_does_not_report_partial_success(self):
        checker = UpdateChecker(installed_version="0.1.0")
        first = Reply(body=json.dumps([self.release()] * 100).encode())
        second = Reply(status=429)
        results = []
        checker.finished.connect(lambda version, error: results.append((version, error)))
        with patch.object(checker.network, "get", side_effect=[first, second]):
            checker.check()
            first.finished.emit()
            second.finished.emit()
        self.assertEqual(len(results), 1)
        self.assertIsNone(results[0][0])
        self.assertIn("request limit", results[0][1])

    def test_cancel_finishes_request(self):
        checker = UpdateChecker()
        reply = Reply()
        with patch.object(checker.network, "get", return_value=reply):
            checker.check()
            checker.cancel()
        self.assertTrue(reply.aborted)
        self.assertIsNone(checker.reply)

    def dialog(self):
        with patch.object(UpdateChecker, "check"):
            dialog = UpdateDialog()
        self.addCleanup(dialog.reject)
        return dialog

    def test_new_equal_and_older_versions(self):
        dialog = self.dialog()
        with patch("app.uis.dialogs.update_dialog.APP_VERSION", "0.2.0"):
            dialog.checked(Version("0.3.0"), "")
            self.assertEqual(dialog.download.text(), "Download")
            for version in ("0.2.0", "0.1.0"):
                dialog.checked(Version(version), "")
                self.assertIn("No newer release", dialog.status.text())
                self.assertEqual(dialog.download.text(), "Open release page")

    def test_browser_only_opens_on_click(self):
        with patch("app.uis.dialogs.update_dialog.QDesktopServices.openUrl", return_value=True) as opened:
            dialog = self.dialog()
            dialog.checked(Version("99.0"), "")
            opened.assert_not_called()
            dialog.download.click()
            self.assertEqual(opened.call_args.args[0].toString(), RELEASES_URL)

    def test_browser_failure(self):
        dialog = self.dialog()
        with patch("app.uis.dialogs.update_dialog.QDesktopServices.openUrl", return_value=False):
            dialog.open_release_page()
        self.assertIn(RELEASES_URL, dialog.status.text())


class ReleaseHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        time.sleep(self.server.delay)
        self.send_response(self.server.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(self.server.body)))
        self.end_headers()
        try:
            self.wfile.write(self.server.body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, *args):
        pass


class NetworkIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), ReleaseHandler)
        self.server.delay = 0
        self.server.status = 200
        self.server.body = b'[{"tag_name":"v99.0.0","draft":false,"prerelease":false}]'
        self.thread = Thread(target=lambda: self.server.serve_forever(poll_interval=0.01), daemon=True)
        self.thread.start()
        self.url = patch("app.updates.RELEASES_API_URL", f"http://127.0.0.1:{self.server.server_port}/releases")
        self.url.start()
        self.errors = []
        self.hook = patch.object(sys, "excepthook", lambda *args: self.errors.append(args[1]))
        self.hook.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        self.url.stop()
        self.hook.stop()
        self.assertEqual(self.errors, [])

    def test_real_request_keeps_event_loop_responsive(self):
        self.server.delay = 0.1
        checker = UpdateChecker()
        spy = QSignalSpy(checker.finished)
        responsive = []
        QTimer.singleShot(10, lambda: responsive.append(True))
        checker.check()
        self.assertTrue(spy.wait(2000))
        self.assertEqual(spy[0], [Version("99.0.0"), ""])
        self.assertTrue(responsive)
        self.assertIsNone(checker.reply)

    def test_real_http_errors_and_retry(self):
        checker = UpdateChecker()
        for status in (404, 403, 429, 500, 200):
            self.server.status = status
            spy = QSignalSpy(checker.finished)
            checker.check()
            self.assertTrue(spy.wait(2000))
            self.assertEqual(bool(spy[0][1]), status != 200)

    def test_real_invalid_response(self):
        self.server.body = b"<html>Service unavailable</html>"
        checker = UpdateChecker()
        spy = QSignalSpy(checker.finished)
        checker.check()
        self.assertTrue(spy.wait(2000))
        self.assertIn("could not be read", spy[0][1])

    def test_real_request_timeout(self):
        self.server.delay = 0.3
        checker = UpdateChecker()
        get = checker.network.get
        def short_timeout(request):
            request.setTransferTimeout(20)
            return get(request)
        spy = QSignalSpy(checker.finished)
        with patch.object(checker.network, "get", side_effect=short_timeout):
            checker.check()
            self.assertTrue(spy.wait(2000))
        self.assertIn("internet connection", spy[0][1])

    def test_close_dialog_during_request(self):
        self.server.delay = 0.1
        dialog = UpdateDialog()
        spy = QSignalSpy(dialog.checker.finished)
        dialog.open()
        QTest.qWait(20)
        dialog.reject()
        self.assertEqual(len(spy), 1)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QTest.qWait(150)

    def test_destroy_parent_during_request(self):
        self.server.delay = 0.1
        parent = QWidget()
        dialog = UpdateDialog(parent)
        dialog.open()
        QTest.qWait(20)
        parent.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QTest.qWait(150)


if __name__ == "__main__":
    unittest.main()
