import sys
from pathlib import Path

from packaging.version import Version
from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QPushButton, QVBoxLayout

from app.updates import RELEASES_URL, UpdateChecker
from app.version import APP_VERSION


class UpdateDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Check for updates")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.resize(480, 220)
        self.checker = UpdateChecker(self, installed_version=APP_VERSION)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Installed version: {APP_VERSION}"))
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        source_install = not getattr(sys, "frozen", False) and (Path(__file__).resolve().parents[3] / "pyproject.toml").is_file()
        if source_install:
            instructions = "For this source installation, update your source and rerun developer setup. Keep local code changes and projects backed up."
        else:
            instructions = "Download the release for your operating system. Save your work and close GoldCoin before running its installer or following its installation instructions."
        instructions += f" This checks {self.checker.release_channel} releases. Nothing is downloaded or installed automatically."
        label = QLabel(instructions)
        label.setWordWrap(True)
        layout.addWidget(label)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        self.download = QPushButton("Open release page")
        self.download.clicked.connect(self.open_release_page)
        buttons.addButton(self.download, QDialogButtonBox.ButtonRole.ActionRole)
        self.retry = QPushButton("Check again")
        self.retry.setEnabled(False)
        self.retry.clicked.connect(self.check)
        buttons.addButton(self.retry, QDialogButtonBox.ButtonRole.ActionRole)
        layout.addWidget(buttons)
        self.checker.finished.connect(self.checked)
        self.finished.connect(self.checker.cancel)
        self.check()

    def check(self):
        self.retry.setEnabled(False)
        self.download.setText("Open release page")
        self.status.setText(f"Checking for {self.checker.release_channel} releases…")
        self.checker.check()

    def checked(self, version, error):
        self.retry.setEnabled(True)
        self.download.setText("Open release page")
        if error:
            self.status.setText(error)
        elif version > Version(APP_VERSION):
            self.status.setText(f"GoldCoin {version} is available.")
            self.download.setText("Download")
        else:
            self.status.setText(f"No newer release is available for your channel. Latest available: {version}.")

    def open_release_page(self):
        if not QDesktopServices.openUrl(QUrl(RELEASES_URL)):
            self.status.setText(f"Could not open your browser. Visit {RELEASES_URL}")
