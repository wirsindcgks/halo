import time
from collections.abc import Callable
from pathlib import Path

import pytest
from fakes import returning
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from halo.config.model import Config
from halo.config.store import ConfigStore
from halo.core.devices import CalibrationPoint, MovingHead
from halo.core.settings import SourceKind, VideoSource
from halo.ui.i18n import Translator
from halo.ui.main_window import MainWindow

CAMERA = Config(video=VideoSource(SourceKind.FILE, "missing.avi"))

MakeWindow = Callable[[], MainWindow]


@pytest.fixture
def make_window(qapp: QApplication, tmp_path: Path) -> MakeWindow:
    return lambda: MainWindow(Translator("en"), ConfigStore(tmp_path))


def notices(window: MainWindow) -> list[str]:
    return [box.text() for box in window.findChildren(QMessageBox)]


def choose(monkeypatch: pytest.MonkeyPatch, method: str, path: Path) -> None:
    monkeypatch.setattr(QFileDialog, method, returning((str(path), "")))


@pytest.mark.parametrize(
    ("language", "text"), [("en", "No camera selected"), ("de", "Keine Kamera ausgewählt")]
)
def test_window_shows_texts_in_its_language(
    qapp: QApplication, tmp_path: Path, language: str, text: str
) -> None:
    window = MainWindow(Translator(language), ConfigStore(tmp_path))
    assert window.windowTitle() == "Halo Light"
    assert window.video.message == text


def test_missing_camera_shows_a_message_with_its_address(make_window: MakeWindow) -> None:
    window = make_window()
    missing = VideoSource(SourceKind.FILE, "missing.mp4")
    window.change_config(Config(video=missing))
    end = time.monotonic() + 5
    while "No picture from missing.mp4" not in window.video.message:
        assert time.monotonic() < end
        QTest.qWait(10)
    window.change_config(Config())
    window.refresh()
    assert window.video.message == "No camera selected"


def test_normal_start_shows_no_notice(make_window: MakeWindow) -> None:
    assert notices(make_window()) == []


def test_broken_configuration_is_shown_at_start(make_window: MakeWindow, tmp_path: Path) -> None:
    (tmp_path / "halo.yaml").write_text("video: [", encoding="utf-8")
    [notice] = notices(make_window())
    assert "halo.yaml" in notice


def test_configuration_is_saved_under_a_new_name_and_opened_again(
    make_window: MakeWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = make_window()
    window.change_config(CAMERA)
    choose(monkeypatch, "getSaveFileName", tmp_path / "other")
    window.save_as_action.trigger()
    assert (tmp_path / "other.yaml").exists()
    window.change_config(Config())
    window.change_config(CAMERA)
    choose(monkeypatch, "getOpenFileName", tmp_path / "halo.yaml")
    window.open_action.trigger()
    assert window.config == CAMERA
    assert notices(window) == []


def test_opening_a_broken_file_shows_a_notice(
    make_window: MakeWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = make_window()
    (tmp_path / "bad.yaml").write_text("- 1", encoding="utf-8")
    choose(monkeypatch, "getOpenFileName", tmp_path / "bad.yaml")
    window.open_action.trigger()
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
    actions = window.calibration_menu.actions()
    assert [action.text() for action in actions] == ["A…", "B…"]
    calibration = window.calibrate("B")
    changed = MovingHead("B", points=(CalibrationPoint(0.1, 0.2, 1, 2, 30),))
    calibration.changed.emit(changed)
    calibration.close()
    assert make_window().config.heads == (MovingHead("A"), changed)


def test_broken_profile_is_shown_at_start(make_window: MakeWindow, tmp_path: Path) -> None:
    (tmp_path / "profiles").mkdir()
    (tmp_path / "profiles" / "desk.yaml").write_text("name: 3", encoding="utf-8")
    [notice] = notices(make_window())
    assert "desk.yaml" in notice
