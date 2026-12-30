"""The main view during operation: the cards and clicks in the picture."""

from dataclasses import replace
from pathlib import Path

import pytest
from operation import AREA, POINTS, A, B, Make, Operator
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from halo.config.store import ConfigStore
from halo.core.devices import MovingHead
from halo.ui.card_layer import MAGNET, Grid
from halo.ui.theme import LIGHT_OFF


def engaged(operator: Operator, name: str) -> bool:
    return operator.window.engine.status(name).engaged


def selected(operator: Operator) -> str:
    """The name of the selected moving head, or an empty text."""
    return operator.bar().name_label.text()


def take_over(operator: Operator, name: str) -> None:
    operator.card(name).quick_button.click()


def at_position(operator: Operator, name: str, x: float = 0.5) -> None:
    take_over(operator, name)
    operator.click(x, 0.5)


def test_all_moving_heads_are_shown_and_released(make: Make) -> None:
    operator = make(A, B)
    assert list(operator.window.cards.cards) == ["A", "B"]
    for name in ("A", "B"):
        card = operator.card(name)
        assert card.state_label.text() == "Free"
        assert card.quick_button.text() == "Take control"
        assert not engaged(operator, name)


def test_card_engages_and_selects(make: Make) -> None:
    operator = make(A, B)
    operator.card("A").quick_button.click()
    card = operator.card("A")
    assert engaged(operator, "A") and not engaged(operator, "B")
    assert card.state_label.text() == "Click a target"
    assert card.quick_button.text() == "" and not card.quick_button.isEnabled()
    bar = operator.bar()
    assert bar.name_label.text() == "A"
    assert bar.automatic_button.isChecked()
    assert bar.control_button.text().startswith("Release")
    bar.control_button.click()
    assert not engaged(operator, "A")
    assert not selected(operator)


def test_name_only_selects(make: Make) -> None:
    operator = make(A, B)
    bar = operator.bar()
    assert not bar.control_button.isEnabled() and not bar.brightness.isEnabled()
    operator.card("B").select_button.click()
    bar = operator.bar()
    assert not engaged(operator, "B")
    assert bar.name_label.text() == "B" and bar.state_label.text() == "Free"
    assert operator.window.engine.all_released and operator.output.sent == []
    bar.control_button.click()
    assert engaged(operator, "B")


def test_bar_and_cards_never_change_their_size(make: Make) -> None:
    operator = make(A, B)

    def sizes() -> tuple[object, ...]:
        operator.refresh()
        QApplication.processEvents()
        window = operator.window
        return operator.bar().size(), operator.card("A").size(), window.video.size()

    operator.card("A").select_button.click()
    before = sizes()
    operator.card("A").quick_button.click()
    assert sizes() == before
    operator.click(0.5, 0.5)
    assert sizes() == before


def test_release_all(make: Make) -> None:
    operator = make(A, B)
    button = operator.window.release_all_button
    assert not button.isEnabled()
    for name in ("A", "B"):
        take_over(operator, name)
        operator.click(0.5, 0.5)
    assert button.isEnabled()
    button.click()
    operator.wait_for(lambda: operator.window.engine.all_released)
    operator.refresh()
    assert not button.isEnabled()


def test_release_all_is_visible_in_the_smallest_window(make: Make) -> None:
    operator = make(A)
    operator.window.resize(100, 100)
    QApplication.processEvents()
    button = operator.window.release_all_button
    corner = button.mapTo(operator.window, button.rect().bottomRight())
    assert button.isVisible() and operator.window.rect().contains(corner)


def test_brightness_in_the_bar_applies_at_once(make: Make) -> None:
    operator = make(A, B)
    take_over(operator, "A")
    operator.click(0.5, 0.5)
    operator.bar().brightness.setValue(40)
    operator.wait_for(lambda: operator.last_dimmer("A") == pytest.approx(0.4))
    assert operator.bar().percent_label.text() == "40 %"
    assert operator.window.config.heads[0].settings.max_brightness == 1  # Not stored.
    operator.card("B").select_button.click()
    assert operator.bar().brightness.value() == 100
    assert operator.window.engine.settings("A").max_brightness == 0.4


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


def test_click_takes_control_of_the_selected_moving_head(make: Make) -> None:
    operator = make(A, B)
    operator.card("A").select_button.click()
    assert "Click a person" in operator.bar().hint.text()
    operator.click(0.5, 0.5)
    operator.wait_for(lambda: operator.last_pan("A") == pytest.approx(50, abs=1))
    assert engaged(operator, "A") and not engaged(operator, "B")
    assert operator.bar().control_button.text().startswith("Release")


