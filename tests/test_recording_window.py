"""The recording as the operator sees it, through the whole program."""

import json
import shutil
import time
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fakes import FakePersonDetector, returning
from operation import A, B, Make, Operator
from PySide6.QtCore import QEventLoop, QPoint, QRect, Qt, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from halo.config.model import Config
from halo.core.interfaces import Detection, Frame, VideoInput
from halo.core.settings import SourceKind, VideoSource
from halo.recording.form import RecordingForm
from halo.recording.session import GB, Session
from halo.ui import main_window
from halo.ui.i18n import Translator
from halo.ui.settings_view import Page

CAMERA = VideoSource(SourceKind.DEVICE, "7")
BOX = Detection(0.4, 0.4, 0.6, 0.6, 0.9)


class NoisyCamera(VideoInput):
    def read(self) -> Frame | None:
        time.sleep(0.03)
        image = np.random.default_rng().integers(0, 255, (48, 64, 3), dtype=np.uint8)
        return Frame(image, time.perf_counter())

    def close(self) -> None:
        pass


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    return tmp_path / "recordings"


@pytest.fixture
def operator(make: Make, monkeypatch: pytest.MonkeyPatch) -> Iterator[Operator]:
    monkeypatch.setattr(main_window, "OpenCvInput", returning(NoisyCamera()))
    created = make(A, B)
    created.window.recorder.change_limit(1)
    yield created
    created.window.recorder.close()


def run(seconds: float) -> None:
    """Unlike `QTest.qWait`, this lets the other threads work."""
    loop = QEventLoop()
    QTimer.singleShot(round(seconds * 1000), loop.quit)
    loop.exec()


def log(folder: Path) -> list[dict[str, Any]]:
    [path] = folder.glob("*/log.jsonl")
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


