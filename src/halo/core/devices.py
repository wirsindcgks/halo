"""The moving heads as the operator describes them."""

from dataclasses import dataclass, field

type Range = tuple[float, float]
"""The lowest and the highest value."""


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
class MovingHead:
    name: str
    pan_range: Range = (-270.0, 270.0)
    tilt_range: Range = (-135.0, 135.0)
    zoom_range: Range = (10.0, 60.0)
    invert_pan: bool = False
    invert_tilt: bool = False
    profile: str = ""
    """Name of the profile of the program that controls this moving head."""
    addresses: Addresses = field(default_factory=Addresses)
