from dataclasses import replace

import numpy as np
import pytest
from fakes import FakeLightOutput
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDoubleSpinBox

from halo.core.area import Area
from halo.core.calibration import Interpolator
from halo.core.devices import CalibrationPoint, MovingHead
from halo.core.interfaces import Frame, LightValues
from halo.ui import calibration_view
from halo.ui.calibration_view import SAVE_MS, CalibrationView
from halo.ui.i18n import Translator
from halo.ui.widgets import DRAG_DISTANCE

POINT = CalibrationPoint(0.25, 0.5, 10, 20, 30)
HEAD = MovingHead("A", points=(POINT,))


class Setup:
    def __init__(self, head: MovingHead = HEAD) -> None:
        self.output = FakeLightOutput()
        self.window = CalibrationView(Translator("en"), head, self.output)
        self.changes: list[MovingHead] = []
        self.window.changed.connect(self.changes.append)
        self.view = self.window.view
        self.view.show_frame(Frame(np.zeros((90, 160, 3), dtype=np.uint8), 0.0))
        self.closed = closed = list[bool]()
        # Without `self`, which would keep the window and its shortcuts after the test.
        self.window.closed.connect(lambda: closed.append(True))
        self.window.resize(1280, 800)
        self.window.show()

    def at(self, x: float, y: float) -> QPoint:
        return self.view.to_widget(x, y).toPoint()

    def click(self, x: float, y: float) -> None:
        QTest.mouseClick(self.view, Qt.MouseButton.LeftButton, pos=self.at(x, y))

    @property
    def points(self) -> tuple[CalibrationPoint, ...]:
        return self.changes[-1].points


@pytest.fixture
def setup(qapp: QApplication) -> Setup:
    return Setup()


def test_first_points_start_with_the_current_values(setup: Setup) -> None:
    setup.window.pan.setValue(42.5)
    setup.click(0.75, 0.25)
    assert setup.points[0] == POINT
    new = setup.points[1]
    assert (new.x, new.y) == pytest.approx((0.75, 0.25), abs=0.01)
    assert new.pan == 42.5


def test_new_point_starts_with_the_interpolated_values(qapp: QApplication) -> None:
    corners = ((0.1, 0.1, -20, 40), (0.9, 0.1, 20, 40), (0.9, 0.9, 30, 20), (0.1, 0.9, -30, 20))
    points = tuple(CalibrationPoint(x, y, pan, tilt, 20) for x, y, pan, tilt in corners)
    head = MovingHead("A", points=points)
    setup = Setup(head)
    setup.click(0.1, 0.1)
    setup.click(0.6, 0.4)
    assert setup.points[:4] == points
    new = setup.points[4]
    expected = Interpolator(points, head)(new.x, new.y)
    assert (new.pan, new.tilt, new.zoom) == pytest.approx(expected, abs=0.051)
    # The wash goes there at once.
    assert setup.output.sent[-1] == ("A", LightValues(new.pan, new.tilt, new.zoom, 1))
    setup.window.tilt.setValue(5)
    setup.window.finish()
    assert (setup.points[4].pan, setup.points[4].tilt) == (new.pan, 5)


def test_click_on_a_point_selects_it_and_shows_its_values(setup: Setup) -> None:
    setup.click(0.25, 0.5)
    assert setup.changes == []
    values = (setup.window.pan.value(), setup.window.tilt.value(), setup.window.zoom.value())
    assert values == (10, 20, 30)


def test_selected_point_takes_over_the_values_by_itself(setup: Setup) -> None:
    setup.click(0.25, 0.5)
    setup.window.tilt.setValue(-15)
    setup.window.tilt.setValue(-16)
    assert setup.changes == []  # Not every step of a slider is saved.
    QTest.qWait(SAVE_MS + 200)
    assert len(setup.changes) == 1
    assert setup.points == (CalibrationPoint(0.25, 0.5, 10, -16, 30),)