def test_click_that_cannot_be_used_does_not_take_control(make: Make) -> None:
    operator = make(A)
    operator.card("A").select_button.click()
    operator.click(0.1, 0.1)
    assert "Outside" in note(operator)
    assert operator.window.engine.all_released and operator.output.sent == []
    assert selected(operator) == "A"  # The next click can be better.
    operator.click(0.5, 0.5)
    assert engaged(operator, "A")


@pytest.mark.parametrize("way", ["bar", "key", "all"])
def test_release_ends_the_selection(make: Make, way: str) -> None:
    operator = make(A, B)
    at_position(operator, "A")
    match way:
        case "bar":
            operator.bar().control_button.click()
        case "key":
            operator.window.activateWindow()
            assert QTest.qWaitForWindowActive(operator.window)
            QTest.keyClick(operator.window, Qt.Key.Key_1)
        case _:
            operator.window.release_all_button.click()
    assert not selected(operator)
    operator.click(0.5, 0.5)
    assert not engaged(operator, "A")
    assert "Choose a moving head" in note(operator)
    operator.card("A").select_button.click()
    operator.click(0.5, 0.5)
    assert engaged(operator, "A")


def test_release_of_another_moving_head_keeps_the_selection(make: Make) -> None:
    operator = make(A, B)
    at_position(operator, "A")
    operator.card("B").select_button.click()
    operator.window.activateWindow()
    assert QTest.qWaitForWindowActive(operator.window)
    QTest.keyClick(operator.window, Qt.Key.Key_1)
    assert not engaged(operator, "A") and selected(operator) == "B"


def test_release_all_ends_the_selection_of_a_free_moving_head(make: Make) -> None:
    operator = make(A, B)
    at_position(operator, "A")
    operator.card("B").select_button.click()
    operator.window.release_all_button.click()
    assert not selected(operator)


def test_position_can_be_chosen_before_taking_control(make: Make) -> None:
    operator = make(A)
    operator.card("A").select_button.click()
    operator.bar().position_button.click()
    assert operator.window.engine.all_released
    take_over(operator, "A")
    assert operator.bar().position_button.isChecked()
    operator.bar().control_button.click()
    operator.card("A").select_button.click()
    assert operator.bar().automatic_button.isChecked()


def test_click_outside_the_area_is_ignored(make: Make) -> None:
    operator = make(A)
    take_over(operator, "A")
    operator.click(0.1, 0.5)
    assert not operator.window.engine.status("A").active


def test_active_wash_goes_to_the_next_click(make: Make) -> None:
    operator = make(B)
    take_over(operator, "B")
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


def test_light_of_a_card_that_is_not_selected_is_switched(make: Make) -> None:
    operator = make(A, B)
    at_position(operator, "A")
    operator.card("B").select_button.click()
    operator.card("A").quick_button.click()
    assert not operator.window.engine.status("A").light
    assert operator.bar().name_label.text() == "B"  # B stays selected.


def test_release_ends_the_target_and_gives_the_moving_head_back(make: Make) -> None:
    operator = make(A)
    at_position(operator, "A")
    operator.wait_for(lambda: bool(operator.output.sent))
    operator.bar().control_button.click()
    operator.wait_for(lambda: operator.output.released == ["A"])
    assert operator.card("A").state_label.text() == "Free"
    operator.click(0.3, 0.5)  # Halo has no control any more.
    assert not operator.window.engine.status("A").active


@pytest.mark.parametrize("enabled", [True, False])
def test_click_on_a_card_does_not_reach_the_picture(make: Make, enabled: bool) -> None:
    operator = make(B)
    take_over(operator, "B")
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
    move(operator, name, by)
    QTest.mouseRelease(card, Qt.MouseButton.LeftButton, pos=start)


def move(operator: Operator, name: str, by: QPoint) -> None:
    """Move the mouse with the pressed button. `QTest.mouseMove` would leave out the button."""
    card = operator.window.cards.cards[name]
    at, button = QPointF(QPoint(20, 20) + by), Qt.MouseButton.LeftButton
    keys = Qt.KeyboardModifier.NoModifier
    event = QMouseEvent(QEvent.Type.MouseMove, at, card.mapToGlobal(at), button, button, keys)
    QApplication.sendEvent(card, event)
    operator.refresh()


def middle(operator: Operator, name: str) -> QPointF:
    """The middle of the card, in the widget of the picture."""
    card = operator.card(name)
    return QPointF(card.pos()) + QPointF(card.width() / 2, card.height() / 2)


def grid_of(operator: Operator) -> Grid:
    operator.refresh()
    grid = operator.window.video.grid
    assert grid is not None
    return grid


