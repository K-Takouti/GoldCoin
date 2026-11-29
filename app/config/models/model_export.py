from dataclasses import dataclass, field
from typing import ClassVar

from app.config.errors import ConfigValidationError
from .base import ConfigBase

from app.config.config_enums import DataDelimiter, FigureFormat


@dataclass(frozen=True, slots=True, kw_only=True)
class DataExportConfig(ConfigBase):
    delimiter: DataDelimiter = DataDelimiter.TAB
    significant_digits: int = 10
    include_header: bool = True
    include_parameters: bool = True

    def __post_init__(self) -> None:
        ConfigBase.__post_init__(self)
        if not (1 <= self.significant_digits <= 17):
            raise ConfigValidationError("export.data.significant_digits must be in [1, 17]")


@dataclass(frozen=True, slots=True, kw_only=True)
class ExportConfig(ConfigBase):
    DPI_RANGE: ClassVar[tuple[int, int]] = (50, 250)
    dpi: int = 250
    transparent: bool = False
    tight_bbox: bool = True
    figure_format: FigureFormat = FigureFormat.PNG
    padding_inches: float = 0.1
    data: DataExportConfig = field(default_factory=DataExportConfig)

    def __post_init__(self) -> None:
        ConfigBase.__post_init__(self)
        if self.padding_inches < 0:
            raise ConfigValidationError("export.padding_inches must be nonnegative")
        if not (self.DPI_RANGE[0] <= self.dpi <= self.DPI_RANGE[1]):
            raise ConfigValidationError("export.dpi must be in [50, 250]")


