"""Several moving heads are selected with Shift and aimed together."""

from dataclasses import replace

import pytest
from fakes import FakePersonDetector
from operation import A, B, Make, Operator
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from test_operation import engaged, note, selected, tag
from test_operation_persons import LEFT, RIGHT, play, video

from halo.core.devices import MovingHead
from halo.core.settings import VideoSource, WashSettings

__all__ = ["video"]

C = replace(B, name="C")


def shift_click(operator: Operator, *names: str) -> None:
    for name in names:
        QTest.mouseClick(
            operator.card(name).select_button,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.ShiftModifier,
        )


def click(operator: Operator, name: str) -> None:
    QTest.mouseClick(operator.card(name).select_button, Qt.MouseButton.LeftButton)


def press(operator: Operator, key: Qt.Key) -> None:
    operator.window.activateWindow()
    assert QTest.qWaitForWindowActive(operator.window)
    QTest.keyClick(operator.window, key)


def position(operator: Operator, name: str) -> tuple[float, float] | None:
    return operator.window.engine.status(name).position


def test_shift_adds_and_removes(make: Make) -> None:
    operator = make(A, B, C)
    shift_click(operator, "A")
    assert selected(operator) == "A"
    shift_click(operator, "B", "C")
    assert selected(operator) == "A + B + C"
    assert all(operator.card(name).property("selected") for name in "ABC")
    shift_click(operator, "B")
    assert selected(operator) == "A + C"
    assert not operator.card("B").property("selected")
    click(operator, "B")
    assert selected(operator) == "B"
    shift_click(operator, "B")
    assert not selected(operator)
    assert operator.window.engine.all_released and operator.output.sent == []


def test_one_click_aims_all_and_keeps_the_selection(make: Make) -> None:
    operator = make(A, B, C)
    shift_click(operator, "A", "B")
    operator.click(0.5, 0.5)
    for name in ("A", "B"):
        operator.wait_for(lambda name=name: operator.last_pan(name) == pytest.approx(50, abs=1))
    assert not engaged(operator, "C")
    operator.click(0.3, 0.5)
    assert position(operator, "A") == position(operator, "B") == pytest.approx((0.3, 0.5), abs=0.01)
    assert selected(operator) == "A + B"
    assert {t.name for t in operator.window.video.targets if t.lamp is not None} == {"A", "B"}


def test_all_follow_the_same_person(make: Make, video: VideoSource) -> None:
    operator = make(A, B)
    operator.detector = FakePersonDetector([LEFT, RIGHT])
    play(operator, video)
    operator.wait_for(lambda: len(operator.window.video.persons) == 2)
    shift_click(operator, "A", "B")
    operator.click(0.7, 0.3)
    status = operator.window.engine.status
    assert status("A").person is not None and status("A").person == status("B").person


@pytest.mark.parametrize("first", ["A", "B"])
def test_the_others_move_when_one_cannot(make: Make, first: str) -> None:
    operator = make(A, B)
    shift_click(operator, first, "B" if first == "A" else "A")
    operator.click(0.1, 0.1)
    assert note(operator) == "A: Outside the allowed area"
    assert engaged(operator, "B") and not engaged(operator, "A")


def test_note_names_each_reason_once(make: Make) -> None:
    operator = make(A, replace(A, name="D"), B, MovingHead("E", profile="Lightkey"))
    shift_click(operator, "A", "D", "B", "E")
    operator.click(0.1, 0.1)
    assert note(operator) == "A, D: Outside the allowed area\nE: Not calibrated"
    shift_click(operator, "B", "E")
    operator.click(0.1, 0.1)
    assert note(operator) == "Outside the allowed area"


def test_one_that_cannot_be_used_does_not_block_the_bar(make: Make) -> None:
    operator = make(MovingHead("E", profile="Lightkey"), B)
    shift_click(operator, "E", "B")
    bar = operator.bar()
    assert bar.automatic_button.isEnabled() and bar.control_button.isEnabled()
    assert bar.hint.text()
    bar.control_button.click()
    assert engaged(operator, "B") and not engaged(operator, "E")
    assert operator.bar().control_button.text() == "Release"


