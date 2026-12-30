import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np
import pytest
from fakes import returning
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from halo.config.model import Config
from halo.config.store import ConfigStore
from halo.core.devices import CalibrationPoint, MovingHead
from halo.core.interfaces import DetectorError, Frame, PersonDetector, VideoInput
from halo.core.settings import AdvancedSettings, SourceKind, VideoSource, WashSettings
from halo.ui import main_window
from halo.ui.calibration_view import SAVE_MS, CalibrationView
from halo.ui.i18n import Translator
from halo.ui.main_window import MainWindow
from halo.ui.settings_view import SettingsView

CAMERA = Config(video=VideoSource(SourceKind.FILE, "missing.avi"))


class StillCamera(VideoInput):
    def read(self) -> Frame | None:
        time.sleep(0.02)
        return Frame(np.zeros((4, 6, 3), dtype=np.uint8), time.perf_counter())

    def close(self) -> None:
        pass


def no_detector(settings: AdvancedSettings, directory: Path) -> PersonDetector:
    """The real one would be downloaded and loaded, and that goes on after the test."""
    raise DetectorError("not in this test")


MakeWindow = Callable[[], MainWindow]


@pytest.fixture
def make_window(qapp: QApplication, tmp_path: Path) -> Iterator[MakeWindow]:
    windows: list[MainWindow] = []

    def make() -> MainWindow:
        store = ConfigStore(tmp_path)
        windows.append(MainWindow(Translator("en"), store, make_detector=no_detector))
        return windows[-1]

    yield make
    for window in windows:
        window.close()


def test_detection_is_prepared_without_a_camera(qapp: QApplication, tmp_path: Path) -> None:
    prepared = threading.Event()
    window = MainWindow(
        Translator("en"),
        ConfigStore(tmp_path),
        make_detector=no_detector,
        prepare_detection=prepared.set,
    )
    assert prepared.wait(3)
    window.close()


def notices(window: MainWindow) -> list[str]:
    return [box.text() for box in window.findChildren(QMessageBox)]


def choose(monkeypatch: pytest.MonkeyPatch, method: str, path: Path) -> None:
    monkeypatch.setattr(QFileDialog, method, returning((str(path), "")))


@pytest.mark.parametrize(
    ("language", "text"), [("en", "Choose the camera"), ("de", "Kamera auswählen")]
)
def test_window_shows_texts_in_its_language(
    qapp: QApplication, tmp_path: Path, language: str, text: str
) -> None:
    window = MainWindow(Translator(language), ConfigStore(tmp_path))
    assert window.windowTitle() == "Halo Light"
    assert window.guide.steps[0].title.text() == text
    window.close()