def test_values_are_saved_at_the_latest_when_the_calibration_ends(setup: Setup) -> None:
    setup.click(0.25, 0.5)
    setup.window.tilt.setValue(-15)
    setup.window.finish()
    assert setup.points == (CalibrationPoint(0.25, 0.5, 10, -15, 30),)


def test_selecting_another_point_changes_none(qapp: QApplication) -> None:
    other = CalibrationPoint(0.75, 0.5, -40, -5, 15)
    setup = Setup(MovingHead("A", points=(POINT, other)))
    setup.click(0.25, 0.5)
    setup.window.tilt.setValue(-15)
    setup.click(0.75, 0.5)
    setup.window.finish()
    assert setup.points == (CalibrationPoint(0.25, 0.5, 10, -15, 30), other)


def test_moving_the_wash_changes_no_point_without_a_selected_one(setup: Setup) -> None:
    setup.window.pan.setValue(5)
    setup.window.edit_area.click()
    setup.click(0.1, 0.1)  # The selected corner is no point.
    setup.window.pan.setValue(6)
    setup.window.finish()
    assert setup.changes == []


def test_shows_for_a_moment_that_the_values_are_saved(
    setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(calibration_view, "SAVE_MS", 20)
    monkeypatch.setattr(calibration_view, "SAVED_MS", 300)
    setup.window.changed.connect(setup.window.show_saved)  # Like the main window.
    setup.click(0.25, 0.5)
    setup.window.pan.setValue(12)
    assert setup.window.saved.text() == ""
    QTest.qWait(120)
    assert setup.window.saved.text() == "Saved"
    QTest.qWait(500)
    assert setup.window.saved.text() == ""


def test_setting_a_point_needs_no_confirmation(setup: Setup) -> None:
    setup.window.changed.connect(setup.window.show_saved)
    setup.click(0.75, 0.25)
    assert setup.window.saved.text() == ""


def test_point_can_be_moved(setup: Setup) -> None:
    QTest.mousePress(setup.view, Qt.MouseButton.LeftButton, pos=setup.at(0.25, 0.5))
    QTest.mouseMove(setup.view, setup.at(0.4, 0.6))
    QTest.mouseRelease(setup.view, Qt.MouseButton.LeftButton, pos=setup.at(0.4, 0.6))
    [moved] = setup.points
    assert (moved.x, moved.y) == pytest.approx((0.4, 0.6), abs=0.01)
    assert moved.pan == 10


def test_point_cannot_leave_the_picture(setup: Setup) -> None:
    QTest.mousePress(setup.view, Qt.MouseButton.LeftButton, pos=setup.at(0.25, 0.5))
    QTest.mouseMove(setup.view, QPoint(-50, -50))
    QTest.mouseRelease(setup.view, Qt.MouseButton.LeftButton, pos=QPoint(-50, -50))
    assert (setup.points[0].x, setup.points[0].y) == (0, 0)


def test_point_can_be_deleted(setup: Setup) -> None:
    assert not setup.window.delete_button.isEnabled()
    setup.click(0.25, 0.5)
    setup.window.delete_button.click()
    assert setup.points == ()
    assert not setup.window.delete_button.isEnabled()


def test_arrow_keys_move_the_wash(setup: Setup) -> None:
    window = setup.window
    window.activateWindow()
    assert QTest.qWaitForWindowActive(window)
    for key in (Qt.Key.Key_Right, Qt.Key.Key_Right, Qt.Key.Key_Left, Qt.Key.Key_Up):
        QTest.keyClick(window, key)
    QTest.keyClick(window, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
    assert (window.pan.value(), window.tilt.value()) == pytest.approx((1.0, 0.9))


def test_wash_is_on_when_the_calibration_opens(setup: Setup) -> None:
    assert setup.output.sent[0] == ("A", LightValues(0, 0, setup.window.zoom.value(), 1))


def test_values_are_sent_live_while_they_change(setup: Setup) -> None:
    setup.window.pan.setValue(7)
    assert setup.output.sent[-1] == ("A", LightValues(7, 0, setup.window.zoom.value(), 1))


def test_wash_goes_dark_and_is_released_at_the_end(setup: Setup) -> None:
    setup.window.finish()
    assert setup.output.sent[-1][1].dimmer == 0
    assert setup.output.released == ["A"]


def drag(setup: Setup, box: QDoubleSpinBox, distance: int) -> None:
    field = box.lineEdit()
    start = field.rect().center()
    QTest.mousePress(field, Qt.MouseButton.LeftButton, pos=start)
    for x in range(0, distance, 1 if distance > 0 else -1):
        QTest.mouseMove(field, start + QPoint(x, 0))
    QTest.mouseMove(field, start + QPoint(distance, 0))
    QTest.mouseRelease(field, Qt.MouseButton.LeftButton, pos=start + QPoint(distance, 0))


@pytest.mark.parametrize("direction", [1, -1])
def test_dragging_in_a_number_changes_it_in_small_steps(setup: Setup, direction: int) -> None:
    pan = setup.window.pan
    drag(setup, pan, direction * (QApplication.startDragDistance() + 10 * DRAG_DISTANCE))
    assert pan.value() == pytest.approx(direction * 1.0)
    assert setup.output.sent[-1][1].pan == pan.value()
    # The arrow keys move the wash again, and not the cursor in the number.
    assert not pan.hasFocus()


def test_click_in_a_number_is_for_typing(setup: Setup) -> None:
    drag(setup, setup.window.pan, 2)
    assert setup.window.pan.value() == 0
    setup.window.pan.selectAll()
    QTest.keyClicks(setup.window.pan, "12")
    assert setup.window.pan.value() == 12


def test_warns_when_the_pan_values_are_far_apart(qapp: QApplication) -> None:
    corners = ((0.1, 0.1, -200), (0.9, 0.1, 150), (0.9, 0.9, 150), (0.1, 0.9, -200))
    points = tuple(CalibrationPoint(x, y, pan, 0, 20) for x, y, pan in corners)
    assert Setup(MovingHead("A", points=points)).window.warning.text() == ""
    points = (*points, CalibrationPoint(0.5, 0.5, 161, 0, 20))
    assert "360°" in Setup(MovingHead("A", points=points)).window.warning.text()


def test_says_what_is_missing_for_a_usable_calibration(setup: Setup) -> None:
    assert "4" in setup.window.warning.text()


def test_values_stay_within_the_range_of_the_device(qapp: QApplication) -> None:
    setup = Setup(MovingHead("A", pan_range=(-20, 30), zoom_range=(12, 40)))
    setup.window.pan.setValue(500)
    setup.window.zoom.setValue(1)
    assert (setup.window.pan.value(), setup.window.zoom.value()) == (30, 12)


L_SHAPE = ((0.1, 0.1), (0.9, 0.1), (0.9, 0.4), (0.4, 0.4), (0.4, 0.9), (0.1, 0.9))


def draw(setup: Setup, corners: Area) -> None:
    for corner in corners:
        setup.click(*corner)


def close_to(area: Area) -> object:
    return pytest.approx(np.array(area), abs=0.01)


def test_any_shape_is_drawn_corner_by_corner(setup: Setup) -> None:
    setup.window.edit_area.click()
    draw(setup, L_SHAPE)
    assert setup.changes == []  # The area is only valid when it is closed.
    setup.click(*L_SHAPE[0])
    assert setup.changes[-1].area == close_to(L_SHAPE)
    assert setup.changes[-1].points == (POINT,)
    assert setup.window.warning.text() == ""


def test_area_is_edited(setup: Setup) -> None:
    setup.window.edit_area.click()
    draw(setup, (*L_SHAPE, L_SHAPE[0]))
    QTest.mousePress(setup.view, Qt.MouseButton.LeftButton, pos=setup.at(0.9, 0.1))
    QTest.mouseMove(setup.view, setup.at(0.8, 0.2))
    QTest.mouseRelease(setup.view, Qt.MouseButton.LeftButton, pos=setup.at(0.8, 0.2))
    assert setup.changes[-1].area[1] == pytest.approx((0.8, 0.2), abs=0.01)
    setup.click(0.1, 0.5)  # on the last edge
    assert setup.changes[-1].area[-1] == pytest.approx((0.1, 0.5), abs=0.01)
    assert len(setup.changes[-1].area) == 7
    setup.window.delete_corner_button.click()
    assert len(setup.changes[-1].area) == 6
    number = len(setup.changes)
    setup.click(0.7, 0.8)  # far away from every edge
    assert len(setup.changes) == number
    setup.window.edit_points.click()
    setup.click(0.25, 0.5)
    assert setup.window.pan.value() == 10


def test_old_area_stays_valid_until_the_new_one_is_closed(qapp: QApplication) -> None:
    setup = Setup(MovingHead("A", points=(POINT,), area=L_SHAPE))
    setup.window.edit_area.click()
    setup.window.redraw_button.click()
    draw(setup, L_SHAPE[:4])
    setup.window.redraw_button.click()  # Cancel
    assert setup.changes == []
    setup.window.redraw_button.click()
    draw(setup, L_SHAPE[:4])
    setup.window.finish()
    assert setup.changes == []


def test_escape_cancels_the_drawing_before_it_ends_the_calibration(qapp: QApplication) -> None:
    setup = Setup(MovingHead("A", area=L_SHAPE))
    setup.window.activateWindow()
    assert QTest.qWaitForWindowActive(setup.window)
    setup.window.edit_area.click()
    setup.window.redraw_button.click()
    draw(setup, L_SHAPE[:2])
    QTest.keyClick(setup.window, Qt.Key.Key_Escape)
    assert not setup.closed
    QTest.keyClick(setup.window, Qt.Key.Key_Escape)
    assert setup.closed


def test_area_without_enough_corners_is_removed(qapp: QApplication) -> None:
    setup = Setup(MovingHead("A", area=L_SHAPE[:3]))
    setup.window.edit_area.click()
    setup.click(*L_SHAPE[1])
    setup.window.delete_corner_button.click()
    assert setup.changes[-1].area == ()


def test_warns_when_edges_of_the_area_cross(setup: Setup) -> None:
    setup.window.edit_area.click()
    crossed = (L_SHAPE[0], (0.9, 0.9), L_SHAPE[1], L_SHAPE[5])
    draw(setup, (*crossed, crossed[0]))
    assert "cross" in setup.window.warning.text()


def test_only_the_selected_point_shows_its_values(
    setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    shown: list[str] = []

    def note(painter: object, at: object, gap: float, text: str) -> None:
        shown.append(text)

    monkeypatch.setattr(setup.view, "paint_label", note)
    setup.click(0.75, 0.25)
    setup.click(0.25, 0.5)
    shown.clear()
    setup.view.grab()
    assert shown == ["P 10.0°  T 20.0°  Z 30.0°"]


def test_no_button_starts_with_a_frame_or_gets_one_by_a_click(setup: Setup) -> None:
    window = setup.window
    assert window.focusWidget() is setup.view
    QTest.mouseClick(window.edit_area, Qt.MouseButton.LeftButton)
    assert window.focusWidget() is setup.view


def test_a_click_in_the_picture_ends_typing(setup: Setup) -> None:
    setup.window.pan.setFocus()
    assert setup.window.focusWidget() is setup.window.pan
    setup.click(0.25, 0.5)
    assert setup.window.focusWidget() is setup.view


def test_calibration_never_sends_an_external_dimmer(qapp: QApplication) -> None:
    setup = Setup(replace(HEAD, external_dimmer=True))
    assert setup.window.dimmer_note.isVisible()
    setup.window.pan.setValue(7)
    setup.window.finish()
    assert setup.output.sent[-1][1].pan == 7
    assert {values.dimmer for _, values in setup.output.sent} == {None}
    assert setup.output.released == ["A"]


def test_calibration_says_nothing_about_the_dimmer_that_halo_controls(setup: Setup) -> None:
    assert not setup.window.dimmer_note.isVisible()
