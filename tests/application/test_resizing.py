from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PyQt6.QtCore import QCoreApplication, QEvent, QPoint, Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication, QScrollArea

from app.config.config_enums import ThemeName
from app.config.paths import AppPaths
from app.controllers.main_controller import MainController


class ResizingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.directory = TemporaryDirectory()
        root = Path(self.directory.name)
        self.controller = MainController(self.app, AppPaths(root / "config.toml", root / "data", root / "cache"))
        self.view = self.controller.view
        self.view.setWindowState(Qt.WindowState.WindowNoState)
        self.view.resize(1366, 768)
        self.view.show()
        self.flush()

    def tearDown(self):
        self.controller.controller_project.dirty = False
        self.view.close()
        self.view.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        self.app.setStyleSheet("")
        self.app.setFont(QFont())
        self.directory.cleanup()

    def flush(self):
        for _ in range(3):
            self.app.processEvents()

    def test_resizing_preserves_sidebar_width_when_the_figure_has_room(self):
        width = self.view.menu_pane.width()
        self.view.resize(1024, 600)
        self.flush()
        self.assertEqual(self.view.menu_pane.width(), width)
        self.assertGreaterEqual(self.view.main_figure.width(), self.view.main_figure.minimumWidth())

    def test_simulation_plot_buttons_stay_visible_at_small_sizes_and_large_fonts(self):
        for theme in ThemeName:
            for font_size in (6, 11, 16):
                self.controller.store.set_section("ui", self.controller.store.current().ui.updated(
                    theme=theme, font_size=font_size))
                for width in (1366, 1024, 800):
                    self.view.resize(width, 600)
                    self.flush()
                    for section, button in (("experimental", self.view.exp_plot_button),
                                            ("literature", self.view.lit_plot_button)):
                        with self.subTest(theme=theme, font_size=font_size, width=width, section=section):
                            self.view.show_section(section)
                            self.flush()
                            position = button.mapTo(self.view.menu_pane, QPoint())
                            self.assertGreaterEqual(position.y(), 0)
                            self.assertLessEqual(position.y() + button.height(), self.view.menu_pane.height())
                            self.assertGreater(button.visibleRegion().boundingRect().width(), 40)
                            scroll = self.view.menu_pane.findChild(QScrollArea)
                            self.assertEqual(scroll.verticalScrollBar().maximum(), 0)


if __name__ == "__main__":
    unittest.main()
