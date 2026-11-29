from PyQt6.QtCore import QFile, QIODevice, Qt, QSize, QDirIterator, QFileInfo
from PyQt6.QtGui import QColor, QIcon, QIconEngine, QPainter, QPixmap

from app.config.config_enums import ThemeName
from app.config.models.model_app import UiConfig
from app.config.paths import resource_path

import json
from string import Template


class ResourceManager:
    ICONS = str(resource_path("app/resources/icons"))

    STYLES = str(resource_path('app/resources/styles'))
    THEMES = str(resource_path('app/resources/themes'))

    # --------------------------------- Icon Based
    @staticmethod
    def icon_path(name: str, ext: str = "svg") -> str:
        return f"{ResourceManager.ICONS}/{name}.{ext}"

    @staticmethod
    def icon(name: str, ext: str = "svg", *, checked: str | None = None) -> QIcon:
        path = ResourceManager.icon_path(name, ext)
        icon = QIcon(path)
        if checked is not None:
            checked_path = ResourceManager.icon_path(checked, ext)
            icon.addFile(checked_path, QSize(), QIcon.Mode.Normal, QIcon.State.On)
        return icon

    icon_figure = icon

    @staticmethod
    def _tint_pixmap(src: QPixmap, color) -> QPixmap:
        """Return a tinted copy of src using src alpha as the mask."""
        if src.isNull():
            return QPixmap()

        tint = QColor(color)

        dst = QPixmap(src.size())
        dst.setDevicePixelRatio(src.devicePixelRatio())
        dst.fill(Qt.GlobalColor.transparent)

        painter = QPainter(dst)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        # Paint the solid tint first...
        painter.fillRect(dst.rect(), tint)

        # ...then keep only the source alpha.
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        painter.drawPixmap(0, 0, src)

        painter.end()
        return dst

    @staticmethod
    def tinted_icon(base_icon: QIcon, color, size: int = 24) -> QIcon:
        if base_icon.isNull() or size <= 0:
            return QIcon()

        return QIcon(_TintedIconEngine(base_icon, QColor(color)))

    @staticmethod
    def tint_icon_white(base_icon: QIcon, size: int = 24) -> QIcon:
        return ResourceManager.tinted_icon(base_icon, Qt.GlobalColor.white, size)
    

    
    # --------------------------------- Text Based
    @staticmethod
    def _text(path: str) -> str:
        file = QFile(path)
        if not file.open(QIODevice.OpenModeFlag.ReadOnly):
            raise FileNotFoundError(path)
        try:
            return bytes(file.readAll()).decode("utf-8")
        finally:
            file.close()


    # ---------------------------------
    @staticmethod
    def style(name: str) -> str:
        R = ResourceManager
        return R._text(f"{R.STYLES}/{name}.qss")
    

    @staticmethod
    def theme(name: str) -> dict:
        R = ResourceManager
        text = R._text(f"{R.THEMES}/{name}.json")
        return json.loads(text)



    # ----------------------------------- Find Ressources
    @staticmethod
    def _find_resources( root ) -> list[str]:
        paths = []
        it = QDirIterator( root, QDirIterator.IteratorFlag.NoIteratorFlags )
        while it.hasNext():
            path = it.next()
            info = QFileInfo(path)
            if info.isFile():
                paths.append(path)
        return sorted(paths)
    
    @staticmethod
    def find_icons_app() -> list[str]:
        R = ResourceManager
        return R._find_resources(R.ICONS)
    
    find_icons_figure = find_icons_app
    find_icons_all = find_icons_app

    @staticmethod
    def find_styles() ->  list[str]:
        R = ResourceManager
        return R._find_resources(R.STYLES)

    @staticmethod
    def get_themed_style_sheet(theme: ThemeName, ui: UiConfig | None = None):
        R = ResourceManager
        ui = ui if ui is not None else UiConfig(theme=theme)
        tokens = dict(R.theme(theme.value), font_family=ui.font_family.value, font_size=ui.font_size)
        for direction in ("up", "down"):
            tokens[f"arrow_{direction}"] = resource_path(
                f"app/resources/control_icons/{direction}_{theme.value}.svg"
            ).as_posix()
            tokens[f"arrow_{direction}_disabled"] = resource_path(
                f"app/resources/control_icons/{direction}_disabled.svg"
            ).as_posix()
        tokens["check_icon"] = resource_path("app/resources/control_icons/check.svg").as_posix()
        parts   = [R._text(path) for path in R.find_styles()] 
        return Template("\n".join(parts)).substitute(tokens)


class _TintedIconEngine(QIconEngine):
    def __init__(self, source: QIcon, color: QColor):
        super().__init__()
        self.source = QIcon(source)
        self.color = QColor(color)

    def clone(self):
        return _TintedIconEngine(self.source, self.color)

    def paint(self, painter, rect, mode, state):
        pixmap = self.scaledPixmap(rect.size(), mode, state, painter.device().devicePixelRatioF())
        painter.drawPixmap(rect, pixmap)

    def pixmap(self, size, mode, state):
        return self.scaledPixmap(size, mode, state, 1.0)

    def scaledPixmap(self, size, mode, state, scale):
        source = self.source.pixmap(size, scale, QIcon.Mode.Normal, state)
        result = ResourceManager._tint_pixmap(source, self.color)
        if mode == QIcon.Mode.Disabled:
            from PyQt6.QtWidgets import QApplication, QStyleOption
            result = QApplication.style().generatedIconPixmap(mode, result, QStyleOption())
        return result
