"""The main view during operation: the cards and clicks in the picture."""

from dataclasses import replace
from pathlib import Path

import pytest
from operation import AREA, POINTS, A, B, Make, Operator
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from halo.config.store import ConfigStore
from halo.core.devices import MovingHead
from halo.ui.theme import LIGHT_OFF


def engaged(operator: Operator, name: str) -> bool:
    return operator.window.engine.status(name).engaged


def at_position(operator: Operator, name: str, x: float = 0.5) -> None:
    operator.card(name).engage_button.click()
    operator.card(name).position_button.click()
    operator.click(x, 0.5)


def test_all_moving_heads_are_shown_and_released(make: Make) -> None:
    operator = make(A, B)
    assert list(operator.window.cards.cards) == ["A", "B"]
    for name in ("A", "B"):
        card = operator.card(name)
        assert card.state_label.text() == "Not controlled"
        assert not engaged(operator, name)
        assert card.quick_button.isVisible()
        assert not card.position_button.isVisible()


def test_quick_button_engages_and_selects(make: Make) -> None:
    operator = make(A, B)
    operator.card("A").quick_button.click()
    card = operator.card("A")
    assert engaged(operator, "A") and not engaged(operator, "B")
    assert card.small_position_button.isVisible() and card.small_person_button.isVisible()
    assert not card.position_button.isVisible()  # The card stays small.
    assert card.quick_button.isVisible() and not card.quick_button.isEnabled()
    assert card.release_button.text().startswith("Release control")
    assert card.state_label.text() == "Click a position"
    card.select_button.click()
    assert card.position_button.isVisible() and card.release_button.isVisible()
    assert not card.small_position_button.isVisible()
    card.release_button.click()
    assert not engaged(operator, "A")


def test_target_is_chosen_from_a_small_card(make: Make) -> None:
    operator = make(A, B)
    for name in ("A", "B"):
        operator.card(name).quick_button.click()
    operator.card("B").select_button.click()  # B is open now.
    operator.card("A").small_position_button.click()
    card = operator.card("A")
    assert card.small_position_button.isChecked()
    assert not card.position_button.isVisible()
    assert not operator.card("B").position_button.isVisible()
    operator.click(0.5, 0.5)
    operator.wait_for(lambda: operator.last_pan("A") == pytest.approx(50, abs=1))
    assert not operator.window.engine.status("B").active


def test_number_key_engages_and_releases(make: Make) -> None:
    operator = make(A, B)
    operator.window.activateWindow()
    assert QTest.qWaitForWindowActive(operator.window)
    QTest.keyClick(operator.window, Qt.Key.Key_2)
    assert engaged(operator, "B")
    QTest.keyClick(operator.window, Qt.Key.Key_2)
    assert not engaged(operator, "B")
    QTest.keyClick(operator.window, Qt.Key.Key_3)  # There is none.


def test_click_in_the_picture_sends_the_wash_there(make: Make) -> None:
    operator = make(A)
    operator.click(0.5, 0.5)
    assert operator.output.sent == []
    # Two clicks are enough: take control and choose the position.
    operator.card("A").quick_button.click()
    operator.click(0.5, 0.5)
    operator.wait_for(lambda: operator.last_pan("A") == pytest.approx(50, abs=1))
    assert operator.card("A").state_label.text() == "At the position"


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


def test_light_off_keeps_the_target(make: Make) -> None:
    operator = make(A)
    at_position(operator, "A")
    operator.wait_for(lambda: operator.last_dimmer("A") == 1)
    operator.card("A").quick_button.click()
    operator.wait_for(lambda: operator.last_dimmer("A") == 0)
    card = operator.card("A")
    assert card.state_label.text() == "Position, light off"
    assert card.quick_button.toolTip() == "Light on"
    [target] = operator.window.video.targets
    assert target.colour == LIGHT_OFF
    card.quick_button.click()
    operator.wait_for(lambda: operator.last_dimmer("A") == 1)
    operator.refresh()
    assert operator.window.video.targets[0].colour != LIGHT_OFF


def test_light_of_a_small_card_is_switched_with_the_quick_button(make: Make) -> None:
    operator = make(A, B)
    at_position(operator, "A")
    operator.card("B").select_button.click()
    operator.card("A").quick_button.click()
    assert not operator.window.engine.status("A").light
    assert operator.card("B").settings_button.isVisible()  # B stays open.


def test_light_button_stays_at_the_top_right(make: Make) -> None:
    operator = make(B)
    at_position(operator, "B")

    def corner() -> QPoint:
        card = operator.card("B")
        QApplication.processEvents()
        assert card.quick_button.isVisible()
        return QPoint(card.width(), 0) - card.quick_button.geometry().topRight()

    large = corner()
    operator.card("B").select_button.click()
    assert corner() == large


