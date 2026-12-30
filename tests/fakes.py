"""Simple modules for tests that need no camera, model or lighting software."""

from collections.abc import Callable, Iterable

from halo.core.devices import MovingHead
from halo.core.interfaces import (
    Detection,
    Frame,
    LightOutput,
    LightValues,
    PersonDetector,
    VideoInput,
)


class FakeVideoInput(VideoInput):
    """Delivers the given frames without waiting, then ends."""

    def __init__(self, frames: Iterable[Frame]) -> None:
        self._frames = iter(frames)

    def read(self) -> Frame | None:
        return next(self._frames, None)

    def close(self) -> None:
        pass


class FakePersonDetector(PersonDetector):
    """Finds the same persons in every frame."""

    def __init__(self, detections: Iterable[Detection]) -> None:
        self._detections = list(detections)
        self.hardware = "FAKE"

    def detect(self, frame: Frame) -> list[Detection]:
        return list(self._detections)


class FakeLightOutput(LightOutput):
    """Records what was sent."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, LightValues]] = []
        self.released: list[str] = []

    def set_heads(self, heads: Iterable[MovingHead]) -> None:
        pass

    def send(self, device: str, values: LightValues) -> None:
        self.sent.append((device, values))

    def release(self, device: str) -> None:
        self.released.append(device)

    def close(self) -> None:
        pass


def brightness(values: LightValues) -> float:
    """The dimmer value, which must have been sent."""
    assert values.dimmer is not None
    return values.dimmer


def returning[T](value: T) -> Callable[..., T]:
    """A replacement for a function, such as a dialog, that always returns the value."""

    def replacement(*args: object, **options: object) -> T:
        return value

    return replacement
