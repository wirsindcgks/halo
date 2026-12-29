"""The toolbar chooses the page and shows which one is open."""

from pathlib import Path

import pytest
from fakes import returning
from operation import A, B, Make, Operator
from PySide6.QtCore import QPoint, QRect
from PySide6.QtWidgets import QApplication, QFileDialog, QToolBar, QToolButton

from halo.config.model import Config
from halo.config.store import ConfigStore
from halo.core.settings import SourceKind, VideoSource
from halo.ui.i18n import LANGUAGES, Translator
from halo.ui.settings_view import Page, SettingsView


def buttons(operator: Operator) -> list[QToolButton]:
    """Those that choose a page, from left to right."""
    bar = operator.window.findChild(QToolBar)
    assert isinstance(bar, QToolBar)
    found = [bar.widgetForAction(action) for action in bar.actions()]
    return [button for button in found if isinstance(button, QToolButton)]


def current(operator: Operator) -> list[str]:
    operator.refresh()
    return [button.text() for button in buttons(operator) if button.isChecked()]


def settings_of(operator: Operator) -> SettingsView:
    view = operator.window._settings  # pyright: ignore[reportPrivateUsage]
    assert view is not None
    return view


def test_live_is_the_first_button(make: Make) -> None:
    operator = make(A)
    texts = [button.text() for button in buttons(operator)]
    assert texts == ["Live", "Camera", "Moving heads", "Calibrate"]
    assert {Translator(language).text("menu.live") for language in LANGUAGES} == {"Live"}


def test_button_of_the_current_page_is_highlighted(make: Make) -> None:
    operator = make(A, B)
    window = operator.window
    assert current(operator) == ["Live"]
    window.source_action.trigger()
    assert current(operator) == ["Camera"]
    window.source_action.trigger()  # A second click changes nothing.
    assert current(operator) == ["Camera"]
    window.heads_action.trigger()
    assert current(operator) == ["Moving heads"]
    settings_of(operator).open_head(0)
    assert current(operator) == ["Moving heads"]
    settings_of(operator).step_back()
    settings_of(operator).rows[0].calibrate_button.click()
    assert current(operator) == ["Calibrate"]
    window.live_action.trigger()
    assert current(operator) == ["Live"] and window.video.isVisible()
    window.live_action.trigger()
    assert current(operator) == ["Live"]
    window.guide.camera_clicked.emit()
    assert current(operator) == ["Camera"]
    settings_of(operator).step_back()
    assert current(operator) == ["Live"]


@pytest.mark.parametrize(("answer", "page"), [(None, "Camera"), (False, "Live")])
def test_live_asks_about_unsaved_changes(
    make: Make, monkeypatch: pytest.MonkeyPatch, answer: bool | None, page: str
) -> None:
    operator = make(A)
    operator.window.source_action.trigger()
    view = settings_of(operator)
    view.source.show_source(VideoSource(SourceKind.RTSP, "rtsp://camera/1"))
    view.source.rtsp.setText("rtsp://camera/2")
    monkeypatch.setattr(view, "ask_to_save", returning(answer))
    operator.window.live_action.trigger()
    assert current(operator) == [page]
    view.closed.emit()  # Otherwise closing the window would ask, too.


def test_live_ends_the_calibration(make: Make) -> None:
    operator = make(A)
    operator.window.calibration_menu.actions()[0].trigger()
    operator.window.live_action.trigger()
    assert operator.output.sent[-1][1].dimmer == 0
    assert operator.output.released[-1] == "A"


def test_highlight_is_visible_in_a_small_window(make: Make) -> None:
    operator = make(A)
    operator.window.resize(420, 700)
    QApplication.processEvents()
    operator.window.heads_action.trigger()
    assert current(operator) == ["Moving heads"]
    for button in buttons(operator):
        place = QRect(button.mapTo(operator.window, QPoint(0, 0)), button.size())
        assert button.isVisible() and operator.window.rect().contains(place)
        assert button.toolTip() and not button.icon().isNull()


@pytest.mark.parametrize("size", [(1280, 720), (1000, 700), (640, 700)])
def test_arrange_is_beside_the_controls(make: Make, size: tuple[int, int]) -> None:
    operator = make(A, B)
    operator.card("A").select_button.click()
    operator.window.resize(*size)
    QApplication.processEvents()
    operator.refresh()
    QApplication.processEvents()
    button = operator.window.arrange_button
    place = QRect(button.mapTo(operator.window, QPoint(0, 0)), button.size())
    bar = operator.window.bar
    assert button.isVisible() and operator.window.rect().contains(place)
    assert place.left() > bar.mapTo(operator.window, bar.rect().topRight()).x()
    button.click()
    operator.refresh()
    assert operator.window.cards.is_arranging and button.isChecked()
    button.click()
    assert not operator.window.cards.is_arranging


def test_arrange_is_hidden_when_it_cannot_be_used(make: Make) -> None:
    operator = make()
    assert not operator.window.arrange_button.isVisible()  # No cards.
    operator = make(A)
    assert operator.window.arrange_button.isVisible()
    operator.window.resize(480, 900)
    QApplication.processEvents()
    operator.refresh()
    assert not operator.window.arrange_button.isVisible()


def test_configuration_can_only_be_opened_when_all_are_released(make: Make) -> None:
    operator = make(A)
    operator.card("A").quick_button.click()
    operator.window.source_action.trigger()
    operator.refresh()
    view = settings_of(operator)
    assert not view.open_button.isEnabled() and view.save_as_button.isEnabled()
    assert view.locked_note.isVisible() and view.locked_note.text()
    operator.window.release_all_button.click()
    operator.wait_for(lambda: operator.window.engine.all_released)
    operator.refresh()
    assert view.open_button.isEnabled() and not view.locked_note.isVisible()


def test_opened_configuration_is_shown_on_the_page(
    make: Make, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    other = ConfigStore(tmp_path / "other")
    other.config = Config(video=VideoSource(SourceKind.FILE, "stage.mp4"), heads=(B,))
    other.save()
    operator = make(A)
    operator.window.source_action.trigger()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", returning(("", "")))
    before = settings_of(operator)
    before.open_button.click()
    assert settings_of(operator) is before  # Cancelled.
    monkeypatch.setattr(QFileDialog, "getOpenFileName", returning((str(other.path), "")))
    before.open_button.click()
    view = settings_of(operator)
    assert view.page is Page.CAMERA and view.source.source() == other.config.video
    operator.window.heads_action.trigger()
    assert len(view.rows) == 1


@pytest.mark.parametrize(("answer", "asked"), [(None, 0), (True, 1)])
def test_unsaved_changes_come_first(
    make: Make, monkeypatch: pytest.MonkeyPatch, answer: bool | None, asked: int
) -> None:
    operator = make(A)
    operator.window.source_action.trigger()
    view = settings_of(operator)
    view.source.show_source(VideoSource(SourceKind.RTSP, "rtsp://camera/1"))
    view.source.rtsp.setText("rtsp://camera/2")
    monkeypatch.setattr(view, "ask_to_save", returning(answer))
    dialogs: list[str] = []

    def dialog(*args: object) -> tuple[str, str]:
        dialogs.append(operator.window.config.video.address)
        return "", ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", dialog)
    view.save_as_button.click()
    assert dialogs == ["rtsp://camera/2"] * asked
    view.closed.emit()  # Otherwise closing the window would ask, too.
