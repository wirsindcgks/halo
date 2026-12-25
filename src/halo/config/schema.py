"""Converts dataclasses to plain YAML data and back, and checks the data on the way in."""

import math
from dataclasses import MISSING, fields, is_dataclass
from enum import Enum
from pathlib import Path
from types import UnionType
from typing import Any, TypeAliasType, cast, get_args, get_origin, get_type_hints

import yaml


class ConfigError(Exception):
    """The data cannot be used. The text names the place, for example `heads[1].name`."""


def read_yaml(path: Path) -> object:
    """Return the content of the file; an empty file is an empty dictionary."""
    try:
        data: object = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as error:
        raise ConfigError(str(error)) from error
    return {} if data is None else data


def to_data(value: object) -> object:
    if is_dataclass(value) and not isinstance(value, type):
        return {f.name: to_data(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, tuple):
        return [to_data(item) for item in cast(tuple[object, ...], value)]
    if isinstance(value, Enum):
        return value.value
    if value is None or isinstance(value, bool | int | float | str):
        return value
    raise TypeError(f"cannot store {type(value).__name__}")


def from_data[T](cls: type[T], data: object) -> T:
    return cast(T, _read(cls, data, ""))


def _read(kind: Any, data: object, place: str) -> object:
    if isinstance(kind, TypeAliasType):
        kind = kind.__value__
    origin = get_origin(kind)
    if origin is UnionType:
        if data is None:
            return None
        [inner] = [arg for arg in get_args(kind) if arg is not type(None)]
        return _read(inner, data, place)
    if origin is tuple:
        return _read_tuple(get_args(kind), data, place)
    if is_dataclass(kind):
        return _read_dataclass(cast(type, kind), data, place)
    if issubclass(kind, Enum):
        try:
            return kind(data)
        except ValueError:
            allowed = ", ".join(str(item.value) for item in kind)
            raise _error(place, f"must be one of: {allowed}") from None
    if kind is float and isinstance(data, int | float) and not isinstance(data, bool):
        if not math.isfinite(data):
            raise _error(place, "must be a finite number")
        return float(data)
    if type(data) is not kind:
        raise _error(place, f"must be {_NAMES[kind]}")
    return data


_NAMES: dict[type, str] = {
    str: "a text",
    int: "a whole number",
    float: "a number",
    bool: "true or false",
}


def _read_tuple(args: tuple[Any, ...], data: object, place: str) -> object:
    if not isinstance(data, list):
        raise _error(place, "must be a list")
    items = cast(list[object], data)
    if args[-1] is Ellipsis:
        args = (args[0],) * len(items)
    elif len(items) != len(args):
        raise _error(place, f"must have {len(args)} entries")
    pairs = zip(args, items, strict=True)
    return tuple(_read(arg, item, f"{place}[{i}]") for i, (arg, item) in enumerate(pairs))


def _read_dataclass(cls: Any, data: object, place: str) -> object:
    if not isinstance(data, dict):
        raise _error(place or cls.__name__, "must be a list of names and values")
    entries = cast(dict[object, object], data)
    known = {f.name: f for f in fields(cls)}
    for name in entries:
        if name not in known:
            raise _error(_join(place, str(name)), "is unknown")
    hints = get_type_hints(cls)
    values: dict[str, object] = {}
    for name, f in known.items():
        if name in entries:
            values[name] = _read(hints[name], entries[name], _join(place, name))
        elif f.default is MISSING and f.default_factory is MISSING:
            raise _error(_join(place, name), "is missing")
    try:
        return cls(**values)
    except ValueError as error:
        raise _error(place, str(error)) from error


def _join(place: str, name: str) -> str:
    return f"{place}.{name}" if place else name


def _error(place: str, text: str) -> ConfigError:
    return ConfigError(f"{place}: {text}" if place else text)
