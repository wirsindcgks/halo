import numpy as np
import pytest
from fakes import FakeLightOutput
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from halo.core.devices import CalibrationPoint, MovingHead
from halo.core.interfaces import Frame, LightValues
from halo.ui.calibration_window import CalibrationWindow
from halo.ui.i18n import Translator

POINT = CalibrationPoint(0.25, 0.5, 10, 20, 30)
HEAD = MovingHead("A", points=(POINT,))


class Setup:
    def __init__(self, head: MovingHead = HEAD) -> None:
        self.output = FakeLightOutput()
        self.window = CalibrationWindow(Translator("en"), head, self.output)
        self.changes: list[MovingHead] = []
        self.window.changed.connect(self.changes.append)
        self.view = self.window.view
        self.view.show_frame(Frame(np.zeros((90, 160, 3), dtype=np.uint8), 0.0))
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


def test_click_sets_a_point_with_the_current_values(setup: Setup) -> None:
    setup.window.pan.setValue(42.5)
    setup.click(0.75, 0.25)
    assert setup.points[0] == POINT
    new = setup.points[1]
    assert (new.x, new.y) == pytest.approx((0.75, 0.25), abs=0.01)
    assert new.pan == 42.5


def test_click_on_a_point_selects_it_and_shows_its_values(setup: Setup) -> None:
    setup.click(0.25, 0.5)
    assert setup.changes == []
    values = (setup.window.pan.value(), setup.window.tilt.value(), setup.window.zoom.value())
    assert values == (10, 20, 30)


def test_values_are_taken_over_with_a_click(setup: Setup) -> None:
    setup.click(0.25, 0.5)
    setup.window.tilt.setValue(-15)
    assert setup.changes == []
    setup.window.take_button.click()
    assert setup.points == (CalibrationPoint(0.25, 0.5, 10, -15, 30),)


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
    assert not setup.window.take_button.isEnabled()


def test_arrow_keys_move_the_wash(setup: Setup) -> None:
    window = setup.window
    window.activateWindow()
    assert QTest.qWaitForWindowActive(window)
    for key in (Qt.Key.Key_Right, Qt.Key.Key_Right, Qt.Key.Key_Left, Qt.Key.Key_Up):
        QTest.keyClick(window, key)
    QTest.keyClick(window, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
    assert (window.pan.value(), window.tilt.value()) == pytest.approx((1.0, 0.9))


def test_nothing_is_sent_until_the_operator_switches_the_wash_on(setup: Setup) -> None:
    setup.window.pan.setValue(5)
    setup.click(0.25, 0.5)
    setup.window.close()
    assert setup.output.sent == []
    assert setup.output.released == []


def test_values_are_sent_live_while_they_change(setup: Setup) -> None:
    setup.window.drive.setChecked(True)
    setup.window.pan.setValue(7)
    assert setup.output.sent[-1] == ("A", LightValues(7, 0, setup.window.zoom.value(), 1))


@pytest.mark.parametrize("by_closing", [True, False])
def test_wash_goes_dark_and_is_released_at_the_end(setup: Setup, by_closing: bool) -> None:
    setup.window.drive.setChecked(True)
    if by_closing:
        setup.window.close()
    else:
        setup.window.drive.setChecked(False)
    assert setup.output.sent[-1][1].dimmer == 0
    assert setup.output.released == ["A"]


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


def test_area_is_drawn_and_edited(setup: Setup) -> None:
    setup.window.edit_area.click()
    corners = ((0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9))
    for corner in corners:
        setup.click(*corner)
    assert setup.changes[-1].points == (POINT,)
    assert setup.changes[-1].area == pytest.approx(np.array(corners), abs=0.01)
    setup.click(0.9, 0.9)
    setup.window.delete_button.click()
    assert setup.changes[-1].area == pytest.approx(np.delete(corners, 2, axis=0), abs=0.01)
    QTest.mousePress(setup.view, Qt.MouseButton.LeftButton, pos=setup.at(0.1, 0.1))
    QTest.mouseMove(setup.view, setup.at(0.3, 0.2))
    QTest.mouseRelease(setup.view, Qt.MouseButton.LeftButton, pos=setup.at(0.3, 0.2))
    assert setup.changes[-1].area[0] == pytest.approx((0.3, 0.2), abs=0.01)
    setup.window.edit_points.click()
    setup.click(0.25, 0.5)
    assert setup.window.pan.value() == 10


def test_unfinished_area_shows_what_is_missing(setup: Setup) -> None:
    setup.window.edit_area.click()
    assert setup.window.warning.text() == ""
    setup.click(0.1, 0.1)
    assert "3" in setup.window.warning.text()
