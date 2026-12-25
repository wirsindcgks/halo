"""OSC profiles: how a target program wants to receive the values. One YAML file per program."""

import ipaddress
from dataclasses import dataclass, field
from enum import StrEnum
from importlib.resources import files
from pathlib import Path

from halo.config.schema import ConfigError, from_data, read_yaml
from halo.core.devices import Addresses, Range


class NumberType(StrEnum):
    FLOAT = "float"
    INT = "int"


@dataclass(frozen=True)
class ValueFormat:
    address: str = ""
    """Template; `{name}` stands for the name of the moving head."""
    type: NumberType = NumberType.FLOAT
    range: Range | None = None
    """The values for the ends of the range of the device (dimmer: 0 and 1), for example [0, 1].
    Without a range the value is sent in the unit of Halo: degrees, dimmer 0 to 1."""
    scale: float = 1.0
    """Factor for values without a range."""

    def __post_init__(self) -> None:
        check_template(self.address)


def _default_format() -> ValueFormat:
    return ValueFormat()


@dataclass(frozen=True)
class OscProfile:
    name: str
    port: int
    host: str = "127.0.0.1"
    """IP address of the target. Host names are not allowed: looking them up could take long."""
    pan: ValueFormat = field(default_factory=_default_format)
    tilt: ValueFormat = field(default_factory=_default_format)
    zoom: ValueFormat = field(default_factory=_default_format)
    dimmer: ValueFormat = field(default_factory=_default_format)
    release: str = ""
    """Template of the address that gives a moving head back, if the program has one."""

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("name must not be empty")
        if not 1 <= self.port <= 65535:
            raise ValueError("port must be from 1 to 65535")
        try:
            ipaddress.IPv4Address(self.host)
        except ValueError:
            raise ValueError("host must be an IP address such as 127.0.0.1") from None
        check_template(self.release)

    def addresses(self, name: str) -> Addresses:
        """Fill in the templates. OSC addresses have no spaces; Lightkey uses underscores, too."""
        name = name.replace(" ", "_")
        return Addresses(
            *(
                template.replace("{name}", name)
                for template in (
                    self.pan.address,
                    self.tilt.address,
                    self.zoom.address,
                    self.dimmer.address,
                    self.release,
                )
            )
        )


def check_template(address: str) -> None:
    if address and (not address.startswith("/") or " " in address):
        raise ValueError(f"address {address!r} must start with / and have no spaces")
    if set("{}") & set(address.replace("{name}", "")):
        raise ValueError(f"address {address!r}: only {{name}} is allowed in braces")


def load_profiles(directory: Path) -> tuple[dict[str, OscProfile], list[str]]:
    """Return the included profiles and those in the directory by name, and the problems found.

    A profile in the directory replaces the included one with the same name.
    """
    included = Path(str(files("halo.outputs") / "profiles"))
    profiles: dict[str, OscProfile] = {}
    problems: list[str] = []
    for path in [*sorted(included.glob("*.yaml")), *sorted(directory.glob("*.yaml"))]:
        try:
            profile = from_data(OscProfile, read_yaml(path))
            profiles[profile.name] = profile
        except ConfigError as error:
            problems.append(f"{path}: {error}")
    return profiles, problems