def test_release_ends_the_target_and_gives_the_moving_head_back(make: Make) -> None:
    operator = make(A)
    at_position(operator, "A")
    operator.wait_for(lambda: bool(operator.output.sent))
    operator.card("A").release_button.click()
    operator.wait_for(lambda: operator.output.released == ["A"])
    assert operator.card("A").state_label.text() == "Not controlled"
    operator.click(0.3, 0.5)  # Halo has no control any more.
    assert not operator.window.engine.status("A").active


def test_second_click_on_the_name_makes_the_card_small(make: Make) -> None:
    operator = make(B)
    operator.card("B").engage_button.click()
    operator.card("B").position_button.click()
    operator.card("B").select_button.click()
    large = operator.card("B").size()
    operator.card("B").select_button.click()
    small = operator.card("B").size()
    assert small.width() == large.width() and small.height() < large.height()
    operator.click(0.5, 0.5)  # The picture still belongs to it.
    assert operator.window.engine.status("B").active


@pytest.mark.parametrize("enabled", [True, False])
def test_click_on_a_card_does_not_reach_the_picture(make: Make, enabled: bool) -> None:
    operator = make(B)
    operator.card("B").engage_button.click()
    operator.card("B").position_button.click()
    card = operator.card("B")
    card.quick_button.setEnabled(enabled)
    clicks: list[float] = []
    operator.window.video.clicked.connect(lambda x, _: clicks.append(x))  # pyright: ignore
    QTest.mouseClick(card, Qt.MouseButton.LeftButton, pos=QPoint(2, 2))
    QTest.mouseClick(card.quick_button, Qt.MouseButton.LeftButton)
    assert clicks == []


def drag(operator: Operator, name: str, by: QPoint) -> None:
    card = operator.card(name)
    start = QPoint(20, 20)
    QTest.mousePress(card, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(card, start + by)
    QTest.mouseRelease(card, Qt.MouseButton.LeftButton, pos=start)


def test_cards_are_only_moved_while_they_are_arranged(make: Make, tmp_path: Path) -> None:
    operator = make(A, B)
    before = operator.card("B").pos()
    drag(operator, "B", QPoint(100, 200))
    assert operator.card("B").pos() == before
    operator.window.arrange_action.trigger()
    drag(operator, "B", QPoint(100, 200))
    after = operator.card("B").pos()
    assert (after - before - QPoint(100, 200)).manhattanLength() <= 2
    store = ConfigStore(tmp_path)
    store.open_last()
    assert store.config.heads[0].card is None
    assert store.config.heads[1].card == operator.window.config.heads[1].card is not None


def test_clicks_choose_no_target_while_the_cards_are_arranged(make: Make) -> None:
    operator = make(B)
    operator.card("B").engage_button.click()
    operator.card("B").position_button.click()
    operator.window.arrange_action.trigger()
    operator.click(0.5, 0.5)
    assert not operator.window.engine.status("B").active


def test_cards_stay_inside_a_smaller_window(make: Make) -> None:
    operator = make(replace(A, card=(0.98, 0.98)), replace(B, card=(-3, -3)))
    operator.window.resize(700, 500)
    for name in ("A", "B"):
        operator.card(name).select_button.click()
        card = operator.card(name)
        assert operator.window.video.rect().contains(card.geometry())


def test_long_names_do_not_make_the_card_wider(make: Make) -> None:
    name = "Moving head at the far left " * 3
    operator = make(replace(A, profile="Lightkey"), MovingHead(name, profile="X"))
    widths = {operator.card(n).sizeHint().width() for n in ("A", name)}
    assert len(widths) == 1


def test_click_belongs_to_the_moving_head_chosen_last(make: Make) -> None:
    operator = make(A, B)
    for name in ("A", "B"):
        at_position(operator, name)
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
    assert not card.quick_button.isEnabled()
    assert words in card.state_label.text()


def test_setup_is_locked_while_a_moving_head_is_engaged(make: Make) -> None:
    operator = make(A)
    window = operator.window
    locked = (window.heads_action, window.open_action, window.calibration_menu)
    assert all(entry.isEnabled() for entry in locked)
    operator.card("A").engage_button.click()
    operator.refresh()
    assert not any(entry.isEnabled() for entry in locked)


def test_buttons_are_large_enough_for_a_finger(make: Make) -> None:
    operator = make(A)
    quick = operator.card("A").quick_button
    assert min(quick.width(), quick.height()) >= 44
    operator.card("A").engage_button.click()
    card = operator.card("A")
    QApplication.processEvents()
    small = (card.small_position_button, card.small_person_button, card.quick_button)
    assert all(min(button.width(), button.height()) >= 44 for button in small)
    card.select_button.click()
    QApplication.processEvents()
    for button in (card.select_button, card.position_button, card.settings_button):
        assert min(button.width(), button.height()) >= 44
