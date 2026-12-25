"""Settings the operator can change. `halo.config` stores them in the configuration file."""

import re
from dataclasses import dataclass
from enum import StrEnum


class SourceKind(StrEnum):
    NONE = "none"
    DEVICE = "device"
    RTSP = "rtsp"
    FILE = "file"


@dataclass(frozen=True)
class VideoSource:
    kind: SourceKind = SourceKind.NONE
    address: str = ""
    """Number of the video device, RTSP address or path of the video file."""
    repeat: bool = True
    """Start a video file again when it has ended."""

    @property
    def shown_address(self) -> str:
        """The address without a user name and password."""
        return re.sub(r"^(\w+://)[^/]*@", r"\1", self.address)


@dataclass(frozen=True)
class WashSettings:
    """How a wash fades and moves. Times in seconds."""

    wait_time: float = 2.0
    """Time in the dark at a new position before fading in, so that the wash has arrived."""
    max_brightness: float = 1.0
    fade_in: float = 1.0
    fade_out: float = 1.0
    move_lit: bool = False
    """Move an active wash to a new position with the light on instead of dark."""

    def __post_init__(self) -> None:
        if min(self.wait_time, self.fade_in, self.fade_out) < 0:
            raise ValueError("times must not be negative")
        if not 0 <= self.max_brightness <= 1:
            raise ValueError("max_brightness must be from 0 to 1")
