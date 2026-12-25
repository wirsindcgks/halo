"""Detected persons in the main view."""

from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
import pytest
from fakes import FakePersonDetector
from operation import A, Make, Operator
from PySide6.QtTest import QTest

from halo.core.interfaces import Detection
from halo.core.settings import Acceleration, AdvancedSettings, SourceKind, VideoSource
from halo.ui.theme import HEAD_COLOURS, LIGHT_OFF

LEFT = Detection(0.2, 0.1, 0.4, 0.9, 0.9)
RIGHT = Detection(0.6, 0.1, 0.8, 0.9, 0.8)


@pytest.fixture
def video(tmp_path: Path) -> VideoSource:
    path = str(tmp_path / "v.avi")
    writer = cv2.VideoWriter(path, cv2.VideoWriter.fourcc(*"MJPG"), 25, (160, 96))
    for i in range(25):
        writer.write(np.full((96, 160, 3), 60 + i, dtype=np.uint8))
    writer.release()
    return VideoSource(SourceKind.FILE, path)


def play(operator: Operator, video: VideoSource) -> None:
    operator.window.change_config(replace(operator.window.config, video=video))


def test_detected_persons_are_marked(make: Make, video: VideoSource) -> None:
    operator = make(A)
    operator.detector = FakePersonDetector([LEFT, RIGHT])
    play(operator, video)
    operator.wait_for(lambda: len(operator.window.video.persons) == 2)
    assert operator.window.detection_message == ""


def test_position_mode_works_without_a_model(make: Make, video: VideoSource) -> None:
    operator = make(A)
    play(operator, video)
    operator.wait_for(lambda: "no model here" in operator.window.detection_message)
    operator.card("A").engage_button.click()
    operator.card("A").position_button.click()
    operator.click(0.5, 0.5)
    assert operator.window.engine.status("A").active


def test_marks_disappear_without_a_camera(make: Make, video: VideoSource) -> None:
    operator = make(A)
    operator.detector = FakePersonDetector([LEFT])
    play(operator, video)
    operator.wait_for(lambda: len(operator.window.video.persons) == 1)
    play(operator, VideoSource())
    operator.refresh()
    assert operator.window.video.persons == []


def follow(operator: Operator, name: str, person: Detection) -> None:
    operator.card(name).engage_button.click()
    operator.card(name).person_button.click()
    operator.click((person.left + person.right) / 2, 0.3)


def test_click_on_a_person_follows_them(make: Make, video: VideoSource) -> None:
    operator = make(A)
    operator.detector = FakePersonDetector([LEFT, RIGHT])
    play(operator, video)
    operator.wait_for(lambda: len(operator.window.video.persons) == 2)
    follow(operator, "A", RIGHT)
    operator.wait_for(lambda: operator.last_pan("A") == pytest.approx(70, abs=1))
    status = operator.window.engine.status("A")
    [followed] = [p for p in operator.window.video.persons if p.id == status.person]
    assert followed.box == RIGHT
    assert operator.window.video.followed == {followed.id: HEAD_COLOURS[0]}
    assert operator.card("A").state_label.text() == "Follows a person"
    operator.click(0.3, 0.3)  # the other person
    operator.wait_for(lambda: operator.last_pan("A") == pytest.approx(30, abs=1))


def test_person_is_followed_in_the_dark_until_they_are_lost(make: Make, video: VideoSource) -> None:
    operator = make(A)
    detector = FakePersonDetector([RIGHT])
    operator.detector = detector
    play(operator, video)
    operator.wait_for(lambda: len(operator.window.video.persons) == 1)
    follow(operator, "A", RIGHT)
    operator.card("A").light_button.click()
    operator.wait_for(lambda: operator.last_dimmer("A") == 0)
    assert operator.card("A").state_label.text() == "Follows in the dark"
    assert list(operator.window.video.followed.values()) == [LIGHT_OFF]
    operator.detector = FakePersonDetector([])
    advanced = replace(operator.window.config.advanced, resolution=320, loss_time=0.2)
    operator.window.change_config(replace(operator.window.config, advanced=advanced))
    operator.wait_for(lambda: operator.card("A").state_label.text() == "Person lost")
    assert not operator.card("A").light_button.isEnabled()


def test_click_beside_the_persons_is_ignored(make: Make, video: VideoSource) -> None:
    operator = make(A)
    operator.detector = FakePersonDetector([LEFT])
    play(operator, video)
    operator.wait_for(lambda: len(operator.window.video.persons) == 1)
    operator.card("A").engage_button.click()
    operator.card("A").person_button.click()
    operator.click(0.5, 0.5)
    assert not operator.window.engine.status("A").active


@pytest.mark.parametrize(("min_rate", "warned"), [(1.0, False), (59.0, True)])
def test_rate_is_shown_with_a_warning_when_it_is_too_low(
    make: Make, video: VideoSource, min_rate: float, warned: bool
) -> None:
    operator = make(A)
    operator.detector = FakePersonDetector([])
    advanced = AdvancedSettings(min_rate=min_rate)
    operator.window.change_config(replace(operator.window.config, advanced=advanced, video=video))
    status = operator.window.detection_status
    operator.wait_for(lambda: any(digit in status.text() for digit in "123456789"))
    operator.window.resize(640, 480)  # The warning must also fit into a small window.
    QTest.qWait(1200)
    operator.window.refresh()
    assert status.isVisible()
    assert "fps" in status.text()
    assert ("slow" in status.text()) is warned


def test_rate_is_visible_without_a_camera(make: Make) -> None:
    operator = make(A)
    operator.refresh()
    assert operator.window.detection_status.isVisible()
    assert "0" in operator.window.detection_status.text()


def test_hardware_and_fallback_to_the_cpu_are_shown(make: Make, video: VideoSource) -> None:
    operator = make(A)
    detector = FakePersonDetector([LEFT])
    operator.detector = detector
    play(operator, video)
    operator.wait_for(lambda: "FAKE" in operator.window.detection_status.text())
    assert operator.window.detection_message == ""
    detector.fallback = "CUDA: out of memory"
    operator.window.refresh()
    assert "CUDA: out of memory" in operator.window.detection_message


def test_other_hardware_loads_the_model_again(make: Make, video: VideoSource) -> None:
    operator = make(A)
    operator.detector = FakePersonDetector([])
    play(operator, video)
    operator.wait_for(lambda: "FAKE" in operator.window.detection_status.text())
    other = FakePersonDetector([])
    other.hardware = "OTHER"
    operator.detector = other
    config = operator.window.config
    advanced = replace(config.advanced, acceleration=Acceleration.CPU)
    operator.window.change_config(replace(config, advanced=advanced))
    operator.wait_for(lambda: "OTHER" in operator.window.detection_status.text())