def test_mode_of_the_first_applies_to_all(make: Make, video: VideoSource) -> None:
    operator = make(A, B)
    operator.detector = FakePersonDetector([RIGHT])
    play(operator, video)
    operator.wait_for(lambda: len(operator.window.video.persons) == 1)
    click(operator, "A")
    operator.bar().position_button.click()
    shift_click(operator, "B")
    assert operator.bar().position_button.isChecked()
    operator.click(0.7, 0.3)
    assert operator.window.engine.status("B").person is None
    press(operator, Qt.Key.Key_1)  # Releases A. The mode of the others must not change.
    assert selected(operator) == "B" and operator.bar().position_button.isChecked()
    shift_click(operator, "A")
    operator.bar().automatic_button.click()
    click(operator, "A")
    assert operator.bar().automatic_button.isChecked()


def test_control_button_belongs_to_all(make: Make) -> None:
    operator = make(A, B)
    operator.card("A").quick_button.click()
    shift_click(operator, "B")
    button = operator.bar().control_button
    assert button.text() == "Take control"
    button.click()
    assert engaged(operator, "A") and engaged(operator, "B")
    assert selected(operator) == "A + B"
    assert operator.bar().control_button.text() == "Release"
    operator.bar().control_button.click()
    assert not engaged(operator, "A") and not engaged(operator, "B")
    assert not selected(operator)


def test_taking_control_on_the_card_or_with_the_key_selects_only_this_one(make: Make) -> None:
    operator = make(A, B, C)
    shift_click(operator, "A", "B")
    press(operator, Qt.Key.Key_3)
    assert selected(operator) == "C"
    shift_click(operator, "A")
    operator.card("B").quick_button.click()
    assert selected(operator) == "B"


def test_brightness_is_set_for_all(make: Make) -> None:
    operator = make(A, B)
    click(operator, "A")
    operator.bar().brightness.setValue(40)
    shift_click(operator, "B")
    bar = operator.bar()
    assert bar.brightness.value() == 40 and bar.percent_label.text() == "40–100 %"
    settings = operator.window.engine.settings
    assert settings("B").max_brightness == 1  # Selecting changes nothing.
    bar.brightness.setValue(60)
    assert settings("A").max_brightness == settings("B").max_brightness == 0.6
    assert operator.bar().percent_label.text() == "60 %"


def test_settings_belong_to_one(make: Make) -> None:
    operator = make(A, B)
    click(operator, "A")
    operator.bar().settings_button.click()
    assert operator.window.wash_panel is not None
    shift_click(operator, "B")
    assert operator.window.wash_panel is None
    assert not operator.bar().settings_button.isEnabled()
    operator.card("B").settings_clicked.emit()
    assert operator.window.wash_panel is not None and selected(operator) == "B"


def test_bar_shows_the_states(make: Make) -> None:
    operator = make(A, B)
    shift_click(operator, "A", "B")
    assert operator.bar().state_label.text() == "Free"
    click(operator, "A")
    operator.click(0.5, 0.5)
    operator.wait_for(lambda: operator.card("A").state_label.text() == "At the position")
    shift_click(operator, "B")
    assert operator.bar().state_label.text() == "At the position / Free"


def test_name_of_a_selected_one_brings_the_others_there(make: Make) -> None:
    operator = make(A, B)
    for name, x in (("A", 0.4), ("B", 0.7)):
        click(operator, name)
        operator.click(x, 0.5)
    before = position(operator, "A")
    shift_click(operator, "A")
    operator.click(*tag(operator, "A"))
    assert position(operator, "A") == position(operator, "B") == before
    # Now both are there, so that the place can be corrected as with a single one.
    x, y = tag(operator, "A")
    operator.click(x, y)
    assert position(operator, "A") == position(operator, "B") == pytest.approx((x, y), abs=0.01)


def test_removed_moving_head_leaves_the_selection(make: Make) -> None:
    operator = make(A, B, C)
    shift_click(operator, "A", "B", "C")
    operator.window.change_config(replace(operator.window.config, heads=(B, C)))
    assert selected(operator) == "B + C"