def test_card_snaps_to_the_grid_only_near_a_line(make: Make) -> None:
    operator = make(B)
    assert operator.window.video.grid is None
    operator.window.arrange_action.trigger()
    grid = grid_of(operator)
    assert any(line == pytest.approx(grid.middle) for line in grid.columns)
    column, row = grid.columns[10], grid.rows[8]
    way = QPointF(column, row) - middle(operator, "B")
    drag(operator, "B", (way + QPointF(MAGNET - 2, 2 - MAGNET)).toPoint())
    snapped = middle(operator, "B")
    assert abs(snapped.x() - column) <= 1 and abs(snapped.y() - row) <= 1
    between = (grid.columns[1] - grid.columns[0]) / 2
    drag(operator, "B", QPoint(round(between), 0))
    assert middle(operator, "B").x() - snapped.x() == pytest.approx(between, abs=1)
    operator.window.arrange_action.trigger()
    operator.refresh()
    assert operator.window.video.grid is None


def test_card_snaps_to_the_place_opposite_another_one(make: Make) -> None:
    operator = make(replace(A, card=(0.083, 0.111)), B)  # Not on the grid.
    operator.window.arrange_action.trigger()
    a, centre = middle(operator, "A"), grid_of(operator).middle
    way = QPointF(2 * centre - a.x(), a.y()) - middle(operator, "B")
    card = operator.card("B")
    QTest.mousePress(card, Qt.MouseButton.LeftButton, pos=QPoint(20, 20))
    move(operator, "B", (way + QPointF(7, -6)).toPoint())
    assert grid_of(operator).pair is not None
    QTest.mouseRelease(card, Qt.MouseButton.LeftButton)
    assert grid_of(operator).pair is None
    for size in ((1000, 700), (1600, 900), (800, 800)):  # Also symmetric in other windows.
        operator.window.resize(*size)
        a, b = middle(operator, "A"), middle(operator, "B")
        assert a.x() + b.x() == pytest.approx(2 * grid_of(operator).middle, abs=3)
        assert a.y() == pytest.approx(b.y(), abs=2)


def test_cards_are_only_moved_while_they_are_arranged(make: Make, tmp_path: Path) -> None:
    operator = make(A, B)
    before = operator.card("B").pos()
    drag(operator, "B", QPoint(100, 200))
    assert operator.card("B").pos() == before
    operator.window.arrange_action.trigger()
    drag(operator, "B", QPoint(100, 200))
    after = operator.card("B").pos()
    assert (after - before - QPoint(100, 200)).manhattanLength() <= 2 * MAGNET
    store = ConfigStore(tmp_path)
    store.open_last()
    assert store.config.heads[0].card is None
    assert store.config.heads[1].card == operator.window.config.heads[1].card is not None


def test_clicks_choose_no_target_while_the_cards_are_arranged(make: Make) -> None:
    operator = make(B)
    take_over(operator, "B")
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
    widths = {operator.card(n).width() for n in ("A", name)}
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
    operator = make(head)
    card = operator.card("A")
    assert not card.quick_button.isVisible()
    assert words in card.state_label.text()
    card.select_button.click()
    bar = operator.bar()
    assert not bar.control_button.isEnabled()
    assert words in bar.state_label.text()


def test_setup_is_locked_while_a_moving_head_is_engaged(make: Make) -> None:
    operator = make(A)
    window = operator.window
    assert window.heads_action.isEnabled()
    take_over(operator, "A")
    operator.refresh()
    assert not window.heads_action.isEnabled() and "Release" in window.heads_action.toolTip()


def test_buttons_are_large_enough_for_a_finger(make: Make) -> None:
    operator = make(A)
    for _ in range(2):  # Free and taken over.
        card, bar = operator.card("A"), operator.bar()
        QApplication.processEvents()
        for button in (
            *(card.select_button, card.quick_button, bar.automatic_button, bar.position_button),
            *(bar.brightness, bar.settings_button, bar.control_button),
        ):
            assert min(button.width(), button.height()) >= 44
        take_over(operator, "A")


def test_arranging_is_ended_below_the_picture(make: Make) -> None:
    operator = make(A)
    done = operator.window.arrange_done_button
    assert not done.isVisible()
    operator.window.arrange_action.trigger()
    assert done.isVisible()
    done.click()
    assert not operator.window.arrange_action.isChecked() and not done.isVisible()
    at_position(operator, "A")
    assert operator.window.engine.status("A").active


def test_every_moving_head_with_a_target_has_a_cone(make: Make) -> None:
    operator = make(A, B)
    for name in ("A", "B"):
        at_position(operator, name)
    assert [t.name for t in operator.window.video.targets if t.lamp is not None] == ["A", "B"]


def note(operator: Operator) -> str:
    shown = operator.window.video.note
    return "" if shown is None else shown[1]


