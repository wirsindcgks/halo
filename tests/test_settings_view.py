"""All settings, in the place of the picture."""

import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from fakes import returning
from operation import A, B, Make, Operator
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
)

from halo.config.model import Config
from halo.core.devices import MovingHead
from halo.core.settings import AdvancedSettings, ModelSize, SourceKind, VideoSource
from halo.outputs.profile import load_profiles
from halo.ui.calibration_view import CalibrationView
from halo.ui.head_form import HeadForm
from halo.ui.i18n import Translator
from halo.ui.settings_view import SAVE_MS, Page, SettingsView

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


def choose(box: QComboBox, data: object) -> None:
    box.setCurrentIndex(box.findData(data))


def wait_until(condition: Callable[[], bool]) -> None:
    end = time.perf_counter() + 3
    while not condition():
        assert time.perf_counter() < end, "timed out"
        QTest.qWait(10)


def opened_form(settings: Settings, index: int | None) -> HeadForm:
    settings.window.open_head(index)
    form = settings.window.form
    assert form is not None
    return form


def test_pages_have_no_bar_at_the_bottom(qapp: QApplication) -> None:
    settings = Settings()
    texts = {button.text() for button in settings.window.findChildren(QPushButton)}
    assert not texts & {"Save", "Cancel", "Close", "Back"}


def test_address_is_saved_when_it_is_complete(qapp: QApplication) -> None:
    settings = Settings()
    rtsp = settings.window.source.rtsp
    rtsp.clear()
    QTest.keyClicks(rtsp, "rtsp://camera/2")
    QTest.qWait(SAVE_MS + 100)
    assert settings.camera == []
    QTest.keyClick(rtsp, Qt.Key.Key_Return)
    # The other settings keep their exact values.
    assert settings.camera == [(replace(VIDEO, address="rtsp://camera/2"), EXACT)]
    QTest.keyClick(rtsp, Qt.Key.Key_Return)
    assert len(settings.camera) == 1 and not settings.closed


def test_choice_is_saved_at_once(qapp: QApplication) -> None:
    settings = Settings()
    choose(settings.window.advanced.model, ModelSize.SMALL)
    assert settings.camera[-1][1].model is ModelSize.SMALL
    choose(settings.window.source.kind, SourceKind.NONE)
    assert settings.camera[-1][0] == VideoSource()


def test_number_is_saved_once_when_it_rests(qapp: QApplication) -> None:
    settings = Settings()
    for value in (2, 3, 4):
        settings.window.advanced.loss_time.setValue(value)
    assert settings.camera == []
    wait_until(lambda: bool(settings.camera))
    QTest.qWait(SAVE_MS + 100)
    assert [advanced.loss_time for _, advanced in settings.camera] == [4]


