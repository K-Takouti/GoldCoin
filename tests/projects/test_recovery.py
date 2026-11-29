from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from app.projects.recovery import RecoveryFiles


class RecoveryFileTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.legacy = Path(self.directory.name) / "session.autosave.goldcoin"

    def recovery(self):
        recovery = RecoveryFiles(self.legacy)
        self.addCleanup(recovery.close)
        return recovery

    def test_live_instances_cannot_recover_overwrite_or_clear_each_other(self):
        first, second = self.recovery(), self.recovery()
        self.assertNotEqual(first.path, second.path)
        first.path.write_bytes(b"first")
        second.path.write_bytes(b"second")
        self.assertEqual(first.available(), [first.path])
        self.assertEqual(second.available(), [second.path])
        self.assertFalse(second.acquire(first.path))
        first.clear()
        self.assertEqual(second.path.read_bytes(), b"second")

    def test_declined_and_legacy_copies_survive_new_autosaves(self):
        self.legacy.write_bytes(b"legacy")
        first = self.recovery()
        first.path.write_bytes(b"older")
        first.close()
        second = self.recovery()
        self.assertEqual(set(second.available()), {first.path, self.legacy})
        second.path.write_bytes(b"newer")
        second.clear()
        self.assertEqual(first.path.read_bytes(), b"older")
        self.assertEqual(self.legacy.read_bytes(), b"legacy")

    def test_claim_is_exclusive_and_only_adopted_sources_are_removed(self):
        self.legacy.write_bytes(b"recover me")
        first, second = self.recovery(), self.recovery()
        self.assertTrue(first.acquire(self.legacy))
        self.assertFalse(second.acquire(self.legacy))
        first.clear()
        self.assertTrue(self.legacy.exists())
        first.adopt(self.legacy)
        first.clear()
        self.assertFalse(self.legacy.exists())

    def test_crashed_process_recovery_lock_is_reclaimed(self):
        script = (
            "import os, sys\n"
            "from app.projects.recovery import RecoveryFiles\n"
            "recovery = RecoveryFiles(sys.argv[1])\n"
            "recovery.path.write_bytes(b'crashed session')\n"
            "print(recovery.path, flush=True)\n"
            "os._exit(0)\n"
        )
        result = subprocess.run([sys.executable, "-c", script, str(self.legacy)],
                                capture_output=True, text=True, check=True)
        crashed = Path(result.stdout.strip())
        recovery = self.recovery()
        self.assertIn(crashed, recovery.available())
        self.assertTrue(recovery.acquire(crashed))
        recovery.adopt(crashed)
        recovery.clear()
        self.assertFalse(crashed.exists())
