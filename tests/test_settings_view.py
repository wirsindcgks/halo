"""All settings, in the place of the picture."""

from dataclasses import replace
from pathlib import Path

import pytest
from fakes import returning
from operation import A, B, Make, Operator
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from halo.config.model import Config
from halo.core.devices import MovingHead
from halo.core.settings import AdvancedSettings, SourceKind, VideoSource
from halo.outputs.profile import load_profiles
from halo.ui.calibration_view import CalibrationView
from halo.ui.i18n import Translator
from halo.ui.settings_view import Page, SettingsView

PROFILES = load_profiles(Path("none"))[0]
VIDEO = VideoSource(SourceKind.RTSP, "rtsp://camera/1")
EXACT = AdvancedSettings(loss_time=1.234)
"""More exact than the window shows."""


class Settings:
    def __init__(self, page: Page = Page.CAMERA, *, locked: bool = False) -> None:
        config = Config(video=VIDEO, advanced=EXACT, heads=(A, B))
        self.window = SettingsView(Translator("en"), config, PROFILES, page, locked=locked)
        self.camera: list[tuple[VideoSource, AdvancedSettings]] = []
        self.heads: list[tuple[MovingHead, ...]] = []
        self.window.camera_saved.connect(lambda *saved: self.camera.append(saved))  # pyright: ignore
        self.window.heads_changed.connect(self.heads.append)
        self.closed = closed = list[bool]()
        # Without `self`, which would keep the window and its shortcuts after the test.
        self.window.closed.connect(lambda: closed.append(True))
        self.window.show()

    def rename(self, name: str) -> None:
        assert self.window.form is not None
        self.window.form.name.setText(name)


def test_camera_is_only_changed_by_save(qapp: QApplication) -> None:
    settings = Settings()
    settings.window.source.rtsp.setText("rtsp://camera/2")
    settings.window.cancel_button.click()
    assert settings.camera == [] and settings.closed
    settings = Settings()
    settings.window.source.rtsp.setText("rtsp://camera/2")
    settings.window.save_button.click()
    assert settings.camera == [(replace(VIDEO, address="rtsp://camera/2"), EXACT)]
    assert settings.closed


def test_head_is_edited_and_saved(qapp: QApplication) -> None:
    settings = Settings(Page.HEADS)
    settings.window.rows[1].edit_button.click()
    settings.rename("Wash")
    settings.window.save_button.click()
    [heads] = settings.heads
    assert [head.name for head in heads] == ["A", "Wash"]
    assert heads[1].points == B.points
    assert settings.window.page is Page.HEADS and not settings.closed


def test_new_head_and_wrong_input(qapp: QApplication) -> None:
    settings = Settings(Page.HEADS)
    settings.window.add_button.click()
    settings.rename("A")
    settings.window.save_button.click()
    assert "already" in settings.window.error.text()
    assert settings.heads == [] and settings.window.page is Page.HEAD
    settings.rename("C")
    settings.window.save_button.click()
    assert [head.name for head in settings.heads[-1]] == ["A", "B", "C"]
    assert settings.window.rows[2].state.text() == "Not calibrated"
    assert "4 points" in settings.window.rows[0].state.text()


def test_wrong_address_opens_the_page_of_the_addresses(qapp: QApplication) -> None:
    settings = Settings(Page.HEADS)
    settings.window.open_head(0)
    form = settings.window.form
    assert form is not None
    form.address_button.click()
    assert settings.window.page is Page.ADDRESSES
    form.addresses["pan"].setText("no slash")
    settings.window.cancel_button.click()
    assert settings.window.page is Page.HEAD
    settings.window.save_button.click()
    assert settings.window.page is Page.ADDRESSES and settings.window.error.text()


