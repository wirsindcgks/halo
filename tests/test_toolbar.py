"""The toolbar chooses the page and shows which one is open."""

from dataclasses import replace
from pathlib import Path

import pytest
from fakes import returning
from operation import A, B, Make, Operator
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QToolBar, QToolButton, QWidget

from halo.config.model import Config
from halo.config.store import ConfigStore
from halo.core.settings import SourceKind, VideoSource
from halo.ui.i18n import LANGUAGES, Translator
from halo.ui.icons import icon
from halo.ui.settings_view import Page, SettingsView
from halo.ui.theme import MARGIN, STYLE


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
    window.calibrate_action.trigger()
    settings_of(operator).calibrate_rows[0].edit_button.click()
    assert current(operator) == ["Calibrate"]
    window.live_action.trigger()
    assert current(operator) == ["Live"] and window.video.isVisible()
    window.live_action.trigger()
    assert current(operator) == ["Live"]
    window.guide.camera_clicked.emit()
    assert current(operator) == ["Camera"]
    settings_of(operator).step_back()
    assert current(operator) == ["Live"]


def test_calibrate_opens_a_page_like_the_others(make: Make) -> None:
    operator = make(A, B)
    window = operator.window
    assert all(button.menu() is None for button in buttons(operator))
    window.calibrate_action.trigger()
    assert current(operator) == ["Calibrate"]
    view = settings_of(operator)
    assert view.title.text() == "Calibrate" and not view.add_button.isVisible()
    assert len(view.calibrate_rows) == 2 and not operator.output.sent
    QTest.mouseClick(view.calibrate_rows[1], Qt.MouseButton.LeftButton)  # Beside the button.
    calibration = window._calibration  # pyright: ignore[reportPrivateUsage]
    assert calibration is not None and "B" in calibration.title.text()
    assert current(operator) == ["Calibrate"]
    # Back to the page, to choose another one.
    window.calibrate_action.trigger()
    assert current(operator) == ["Calibrate"] and settings_of(operator).page is Page.CALIBRATE
    assert operator.output.released[-1] == "B"
    settings_of(operator).step_back()
    assert current(operator) == ["Live"]


def test_icons_of_the_lists_say_what_a_click_does(make: Make) -> None:
    operator = make(A)
    operator.window.heads_action.trigger()
    view = settings_of(operator)
    edit = view.rows[0].edit_button
    operator.window.calibrate_action.trigger()
    calibrate = view.calibrate_rows[0].edit_button
    assert edit.icon().cacheKey() == icon("edit").cacheKey() and "Edit" in edit.toolTip()
    assert calibrate.icon().cacheKey() == icon("calibrate").cacheKey()
    assert "Calibrate" in calibrate.toolTip()


@pytest.mark.parametrize("size", [(1280, 760), (1900, 1000), (484, 760)])
def test_everything_has_the_same_distance_to_the_window(make: Make, size: tuple[int, int]) -> None:
    operator = make(A, B)
    window = operator.window
    window.hide()
    window.setStyleSheet(STYLE)
    window.show()  # Measures the toolbar again.
    window.resize(*size)

    def edges(widget: QWidget) -> tuple[int, int, int]:
        """What is free at the left, above and at the right."""
        QApplication.processEvents()
        assert widget.isVisible()
        at = widget.mapTo(window, QPoint(0, 0))
        return at.x(), at.y(), window.width() - at.x() - widget.width()

    release = window.release_all_button
    first = buttons(operator)[0]
    assert edges(first)[:2] == (MARGIN, MARGIN) and edges(release)[1:] == (MARGIN, MARGIN)
    assert first.height() == release.height()
    top = 2 * MARGIN + first.height()
    assert edges(window.video) == (MARGIN, top, MARGIN)
    controls = window.bar.parentWidget()
    assert controls is not None
    assert edges(controls)[1] - (top + window.video.height()) == MARGIN
    window.source_action.trigger()
    view = settings_of(operator)
    assert edges(view.title)[:2] == (MARGIN, top)
    assert edges(view.source)[::2] == (MARGIN, MARGIN)  # Also beside a scroll bar.
    window.heads_action.trigger()
    assert edges(view.add_button)[2] == MARGIN
    assert edges(view.rows[0])[::2] == (MARGIN, MARGIN)
    view.open_head(0)
    assert view.form is not None and edges(view.form)[::2] == (MARGIN, MARGIN)
    window.calibrate_action.trigger()
    assert edges(view.calibrate_rows[0])[::2] == (MARGIN, MARGIN)
    view.calibrate_rows[0].edit_button.click()
    calibration = window._calibration  # pyright: ignore[reportPrivateUsage]
    assert calibration is not None and edges(calibration.view)[:2] == (MARGIN, top)


