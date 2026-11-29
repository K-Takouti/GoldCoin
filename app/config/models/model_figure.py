from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, ClassVar, Mapping

from app.config.errors import ConfigValidationError
from .base import ConfigBase

from app.config.config_enums import AxisScale

# ------------------------------------------- Config Figure
@dataclass(frozen=True, slots=True, kw_only=True)
class FigureConfig(ConfigBase):
    CURVE_LIMIT: ClassVar[int] = 1000
    DPI_RANGE: ClassVar[tuple[int, int]] = (50, 250)
    LINE_WIDTH_RANGE: ClassVar[tuple[float, float]] = (0.1, 10.0)
    dpi         : int                  = 120
    line_width  : float                = 1.5
    antialias   : bool                 = True
    default_x_scale: AxisScale = AxisScale.LINEAR
    default_y_scale: AxisScale = AxisScale.LINEAR
    show_grid: bool = True
    show_minor_ticks: bool = True
    show_legend: bool = False
    tick_label_size: float = 9.0
    extra       : Mapping[str, Any]    = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        ConfigBase.__post_init__(self)
        if self.tick_label_size <= 0:
            raise ConfigValidationError("figure.tick_label_size must be positive")
        if not (self.DPI_RANGE[0] <= self.dpi <= self.DPI_RANGE[1]):
            raise ConfigValidationError("figure.dpi must be in [50, 250]")
        if not (self.LINE_WIDTH_RANGE[0] <= self.line_width <= self.LINE_WIDTH_RANGE[1]):
            raise ConfigValidationError("figure.line_width must be in [0.1, 10.0]")
    


@dataclass(frozen=True, slots=True, kw_only=True)
class InteractionConfig(ConfigBase):
    scroll_zoom_enabled: bool = True
    scroll_zoom_factor: float = 1.18
    scroll_zoom_x: bool = True
    scroll_zoom_y: bool = True
    auto_open_line_panel: bool = True
    line_pick_radius_px: float = 5.0
    autoscale_margin: float = 0.05

    def __post_init__(self) -> None:
        ConfigBase.__post_init__(self)
        if self.scroll_zoom_factor <= 1:
            raise ConfigValidationError("interaction.scroll_zoom_factor must exceed 1")
        if self.line_pick_radius_px <= 0 or self.autoscale_margin < 0:
            raise ConfigValidationError("interaction requires a positive pick radius and nonnegative autoscale margin")
