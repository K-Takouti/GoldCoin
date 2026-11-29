from __future__ import annotations

from collections.abc import Mapping
from dataclasses import MISSING, fields, replace
from enum import Enum
from math import isfinite
from types import MappingProxyType
from typing import Self, Any, Type, ClassVar, TypeVar, get_type_hints, get_origin

from app.config.errors import ConfigValidationError

T = TypeVar("T", bound="ConfigBase")

# ------------------------------------------- Helpers
def _to_plain(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, ConfigBase):
        return value.to_dict()
    if isinstance(value, (list, tuple)):
        return [_to_plain(x) for x in value]
    if isinstance(value, Mapping):
        return {k: _to_plain(v) for k, v in value.items()}
    return value


def _freeze(value):
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    return value


def _unwrap_type(tp: Any) -> Any:
    origin = get_origin(tp)
    return origin or tp


def _convert_scalar(field_name: str, field_type: Any, value: Any) -> Any:
    field_type = _unwrap_type(field_type)

    if field_type is bool:
        if type(value) is not bool:
            raise ConfigValidationError(
                f"{field_name} must be bool, got {type(value).__name__}"
            )
        return value

    if field_type is int:
        if type(value) is not int:
            raise ConfigValidationError(
                f"{field_name} must be int, got {type(value).__name__}"
            )
        return value

    if field_type is float:
        if type(value) is bool or not isinstance(value, (int, float)):
            raise ConfigValidationError(
                f"{field_name} must be float, got {type(value).__name__}"
            )
        if not isfinite(value):
            raise ConfigValidationError(f"{field_name} must be finite")
        return float(value)

    if field_type is str:
        if not isinstance(value, str):
            raise ConfigValidationError(
                f"{field_name} must be str, got {type(value).__name__}"
            )
        return value

    if field_type in (dict, Mapping):
        if not isinstance(value, Mapping):
            raise ConfigValidationError(f"{field_name} must be a table/object")
        return dict(value)

    return value


def build_config(cls: Type[T], raw: Mapping[str, Any], extras_field: str = "extra") -> T:
    data = dict(raw)
    kwargs: dict[str, Any] = {}
    hints = get_type_hints(cls)

    extras_toml_key = getattr(cls, "_EXTRAS_TOML_KEY", "_extra")
    raw_extra = data.pop(extras_toml_key, {})

    if raw_extra is None:
        raw_extra = {}
    if not isinstance(raw_extra, Mapping):
        raise ConfigValidationError(f"{cls.__name__}.{extras_toml_key} must be a table/object")

    for f in fields(cls):
        name = f.name
        if name == extras_field:
            continue

        field_type = hints.get(name, f.type)

        if name in data:
            value = data.pop(name)

            if (
                isinstance(_unwrap_type(field_type), type)
                and issubclass(_unwrap_type(field_type), ConfigBase)
            ):
                if not isinstance(value, Mapping):
                    raise ConfigValidationError(f"{name} must be a table/object")
                value = _unwrap_type(field_type).from_mapping(value)

            elif (
                isinstance(_unwrap_type(field_type), type)
                and issubclass(_unwrap_type(field_type), Enum)
            ):
                try:
                    value = _unwrap_type(field_type)(value)
                except Exception as e:
                    raise ConfigValidationError(f"Invalid value for {name}: {value!r}") from e

            else:
                value = _convert_scalar(name, field_type, value)

        elif f.default is not MISSING:
            value = f.default
        elif f.default_factory is not MISSING:
            value = f.default_factory()
        else:
            raise ConfigValidationError(f"Missing required config key: {name}")

        kwargs[name] = value

    if data:
        raise ConfigValidationError(f"Unknown config keys for {cls.__name__}: {sorted(data)}")

    if any(f.name == extras_field for f in fields(cls)):
        kwargs[extras_field] = MappingProxyType(dict(raw_extra))
    elif raw_extra:
        raise ConfigValidationError(f"{cls.__name__} does not support {extras_toml_key}")

    try:
        return cls(**kwargs)
    except ConfigValidationError:
        raise
    except Exception as e:
        raise ConfigValidationError(f"Invalid {cls.__name__} config: {e}") from e


# ------------------------------------------- Config BASE
class ConfigBase:
    _EXTRAS_FIELD: ClassVar[str]    = "extra"  # Unknown keys preserved (forward compat, plugins)
    _EXTRAS_TOML_KEY: ClassVar[str] = "_extra"

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if isinstance(value, (Mapping, list, tuple)):
                object.__setattr__(self, field.name, _freeze(value))

    def updated(self, **changes) -> Self:
        raw = self.to_dict()
        for name, value in changes.items():
            raw[self._EXTRAS_TOML_KEY if name == self._EXTRAS_FIELD else name] = _to_plain(value)
        validated = type(self).from_mapping(raw)
        return replace(self, **{name: getattr(validated, name) for name in changes})

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {}
        for f in fields(self):
            if f.name == self._EXTRAS_FIELD:
                continue
            d[f.name] = _to_plain(getattr(self, f.name))

        extra = getattr(self, self._EXTRAS_FIELD, {})
        if extra:
            d[self._EXTRAS_TOML_KEY] = _to_plain(dict(extra))
        return d

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) :
        return build_config(cls, raw, extras_field=cls._EXTRAS_FIELD)
    