def test_release_all_is_visible_in_the_smallest_window(make: Make, qapp: QApplication) -> None:
    window = make(A).window
    before = qapp.styleSheet()
    try:
        for size in (12, 14, 16, 18, 20, 22):  # The fonts differ between systems.
            window.hide()
            qapp.setStyleSheet(STYLE.replace("font-size: 14px", f"font-size: {size}px"))
            window.show()
            QApplication.processEvents()
            window.resize(window.minimumWidth(), 760)
            QApplication.processEvents()
            assert window.width() == window.minimumWidth()
            assert window.release_all_button.isVisible(), size
    finally:
        qapp.setStyleSheet(before)


def test_pages_say_what_they_are_for(make: Make) -> None:
    operator = make(A)
    window = operator.window
    for action, text in (
        (window.source_action, "Choose the camera and"),
        (window.heads_action, "Add moving heads"),
        (window.calibrate_action, "Choose the moving head"),
    ):
        action.trigger()
        view = settings_of(operator)
        assert view.description.isVisible() and view.description.text().startswith(text)
    window.heads_action.trigger()
    view.open_head(0)
    assert not view.description.isVisible() and view.error.isVisible()


@pytest.mark.parametrize("width", [1280, 484])
def test_lists_start_at_the_same_height(make: Make, width: int) -> None:
    operator = make(A, B)
    operator.window.resize(width, 760)
    operator.window.heads_action.trigger()
    view = settings_of(operator)
    QApplication.processEvents()
    before = view.rows[0].mapTo(view, QPoint(0, 0))
    operator.window.calibrate_action.trigger()
    QApplication.processEvents()
    assert view.calibrate_rows[0].mapTo(view, QPoint(0, 0)) == before


def test_number_of_points_is_only_shown_for_the_calibration(make: Make) -> None:
    operator = make(A, replace(B, points=()))
    operator.window.heads_action.trigger()
    view = settings_of(operator)
    assert not view.rows[0].state.isVisible()
    assert view.rows[1].state.isVisible() and view.rows[1].state.text() == "Not calibrated"
    operator.window.calibrate_action.trigger()
    states = [row.state for row in view.calibrate_rows]
    assert all(state.isVisible() for state in states)
    assert [state.text() for state in states] == ["✓ 4 points", "Not calibrated"]


def test_live_saves_what_is_still_open(make: Make) -> None:
    operator = make(A)
    operator.window.source_action.trigger()
    settings_of(operator).advanced.loss_time.setValue(4)
    operator.window.live_action.trigger()
    assert current(operator) == ["Live"]
    assert operator.window.config.advanced.loss_time == 4


def test_live_ends_the_calibration(make: Make) -> None:
    operator = make(A)
    operator.window.calibrate_action.trigger()
    settings_of(operator).calibrate_rows[0].edit_button.click()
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
    assert place.top() == bar.mapTo(operator.window, QPoint(0, 0)).y()
    assert place.height() == bar.height()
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


def test_open_changes_are_saved_first(make: Make, monkeypatch: pytest.MonkeyPatch) -> None:
    operator = make(A)
    operator.window.source_action.trigger()
    view = settings_of(operator)
    view.advanced.loss_time.setValue(4)
    dialogs: list[float] = []

    def dialog(*args: object) -> tuple[str, str]:
        dialogs.append(operator.window.config.advanced.loss_time)
        return "", ""

    monkeypatch.setattr(QFileDialog, "getSaveFileName", dialog)
    view.save_as_button.click()
    assert dialogs == [4]
