"""Interfaces of the exchangeable modules: video input, person detection and light output.

The core knows only these classes. The modules implement them in `halo.inputs`, `halo.detection` and
`halo.outputs`.
"""

from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from halo.core.devices import MovingHead


@dataclass(frozen=True, eq=False)
class Frame:
    """One camera picture."""

    image: NDArray[np.uint8]
    """Height x width x 3 colour channels in the order blue, green, red."""
    timestamp: float
    """When the picture was received, in seconds of `time.perf_counter()`.

    Not `time.monotonic()`: on Windows it only changes every 16 ms."""


@dataclass(frozen=True)
class Detection:
    """The box around a detected person, in relative positions.

    0, 0 is the top left corner of the picture and 1, 1 the bottom right one, so the values do not
    depend on the resolution.
    """

    left: float
    top: float
    right: float
    bottom: float
    confidence: float
    """From 0 (unsure) to 1 (sure)."""


TARGET_SHARE = 1 / 3
"""How far below the top edge of a person the target is, in shares of their height. This is the
chest, where the operator also clicks for the calibration."""


@dataclass(frozen=True)
class Person:
    """A detected person who keeps the same number across frames."""

    id: int
    box: Detection
    """As it was detected."""
    edges: tuple[float, float] | None = None
    """The upper and lower edge of the person, calmer than those of the box: its lower one jumps
    when the legs are not detected. `None`: those of the box."""

    @property
    def x(self) -> float:
        """The target is the chest, not the feet: people may stand behind a lectern."""
        return (self.box.left + self.box.right) / 2

    @property
    def y(self) -> float:
        top, bottom = self.edges or (self.box.top, self.box.bottom)
        return top + TARGET_SHARE * (bottom - top)


@dataclass(frozen=True)
class LightValues:
    """What one moving head should do. The output module converts the units for its target."""

    pan: float
    """Degrees, 0 is the middle of the range."""
    tilt: float
    """Degrees, 0 is the middle of the range."""
    zoom: float
    """Beam angle in degrees."""
    dimmer: float | None
    """From 0 (dark) to 1 (full). `None`: the lighting software controls it, so do not send it."""


class VideoInputError(Exception):
    """The video source is missing or was lost."""


class VideoInput(ABC):
    """An open video source. Creating a module opens its source or raises `VideoInputError`."""

    @abstractmethod
    def read(self) -> Frame | None:
        """Wait for the next frame and return it, or `None` when the video has ended.

        Blocks, so do not call it in the user interface thread. Raises `VideoInputError` when the
        source is lost.
        """

    @abstractmethod
    def close(self) -> None:
        """Release the source."""


class DetectorError(Exception):
    """The detection cannot be used, for example because its model is missing."""


class PersonDetector(ABC):
    """Creating a module loads its model or raises `DetectorError`."""

    hardware: str = ""
    """What the detection runs on, for the user interface."""
    fallback: str = ""
    """Why it does not run on the wanted hardware but on the CPU."""

    @abstractmethod
    def detect(self, frame: Frame) -> list[Detection]:
        """Return the persons in the frame. May take long; do not call it in the user interface
        thread."""

    def look_closer(self, frame: Frame, place: Detection) -> Detection | None:
        """Search again for one person who should be at this place but was not found, for example
        with this part of the picture enlarged. A module that cannot do that finds nobody."""
        return None


class LightOutput(ABC):
    """Sends values to the lighting software. Creating a module must not send anything."""

    @abstractmethod
    def set_heads(self, heads: Iterable[MovingHead]) -> None:
        """Know these moving heads from now on. Sends nothing."""

    @abstractmethod
    def send(self, device: str, values: LightValues) -> None:
        """Send the values for the moving head with this name, without waiting for an answer."""

    @abstractmethod
    def release(self, device: str) -> None:
        """Give the moving head back to the lighting software, if it offers a way to do that."""

    @abstractmethod
    def close(self) -> None:
        """Release the connection without sending anything."""
