import os
import unittest
from pathlib import Path
from xml.etree import ElementTree

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLCONFIGDIR", "/tmp/goldcoin-test-mpl")

from PyQt6.QtCore import QCoreApplication, QEvent, QSize, Qt
from PyQt6.QtGui import QColor, QIcon
from PyQt6.QtWidgets import QLabel, QApplication, QListWidgetItem, QPushButton

from app.config.config_enums import ThemeName
from app.config.paths import resource_path
from app.controllers.theme_appliers import apply_ui_theme
from app.resources.icon_theme_manager import IconThemeManager
from app.resources.manager_resources import ResourceManager
from app.uis.main_gui import MainView
from app.extensions.host import ExtensionHost


class IconTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.view = MainView()
        self.extensions = ExtensionHost(self.view, None)

    def tearDown(self):
        self.extensions.shutdown()
        self.view.close()
        self.app.processEvents()
        self.view.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def switch(self, theme):
        apply_ui_theme(self.app, self.view, theme)
        self.app.processEvents()

    def solid_colors(self, image):
        return {
            image.pixelColor(x, y).name()
            for x in range(image.width())
            for y in range(image.height())
            if image.pixelColor(x, y).alpha() == 255
        }

    def test_all_icons_load_without_resource_registration(self):
        paths = ResourceManager.find_icons_all()
        self.assertEqual(set(paths), {str(path) for path in Path(ResourceManager.ICONS).glob("*.svg")})
        for path in paths:
            with self.subTest(path=path):
                icon = ResourceManager.icon(Path(path).stem)
                self.assertFalse(icon.isNull())
                self.assertTrue(self.solid_colors(icon.pixmap(24).toImage()))

    def test_theme_round_trip_updates_all_bindings(self):
        self.view.show()
        first = None
        for theme in (ThemeName.LIGHT, ThemeName.DARK, ThemeName.LIGHT):
            self.switch(theme)
            targets = [self.view.collapse_icon, self.view.settings_icon,
                       self.view.save_icon, self.view.upload_button]
            for toolbar in (self.view.menu_icons, self.view.figure_btns, self.view.zoom_btns):
                targets.extend(toolbar.item(row) for row in range(toolbar.count())
                               if toolbar.item(row).data(IconThemeManager.ICON_ROLE))
            for target in targets:
                widget = target.listWidget() if isinstance(target, QListWidgetItem) else target
                color = widget.palette().text().color().name()
                self.assertEqual(self.solid_colors(target.icon().pixmap(32).toImage()), {color})
            image = self.view.save_icon.icon().pixmap(32).toImage()
            self.assertFalse(self.view.windowIcon().isNull())
            if first is None:
                first = image
            elif theme == ThemeName.DARK:
                self.assertNotEqual(first, image)
            else:
                self.assertEqual(first, image)

    def test_checked_and_disabled_states_survive_theme_changes(self):
        for theme in (ThemeName.LIGHT, ThemeName.DARK):
            self.switch(theme)
            button = self.view.collapse_icon
            icon = button.icon()
            off = icon.pixmap(QSize(32, 32), QIcon.Mode.Normal, QIcon.State.Off).toImage()
            on = icon.pixmap(QSize(32, 32), QIcon.Mode.Normal, QIcon.State.On).toImage()
            disabled = icon.pixmap(QSize(32, 32), QIcon.Mode.Disabled, QIcon.State.On).toImage()
            self.assertNotEqual(off, on)
            self.assertNotEqual(on, disabled)
            button.setChecked(True)
            self.assertTrue(button.isChecked())
            self.assertFalse(disabled.isNull())

    def test_high_dpi_and_arbitrary_size_redraw(self):
        source = ResourceManager.icon("unfold_icon", checked="fold_icon")
        icon = ResourceManager.tinted_icon(source, QColor("#abcdef"))
        for size in (16, 37, 64):
            for scale in (1.0, 2.0):
                with self.subTest(size=size, scale=scale):
                    pixmap = icon.pixmap(QSize(size, size), scale, QIcon.Mode.Normal, QIcon.State.On)
                    self.assertEqual(pixmap.size(), QSize(int(size * scale), int(size * scale)))
                    self.assertEqual(pixmap.devicePixelRatio(), scale)
                    self.assertEqual(self.solid_colors(pixmap.toImage()), {"#abcdef"})
        self.assertNotEqual(source.pixmap(32).toImage(), icon.pixmap(32).toImage())

    def test_new_bindings_use_current_theme_and_keep_updating(self):
        self.switch(ThemeName.DARK)
        button = QPushButton(self.view)
        IconThemeManager.bind(button, "search_icon")
        item = QListWidgetItem("")
        self.view.zoom_btns.addItem(item)
        IconThemeManager.bind(item, "info_icon")
        for theme in (ThemeName.DARK, ThemeName.LIGHT):
            self.switch(theme)
            self.assertEqual(self.solid_colors(button.icon().pixmap(32).toImage()),
                             {button.palette().buttonText().color().name()})
            self.assertEqual(self.solid_colors(item.icon().pixmap(32).toImage()),
                             {self.view.zoom_btns.palette().text().color().name()})

    def test_ui_integration_keeps_tool_order_and_declarative_names(self):
        items = [self.view.menu_icons.item(row) for row in range(self.view.menu_icons.count())]
        headings = [item for item in items if item.data(Qt.ItemDataRole.UserRole) is None]
        self.assertEqual([self.view.menu_icons.itemWidget(item).findChild(QLabel).text() for item in headings],
                         ["Simulations", "Lines", "Extensions"])
        self.assertTrue(all(item.text() == "" for item in headings))
        self.assertEqual([item.data(Qt.ItemDataRole.AccessibleTextRole) for item in headings],
                         ["Simulations", "Lines", "Extensions"])
        self.assertTrue(all(not item.flags() & Qt.ItemFlag.ItemIsSelectable for item in headings))
        self.assertEqual([item.data(Qt.ItemDataRole.UserRole) for item in items if item not in headings],
                         ["experimental", "literature", "lines", *self.extensions.controllers])
        self.assertEqual(self.view.figure_btns.count(), 3)
        self.assertEqual(self.view.zoom_btns.count(), 5)
        self.assertEqual(self.view.zoom_btns.currentRow(), 0)
        self.assertIn("Fit all", self.view.zoom_btns.item(3).toolTip())
        self.assertIn("Measure", self.view.figure_btns.item(2).toolTip())
        self.assertIn("Fit selected lines", self.view.zoom_btns.item(4).toolTip())
        root = ElementTree.parse(resource_path("app/uis/maingui.ui"))
        self.assertEqual(root.findall(".//iconset"), [])
        self.assertEqual(self.view.collapse_icon.property("checkedIconName"), "fold_icon")
        emitted = []
        self.view.signal_change_btn_zoom.connect(emitted.append)
        self.view.zoom_btns.setCurrentRow(2)
        self.assertEqual(emitted, [2])


if __name__ == "__main__":
    unittest.main()
