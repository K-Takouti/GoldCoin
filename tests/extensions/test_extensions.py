import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLCONFIGDIR", "/tmp/goldcoin-test-mpl")

from PyQt6.QtCore import QCoreApplication, QEvent
from PyQt6.QtWidgets import QApplication, QLabel

from app.extensions.api import ExtensionController
from app.extensions.host import ExtensionHost
from app.extensions.registry import ExtensionDefinition, load_extensions
from app.uis.main_gui import MainView
from app.utils.utils_figure.tools_mpl.span_selector import SpanSelectorTool


ROOT = Path(__file__).resolve().parents[2]


def definition(key, factory=ExtensionController):
    return ExtensionDefinition(key, key.title(), "manager_icon", QLabel,
                               lambda context, panel: factory(panel))


def entry(name, value):
    result = Mock()
    result.name = name
    result.load.return_value = value
    return result


class DiscoveryTests(unittest.TestCase):
    def test_empty_installation_has_no_implicit_extensions(self):
        report = Mock()
        with patch("app.extensions.registry.entry_points", return_value=[]) as discover:
            self.assertEqual(load_extensions(report), ())
        discover.assert_called_once_with(group="goldcoin.extensions")
        report.assert_not_called()

    def test_discovery_orders_entries_and_isolates_invalid_registrations(self):
        first = definition("first")
        last = definition("last")
        broken = entry("broken", None)
        broken.load.side_effect = ImportError("missing dependency")
        entries = [entry("z-last", last), entry("a-first", first), broken,
                   entry("duplicate", first), entry("empty", definition("")), entry("invalid", object())]
        report = Mock()
        with patch("app.extensions.registry.entry_points", return_value=entries):
            self.assertEqual(load_extensions(report), (first, last))
        self.assertEqual([call.args[0] for call in report.call_args_list],
                         ["broken", "duplicate", "empty", "invalid"])


class HostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.view = MainView()
        self.host = None

    def tearDown(self):
        if self.host is not None:
            self.host.shutdown()
        self.view.close()
        self.view.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def load(self, definitions):
        with patch("app.extensions.host.load_extensions", return_value=definitions):
            self.host = ExtensionHost(self.view, None)
        return self.host

    def test_failed_constructor_removes_tools_actions_and_signal_connections(self):
        calls = []

        def fail(context, panel):
            context.register_action("inspect", "Inspect", lambda ids: None)
            tool = SpanSelectorTool(context.canvas)
            tool.name_tool = "broken.range"
            context.register_tool(tool)
            context.connect(context.canvas.line_activated, calls.append)
            raise RuntimeError("construction failed")

        bad = ExtensionDefinition("broken", "Broken", "manager_icon", QLabel, fail)
        host = self.load([bad, definition("healthy")])
        self.assertEqual(set(host.controllers), {"healthy"})
        self.assertEqual(len(host.errors), 1)
        self.assertNotIn("broken", self.view._sections)
        self.assertNotIn("broken.inspect", self.view.main_figure.line_actions.actions)
        self.assertNotIn("broken.range", self.view.main_figure.interaction_tools)
        manager = self.view.main_figure.manager_tools
        self.assertFalse(manager.is_registered("broken.range"))
        self.view.main_figure.line_activated.emit("source")
        self.assertEqual(calls, [])
        manager.activate("pan")
        self.assertTrue(manager.is_active("pan"))

    def test_core_section_collision_is_rejected_before_initialization(self):
        factory = Mock()
        host = self.load([ExtensionDefinition("lines", "Collision", "manager_icon", factory, factory)])
        factory.assert_not_called()
        self.assertEqual(host.controllers, {})
        self.assertEqual(len(host.errors), 1)
        self.assertIs(self.view._sections["lines"], self.view.panel_section)

    def test_shutdown_cleans_namespaced_actions_and_connections(self):
        calls = []

        def create(context, panel):
            context.register_action("inspect", "Inspect", calls.append)
            context.connect(context.canvas.line_activated, calls.append)
            return ExtensionController(panel)

        host = self.load([ExtensionDefinition("custom", "Custom", "manager_icon", QLabel, create)])
        self.view.main_figure.line_actions.actions["custom.inspect"].execute(())
        self.view.main_figure.line_activated.emit("before")
        self.assertEqual(calls, [(), "before"])
        host.shutdown()
        self.view.main_figure.line_activated.emit("after")
        self.assertEqual(calls, [(), "before"])
        self.assertNotIn("custom.inspect", self.view.main_figure.line_actions.actions)

    def test_failed_tool_deactivation_is_isolated_when_panel_is_hidden(self):
        class BrokenTool(SpanSelectorTool):
            def on_deactivate(self):
                super().on_deactivate()
                raise RuntimeError("deactivation failed")

        def create(context, panel):
            tool = BrokenTool(context.canvas)
            tool.name_tool = "custom.range"
            context.register_tool(tool)
            return ExtensionController(panel)

        host = self.load([ExtensionDefinition("custom", "Custom", "manager_icon", QLabel, create)])
        manager = self.view.main_figure.manager_tools
        manager.activate_exclusive("custom.range")
        host.eventFilter(self.view.extension_views["custom"], QEvent(QEvent.Type.Hide))
        self.assertEqual(len(host.errors), 1)
        self.assertIn("deactivation failed", host.errors[0])
        self.assertFalse(manager.is_active("custom.range"))
        self.assertFalse(manager.is_connected("custom.range"))
        self.assertTrue(manager.is_active("pan"))
        self.assertFalse(manager.is_suspended("pan"))

    def test_failed_tool_activation_restores_navigation(self):
        class BrokenTool(SpanSelectorTool):
            def on_activate(self):
                raise RuntimeError("activation failed")

        manager = self.view.main_figure.manager_tools
        tool = BrokenTool(self.view.main_figure)
        tool.name_tool = "custom.range"
        manager.register(tool, {"pan"})
        with self.assertRaisesRegex(RuntimeError, "activation failed"):
            manager.activate_exclusive(tool.name_tool)
        self.assertFalse(manager.is_active(tool.name_tool))
        self.assertFalse(manager.is_connected(tool.name_tool))
        self.assertTrue(manager.is_active("pan"))
        self.assertFalse(manager.is_suspended("pan"))

    def test_unavailable_extension_state_survives_without_mutation(self):
        host = self.load([])
        saved = {"missing": {"settings": {"value": 12}, "results": [1, 2]}}
        prepared = host.prepare_state(saved, {})
        host.restore_state(prepared)
        captured = host.capture_state()
        self.assertEqual(captured, saved)
        captured["missing"]["results"].append(3)
        self.assertEqual(host.capture_state(), saved)
        self.assertIn("missing", self.view.statusBar().currentMessage())

    def test_absent_state_resets_installed_extension_to_initial_state(self):
        class Controller(ExtensionController):
            def __init__(self, panel):
                super().__init__(panel)
                self.value = 1

            def capture_state(self):
                return {"value": self.value}

            def restore_state(self, state):
                self.value = state["value"]

        host = self.load([definition("custom", Controller)])
        host.controllers["custom"].value = 2
        host.restore_state(host.prepare_state({}, {}))
        self.assertEqual(host.capture_state(), {"custom": {"value": 1}})


class CoreIndependenceTests(unittest.TestCase):
    def test_application_and_projects_work_when_gaussian_cannot_be_imported(self):
        script = '''
import importlib.abc
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

class BlockGaussian(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith("goldcoin_gaussian"):
            raise ImportError("Gaussian Fit is not installed")

sys.meta_path.insert(0, BlockGaussian())
from PyQt6.QtWidgets import QApplication
from app.config.paths import AppPaths
from app.controllers.main_controller import MainController
app = QApplication([])
with TemporaryDirectory() as directory, patch("app.extensions.registry.entry_points", return_value=[]):
    root = Path(directory)
    controller = MainController(app, AppPaths(root / "config.toml", root / "data", root / "cache"))
    assert controller.extensions == {}
    assert not controller.extension_host.errors
    controller.view.lit_plot_button.click()
    assert controller.view.main_figure.manager_lines.get_all_line_ids()
    project = controller.controller_project
    state = project.session.capture()
    state["extensions"] = {"gaussian": {"fits": [], "fit_number": 0, "analysis": {}}}
    state["view"]["section"] = "gaussian"
    state["view"]["tool"] = "gaussian"
    project._restore(state)
    assert project.session.capture()["extensions"] == state["extensions"]
    assert controller.view.current_section() == "experimental"
    assert controller.view.main_figure.manager_tools.is_active("pan")
    assert project.save_to(root / "test.goldcoin")
    assert project.load_from(root / "test.goldcoin")
    assert not any(name.startswith("goldcoin_gaussian") for name in sys.modules)
    project.dirty = False
    controller.view.close()
'''
        result = subprocess.run([sys.executable, "-c", script], cwd=ROOT,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
