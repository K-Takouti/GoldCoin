from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Mapping

from app.config.errors import ConfigValidationError
from .base import ConfigBase
from .model_application import BehaviorConfig, PathsConfig, SavingConfig
from .model_export import ExportConfig
from .model_figure import FigureConfig, InteractionConfig
from .model_simulation import SimulationConfig
from .model_ui import UiConfig

CURRENT_CONFIG_VERSION = 4

# ------------------------------------------- The App's MetaData
@dataclass(frozen=True, slots=True, kw_only=True)
class AppMetadata(ConfigBase):
    app_name    : str       = "Goldcoin"       
    version     : int       = CURRENT_CONFIG_VERSION  
    author      : str       = "Kerim Takouti"
    extra       : Mapping[str, Any]  = field(default_factory=lambda: MappingProxyType({}))  

    def __post_init__(self) -> None:
        ConfigBase.__post_init__(self)
        if self.version != CURRENT_CONFIG_VERSION:
            raise ConfigValidationError( f"version must be exactly {CURRENT_CONFIG_VERSION}, got {self.version}")


@dataclass(frozen=True, slots=True, kw_only=True)
class AppConfig(ConfigBase):
    meta: AppMetadata = field(default_factory=AppMetadata)
    ui: UiConfig = field(default_factory=UiConfig)
    figure: FigureConfig = field(default_factory=FigureConfig)
    interaction: InteractionConfig = field(default_factory=InteractionConfig)
    simulation: SimulationConfig = field(default_factory=SimulationConfig)
    saving: SavingConfig = field(default_factory=SavingConfig)
    export: ExportConfig = field(default_factory=ExportConfig)
    paths: PathsConfig = field(default_factory=PathsConfig)
    behavior: BehaviorConfig = field(default_factory=BehaviorConfig)
    extra: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))
