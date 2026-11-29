from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QFont

from app.config.config_enums import ThemeName
from app.config.models.model_app import UiConfig
from app.models.plot import ModelFigStyle
from app.resources.icon_theme_manager import IconThemeManager
from app.resources.manager_resources import ResourceManager
from app.uis.main_gui import MainView
from app.utils.utils_panel.model_bundle_widget import ModelBundleWidgetItem
from app.utils.utils_panel.model_line_widget import ModelLineWidgetItem


def apply_ui_theme( app: QApplication,
                    root: MainView,
                    theme: ThemeName, ui: UiConfig | None = None) -> None:
    
    ui = ui if ui is not None else UiConfig(theme=theme)
    app.setFont(QFont(ui.font_family.value, ui.font_size))
    app.setStyleSheet(ResourceManager.get_themed_style_sheet(theme, ui))
    root.update_font_layout()

    IconThemeManager.apply_theme(root, theme)

    ModelBundleWidgetItem.set_theme(theme)
    ModelLineWidgetItem.set_theme(theme)

    root.panel_section.apply_theme_on_widget_items(theme)


def apply_figure_theme(model: ModelFigStyle, theme: ThemeName) -> None:
    colors = {
        ThemeName.LIGHT: "black",
        ThemeName.DARK: "white",
    }
    model.foreground_color = colors[theme]