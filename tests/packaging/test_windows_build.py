import contextlib
import ctypes
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import build_windows
from app.windows import INSTALLER_MUTEX, register_installer_mutex


class WindowsBuildTests(unittest.TestCase):
    def test_non_windows_build_is_rejected_before_running_tools(self):
        with patch.object(sys, "argv", ["build_windows.py", "--bundle-only"]), \
             patch.object(sys, "platform", "linux"), \
             patch.object(build_windows.subprocess, "run") as run, \
             contextlib.redirect_stderr(io.StringIO()), \
             self.assertRaises(SystemExit) as error:
            build_windows.main()
        self.assertEqual(error.exception.code, 2)
        run.assert_not_called()

    def test_installer_only_keeps_signed_bundle_and_hashes_installer(self):
        with TemporaryDirectory(prefix="goldcoin signed bundle ") as directory:
            root = Path(directory)
            version = "0.1.0a1"
            (root / "pyproject.toml").write_text(f'[project]\nversion = "{version}"\n')
            destination = root / "dist/windows" / version
            bundle = destination / "GoldCoin"
            bundle.mkdir(parents=True)
            executable = bundle / "GoldCoin.exe"
            executable.write_bytes(b"signed executable sentinel")
            (destination / "bundle.json").write_text(json.dumps({"version": version, "numeric_version": "0.1.0.0"}))
            installer = destination / f"GoldCoin-{version}-windows-x64-setup.exe"
            def compile_installer(command, **kwargs):
                self.assertEqual(command[0], "compiler.exe")
                self.assertIn(f"/DBundleDir={bundle}", command)
                installer.write_bytes(b"installer sentinel")
            with patch.object(build_windows, "ROOT", root), \
                 patch.object(build_windows, "find_inno_setup", return_value=None), \
                 patch.object(sys, "platform", "win32"), \
                 patch.object(build_windows.platform, "machine", return_value="AMD64"), \
                 patch.object(sys, "argv", ["build_windows.py", "--installer-only", "--iscc", "compiler.exe"]), \
                 patch.object(build_windows.subprocess, "run", side_effect=compile_installer) as run, \
                 patch.object(build_windows.subprocess, "check_output") as rebuild, \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(build_windows.main(), 0)
            run.assert_called_once()
            rebuild.assert_not_called()
            self.assertEqual(executable.read_bytes(), b"signed executable sentinel")
            import hashlib
            self.assertEqual((destination / "SHA256SUMS").read_text(),
                             f"{hashlib.sha256(installer.read_bytes()).hexdigest()}  {installer.name}\n")

    def test_installer_and_application_use_same_mutex(self):
        definition = (build_windows.ROOT / "packaging/windows.iss").read_text()
        self.assertIn(f"AppMutex={INSTALLER_MUTEX}\n", definition)
        self.assertIn("CloseApplications=no\n", definition)
        self.assertNotIn("[UninstallDelete]", definition)

    def test_mutex_keeps_full_width_windows_handle(self):
        with patch.object(ctypes, "WinDLL", create=True) as loader:
            kernel = loader.return_value
            kernel.CreateMutexW.return_value = 1 << 40
            register_installer_mutex()
            kernel.CreateMutexW.assert_called_once_with(None, False, INSTALLER_MUTEX)
            self.assertEqual(kernel.CreateMutexW.restype, ctypes.c_void_p)


if __name__ == "__main__":
    unittest.main()
