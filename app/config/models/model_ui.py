from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, ClassVar, Mapping

from app.config.errors import ConfigValidationError
from .base import ConfigBase

from app.config.config_enums import FontFamily, ThemeName

# ------------------------------------------- Config UI
@dataclass(frozen=True, slots=True, kw_only=True)
class UiConfig(ConfigBase):
    FONT_SIZE_RANGE: ClassVar[tuple[int, int]] = (6, 16)
    theme       : ThemeName       = ThemeName.LIGHT
    font_family : FontFamily      = FontFamily.SANS_SERIF
    font_size   : int             = 11
    show_tooltips: bool = True
    restore_window_geometry: bool = True
    restore_panel_layout: bool = True
    reduce_motion: bool = False
    extra       : Mapping[str, Any]  = field(default_factory=lambda: MappingProxyType({}))     

    def __post_init__(self) -> None:
        ConfigBase.__post_init__(self)
        if not (self.FONT_SIZE_RANGE[0] <= self.font_size <= self.FONT_SIZE_RANGE[1]):
            raise ConfigValidationError("ui.font_size must be in [6, 16]")