def test_click_that_cannot_be_used_says_why(make: Make) -> None:
    operator = make(A)
    operator.click(0.5, 0.5)
    assert "Choose a moving head" in note(operator)
    take_over(operator, "A")
    assert note(operator) == ""
    operator.click(0.1, 0.1)
    assert "Outside" in note(operator)
    operator.click(0.5, 0.5)
    assert note(operator) == ""
    operator.window.arrange_action.trigger()
    operator.click(0.4, 0.5)
    assert "Done" in note(operator)


def test_click_for_a_moving_head_that_cannot_be_used_says_why(make: Make) -> None:
    operator = make(replace(A, points=()))
    operator.card("A").select_button.click()
    operator.click(0.5, 0.5)
    assert note(operator) == "Not calibrated"
    assert not operator.bar().automatic_button.isEnabled()
    operator.point_at(0.5, 0.5)
    assert operator.window.video.cursor().shape() == Qt.CursorShape.ArrowCursor
    assert operator.window.engine.all_released


def test_click_for_a_moving_head_without_a_profile_does_not_take_control(make: Make) -> None:
    operator = make(replace(A, profile="X"))
    operator.card("A").select_button.click()
    operator.click(0.5, 0.5)
    assert note(operator) == "OSC profile missing"
    assert operator.window.engine.all_released


def test_note_disappears_by_itself(make: Make) -> None:
    operator = make(A)
    operator.click(0.5, 0.5)
    assert note(operator)
    operator.wait_for(lambda: not note(operator))


def tag(operator: Operator, name: str) -> tuple[float, float]:
    """The middle of the name tag in the picture."""
    operator.refresh()
    operator.window.video.grab()
    tags = operator.window.video._tags  # pyright: ignore[reportPrivateUsage]
    [rect] = [rect for rect, owner in tags if owner == name]
    return operator.window.video.to_picture(rect.center())


def test_name_of_another_moving_head_stands_for_its_position(make: Make) -> None:
    operator = make(A, B)
    at_position(operator, "A", 0.4)
    at_position(operator, "B", 0.7)
    status = operator.window.engine.status
    before = status("A").position
    operator.click(*tag(operator, "A"))
    assert operator.bar().name_label.text() == "B"
    assert status("B").position == status("A").position == before
    # Both names can be read, and the own one does not stand for it, so that it can be corrected.
    assert tag(operator, "A") != tag(operator, "B")
    x, y = tag(operator, "B")
    operator.click(x, y)
    assert status("B").position == pytest.approx((x, y), abs=0.01)


def test_name_in_the_picture_never_selects(make: Make) -> None:
    operator = make(A, B)
    at_position(operator, "A", 0.4)
    operator.card("B").select_button.click()
    operator.click(*tag(operator, "A"))
    assert operator.bar().name_label.text() == "B"
    status = operator.window.engine.status
    assert status("B").position == status("A").position is not None


def test_names_select_nothing_while_the_cards_are_arranged(make: Make) -> None:
    operator = make(A, B)
    at_position(operator, "A", 0.4)
    at_position(operator, "B", 0.7)
    x, y = tag(operator, "A")
    operator.window.arrange_action.trigger()
    operator.click(x, y)
    assert operator.bar().name_label.text() == "B"


def test_pointer_shows_what_a_click_does(make: Make) -> None:
    operator = make(A, B)
    video = operator.window.video
    # Without a camera, it would take the picture away while the mouse moves.
    operator.window._timer.stop()  # pyright: ignore[reportPrivateUsage]

    # All places are beside the guide, which covers the middle of the picture.
    def shape(x: float, y: float) -> Qt.CursorShape:
        operator.point_at(x, y)
        return video.cursor().shape()

    assert shape(0.75, 0.7) == Qt.CursorShape.ArrowCursor
    operator.card("A").select_button.click()  # Free, but the next click takes control.
    operator.refresh()
    assert shape(0.75, 0.7) == Qt.CursorShape.BitmapCursor
    at_position(operator, "A", 0.25)
    at_position(operator, "B", 0.75)
    assert shape(0.75, 0.7) == Qt.CursorShape.BitmapCursor
    assert operator.card("A").cursor().shape() == Qt.CursorShape.ArrowCursor
    assert shape(*tag(operator, "A")) == Qt.CursorShape.BitmapCursor
    assert shape(*tag(operator, "B")) == Qt.CursorShape.BitmapCursor
    # The pointer has the name of the selected one, and none when nothing is selected.
    named = video.cursor().pixmap().toImage()
    operator.card("A").select_button.click()
    operator.refresh()
    assert shape(0.75, 0.7) == Qt.CursorShape.BitmapCursor
    assert video.cursor().pixmap().toImage() != named
    operator.window.release_all_button.click()
    assert shape(0.75, 0.7) == Qt.CursorShape.ArrowCursor
