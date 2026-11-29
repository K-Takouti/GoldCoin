import json

from packaging.version import InvalidVersion, Version
from PyQt6.QtCore import QObject, QUrl, pyqtSignal
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from app.version import APP_VERSION


REPOSITORY = "K-Takouti/GoldCoin"
RELEASES_URL = f"https://github.com/{REPOSITORY}/releases"
RELEASES_API_URL = f"https://api.github.com/repos/{REPOSITORY}/releases"


def release_version(payload, *, include_prereleases=False):
    if payload["draft"]:
        return None
    try:
        version = Version(payload["tag_name"])
    except InvalidVersion:
        return None
    if not include_prereleases and (payload["prerelease"] or version.is_prerelease or version.is_devrelease):
        return None
    return version


class UpdateChecker(QObject):
    finished = pyqtSignal(object, str)

    def __init__(self, parent=None, *, installed_version=APP_VERSION):
        super().__init__(parent)
        installed = Version(installed_version)
        self.include_prereleases = installed.is_prerelease or installed.is_devrelease
        self.network = QNetworkAccessManager(self)
        self.reply = None
        self._page = 1
        self._latest = None

    @property
    def release_channel(self):
        return "stable and prerelease" if self.include_prereleases else "stable"

    def check(self):
        if self.reply is not None:
            return
        self._page = 1
        self._latest = None
        self._request_page()

    def _request_page(self):
        request = QNetworkRequest(QUrl(f"{RELEASES_API_URL}?per_page=100&page={self._page}"))
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        request.setRawHeader(b"User-Agent", b"GoldCoin-update-check")
        request.setRawHeader(b"X-GitHub-Api-Version", b"2022-11-28")
        request.setTransferTimeout(15000)
        self.reply = self.network.get(request)
        self.reply.finished.connect(self._finished)

    def cancel(self):
        if self.reply is not None:
            self.reply.abort()

    def _finished(self):
        reply, self.reply = self.reply, None
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        version = None
        message = ""
        if status == 404:
            message = "The release repository is unavailable. It may be private or no longer exist."
        elif status in (403, 429):
            message = "GitHub refused the request or its request limit was reached. Try again later."
        elif reply.error() != QNetworkReply.NetworkError.NoError or status != 200:
            message = "Could not check for updates. Check your internet connection and try again."
        else:
            try:
                releases = json.loads(bytes(reply.readAll()))
                for release in releases:
                    candidate = release_version(release, include_prereleases=self.include_prereleases)
                    if candidate is not None and (self._latest is None or candidate > self._latest):
                        self._latest = candidate
                if len(releases) == 100:
                    reply.deleteLater()
                    self._page += 1
                    self._request_page()
                    return
                version = self._latest
                if version is None:
                    message = ("No public release is available yet." if self.include_prereleases
                               else "No stable release is available yet.")
            except (ValueError, KeyError, TypeError):
                message = "The release information could not be read. Open the release page instead."
        reply.deleteLater()
        self.finished.emit(version, message)
