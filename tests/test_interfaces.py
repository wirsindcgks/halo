import numpy as np
import pytest
from fakes import FakeLightOutput, FakePersonDetector, FakeVideoInput

from halo.core.interfaces import (
    Detection,
    Frame,
    LightOutput,
    LightValues,
    PersonDetector,
    VideoInput,
)


def make_frame(timestamp: float) -> Frame:
    return Frame(np.zeros((4, 6, 3), dtype=np.uint8), timestamp)


@pytest.mark.parametrize("interface", [VideoInput, PersonDetector, LightOutput])
def test_module_without_the_methods_cannot_be_created(interface: type) -> None:
    incomplete = type("Incomplete", (interface,), {})
    with pytest.raises(TypeError, match="abstract"):
        incomplete()


def test_frames_can_be_compared() -> None:
    # Comparing the images would raise an error, because NumPy compares each pixel.
    frame = make_frame(1.0)
    assert frame == frame
    assert frame != make_frame(1.0)


def test_fake_input_delivers_its_frames_and_then_ends() -> None:
    first, second = make_frame(1.0), make_frame(1.04)
    video = FakeVideoInput([first, second])
    assert [video.read(), video.read(), video.read()] == [first, second, None]


def test_fake_detector_returns_its_detections_for_every_frame() -> None:
    person = Detection(left=0.2, top=0.1, right=0.4, bottom=0.9, confidence=0.9)
    detector = FakePersonDetector([person])
    assert detector.detect(make_frame(1.0)) == [person]
    assert detector.detect(make_frame(2.0)) == [person]


def test_fake_output_records_what_was_sent_per_device() -> None:
    output = FakeLightOutput()
    left = LightValues(pan=10, tilt=-20, zoom=15, dimmer=0.5)
    right = LightValues(pan=0, tilt=5, zoom=30, dimmer=0)
    output.send("left", left)
    output.send("right", right)
    assert output.sent == [("left", left), ("right", right)]
    output.release("left")
    assert output.released == ["left"]
