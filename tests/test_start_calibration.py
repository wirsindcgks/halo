"""Starting the calibration while Halo controls moving heads."""

from dataclasses import replace

import pytest
from operation import FAST, A, B, Make, Operator
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel

from halo.core.devices import MovingHead
from halo.ui.calibration_view import CalibrationView
from halo.ui.operation_view import OperationView
from halo.ui.settings_view import Page

SLOW = replace(A, settings=replace(FAST, fade_out=0.4))
"""Slow enough to look at the window while it fades out."""


def calibration_of(operator: Operator) -> CalibrationView | None:
    return operator.window._calibration  # pyright: ignore[reportPrivateUsage]


def light(operator: Operator, name: str = "A") -> None:
    operator.card(name).quick_button.click()
    operator.click(0.5, 0.5)
    operator.wait_for(lambda: operator.last_dimmer(name) == 1)
    operator.refresh()


def choose(operator: Operator, index: int) -> None:
    operator.window.calibrate_action.trigger()
    settings = operator.window._settings  # pyright: ignore[reportPrivateUsage]
    assert settings is not None and settings.page is Page.CALIBRATE
    settings.calibrate_rows[index].edit_button.click()


def shown_texts(operator: Operator) -> str:
    view = operator.window.findChild(OperationView)
    assert isinstance(view, OperationView)
    return "\n".join(label.text() for label in view.findChildren(QLabel) if label.isVisible())


def test_calibration_starts_when_all_washes_have_faded_out(make: Make) -> None:
    operator = make(SLOW, B)
    light(operator)
    window = operator.window
    assert window.calibrate_action.isEnabled()
    choose(operator, 1)
    operator.refresh()
    assert not window.engine.status("A").engaged and not window.engine.all_released
    assert calibration_of(operator) is None and window.video.isVisible()
    assert "calibration of B starts" in shown_texts(operator)
    operator.wait_for(lambda: calibration_of(operator) is not None)
    calibration = calibration_of(operator)
    assert calibration is not None and "B" in calibration.title.text()
    sent = operator.output.sent
    first = next(i for i, (name, _) in enumerate(sent) if name == "B")
    assert next(v.dimmer for name, v in reversed(sent[:first]) if name == "A") == 0
    assert operator.output.released[0] == "A"
    window.live_action.trigger()
    operator.refresh()
    assert window.engine.all_released
    assert "calibration of" not in shown_texts(operator)


def test_opening_the_page_releases_nothing(make: Make) -> None:
    operator = make(A)
    light(operator)
    operator.window.calibrate_action.trigger()
    operator.refresh()
    assert operator.window.engine.status("A").engaged


def test_moving_head_without_a_target_needs_no_waiting(make: Make) -> None:
    operator = make(A)
    operator.card("A").quick_button.click()
    choose(operator, 0)
    assert calibration_of(operator) is not None and operator.window.engine.all_released


def test_nothing_can_be_taken_over_while_halo_waits(make: Make) -> None:
    operator = make(SLOW, B)
    light(operator)
    choose(operator, 0)
    operator.card("B").select_button.click()
    operator.point_at(0.5, 0.5)
    assert operator.window.video.cursor().shape() == Qt.CursorShape.ArrowCursor
    for name in ("A", "B"):
        assert not operator.card(name).quick_button.isEnabled()
    assert not operator.bar().control_button.isVisible()
    operator.window.activateWindow()
    assert QTest.qWaitForWindowActive(operator.window)
    QTest.keyClick(operator.window, Qt.Key.Key_2)
    operator.click(0.5, 0.5)
    note = operator.window.video.note
    assert note is not None and "calibration" in note[1]
    assert calibration_of(operator) is None
    assert not operator.window.engine.status("B").engaged


def test_calibration_ends_the_selection(make: Make) -> None:
    operator = make(SLOW, B)
    light(operator)
    choose(operator, 1)
    operator.wait_for(lambda: calibration_of(operator) is not None)
    calibration = calibration_of(operator)
    assert calibration is not None
    operator.window.live_action.trigger()
    operator.click(0.5, 0.5)
    assert operator.window.engine.all_released


def test_open_settings_of_a_moving_head_do_not_hide_the_waiting(make: Make) -> None:
    operator = make(SLOW)
    light(operator)
    operator.window.resize(700, 560)
    operator.bar().settings_button.click()
    assert operator.window.wash_panel is not None
    choose(operator, 0)
    operator.refresh()
    assert operator.window.wash_panel is None
    assert "calibration of A starts" in shown_texts(operator)


@pytest.mark.parametrize("way", ["camera", "arrange", "release"])
def test_waiting_ends_when_the_operator_does_something_else(make: Make, way: str) -> None:
    operator = make(SLOW)
    light(operator)
    window = operator.window
    choose(operator, 0)
    match way:
        case "camera":
            window.source_action.trigger()
        case "arrange":
            window.arrange_action.trigger()
        case _:
            assert window.release_all_button.isEnabled()
            window.release_all_button.click()
    operator.wait_for(lambda: window.engine.all_released)
    operator.refresh()
    assert calibration_of(operator) is None
    if way == "release":
        operator.card("A").quick_button.click()
        assert window.engine.status("A").engaged


def test_last_chosen_moving_head_is_calibrated(make: Make) -> None:
    operator = make(SLOW, B)
    light(operator)
    choose(operator, 0)
    choose(operator, 1)
    operator.wait_for(lambda: calibration_of(operator) is not None)
    calibration = calibration_of(operator)
    assert calibration is not None and "B" in calibration.title.text()


def test_window_closes_while_halo_waits(make: Make) -> None:
    operator = make(SLOW)
    light(operator)
    choose(operator, 0)
    operator.window.close()
    operator.wait_for(lambda: not operator.window.isVisible())
    assert calibration_of(operator) is None


def test_values_that_cannot_be_used_release_nothing(
    make: Make, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator = make(A)
    light(operator)
    operator.window.source_action.trigger()
    settings = operator.window._settings  # pyright: ignore[reportPrivateUsage]
    assert settings is not None
    monkeypatch.setattr(settings, "leave", lambda: False)  # "Stay" in the question.
    choose(operator, 0)
    operator.refresh()
    assert operator.window.engine.status("A").engaged and settings.isVisible()
    assert calibration_of(operator) is None


def test_guide_also_releases_the_others(make: Make) -> None:
    operator = make(A, MovingHead("New", profile="Lightkey"))
    light(operator)
    operator.window.guide.calibrate_clicked.emit()
    operator.wait_for(lambda: calibration_of(operator) is not None)
    calibration = calibration_of(operator)
    assert calibration is not None and "New" in calibration.title.text()
    assert operator.output.released[0] == "A"


def test_calibrate_is_only_grey_without_moving_heads(make: Make) -> None:
    operator = make()
    assert not operator.window.calibrate_action.isEnabled()
    operator = make(A)
    light(operator)
    assert operator.window.calibrate_action.isEnabled()
