from __future__ import annotations
from collections.abc import Mapping, Callable
from typing import Any
from .errors import ConfigMigrationError



MigrationStep = Callable[[dict[str, Any]], dict[str, Any]]

def migrate(    raw: Mapping[str, Any],
                *,
                from_version: int,
                to_version: int,
                steps: Mapping[int, MigrationStep]) -> tuple[dict[str, Any], bool]:
    data = _copy_plain(raw)
    if from_version > to_version:
        raise ConfigMigrationError(
            f"Config version {from_version} is newer than supported version {to_version}")
    changed = False
    version = from_version
    while version < to_version:
        step = steps.get(version)
        if step is None:
            raise ConfigMigrationError(f"No migration step registered for version {version}")
        data = step(data)
        version += 1
        data.pop("version", None)
        data.setdefault("meta", {})["version"] = version
        changed = True
    return data, changed

def read_version(raw: Mapping[str, Any], *, default: int = 0) -> int:
    meta = raw.get("meta", {})
    if not isinstance(meta, Mapping):
        raise ConfigMigrationError("Config meta must be a table/object")
    value = meta.get("version", raw.get("version", default))
    if type(value) is not int:
        raise ConfigMigrationError(f"Config version must be int, got {value!r}")
    return value

def migrate_v0_to_v1(data: dict[str, Any]) -> dict[str, Any]:
    fields_by_section = {
        "meta": ("app_name", "version", "author"),
        "ui": ("theme", "font_family", "font_size", "somethingelse"),
        "figure": ("dpi", "line_width", "antialias"),
    }
    out = _copy_plain(data)
    for name, keys in fields_by_section.items():
        section = _ensure_table(out.get(name))
        for key in keys:
            if key != "version" and key in out and key not in section:
                section[key] = out.pop(key)
        _pack_unknown_into_extra(section, known_keys={*keys, "_extra"})
        out[name] = section

    _pack_unknown_into_extra(out, known_keys={*fields_by_section, "version", "_extra"})
    return out


def migrate_v1_to_v2(data: dict[str, Any]) -> dict[str, Any]:
    if "ui" in data:
        data["ui"] = _ensure_table(data["ui"])
        data["ui"].pop("somethingelse", None)
    return data


def migrate_v2_to_v3(data: dict[str, Any]) -> dict[str, Any]:
    for section, key, maximum in (("ui", "font_size", 16), ("figure", "dpi", 250), ("export", "dpi", 250)):
        if section not in data:
            continue
        values = data[section] = _ensure_table(data[section])
        value = values.get(key)
        if isinstance(value, (int, float)) and value > maximum:
            values[key] = maximum
    return data


def migrate_v3_to_v4(data: dict[str, Any]) -> dict[str, Any]:
    if "behavior" in data:
        data["behavior"] = _ensure_table(data["behavior"])
        data["behavior"].pop("reporting_destination", None)
    return data


def _ensure_table(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, Mapping):
        return {k: _copy_plain(v) for k, v in value.items()}
    raise ConfigMigrationError(f"Expected table/object, got {type(value).__name__}")

def _pack_unknown_into_extra(data: dict[str, Any], known_keys: set[str]) -> None:
    raw_extra = data.get("_extra")

    if raw_extra is None:
        extra: dict[str, Any] = {}
    elif isinstance(raw_extra, Mapping):
        extra = {k: _copy_plain(v) for k, v in raw_extra.items()}
    else:
        raise ConfigMigrationError("_extra must be a table/object when present")

    for key in list(data.keys()):
        if key not in known_keys:
            extra[key] = data.pop(key)

    if extra:
        data["_extra"] = extra

def _copy_plain(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {k: _copy_plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_copy_plain(x) for x in value]
    return value
