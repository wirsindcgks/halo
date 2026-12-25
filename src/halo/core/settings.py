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
