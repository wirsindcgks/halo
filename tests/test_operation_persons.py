"""Detected persons in the main view."""

import time
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
import pytest
from fakes import FakePersonDetector
from operation import A, B, Make, Operator
from PySide6.QtTest import QTest

from halo.core.interfaces import Detection, Person
from halo.core.settings import Acceleration, AdvancedSettings, SourceKind, VideoSource
from halo.ui.theme import HEAD_COLOURS, LIGHT_OFF

LEFT = Detection(0.2, 0.1, 0.4, 0.9, 0.9)
RIGHT = Detection(0.6, 0.1, 0.8, 0.9, 0.8)
WITH_TEXTS = 2000
"""Wide enough for the texts of the toolbar with the fonts of every system."""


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
    operator.card("A").quick_button.click()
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
    """Two clicks are enough: take control and choose the person."""
    operator.card(name).quick_button.click()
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


def test_click_on_a_person_takes_control(make: Make, video: VideoSource) -> None:
    operator = make(A)
    operator.detector = FakePersonDetector([LEFT, RIGHT])
    play(operator, video)
    operator.wait_for(lambda: len(operator.window.video.persons) == 2)
    operator.card("A").select_button.click()
    operator.click(0.7, 0.3)
    status = operator.window.engine.status("A")
    assert status.engaged and status.person is not None


def test_person_is_followed_in_the_dark_until_they_are_lost(make: Make, video: VideoSource) -> None:
    operator = make(A)
    detector = FakePersonDetector([RIGHT])
    operator.detector = detector
    play(operator, video)
    operator.wait_for(lambda: len(operator.window.video.persons) == 1)
    follow(operator, "A", RIGHT)
    operator.card("A").quick_button.click()
    operator.wait_for(lambda: operator.last_dimmer("A") == 0)
    assert operator.card("A").state_label.text() == "Follows in the dark"
    assert list(operator.window.video.followed.values()) == [LIGHT_OFF]
    operator.detector = FakePersonDetector([])
    advanced = replace(operator.window.config.advanced, resolution=320, loss_time=0.2)
    operator.window.change_config(replace(operator.window.config, advanced=advanced))
    operator.wait_for(lambda: operator.card("A").state_label.text() == "Person lost")
    status = operator.window.engine.status("A")
    assert (status.active, status.light, status.person) == (True, False, None)


def test_click_beside_the_persons_lights_the_position(make: Make, video: VideoSource) -> None:
    operator = make(A)
    operator.detector = FakePersonDetector([LEFT])
    play(operator, video)
    operator.wait_for(lambda: len(operator.window.video.persons) == 1)
    operator.card("A").quick_button.click()
    operator.click(0.5, 0.5)
    status = operator.window.engine.status("A")
    assert status.person is None and status.position == pytest.approx((0.5, 0.5), abs=0.01)


def test_person_is_highlighted_before_the_click(make: Make, video: VideoSource) -> None:
    operator = make(A)
    operator.detector = FakePersonDetector([LEFT, RIGHT])
    play(operator, video)
    view = operator.window.video
    operator.wait_for(lambda: len(view.persons) == 2)

    def hovered(x: float) -> Detection | None:
        operator.point_at(x, 0.5)
        return None if view.hovered is None else view.hovered.box

    assert hovered(0.3) is None  # No moving head is selected.
    operator.card("A").select_button.click()
    assert hovered(0.31) == LEFT
    assert hovered(0.7) == RIGHT
    assert hovered(0.5) is None
    operator.bar().position_button.click()
    assert hovered(0.3) is None


def test_person_behind_a_name_is_followed(make: Make, video: VideoSource) -> None:
    operator = make(A, B)
    operator.detector = FakePersonDetector([LEFT])
    play(operator, video)
    view = operator.window.video
    operator.wait_for(lambda: len(view.persons) == 1)
    operator.card("A").quick_button.click()
    operator.bar().position_button.click()
    operator.click(0.3, 0.6)  # The name of A covers a part of the person.
    operator.card("B").quick_button.click()
    view.grab()
    [name] = [rect for rect, name in view._tags if name == "A"]  # pyright: ignore[reportPrivateUsage]
    operator.click(*view.to_picture(name.center()))
    assert operator.window.engine.status("B").person is not None


def test_name_above_a_person_stands_for_the_person(make: Make, video: VideoSource) -> None:
    operator = make(A, B)
    person = replace(LEFT, top=0.4)  # Leaves room for the name above the box.
    operator.detector = FakePersonDetector([person])
    play(operator, video)
    view = operator.window.video
    operator.wait_for(lambda: len(view.persons) == 1)
    operator.card("A").quick_button.click()
    operator.click(0.3, 0.6)
    operator.card("B").quick_button.click()
    view.grab()
    [name] = [rect for rect, name in view._tags if name == "A"]  # pyright: ignore[reportPrivateUsage]
    x, y = view.to_picture(name.center())
    assert view.person_at(x, y) is None
    operator.point_at(x, y)
    assert view.hovered == view.persons[0]
    operator.click(x, y)
    status = operator.window.engine.status
    assert status("B").person == status("A").person is not None
    assert operator.bar().name_label.text() == "B"