def test_button_starts_and_stops_and_shows_the_time(
    operator: Operator, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = operator.window
    button = window.record_button
    window.resize(2000, 720)  # Wide enough for the text with every font.
    QApplication.processEvents()
    operator.refresh()
    assert button.isVisible() and button.text() == "Record" and not button.isChecked()
    assert not folder.exists()
    button.click()
    operator.refresh()
    assert window.recorder.is_recording and button.isChecked() and button.text() == "0:00:00"
    monkeypatch.setattr(type(window.recorder), "elapsed", 3725.9)
    operator.refresh()
    assert button.text() == "1:02:05"
    button.click()
    operator.refresh()
    assert not window.recorder.is_recording
    assert not button.isChecked() and button.text() == "Record"
    window.recorder.close()  # Waits until everything is written.
    assert len(list(folder.iterdir())) == 1


@pytest.mark.parametrize("width", [1280, 640, 300])
@pytest.mark.parametrize("language", ["en", "de"])
def test_everything_stays_visible_in_a_narrow_window(
    make: Make, width: int, language: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("operation.Translator", lambda _: Translator(language))  # pyright: ignore
    operator = make(A)
    window = operator.window
    window.resize(width, 700)
    window.recorder.change_limit(1)
    for _ in range(2):
        QApplication.processEvents()
        operator.refresh()
        places = [
            QRect(button.mapTo(window, QPoint(0, 0)), button.size())
            for button in (window.record_button, window.release_all_button)
        ]
        assert window.record_button.isVisible() and window.release_all_button.isVisible()
        assert all(window.rect().contains(place) for place in places)
        assert places[0].right() < places[1].left()
        room = window.record_button.sizeHint().width()
        assert window.record_button.width() >= room
        window.record_button.click()  # The second time with the elapsed time.
    window.recorder.stop()


def test_whole_session_is_in_the_log(operator: Operator, folder: Path) -> None:
    window = operator.window
    operator.detector = FakePersonDetector([BOX])
    window.record_button.click()
    window.change_config(Config(video=CAMERA, heads=(A, B)))
    run(1)
    operator.card("A").select_button.click()
    operator.click(0.5, 0.5)
    operator.card("B").select_button.click()
    operator.click(0.1, 0.9)
    operator.card("A").select_button.click()
    operator.click(0.05, 0.05)
    run(0.5)
    window.close()
    operator.wait_for(lambda: window.engine.all_released)
    window.refresh()
    window.close()
    assert not window.recorder.is_recording
    lines = log(folder)
    assert lines[-1]["event"] == "end"  # Closing Halo has ended the recording.
    pictures = {(line["video"], line["picture"]) for line in lines if line["event"] == "picture"}
    detections = [line for line in lines if line["event"] == "detection"]
    assert len(pictures) > 20 and len(detections) > 10
    assert all((line["video"], line["picture"]) in pictures for line in detections)
    assert detections[-1]["persons"][0]["box"] == [0.4, 0.4, 0.6, 0.6]
    states = [line for line in lines if line["event"] == "detection_state"]
    assert states[-1]["state"] == "running" and states[-1]["hardware"] == "FAKE"
    clicks = [line for line in lines if line["event"] == "click"]
    assert [(line["heads"], line["mode"]) for line in clicks] == [
        *((["A"], "automatic"), (["B"], "automatic"), (["A"], "automatic")),
    ]
    assert clicks[0]["x"] == pytest.approx(0.5, abs=0.01)
    assert [bool(line["refused"]) for line in clicks] == [False, False, True]
    [follow] = [line for line in lines if line["event"] == "follow"]
    assert follow["head"] == "A" and follow["accepted"]
    assert [line["accepted"] for line in lines if line["event"] == "go_to"] == [True, False]
    light = [line for line in lines if line["event"] == "light"]
    assert light[-1]["heads"]["A"]["state"] == "released"
    assert any(line["heads"]["A"]["person"] == follow["person"] for line in light)
    assert "live" in [line["state"] for line in lines if line["event"] == "camera"]


def test_closer_look_is_marked(operator: Operator, folder: Path) -> None:
    class Detector(FakePersonDetector):
        def __init__(self) -> None:
            super().__init__([BOX])
            self.count = 0

        def detect(self, frame: Frame) -> list[Detection]:
            self.count += 1
            return [BOX] if self.count < 10 else []

        def look_closer(self, frame: Frame, place: Detection) -> Detection | None:
            return replace(BOX, confidence=0.6)

    operator.detector = Detector()
    operator.window.record_button.click()
    operator.window.change_config(Config(video=CAMERA, heads=(A,)))
    run(1)
    operator.window.recorder.close()
    found = [line for line in log(folder) if line["event"] == "detection"]
    assert not found[0]["boxes"][0]["closer"] and found[0]["looked_at"] == []
    assert found[-1]["boxes"][0]["closer"] and len(found[-1]["looked_at"]) == 1


def test_calibration_is_recorded(operator: Operator, folder: Path) -> None:
    operator.window.record_button.click()
    operator.window.calibrate("A").finish()
    operator.window.recorder.close()
    assert "calibration" in [line["event"] for line in log(folder)]


def test_full_disk_shows_a_message_that_blocks_nothing(operator: Operator, folder: Path) -> None:
    window = operator.window
    free = shutil.disk_usage(folder.parent).free / GB
    unlimited = property(lambda self: free + 1000)  # pyright: ignore
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(type(window.recorder), "min_free_gb", unlimited)
        window.record_button.click()
        operator.wait_for(lambda: not window.recorder.is_recording)
        operator.refresh()
    [box] = window.findChildren(QMessageBox)
    assert "disk" in box.text() and box.windowModality() is Qt.WindowModality.NonModal
    assert not window.record_button.isChecked()
    operator.card("A").select_button.click()
    operator.click(0.5, 0.5)
    assert window.engine.status("A").position is not None
    box.close()


def test_error_shows_its_text(operator: Operator, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(self: Session) -> None:
        raise OSError("drive is gone")

    monkeypatch.setattr(Session, "_open", broken)
    operator.window.record_button.click()
    operator.wait_for(lambda: not operator.window.recorder.is_recording)
    operator.refresh()
    [box] = operator.window.findChildren(QMessageBox)
    assert "drive is gone" in box.text()
    box.close()


def test_limit_can_be_changed_on_the_camera_page(operator: Operator) -> None:
    window = operator.window
    window.open_settings(Page.CAMERA)
    form = window.findChild(RecordingForm)
    assert isinstance(form, RecordingForm) and form.isVisible()
    assert form.min_free.value() == 1
    form.min_free.setValue(35)
    assert window.recorder.min_free_gb == 35
    window._close_settings()  # pyright: ignore[reportPrivateUsage]
    window.open_settings(Page.CAMERA)
    [*_, shown] = window.findChildren(RecordingForm)
    assert shown.min_free.value() == 35


def test_released_halo_can_read_the_configuration(operator: Operator, tmp_path: Path) -> None:
    operator.window.recorder.change_limit(35)
    operator.window.change_config(Config(video=CAMERA, heads=(A,)))
    assert "min_free" not in (tmp_path / "halo.yaml").read_text("utf-8")
