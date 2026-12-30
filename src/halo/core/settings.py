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
    """Time in the dark at a new position before fading in, so that the wash has arrived. Only used
    when the time cannot be calculated, see `MovingHead.is_timed`."""
    max_brightness: float = 1.0
    fade_in: float = 1.0
    fade_out: float = 1.0
    move_lit: bool = False
    """Move an active wash to a new position with the light on instead of dark."""
    reserve: float = 0.5
    """Added to the calculated time for accelerating, braking and zooming."""

    def __post_init__(self) -> None:
        if min(self.wait_time, self.fade_in, self.fade_out, self.reserve) < 0:
            raise ValueError("times must not be negative")
        if not 0 <= self.max_brightness <= 1:
            raise ValueError("max_brightness must be from 0 to 1")


class ModelSize(StrEnum):
    """Larger models find persons more reliably but are slower."""

    NANO = "nano"
    SMALL = "small"
    MEDIUM = "medium"


class Acceleration(StrEnum):
    """The hardware that runs the detection."""

    AUTO = "auto"
    """The best one this computer has."""
    CPU = "cpu"
    CUDA = "cuda"
    """NVIDIA graphics card."""
    MPS = "mps"
    """Apple chip."""
    DIRECTML = "directml"
    """AMD graphics card, on Windows."""
    OPENVINO = "openvino"
    """Intel hardware. Also makes other processors faster."""


@dataclass(frozen=True)
class AdvancedSettings:
    """Settings that are not needed in everyday use."""

    model: ModelSize = ModelSize.NANO
    resolution: int = 640
    """Longest side of the picture the model gets, in pixels. Smaller is faster."""

    acceleration: Acceleration = Acceleration.AUTO
    smoothing: float = 0.5
    """From 0 (a wash follows a person at once) to 1 (very calm, but slower)."""

    lead_time: float = 0.3
    """How far ahead of a walking person a wash aims, in seconds. Makes up for the delay of the
    camera and of the moving head, which Halo cannot measure."""

    loss_time: float = 1.5
    """How long a wash looks for its person when they are not detected, in seconds. After it, it
    stays lit where they should be."""

    min_rate: float = 12.0
    """Below this number of detections per second, a warning is shown."""

    def __post_init__(self) -> None:
        if self.min_rate <= 0:
            raise ValueError("min_rate must be above 0")
        if self.loss_time <= 0:
            raise ValueError("loss_time must be above 0")
        if not 0 <= self.smoothing <= 1:
            raise ValueError("smoothing must be from 0 to 1")
        if not 0 <= self.lead_time <= 1:
            raise ValueError("lead_time must be from 0 to 1")
        if not 160 <= self.resolution <= 1920 or self.resolution % 32:
            raise ValueError("resolution must be a multiple of 32 from 160 to 1920")