def test_person_outside_the_area_cannot_be_followed(make: Make, video: VideoSource) -> None:
    operator = make(replace(A, area=((0.5, 0.2), (0.8, 0.2), (0.8, 0.8), (0.5, 0.8))))
    operator.detector = FakePersonDetector([LEFT])
    play(operator, video)
    operator.wait_for(lambda: len(operator.window.video.persons) == 1)
    operator.card("A").select_button.click()
    operator.click(0.3, 0.3)
    note = operator.window.video.note
    assert note is not None and "cannot be followed" in note[1]
    assert not operator.window.engine.status("A").engaged


def test_position_is_lit_on_a_person_until_the_release(make: Make, video: VideoSource) -> None:
    operator = make(A)
    operator.detector = FakePersonDetector([LEFT])
    play(operator, video)
    operator.wait_for(lambda: len(operator.window.video.persons) == 1)
    operator.card("A").quick_button.click()
    operator.bar().position_button.click()
    operator.click(0.3, 0.3)
    status = operator.window.engine.status("A")
    assert status.active and status.person is None
    operator.bar().control_button.click()
    operator.wait_for(lambda: operator.window.engine.all_released)
    operator.card("A").quick_button.click()
    assert operator.bar().automatic_button.isChecked()
    operator.click(0.3, 0.3)
    assert operator.window.engine.status("A").person is not None


def test_names_of_all_followers_are_shown_while_the_person_is_not_detected(make: Make) -> None:
    operator = make(replace(A, area=B.area), B)
    engine = operator.window.engine
    now = time.perf_counter()
    engine.see([Person(1, LEFT)], now - 0.1)
    assert engine.follow("A", 1)
    engine.see([Person(1, replace(LEFT, left=0.22, right=0.42))], now)
    assert engine.follow("B", 1)
    engine.see([], now)
    operator.refresh()
    view = operator.window.video
    a, b = view.targets
    assert a.person == b.person == 1 and a.position != b.position
    view.grab()
    tags = {name: rect for rect, name in view._tags}  # pyright: ignore[reportPrivateUsage]
    assert tags["A"].top() == tags["B"].top()
    assert not tags["A"].intersects(tags["B"])


def test_lost_person_is_chosen_again_with_one_click(make: Make, video: VideoSource) -> None:
    operator = make(A)
    operator.detector = FakePersonDetector([RIGHT])
    play(operator, video)
    operator.wait_for(lambda: len(operator.window.video.persons) == 1)
    follow(operator, "A", RIGHT)
    operator.window.engine.see([], 0.0)
    operator.window.engine._heads["A"].lose_person()  # pyright: ignore[reportPrivateUsage]
    assert operator.card("A").state_label.text() == "Person lost"
    operator.wait_for(lambda: bool(operator.window.engine._persons))  # pyright: ignore
    operator.click(0.7, 0.3)
    assert operator.window.engine.status("A").person is not None


@pytest.mark.parametrize(("min_rate", "warned"), [(1.0, False), (59.0, True)])
def test_rate_is_shown_with_a_warning_when_it_is_too_low(
    make: Make, video: VideoSource, min_rate: float, warned: bool
) -> None:
    operator = make(A)
    operator.detector = FakePersonDetector([])
    advanced = AdvancedSettings(min_rate=min_rate)
    operator.window.change_config(replace(operator.window.config, advanced=advanced, video=video))
    operator.window.resize(WITH_TEXTS, 700)
    status = operator.window.detection_status
    operator.wait_for(lambda: any(digit in status.toolTip() for digit in "123456789"))
    QTest.qWait(1200)
    operator.window.refresh()
    assert status.isVisible()
    assert "FPS" in status.toolTip()
    assert ("FPS too low" in status.text()) is warned
    assert ("good" in status.text()) is not warned
    operator.window.resize(640, 480)  # A small window shows only the warning.
    short = operator.window._operation.detection_short  # pyright: ignore[reportPrivateUsage]
    operator.wait_for(lambda: short.isVisible())
    assert not status.isVisible()
    assert ("FPS" in short.text()) is warned


def test_missing_detection_is_shown_without_a_camera(make: Make) -> None:
    operator = make(A)
    operator.window.resize(WITH_TEXTS, 700)
    operator.refresh()
    assert operator.window.detection_status.isVisible()
    assert operator.window.detection_status.text() == "No person detection"


def test_hardware_and_fallback_to_the_cpu_are_shown(make: Make, video: VideoSource) -> None:
    operator = make(A)
    detector = FakePersonDetector([LEFT])
    operator.detector = detector
    play(operator, video)
    operator.wait_for(lambda: "FAKE" in operator.window.detection_status.toolTip())
    assert operator.window.detection_message == ""
    detector.fallback = "CUDA: out of memory"
    operator.window.refresh()
    assert "CUDA: out of memory" in operator.window.detection_message


def test_other_hardware_loads_the_model_again(make: Make, video: VideoSource) -> None:
    operator = make(A)
    operator.detector = FakePersonDetector([])
    play(operator, video)
    operator.wait_for(lambda: "FAKE" in operator.window.detection_status.toolTip())
    other = FakePersonDetector([])
    other.hardware = "OTHER"
    operator.detector = other
    config = operator.window.config
    advanced = replace(config.advanced, acceleration=Acceleration.CPU)
    operator.window.change_config(replace(config, advanced=advanced))
    operator.wait_for(lambda: "OTHER" in operator.window.detection_status.toolTip())
