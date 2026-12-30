"""The settings of a wash, beside the picture."""

from dataclasses import replace
from pathlib import Path

import pytest
from operation import FAST, POINTS, Make, Operator
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from halo.config.store import ConfigStore
from halo.core.devices import MovingHead
from halo.core.settings import WashSettings
from halo.ui.i18n import Translator
from halo.ui.wash_panel import WashPanel

START = WashSettings(wait_time=1.5, max_brightness=0.8, fade_in=0.5, fade_out=2.5, move_lit=True)
HEAD = MovingHead("A", points=POINTS, settings=FAST, profile="Lightkey")


def open_settings(operator: Operator) -> None:
    operator.card("A").select_button.click()
    operator.bar().settings_button.click()


def test_panel_shows_and_reports_all_settings(qapp: QApplication) -> None:
    panel = WashPanel(Translator("en"), "A", "#5ab0ff", START)
    changes: list[WashSettings] = []
    panel.changed.connect(changes.append)
    panel.wait_time.setValue(2)
    panel.fade_in.setValue(1.5)
    panel.fade_out.setValue(3)
    panel.move_dark.click()
    assert changes[0] == replace(START, wait_time=2)
    assert changes[-1] == WashSettings(2, 0.8, 1.5, 3, False)


def test_panel_shows_the_reserve_when_the_time_is_calculated(qapp: QApplication) -> None:
    panel = WashPanel(Translator("en"), "A", "#5ab0ff", START, calculated=True)
    changes: list[WashSettings] = []
    panel.changed.connect(changes.append)
    assert not panel.wait_time.isVisibleTo(panel) and panel.reserve.isVisibleTo(panel)
    panel.reserve.setValue(0.8)
    assert changes == [replace(START, reserve=0.8)]
    panel = WashPanel(Translator("en"), "A", "#5ab0ff", START)
    assert not panel.reserve.isVisibleTo(panel) and panel.wait_time.isVisibleTo(panel)


def test_panel_shows_the_reserve_for_a_moving_head_with_times(make: Make) -> None:
    operator = make(replace(HEAD, pan_time=3, tilt_time=2))
    open_settings(operator)
    panel = operator.window.wash_panel
    assert panel is not None and panel.reserve.isVisible()


def test_panel_opens_by_right_click_and_by_touch(make: Make) -> None:
    operator = make(HEAD)
    open_settings(operator)
    panel = operator.window.wash_panel
    assert panel is not None and panel.isVisible()
    panel.close_button.click()
    button = operator.card("A").select_button
    event = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, QPoint(5, 5), QPoint(5, 5))
    QApplication.sendEvent(button, event)
    panel = operator.window.wash_panel
    assert panel is not None and panel.isVisible()


def test_changes_apply_at_once_but_are_only_stored_on_request(
    make: Make,
    tmp_path: Path,
) -> None:
    def stored() -> WashSettings:
        store = ConfigStore(tmp_path)
        store.open_last()
        return store.config.heads[0].settings

    operator = make(HEAD)
    operator.card("A").quick_button.click()
    operator.click(0.5, 0.5)
    operator.wait_for(
        lambda: bool(operator.output.sent) and operator.output.sent[-1][1].dimmer == 1
    )
    open_settings(operator)
    panel = operator.window.wash_panel
    assert panel is not None
    operator.bar().brightness.setValue(40)
    panel.fade_in.setValue(0.2)  # Must not bring back the old brightness.
    operator.wait_for(lambda: operator.output.sent[-1][1].dimmer == pytest.approx(0.4))
    assert stored() == FAST
    panel.save_button.click()
    assert stored() == replace(FAST, max_brightness=0.4, fade_in=0.2)
    assert operator.window.engine.status("A").active


def test_panel_shows_the_current_values_again(make: Make) -> None:
    operator = make(HEAD)
    for expected in (0, 3):
        open_settings(operator)
        panel = operator.window.wash_panel
        assert panel is not None
        assert panel.fade_in.value() == expected
        panel.fade_in.setValue(3)
        operator.bar().settings_button.click()  # The same button closes the panel.
        assert operator.window.wash_panel is None
        assert not operator.bar().settings_button.isChecked()


def test_panel_belongs_to_the_selected_moving_head(make: Make) -> None:
    operator = make(HEAD, replace(HEAD, name="B"))
    open_settings(operator)
    panel = operator.window.wash_panel
    assert panel is not None and panel.name == "A"
    operator.card("B").select_button.click()
    panel = operator.window.wash_panel
    assert panel is not None and panel.name == "B"
    panel.fade_out.setValue(2)
    assert operator.window.engine.settings("B").fade_out == 2
    assert operator.window.engine.settings("A").fade_out == 0
    operator.window.change_config(replace(operator.window.config, heads=()))
    assert operator.window.wash_panel is None


def test_panel_is_closed_while_the_cards_are_arranged(make: Make) -> None:
    operator = make(HEAD)
    open_settings(operator)
    operator.window.arrange_action.trigger()
    assert operator.window.wash_panel is None
    operator.card("A").settings_clicked.emit()
    assert operator.window.wash_panel is None


def test_panel_is_closed_by_the_release(make: Make) -> None:
    operator = make(HEAD)
    operator.card("A").quick_button.click()
    open_settings(operator)
    operator.bar().control_button.click()
    assert operator.window.wash_panel is None


def test_digits_in_a_field_do_not_take_control(make: Make) -> None:
    operator = make(HEAD)
    open_settings(operator)
    operator.window.activateWindow()
    panel = operator.window.wash_panel
    assert panel is not None
    panel.fade_in.setFocus()
    operator.wait_for(lambda: QApplication.focusWidget() is panel.fade_in)
    panel.fade_in.selectAll()
    QTest.keyClick(panel.fade_in, Qt.Key.Key_1)
    assert not operator.window.engine.status("A").engaged
    assert panel.fade_in.value() == 1
    operator.click(0.5, 0.5)  # Leaves the field, so that the number keys work again.
    assert not panel.fade_in.hasFocus()
    assert operator.window.engine.status("A").engaged
    QTest.keyClick(operator.window, Qt.Key.Key_1)
    assert not operator.window.engine.status("A").engaged


def test_picture_keeps_its_height_and_the_hint_is_in_the_bar(make: Make) -> None:
    operator = make(HEAD)
    operator.refresh()
    QApplication.processEvents()
    height = operator.window.video.height()
    open_settings(operator)
    assert "Click a person" in operator.bar().hint.text()
    QApplication.processEvents()
    assert operator.window.video.height() == height


def test_control_button_takes_the_keys_back_from_a_field(make: Make) -> None:
    operator = make(HEAD)
    open_settings(operator)
    operator.window.activateWindow()
    panel = operator.window.wash_panel
    assert panel is not None
    panel.fade_in.setFocus()
    operator.wait_for(lambda: QApplication.focusWidget() is panel.fade_in)
    operator.bar().control_button.click()
    assert operator.window.engine.status("A").engaged
    assert QApplication.focusWidget() is not panel.fade_in
