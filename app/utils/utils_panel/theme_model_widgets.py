from string import Template

from app.config.config_enums import ThemeName
from app.resources.manager_resources import ResourceManager


def _theme_colors(theme: ThemeName) -> dict:
    palette = ResourceManager.theme(theme.value)
    return {
        "COLOR_BG": palette["surface"],
        "COLOR_SURFACE": palette["background"],
        "COLOR_HOVER": palette["primary_hover"],
        "COLOR_SELECTED": palette["primary_selected"],
        "COLOR_BORDER": palette["border"],
        "COLOR_TEXT": palette["text_color"],
        "COLOR_TEXT_MUTED": palette["text_muted"],
    }

QSS_TEMPLATE_BUNDLE_CARD = Template("""
    QWidget#bundleCard {
        background: $COLOR_BG;
        border: 1px solid $BUNDLE_COLOR;
        border-left: 5px solid $BUNDLE_COLOR;
        border-radius: 10px;
    }

    QWidget#bundleCard[hovered="true"] {
        border-color: $COLOR_TEXT_MUTED;
        border-left-color: $BUNDLE_COLOR;
    }

    QWidget#bundleCard[selected="true"] {
        background: $COLOR_BG;
        border: 2px solid $BUNDLE_COLOR;
        border-left: 5px solid $BUNDLE_COLOR;
        border-radius: 10px;
    }
                                    
    QWidget#tilesContainer {
        background: $COLOR_BG;
    }

    QScrollArea#bundleTilesScroll {
        background: $COLOR_BG;
        border: none;
    }

    QWidget#bundleTilesViewport {
        background: $COLOR_BG;
    }

    QLabel#bundleTag {
        color: $COLOR_TEXT_MUTED;
        font-weight: 600;
    }

    QLabel#bundleTitle {
        color: $COLOR_TEXT;
        font-weight: 700;
    }

    QFrame#paramTile {
        background: $COLOR_SURFACE;
        border: 1px solid $COLOR_BORDER;
        border-radius: 8px;
    }

    QLabel#paramTileName {
        color: $COLOR_TEXT;
        font-weight: 600;
    }

    QLabel#paramTileMode {
        color: $COLOR_TEXT_MUTED;
    }

    QLabel#paramFieldName {
        color: $COLOR_TEXT_MUTED;
    }

    QLabel#paramFieldValue {
        color: $COLOR_TEXT;
        font-weight: 600;
    }

    QWidget#bundleCard[selected="true"] QLabel#bundleTag {
        color: $BUNDLE_COLOR;
    }
""")

QSS_TEMPLATE_LINE_CARD = Template("""
    QWidget#lineCard {
        background: $COLOR_BG;
        border: 1px solid $LINE_COLOR;
        border-left: 4px solid $LINE_COLOR;
        border-radius: 8px;
    }

    QWidget#lineCard[hovered="true"] {
        background: $COLOR_HOVER;
        border: 1px solid $LINE_COLOR;
        border-left: 4px solid $LINE_COLOR;
    }

    QWidget#lineCard[selected="true"] {
        background: $COLOR_SELECTED;
        border: 2px solid $LINE_COLOR;
        border-left: 5px solid $LINE_COLOR;
        border-radius: 8px;
    }

    QLabel#paramName {
        color: $COLOR_TEXT_MUTED;
        padding: 1px 0;
    }

    QLabel#paramValue {
        color: $COLOR_TEXT;
        font-weight: 600;
        padding: 1px 0;
    }

    QWidget#lineCard[selected="true"] QLabel#paramName,
    QWidget#lineCard[selected="true"] QLabel#paramValue {
        color: $COLOR_TEXT;
        font-weight: bold;
    }
""")



def get_qss_bundle_card(theme: ThemeName, bundle_color: str) -> str:
    colors = _theme_colors(theme)
    return QSS_TEMPLATE_BUNDLE_CARD.substitute(**colors, BUNDLE_COLOR=bundle_color) + get_qss_scrollbar(bundle_color)


def get_qss_scrollbar(color: str) -> str:
    return f"QScrollBar::handle:vertical, QScrollBar::handle:horizontal, QScrollBar::handle:hover {{ background-color: {color}; }}"


def get_qss_line_card(theme: ThemeName, line_color: str) -> str:
    colors = _theme_colors(theme)
    return QSS_TEMPLATE_LINE_CARD.substitute( **colors, LINE_COLOR=line_color)


if __name__ == "__main__":
    qss = get_qss_bundle_card("light", "black")
    print(qss)