"""The moving heads as the operator describes them."""

from collections.abc import Iterable
from dataclasses import dataclass, field, fields

from halo.core.area import Area
from halo.core.settings import WashSettings

type Range = tuple[float, float]
"""The lowest and the highest value."""


class InvalidDevice(ValueError):
    """A value of a moving head is wrong. `key` tells the user interface which text to show."""

    def __init__(self, key: str, text: str) -> None:
        super().__init__(text)
        self.key = key


@dataclass(frozen=True)
class Addresses:
    """Where the output sends the values of one moving head. An empty address is not used."""

    pan: str = ""
    tilt: str = ""
    zoom: str = ""
    dimmer: str = ""
    release: str = ""
    """Gives the moving head back to the lighting software."""


@dataclass(frozen=True)
class CalibrationPoint:
    """Pan, tilt and zoom that light this position in the picture."""

    x: float
    y: float
    pan: float
    tilt: float
    zoom: float


@dataclass(frozen=True)
class MovingHead:
    name: str
    pan_range: Range = (-270.0, 270.0)
    tilt_range: Range = (-135.0, 135.0)
    zoom_range: Range = (10.0, 60.0)
    pan_time: float = 0.0
    tilt_time: float = 0.0
    """How long the full range takes, in seconds. 0 means unknown."""
    invert_pan: bool = False
    invert_tilt: bool = False
    external_dimmer: bool = False
    """The lighting software controls the dimmer. Halo only aims and never sends a dimmer value."""
    profile: str = ""
    """Name of the profile of the program that controls this moving head."""
    addresses: Addresses = field(default_factory=Addresses)
    points: tuple[CalibrationPoint, ...] = ()
    area: Area = ()
    """The wash only goes to positions in this area."""
    settings: WashSettings = field(default_factory=WashSettings)
    card: tuple[float, float] | None = None
    """Where the operator has put the card of the moving head: its top left corner, relative to the
    picture. It may be beside the picture."""

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise InvalidDevice("name_empty", "the name must not be empty")
        for key, (low, high) in (
            ("pan_range", self.pan_range),
            ("tilt_range", self.tilt_range),
            ("zoom_range", self.zoom_range),
        ):
            if low >= high:
                raise InvalidDevice(key, f"{key}: the minimum must be below the maximum")
        if self.zoom_range[0] <= 0:
            raise InvalidDevice("zoom_range", "zoom_range: the minimum must be above 0")
        if min(self.pan_time, self.tilt_time) < 0 or (self.pan_time > 0) != (self.tilt_time > 0):
            raise InvalidDevice("move_time", "pan_time and tilt_time: both above 0, or both 0")
        for f in fields(self.addresses):
            address: str = getattr(self.addresses, f.name)
            if address and (not address.startswith("/") or " " in address):
                text = f"address {address!r} must start with / and have no spaces"
                raise InvalidDevice("address", text)

    @property
    def is_timed(self) -> bool:
        """Whether the time of a move can be calculated."""
        return self.pan_time > 0 and self.tilt_time > 0


def check_names(heads: Iterable[MovingHead]) -> None:
    """The name identifies a moving head, so it must be unique."""
    names: set[str] = set()
    for head in heads:
        if head.name in names:
            raise InvalidDevice("name_used", f"the name {head.name!r} is used twice")
        names.add(head.name)
