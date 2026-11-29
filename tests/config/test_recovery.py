from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PyQt6.QtWidgets import QMessageBox

from app.config.defaults import default_config
from app.config.repo import TomlConfigRepository
from app.config.store import ConfigStore
from app.uis.config_recovery import StartupCancelled, bootstrap_config


class ConfigRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "config.toml"
        self.repo = TomlConfigRepository(self.path)
        self.store = ConfigStore(self.repo)

    def test_invalid_preferences_are_preserved_before_reset(self):
        for original in (b"broken [", b"meta = 7", b"[meta]\nversion = 3\n[ui]\nfont_size = 'bad'",
                         b"[meta]\nversion = 999", b"ui = 7\n[meta]\nversion = 1",
                         b"figure = 7\n[meta]\nversion = 2"):
            with self.subTest(original=original):
                self.path.write_bytes(original)
                with patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Yes):
                    cfg = bootstrap_config(self.store, self.repo)
                self.assertEqual(cfg, default_config())
                self.assertEqual(self.store.current(), cfg)
                self.assertEqual(self.repo.load(), cfg)
                self.assertIn(original, [p.read_bytes() for p in self.path.parent.glob("*.recovery-*.bak")])
        self.assertEqual(len(list(self.path.parent.glob("*.recovery-*.bak"))), 6)

    def test_cancel_preserves_file_and_does_not_bootstrap(self):
        self.path.write_bytes(b"broken [")
        with patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Cancel):
            with self.assertRaises(StartupCancelled):
                bootstrap_config(self.store, self.repo)
        self.assertEqual(self.path.read_bytes(), b"broken [")
        self.assertEqual(list(self.path.parent.glob("*.bak")), [])
        with self.assertRaises(RuntimeError):
            self.store.current()

    def test_failed_backup_never_overwrites_preferences(self):
        self.path.write_bytes(b"broken [")
        with patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Yes), \
             patch("app.config.repo.shutil.copy2", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                bootstrap_config(self.store, self.repo)
        self.assertEqual(self.path.read_bytes(), b"broken [")

    def test_failed_reset_write_keeps_original_and_backup(self):
        self.path.write_bytes(b"broken [")
        with patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Yes), \
             patch("app.config.repo.os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(ValueError):
                bootstrap_config(self.store, self.repo)
        self.assertEqual(self.path.read_bytes(), b"broken [")
        self.assertEqual(next(self.path.parent.glob("*.recovery-*.bak")).read_bytes(), b"broken [")

    def test_valid_preferences_do_not_prompt(self):
        with patch.object(QMessageBox, "warning") as prompt:
            bootstrap_config(self.store, self.repo)
        prompt.assert_not_called()