def test_name_of_a_selected_one_does_not_darken_it(make: Make) -> None:
    slow = WashSettings(wait_time=0, fade_in=0, fade_out=1)
    operator = make(replace(A, settings=slow), B)
    for name, x in (("A", 0.4), ("B", 0.7)):
        click(operator, name)
        operator.click(x, 0.5)
    operator.wait_for(lambda: operator.last_dimmer("A") == 1)
    shift_click(operator, "A")
    operator.click(*tag(operator, "A"))
    assert not operator.window.engine.status("A").moving
    assert position(operator, "B") == position(operator, "A")


def test_name_of_a_selected_one_keeps_it_following(make: Make, video: VideoSource) -> None:
    operator = make(A, B)
    operator.detector = FakePersonDetector([RIGHT])
    play(operator, video)
    operator.wait_for(lambda: len(operator.window.video.persons) == 1)
    click(operator, "A")
    operator.click(0.7, 0.3)
    person = operator.window.engine.status("A").person
    assert person is not None
    click(operator, "B")
    operator.bar().position_button.click()
    shift_click(operator, "A")
    operator.click(*tag(operator, "A"))
    status = operator.window.engine.status
    assert status("A").person == person
    assert status("B").person is None and status("B").active


def test_place_can_be_corrected_beside_one_that_cannot_be_used(make: Make) -> None:
    operator = make(B, MovingHead("E", profile="Lightkey"))
    click(operator, "B")
    operator.click(0.5, 0.5)
    shift_click(operator, "E")
    x, y = tag(operator, "B")
    operator.click(x, y)
    assert position(operator, "B") == pytest.approx((x, y), abs=0.01)


def test_brightness_shown_by_the_slider_can_be_set_for_all(make: Make) -> None:
    operator = make(A, B)
    click(operator, "B")
    operator.bar().brightness.setValue(40)
    click(operator, "A")
    shift_click(operator, "B")
    operator.bar().brightness.sliderReleased.emit()  # Clicked without moving it.
    assert operator.window.engine.settings("B").max_brightness == 1


def test_one_that_cannot_be_used_does_not_change_the_area(make: Make) -> None:
    operator = make(A, MovingHead("E", profile="Lightkey"))
    shift_click(operator, "A", "E")
    operator.refresh()
    assert operator.window.video.area == A.area
    assert operator.window.video.other_areas == ()


def test_release_all_ends_the_whole_selection(make: Make) -> None:
    operator = make(A, B)
    shift_click(operator, "A", "B")
    operator.click(0.5, 0.5)
    operator.bar()
    operator.window.release_all_button.click()
    assert not selected(operator)
    assert not engaged(operator, "A") and not engaged(operator, "B")


def test_works_with_the_list_of_a_narrow_window(make: Make) -> None:
    operator = make(A, B)
    operator.window.resize(400, 700)
    shift_click(operator, "A", "B")
    assert selected(operator) == "A + B"
    operator.click(0.5, 0.5)
    assert engaged(operator, "A") and engaged(operator, "B")


def test_brightness_belongs_to_those_whose_dimmer_halo_controls(make: Make) -> None:
    operator = make(replace(A, external_dimmer=True), B, replace(C, external_dimmer=True))
    click(operator, "B")
    operator.bar().brightness.setValue(40)
    click(operator, "A")
    shift_click(operator, "B")
    bar = operator.bar()
    assert bar.brightness.isEnabled() and bar.percent_label.text() == "40 %"
    bar.brightness.setValue(60)
    settings = operator.window.engine.settings
    assert settings("B").max_brightness == 0.6 and settings("A").max_brightness == 1
    operator.click(0.5, 0.5)
    operator.click(*tag(operator, "A"))
    operator.wait_for(lambda: operator.last_pan("A") is not None)
    assert {v.dimmer for name, v in operator.output.sent if name == "A"} == {None}
    shift_click(operator, "B", "C")
    bar = operator.bar()
    assert "lighting software" in bar.brightness_label.text()
    assert not bar.brightness.isEnabled() and not bar.settings_button.isEnabled()
