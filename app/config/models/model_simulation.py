from dataclasses import dataclass, field
from collections.abc import Mapping
from typing import ClassVar

from app.config.errors import ConfigValidationError
from .base import ConfigBase

@dataclass(frozen=True, slots=True, kw_only=True)
class SimulationConfig(ConfigBase):
    POINTS_RANGE: ClassVar[tuple[int, int]] = (2, 100000)
    PLOT_CURVE_LIMIT: ClassVar[int] = 200
    line_styles: Mapping[str, Mapping] = field(default_factory=dict)
    spline_method: str = "linear"
    spline_points: int = 500
    gaussian_sample_count: int = PLOT_CURVE_LIMIT - 1
    max_parameter_combinations: int = PLOT_CURVE_LIMIT

    def __post_init__(self) -> None:
        ConfigBase.__post_init__(self)
        if self.gaussian_sample_count < 1 or self.max_parameter_combinations < 1:
            raise ConfigValidationError("simulation sample and combination counts must be positive")
        if self.spline_method not in ("linear", "cubic"):
            raise ConfigValidationError("simulation.spline_method must be linear or cubic")
        if not (self.POINTS_RANGE[0] <= self.spline_points <= self.POINTS_RANGE[1]):
            raise ConfigValidationError("simulation.spline_points must be in [2, 100000]")

