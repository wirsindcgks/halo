"""Detected persons in the main view."""

from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
import pytest
from fakes import FakePersonDetector
from operation import A, Make, Operator

from halo.core.interfaces import Detection
from halo.core.settings import SourceKind, VideoSource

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
