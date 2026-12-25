"""The main view during operation: device bar and clicks in the picture."""

import pytest
from operation import AREA, POINTS, A, B, Make
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from halo.core.devices import MovingHead


def test_all_moving_heads_are_shown_and_disengaged(make: Make) -> None:
    operator = make(A, B)
    assert list(operator.window.bar.cards) == ["A", "B"]
    for name in ("A", "B"):
        card = operator.card(name)
        assert not card.engage_button.isChecked()
        assert not card.position_button.isEnabled()
        assert card.off_button.isHidden()


def test_one_click_engages_and_disengages(make: Make) -> None:
    operator = make(A, B)
    operator.card("A").engage_button.click()
    assert operator.card("A").engage_button.isChecked()
    assert operator.card("A").position_button.isEnabled()
    assert not operator.card("B").position_button.isEnabled()
    operator.card("A").engage_button.click()
    assert not operator.card("A").engage_button.isChecked()


def test_number_key_engages_and_disengages(make: Make) -> None:
    operator = make(A, B)
    operator.window.activateWindow()
    assert QTest.qWaitForWindowActive(operator.window)
    QTest.keyClick(operator.window, Qt.Key.Key_2)
    assert operator.card("B").engage_button.isChecked()
    QTest.keyClick(operator.window, Qt.Key.Key_2)
    assert not operator.card("B").engage_button.isChecked()


def test_click_in_the_picture_sends_the_wash_there(make: Make) -> None:
    operator = make(A)
    operator.card("A").engage_button.click()
    operator.click(0.5, 0.5)  # Nothing is chosen yet.
    assert not operator.window.engine.status("A").active
    operator.card("A").position_button.click()
    operator.click(0.5, 0.5)
    operator.wait_for(lambda: operator.last_pan("A") == pytest.approx(50, abs=1))
    assert operator.card("A").position_button.isHidden()
    assert not operator.card("A").off_button.isHidden()


def test_click_outside_the_area_is_ignored(make: Make) -> None:
    operator = make(A)
    operator.card("A").engage_button.click()
    operator.card("A").position_button.click()
    operator.click(0.1, 0.5)
    assert not operator.window.engine.status("A").active


def test_active_wash_goes_to_the_next_click(make: Make) -> None:
    operator = make(B)
    operator.card("B").engage_button.click()
    operator.card("B").position_button.click()
    operator.click(0.3, 0.5)
    operator.click(0.7, 0.5)
    operator.wait_for(lambda: operator.last_pan("B") == pytest.approx(70, abs=1))


def test_x_fades_out_and_keeps_the_moving_head_engaged(make: Make) -> None:
    operator = make(A)
    operator.card("A").engage_button.click()
    operator.card("A").position_button.click()
    operator.click(0.5, 0.5)
    operator.wait_for(lambda: bool(operator.output.sent))
    operator.card("A").off_button.click()
    operator.wait_for(lambda: not operator.window.engine.status("A").active)
    card = operator.card("A")
    assert card.engage_button.isChecked()
    assert not card.position_button.isHidden()
    assert operator.output.released == []
    operator.click(0.5, 0.5)  # The next target has to be chosen again.
    assert not operator.window.engine.status("A").active


def test_click_belongs_to_the_moving_head_chosen_last(make: Make) -> None:
    operator = make(A, B)
    for name in ("A", "B"):
        operator.card(name).engage_button.click()
        operator.card(name).position_button.click()
        operator.click(0.5, 0.5)
    operator.card("A").select_button.click()
    operator.click(0.3, 0.5)
    operator.wait_for(lambda: operator.last_pan("A") == pytest.approx(30, abs=1))
    assert operator.last_pan("B") == pytest.approx(50, abs=1)


def test_area_of_the_selected_moving_head_is_shown(make: Make) -> None:
    operator = make(A, B)
    assert operator.window.video.area == ()
    operator.card("A").select_button.click()
    operator.refresh()
    assert operator.window.video.area == AREA
    operator.card("B").select_button.click()
    operator.refresh()
    assert operator.window.video.area == ()


@pytest.mark.parametrize(
    ("head", "words"),
    [(MovingHead("A", profile="Lightkey"), "calibrated"), (MovingHead("A", points=POINTS), "OSC")],
)
def test_moving_head_that_cannot_be_used_says_why(make: Make, head: MovingHead, words: str) -> None:
    card = make(head).card("A")
    assert not card.engage_button.isEnabled()
    assert words in card.engage_button.text()


def test_setup_is_locked_while_a_moving_head_is_engaged(make: Make) -> None:
    operator = make(A)
    window = operator.window
    locked = (window.heads_action, window.open_action, window.calibration_menu)
    assert all(entry.isEnabled() for entry in locked)
    operator.card("A").engage_button.click()
    operator.refresh()
    assert not any(entry.isEnabled() for entry in locked)


def test_buttons_are_large_enough_for_a_finger(make: Make) -> None:
    card = make(A).card("A")
    card.engage_button.click()
    for button in (card.engage_button, card.select_button, card.position_button):
        assert min(button.width(), button.height()) >= 44
