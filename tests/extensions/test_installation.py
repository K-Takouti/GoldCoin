import os
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
from tempfile import TemporaryDirectory
import unittest
import venv
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[2]


class InstallationTests(unittest.TestCase):
    def run_command(self, *args, **kwargs):
        result = subprocess.run(args, capture_output=True, text=True, **kwargs)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def test_wheels_install_and_register_panels_without_source_packages(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            wheels = root / "wheels"
            for source in (ROOT / "extension_template", ROOT / "extensions/gaussian_fit",
                           ROOT / "extensions/baseline_correction", ROOT / "extensions/fourier_transform"):
                copy = root / source.name
                shutil.copytree(source, copy, ignore=shutil.ignore_patterns("build", "*.egg-info", "__pycache__"))
                self.run_command(sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation",
                                 "--no-index", "--wheel-dir", str(wheels), str(copy))
            wheel_paths = sorted(wheels.glob("*.whl"))
            self.assertEqual(len(wheel_paths), 4)
            for wheel in wheel_paths:
                with ZipFile(wheel) as archive:
                    self.assertTrue(any(name.endswith(".svg") for name in archive.namelist()))
                    metadata = next(name for name in archive.namelist() if name.endswith("/METADATA"))
                    self.assertIn("Requires-Dist: goldcoin==0.1.0a1", archive.read(metadata).decode())
            target = root / "installed"
            self.run_command(sys.executable, "-m", "pip", "install", "--no-deps", "--no-index",
                             "--target", str(target), *(str(wheel) for wheel in wheel_paths))
            script = '''
import sys
from pathlib import Path
from PyQt6.QtWidgets import QApplication
from app.extensions.host import ExtensionHost
from app.uis.main_gui import MainView
import goldcoin_gaussian
import goldcoin_example
import goldcoin_baseline
import goldcoin_fourier
root = Path(sys.argv[1])
assert Path(goldcoin_gaussian.__file__).is_relative_to(root)
assert Path(goldcoin_example.__file__).is_relative_to(root)
assert Path(goldcoin_baseline.__file__).is_relative_to(root)
assert Path(goldcoin_fourier.__file__).is_relative_to(root)
app = QApplication([])
view = MainView()
host = ExtensionHost(view, None)
assert not host.errors, host.errors
assert {"gaussian", "selection_summary", "baseline", "fourier"} <= host.controllers.keys()
for key in ("gaussian", "selection_summary", "baseline", "fourier"):
    host.open_panel(key)
    assert view.current_section() == key
    assert not view._section_items[key].icon().isNull()
assert "gaussian.analyse" in view.main_figure.line_actions.actions
assert "baseline.correct" in view.main_figure.line_actions.actions
assert "fourier.transform" in view.main_figure.line_actions.actions
assert "selection_summary.summarize" in view.main_figure.line_actions.actions
assert view.main_figure.manager_tools.is_registered("gaussian")
host.shutdown()
assert "gaussian.analyse" not in view.main_figure.line_actions.actions
assert "baseline.correct" not in view.main_figure.line_actions.actions
assert "fourier.transform" not in view.main_figure.line_actions.actions
assert not view.main_figure.manager_tools.is_registered("gaussian")
view.close()
'''
            environment = dict(os.environ, PYTHONPATH=os.pathsep.join((str(target), str(ROOT))),
                               QT_QPA_PLATFORM="offscreen", MPLCONFIGDIR=str(root / "mpl"))
            self.run_command(sys.executable, "-c", script, str(target), cwd=root, env=environment)

    def test_editable_install_registers_and_uninstall_removes_entry_point(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "extension"
            shutil.copytree(ROOT / "extension_template", source,
                            ignore=shutil.ignore_patterns("build", "*.egg-info", "__pycache__"))
            environment_path = root / "environment"
            venv.create(environment_path, with_pip=False)
            executable = environment_path / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            environment = dict(os.environ, PYTHONPATH=os.pathsep.join((str(ROOT), sysconfig.get_path("purelib"))),
                               QT_QPA_PLATFORM="offscreen", MPLCONFIGDIR=str(root / "mpl"))
            self.run_command(sys.executable, "-m", "pip", "--python", str(executable), "install",
                             "--no-deps", "--no-index", "--no-build-isolation", "-e", str(source), env=environment)
            script = '''
from importlib.metadata import entry_points
from pathlib import Path
import sys
entries = [entry for entry in entry_points(group="goldcoin.extensions") if entry.name == "selection_summary"]
assert len(entries) == 1
extension = entries[0].load()
assert extension.key == "selection_summary"
import goldcoin_example
assert Path(goldcoin_example.__file__).is_relative_to(Path(sys.argv[1]))
assert extension.icon.is_file()
'''
            self.run_command(str(executable), "-c", script, str(source), env=environment, cwd=root)
            self.run_command(sys.executable, "-m", "pip", "--python", str(executable), "uninstall", "-y",
                             "goldcoin-example", env=environment)
            self.run_command(str(executable), "-c",
                             'from importlib.metadata import entry_points; assert not any(e.name == "selection_summary" for e in entry_points(group="goldcoin.extensions"))',
                             env=environment, cwd=root)