def test_guide_leads_through_the_first_steps(
    make_window: MakeWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = make_window()
    window.show()
    monkeypatch.setattr(main_window, "OpenCvInput", returning(StillCamera()))

    def offered() -> list[bool]:
        window.refresh()
        return [step.button.isVisible() for step in window.guide.steps]

    assert offered() == [True, False, False]
    camera = VideoSource(SourceKind.DEVICE, "7")
    window.change_config(Config(video=camera))
    assert offered() == [False, True, False]
    window.change_config(Config(video=camera, heads=(MovingHead("A"),)))
    assert offered() == [False, False, True]
    assert [step.result.text() for step in window.guide.steps[:2]] == [
        "Camera on this computer",
        "A",
    ]
    window.guide.steps[2].button.click()
    calibration = window.findChild(CalibrationView)
    assert isinstance(calibration, CalibrationView) and "A" in calibration.title.text()
    calibration.finish()
    points = tuple(CalibrationPoint(x, y, x, y, 20) for x in (0, 1) for y in (0, 1))
    window.change_config(Config(video=camera, heads=(MovingHead("A", points=points),)))
    window.refresh()
    assert not window.guide.isVisible()


def test_missing_camera_shows_a_message_with_its_address(make_window: MakeWindow) -> None:
    window = make_window()
    missing = VideoSource(SourceKind.FILE, "missing.mp4")
    window.change_config(Config(video=missing))
    end = time.perf_counter() + 5
    while "No picture from missing.mp4" not in window.video.message:
        assert time.perf_counter() < end
        QTest.qWait(10)
    window.change_config(Config())
    window.show()
    window.refresh()
    assert window.guide.isVisible()
    assert window.video.message == ""


def test_frozen_camera_is_shown_in_both_pictures(
    make_window: MakeWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = make_window()
    monkeypatch.setattr(main_window, "OpenCvInput", returning(StillCamera()))
    camera = VideoSource(SourceKind.DEVICE, "7")
    window.change_config(Config(video=camera, heads=(MovingHead("A"),)))
    calibration = window.calibrate("A")
    end = time.perf_counter() + 6
    while "The picture is frozen" not in window.video.message:
        assert time.perf_counter() < end
        QTest.qWait(10)
        time.sleep(0.005)
    assert calibration.view.message == window.video.message
    calibration.finish()


def test_normal_start_shows_no_notice(make_window: MakeWindow) -> None:
    assert notices(make_window()) == []


def test_broken_configuration_is_shown_at_start(make_window: MakeWindow, tmp_path: Path) -> None:
    (tmp_path / "halo.yaml").write_text("video: [", encoding="utf-8")
    [notice] = notices(make_window())
    assert "halo.yaml" in notice


def settings_of(window: MainWindow) -> SettingsView:
    view = window._settings  # pyright: ignore[reportPrivateUsage]
    assert view is not None
    return view


def test_configuration_is_saved_under_a_new_name_and_opened_again(
    make_window: MakeWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = make_window()
    window.change_config(CAMERA)
    choose(monkeypatch, "getSaveFileName", tmp_path / "other")
    window.source_action.trigger()
    settings_of(window).save_as_button.click()
    assert (tmp_path / "other.yaml").exists()
    window.change_config(Config())
    window.change_config(CAMERA)
    choose(monkeypatch, "getOpenFileName", tmp_path / "halo.yaml")
    settings_of(window).open_button.click()
    assert window.config == CAMERA
    assert notices(window) == []


def test_opening_a_broken_file_shows_a_notice(
    make_window: MakeWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = make_window()
    (tmp_path / "bad.yaml").write_text("- 1", encoding="utf-8")
    choose(monkeypatch, "getOpenFileName", tmp_path / "bad.yaml")
    window.source_action.trigger()
    settings_of(window).open_button.click()
    [notice] = notices(window)
    assert "bad.yaml" in notice


@pytest.mark.parametrize("overwrite", [True, False])
def test_broken_file_is_only_overwritten_after_asking(
    make_window: MakeWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, overwrite: bool
) -> None:
    path = tmp_path / "halo.yaml"
    path.write_text("video: [", encoding="utf-8")
    window = make_window()
    answer = QMessageBox.StandardButton.Yes if overwrite else QMessageBox.StandardButton.No
    monkeypatch.setattr(QMessageBox, "question", returning(answer))
    window.change_config(CAMERA)
    assert (path.read_text(encoding="utf-8") == "video: [") is not overwrite
    assert window.config == CAMERA


def test_calibration_is_opened_for_a_device_and_stored(
    make_window: MakeWindow, tmp_path: Path
) -> None:
    window = make_window()
    window.change_config(Config(heads=(MovingHead("A"), MovingHead("B"))))
    calibration = window.calibrate("B")
    changed = MovingHead("B", points=(CalibrationPoint(0.1, 0.2, 1, 2, 30),))
    calibration.changed.emit(changed)
    calibration.finish()
    assert make_window().config.heads == (MovingHead("A"), changed)


@pytest.mark.parametrize("fails", [False, True])
def test_values_of_a_point_are_only_confirmed_when_they_are_saved(
    make_window: MakeWindow, monkeypatch: pytest.MonkeyPatch, fails: bool
) -> None:
    window = make_window()
    point = CalibrationPoint(0.1, 0.2, 1, 2, 30)
    window.change_config(Config(heads=(MovingHead("A", points=(point,)),)))
    calibration = window.calibrate("A")
    calibration.view.pressed.emit(0)
    if fails:

        def fail(store: ConfigStore, overwrite_broken: bool = False) -> None:
            raise OSError("disk full")

        monkeypatch.setattr(ConfigStore, "save", fail)
    calibration.pan.setValue(3)
    QTest.qWait(SAVE_MS + 200)
    assert (calibration.saved.text() == "Saved") is not fails
    assert len(notices(window)) == int(fails)


def test_broken_profile_is_shown_at_start(make_window: MakeWindow, tmp_path: Path) -> None:
    (tmp_path / "profiles").mkdir()
    (tmp_path / "profiles" / "desk.yaml").write_text("name: 3", encoding="utf-8")
    [notice] = notices(make_window())
    assert "desk.yaml" in notice


def test_closing_waits_until_all_moving_heads_are_released(make_window: MakeWindow) -> None:
    window = make_window()
    points = tuple(CalibrationPoint(x, y, x, y, 20) for x in (0, 1) for y in (0, 1))
    settings = WashSettings(wait_time=0, fade_in=0, fade_out=0.2)
    window.change_config(Config(heads=(MovingHead("A", points=points, settings=settings),)))
    window.show()
    window.engine.engage("A")
    window.engine.go_to("A", 0.5, 0.5)
    QTest.qWait(150)
    window.close()
    assert window.isVisible()
    assert not window.engine.all_released
    end = time.perf_counter() + 3
    while window.isVisible():
        assert time.perf_counter() < end
        QTest.qWait(10)
    assert window.engine.all_released