def test_head_is_deleted_after_a_question(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(Page.HEADS)
    settings.window.open_head(0)
    monkeypatch.setattr(QMessageBox, "question", returning(QMessageBox.StandardButton.No))
    settings.window.delete_button.click()
    assert settings.heads == []
    monkeypatch.setattr(QMessageBox, "question", returning(QMessageBox.StandardButton.Yes))
    settings.window.delete_button.click()
    assert settings.heads == [(B,)]
    assert settings.window.page is Page.HEADS and len(settings.window.rows) == 1


@pytest.mark.parametrize(
    ("answer", "saved", "page"),
    [(None, 0, Page.HEAD), (False, 0, Page.CAMERA), (True, 1, Page.CAMERA)],
)
def test_other_page_asks_about_unsaved_changes(
    qapp: QApplication,
    monkeypatch: pytest.MonkeyPatch,
    answer: bool | None,
    saved: int,
    page: Page,
) -> None:
    settings = Settings(Page.HEADS)
    settings.window.open_head(0)
    settings.rename("C")
    monkeypatch.setattr(settings.window, "ask_to_save", returning(answer))
    settings.window.camera_button.click()
    assert len(settings.heads) == saved and settings.window.page is page


def test_leaving_asks_only_when_something_was_changed(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings()
    settings.window.source.rtsp.setText("rtsp://camera/2")
    monkeypatch.setattr(settings.window, "ask_to_save", returning(None))
    settings.window.back_button.click()
    assert not settings.closed
    settings.window.source.rtsp.setText(VIDEO.address)
    settings.window.back_button.click()
    assert settings.closed and settings.camera == []


def test_keys_save_and_go_back(qapp: QApplication) -> None:
    settings = Settings(Page.HEADS)
    settings.window.open_head(0)
    form = settings.window.form
    assert form is not None
    settings.rename("C")
    QTest.keyClick(form.name, Qt.Key.Key_Return)
    assert settings.heads[-1][0].name == "C" and settings.window.page is Page.HEADS
    settings.window.open_head(0)
    QTest.keyClick(settings.window, Qt.Key.Key_Escape)
    assert settings.window.page is Page.HEADS and not settings.closed
    QTest.keyClick(settings.window, Qt.Key.Key_Escape)
    assert settings.closed


def test_heads_are_locked_during_the_operation(qapp: QApplication) -> None:
    settings = Settings(Page.HEADS, locked=True)
    assert settings.window.page is Page.CAMERA
    settings.window.heads_button.click()
    assert settings.window.page is Page.CAMERA
    settings.window.set_locked(False)  # The last wash has faded out.
    settings.window.heads_button.click()
    assert settings.window.page is Page.HEADS


def settings_of(operator: Operator) -> SettingsView | None:
    return operator.window._settings  # pyright: ignore[reportPrivateUsage]


def opened(operator: Operator) -> SettingsView:
    operator.window.source_action.trigger()
    view = settings_of(operator)
    assert view is not None and view.isVisible()
    return view


def test_settings_take_the_place_of_the_picture(make: Make) -> None:
    operator = make(A, B)
    window = operator.window
    view = opened(operator)
    assert view.window() is window
    assert not window.video.isVisible() and window.release_all_button.isVisible()
    window.heads_action.trigger()
    assert settings_of(operator) is view and view.page is Page.HEADS
    view.back_button.click()
    assert settings_of(operator) is None and window.video.isVisible()


def test_no_key_takes_control_while_the_settings_are_open(make: Make) -> None:
    operator = make(A)
    view = opened(operator)
    QApplication.processEvents()
    QTest.keyClick(view, Qt.Key.Key_1)
    assert not operator.window.engine.status("A").engaged
    view.back_button.click()
    QApplication.processEvents()
    QTest.keyClick(operator.window, Qt.Key.Key_1)
    assert operator.window.engine.status("A").engaged


def test_settings_are_used_and_lead_to_the_calibration(
    make: Make, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator = make(A, B)
    calibrated: list[str] = []
    monkeypatch.setattr(operator.window, "calibrate", calibrated.append)
    view = opened(operator)
    view.camera_saved.emit(VideoSource(), AdvancedSettings(loss_time=3))
    assert operator.window.config.advanced.loss_time == 3
    view.heads_button.click()
    view.rows[1].calibrate_button.click()
    assert calibrated == ["B"] and settings_of(operator) is None


def test_unsaved_changes_keep_the_settings_open(
    make: Make, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator = make(A)
    window = operator.window
    calibrated: list[str] = []
    monkeypatch.setattr(window, "calibrate", calibrated.append)
    view = opened(operator)
    view.advanced.show_settings(AdvancedSettings())
    view.source.show_source(VIDEO)
    view.source.rtsp.setText("rtsp://camera/2")
    monkeypatch.setattr(view, "ask_to_save", returning(None))
    window.calibration_menu.actions()[0].trigger()
    window.arrange_action.trigger()
    window.close()
    assert settings_of(operator) is view and window.isVisible()
    assert calibrated == [] and not window.arrange_action.isChecked()
    monkeypatch.setattr(view, "ask_to_save", returning(False))
    window.arrange_action.trigger()
    assert settings_of(operator) is None and window.cards.is_arranging


def test_open_settings_are_unlocked_when_the_last_wash_is_released(make: Make) -> None:
    operator = make(A)
    operator.card("A").quick_button.click()
    view = opened(operator)
    operator.refresh()
    assert not view.heads_button.isEnabled()
    operator.window.release_all_button.click()
    operator.wait_for(lambda: operator.window.engine.all_released)
    operator.refresh()
    assert view.heads_button.isEnabled()


def calibration_of(operator: Operator) -> CalibrationView | None:
    return operator.window._calibration  # pyright: ignore[reportPrivateUsage]


def test_calibration_from_the_list_leads_back_to_the_list(make: Make) -> None:
    operator = make(A, B)
    view = opened(operator)
    view.heads_button.click()
    view.rows[1].calibrate_button.click()
    calibration = calibration_of(operator)
    assert calibration is not None and calibration.window() is operator.window
    assert calibration.isVisible() and not operator.window.video.isVisible()
    calibration.changed.emit(replace(B, points=()))
    calibration.done_button.click()
    after = settings_of(operator)
    assert after is not None and after.page is Page.HEADS
    assert after.rows[1].state.text() == "Not calibrated"


def test_calibration_from_the_menu_leads_back_to_the_picture(make: Make) -> None:
    operator = make(A, B)
    window = operator.window
    window.calibration_menu.actions()[0].trigger()
    window.calibration_menu.actions()[1].trigger()
    calibration = calibration_of(operator)
    assert calibration is not None and "B" in calibration.title.text()
    calibration.done_button.click()
    assert calibration_of(operator) is None and settings_of(operator) is None
    assert window.video.isVisible()


@pytest.mark.parametrize("way", ["release", "camera", "arrange", "close"])
def test_every_way_out_of_the_calibration_switches_the_wash_off(make: Make, way: str) -> None:
    operator = make(A)
    window = operator.window
    calibration = window.calibrate("A")
    operator.refresh()
    assert window.release_all_button.isEnabled()
    calibration.drive.click()
    operator.refresh()
    assert not window.release_all_button.isEnabled()
    calibration.drive.click()
    operator.refresh()
    match way:
        case "release":
            window.release_all_button.click()
        case "camera":
            window.source_action.trigger()
        case "arrange":
            window.arrange_action.trigger()
        case _:
            window.close()
    assert operator.output.sent[-1][1].dimmer == 0
    assert operator.output.released[-1] == "A"
    assert (calibration_of(operator) is None) is (way != "release")
    assert (settings_of(operator) is not None) is (way == "camera")