def test_start_values_are_saved_together(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings()
    monkeypatch.setattr(settings.window.advanced, "ask_to_reset", returning(True))
    changed = AdvancedSettings(model=ModelSize.SMALL, resolution=960, loss_time=5)
    settings.window.advanced.show_settings(changed)
    assert settings.camera == []  # Only shown.
    settings.window.advanced.reset_button.click()
    assert [advanced for _, advanced in settings.camera] == [AdvancedSettings()]


def test_camera_without_an_address_does_not_replace_the_current_one(qapp: QApplication) -> None:
    settings = Settings()
    source = settings.window.source
    assert not source.incomplete_note.isVisible()
    choose(source.kind, SourceKind.FILE)
    assert settings.camera == [] and source.incomplete_note.isVisible()
    settings.window.advanced.loss_time.setValue(4)
    wait_until(lambda: bool(settings.camera))
    assert settings.camera[-1][0] == VIDEO
    settings.window.go(Page.HEADS)
    settings.window.go(Page.CAMERA)
    assert source.source() == VIDEO
    choose(source.kind, SourceKind.FILE)
    source.file.setText("stage.mp4")
    settings.window.leave()
    assert settings.closed and settings.camera[-1][0].address == "stage.mp4"


def test_mouse_wheel_changes_no_values(qapp: QApplication) -> None:
    settings = Settings()
    window = settings.window
    window.resize(700, 460)
    qapp.processEvents()
    [area] = [a for a in window.findChildren(QScrollArea) if a.isVisible()]
    before = window.source.source(), window.advanced.settings()
    for part in (window.source.kind, *window.advanced.findChildren(QSlider)):
        area.ensureWidgetVisible(part)
        qapp.processEvents()
        old = area.verticalScrollBar().value()
        at = QPointF(part.mapTo(window, part.rect().center()))
        delta = QPoint(0, 120 if old else -120)  # Where the page can still scroll.
        QTest.wheelEvent(window.windowHandle(), at, delta)
        qapp.processEvents()
        assert area.verticalScrollBar().value() != old
    assert (window.source.source(), window.advanced.settings()) == before
    form = opened_form(settings, 0)
    qapp.processEvents()
    head = form.head()
    for part in (form.ranges["pan"][0], form.profile):
        at = QPointF(part.mapTo(window, part.rect().center()))
        QTest.wheelEvent(window.windowHandle(), at, QPoint(0, 120))
        qapp.processEvents()
    assert form.head() == head


def test_head_is_edited_and_saved(qapp: QApplication) -> None:
    settings = Settings(Page.HEADS)
    settings.window.rows[1].edit_button.click()
    form = settings.window.form
    assert form is not None
    form.name.selectAll()
    QTest.keyClicks(form.name, "Wash")
    assert settings.heads == []
    QTest.keyClick(form.name, Qt.Key.Key_Return)
    [heads] = settings.heads
    assert [head.name for head in heads] == ["A", "Wash"]
    assert heads[1].points == B.points
    assert settings.window.page is Page.HEAD
    assert settings.window.title.text() == "Wash"
    form.invert_pan.click()
    assert settings.heads[-1][1].invert_pan
    form.dimmer.setCurrentIndex(1)
    assert settings.heads[-1][1].external_dimmer
    form.ranges["pan"][0].setValue(-100)
    wait_until(lambda: settings.heads[-1][1].pan_range[0] == -100)
    assert len(settings.heads[-1]) == 2


def test_new_head_is_created_with_its_name(qapp: QApplication) -> None:
    settings = Settings(Page.HEADS)
    form = opened_form(settings, None)
    assert not settings.window.delete_button.isVisible()
    settings.rename("A")
    QTest.keyClick(form.name, Qt.Key.Key_Return)
    assert "already" in settings.window.error.text()
    assert settings.heads == []
    settings.rename("C")
    QTest.keyClick(form.name, Qt.Key.Key_Return)
    assert settings.window.error.text() == ""
    assert [head.name for head in settings.heads[-1]] == ["A", "B", "C"]
    assert settings.window.delete_button.isVisible()
    settings.rename("D")
    settings.window.go(Page.HEADS)
    assert [head.name for head in settings.heads[-1]] == ["A", "B", "D"]
    assert settings.window.rows[2].state.text() == "Not calibrated"
    assert settings.window.rows[0].is_calibrated


def test_untouched_new_head_is_not_created(qapp: QApplication) -> None:
    settings = Settings(Page.HEADS)
    opened_form(settings, None)
    settings.window.step_back()
    assert settings.window.page is Page.HEADS and settings.heads == []


def test_click_on_the_path_is_not_lost_after_a_new_name(qapp: QApplication) -> None:
    """The click takes the focus from the field, and that saves."""
    settings = Settings(Page.HEADS)
    form = opened_form(settings, 0)
    qapp.processEvents()
    form.name.setFocus()
    settings.rename("C")
    [step] = [b for b in settings.window.findChildren(QPushButton) if b.text() == "Moving heads"]
    QTest.mousePress(step, Qt.MouseButton.LeftButton)
    form.name.editingFinished.emit()
    qapp.processEvents()
    QTest.mouseRelease(step, Qt.MouseButton.LeftButton)
    assert settings.window.page is Page.HEADS
    assert settings.heads[-1][0].name == "C"


def test_wrong_address_is_shown_on_both_pages(qapp: QApplication) -> None:
    settings = Settings(Page.HEADS)
    form = opened_form(settings, 0)
    form.address_button.click()
    assert settings.window.page is Page.ADDRESSES
    form.addresses["pan"].setText("no slash")
    settings.window.step_back()
    assert settings.window.page is Page.HEAD
    assert "address" in settings.window.error.text() and settings.heads == []
    form.addresses["pan"].setText("/pan")
    settings.window.save()
    assert settings.window.error.text() == "" and settings.heads[-1][0].addresses.pan == "/pan"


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


@pytest.mark.parametrize(("discard", "page"), [(False, Page.HEAD), (True, Page.CAMERA)])
def test_leaving_asks_about_values_that_cannot_be_used(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch, discard: bool, page: Page
) -> None:
    settings = Settings(Page.HEADS)
    settings.window.open_head(0)
    settings.rename("B")
    monkeypatch.setattr(settings.window, "ask_to_discard", returning(discard))
    settings.window.go(Page.CAMERA)
    assert settings.heads == [] and settings.window.page is page


def test_leaving_saves_what_is_still_open(qapp: QApplication) -> None:
    settings = Settings()
    settings.window.source.rtsp.setText("rtsp://camera/2")
    settings.window.advanced.loss_time.setValue(4)
    settings.window.leave()
    [(video, advanced)] = settings.camera
    assert settings.closed and video.address == "rtsp://camera/2" and advanced.loss_time == 4
    QTest.qWait(SAVE_MS + 100)
    assert len(settings.camera) == 1


def test_escape_goes_back(qapp: QApplication) -> None:
    settings = Settings(Page.HEADS)
    settings.window.open_head(0)
    settings.rename("C")
    QTest.keyClick(settings.window, Qt.Key.Key_Escape)
    assert settings.window.page is Page.HEADS and not settings.closed
    assert settings.heads[-1][0].name == "C"
    QTest.keyClick(settings.window, Qt.Key.Key_Escape)
    assert settings.closed


def test_heads_are_locked_during_the_operation(qapp: QApplication) -> None:
    settings = Settings(Page.HEADS, locked=True)
    assert settings.window.page is Page.CAMERA
    assert not settings.window.open_button.isEnabled()
    settings.window.set_locked(False)  # The last wash has faded out.
    assert settings.window.open_button.isEnabled()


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
    operator.window.live_action.trigger()
    assert settings_of(operator) is None and window.video.isVisible()


def test_no_key_takes_control_while_the_settings_are_open(make: Make) -> None:
    operator = make(A)
    view = opened(operator)
    QApplication.processEvents()
    QTest.keyClick(view, Qt.Key.Key_1)
    assert not operator.window.engine.status("A").engaged
    operator.window.live_action.trigger()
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
    operator.window.calibrate_action.trigger()
    view.calibrate_rows[1].edit_button.click()
    assert calibrated == ["B"] and settings_of(operator) is None


def test_values_that_cannot_be_used_keep_the_settings_open(
    make: Make, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator = make(A, B)
    window = operator.window
    calibrated: list[str] = []
    monkeypatch.setattr(window, "calibrate", calibrated.append)
    view = opened(operator)
    view.open_head(0)
    assert view.form is not None
    view.form.name.setText("B")
    monkeypatch.setattr(view, "ask_to_discard", returning(False))
    window.calibrate_action.trigger()
    window.live_action.trigger()
    window.close()
    assert settings_of(operator) is view and window.isVisible()
    assert calibrated == []
    monkeypatch.setattr(view, "ask_to_discard", returning(True))
    window.live_action.trigger()
    assert settings_of(operator) is None
    assert [head.name for head in window.config.heads] == ["A", "B"]


def test_open_settings_are_unlocked_when_the_last_wash_is_released(make: Make) -> None:
    operator = make(A)
    operator.card("A").quick_button.click()
    opened(operator)
    operator.refresh()
    assert not operator.window.heads_action.isEnabled()
    operator.window.release_all_button.click()
    operator.wait_for(lambda: operator.window.engine.all_released)
    operator.refresh()
    assert operator.window.heads_action.isEnabled()


def calibration_of(operator: Operator) -> CalibrationView | None:
    return operator.window._calibration  # pyright: ignore[reportPrivateUsage]


@pytest.mark.parametrize("way", ["toolbar", "escape"])
def test_calibration_leads_back_to_its_page(make: Make, way: str) -> None:
    operator = make(A, B)
    view = opened(operator)
    operator.window.calibrate_action.trigger()
    view.calibrate_rows[1].edit_button.click()
    calibration = calibration_of(operator)
    assert calibration is not None and calibration.window() is operator.window
    assert calibration.isVisible() and not operator.window.video.isVisible()
    calibration.changed.emit(replace(B, points=()))
    if way == "toolbar":
        operator.window.calibrate_action.trigger()
    else:
        operator.window.activateWindow()
        assert QTest.qWaitForWindowActive(operator.window)
        QTest.keyClick(calibration, Qt.Key.Key_Escape)
    after = settings_of(operator)
    assert after is not None and after.page is Page.CALIBRATE
    assert after.calibrate_rows[1].state.text() == "Not calibrated"


def test_live_leads_from_the_calibration_to_the_picture(make: Make) -> None:
    operator = make(A, B)
    window = operator.window
    for index in (0, 1):
        window.calibrate_action.trigger()
        view = settings_of(operator)
        assert view is not None
        view.calibrate_rows[index].edit_button.click()
    calibration = calibration_of(operator)
    assert calibration is not None and "B" in calibration.title.text()
    window.live_action.trigger()
    assert calibration_of(operator) is None and settings_of(operator) is None
    assert window.video.isVisible()


@pytest.mark.parametrize("way", ["release", "camera", "live", "close"])
def test_every_way_out_of_the_calibration_switches_the_wash_off(make: Make, way: str) -> None:
    operator = make(A)
    window = operator.window
    window.calibrate("A")
    operator.refresh()
    assert window.release_all_button.isEnabled()
    match way:
        case "release":
            window.release_all_button.click()
        case "camera":
            window.source_action.trigger()
        case "live":
            window.live_action.trigger()
        case _:
            window.close()
    assert operator.output.sent[-1][1].dimmer == 0
    assert operator.output.released[-1] == "A"
    assert calibration_of(operator) is None
    assert (settings_of(operator) is not None) is (way == "camera")
