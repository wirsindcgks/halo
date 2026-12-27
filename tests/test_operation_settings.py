"""The settings menu of a wash."""

from dataclasses import replace
from pathlib import Path

import pytest
from operation import FAST, POINTS, Make, Operator
from PySide6.QtCore import QPoint
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtWidgets import QApplication

from halo.config.store import ConfigStore
from halo.core.devices import MovingHead
from halo.core.settings import WashSettings
from halo.ui.i18n import Translator
from halo.ui.wash_dialog import WashDialog

START = WashSettings(wait_time=1.5, max_brightness=0.8, fade_in=0.5, fade_out=2.5, move_lit=True)
HEAD = MovingHead("A", points=POINTS, settings=FAST, profile="Lightkey")


def open_settings(operator: Operator) -> None:
    operator.card("A").select_button.click()
    operator.bar().settings_button.click()


def test_dialog_shows_and_reports_all_settings(qapp: QApplication) -> None:
    dialog = WashDialog(Translator("en"), "A", START)
    changes: list[WashSettings] = []
    dialog.changed.connect(changes.append)
    dialog.wait_time.setValue(2)
    dialog.max_brightness.setValue(60)
    dialog.fade_in.setValue(1.5)
    dialog.fade_out.setValue(3)
    dialog.move_dark.click()
    assert changes[0] == replace(START, wait_time=2)
    assert changes[-1] == WashSettings(2, 0.6, 1.5, 3, False)


def test_dialog_shows_the_reserve_when_the_time_is_calculated(qapp: QApplication) -> None:
    dialog = WashDialog(Translator("en"), "A", START, calculated=True)
    changes: list[WashSettings] = []
    dialog.changed.connect(changes.append)
    assert dialog.wait_time.isHidden() and not dialog.reserve.isHidden()
    dialog.reserve.setValue(0.8)
    assert changes == [replace(START, reserve=0.8)]
    dialog = WashDialog(Translator("en"), "A", START)
    assert dialog.reserve.isHidden() and not dialog.wait_time.isHidden()


def test_menu_shows_the_reserve_for_a_moving_head_with_times(make: Make) -> None:
    operator = make(replace(HEAD, pan_time=3, tilt_time=2))
    open_settings(operator)
    dialog = operator.window.wash_dialog
    assert dialog is not None and dialog.reserve.isVisible()


def test_menu_opens_by_right_click_and_by_touch(make: Make) -> None:
    operator = make(HEAD)
    open_settings(operator)
    dialog = operator.window.wash_dialog
    assert dialog is not None and dialog.isVisible()
    dialog.close()
    button = operator.card("A").select_button
    event = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, QPoint(5, 5), QPoint(5, 5))
    QApplication.sendEvent(button, event)
    dialog = operator.window.wash_dialog
    assert dialog is not None and dialog.isVisible()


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
    dialog = operator.window.wash_dialog
    assert dialog is not None
    dialog.max_brightness.setValue(40)
    operator.wait_for(lambda: operator.output.sent[-1][1].dimmer == pytest.approx(0.4))
    assert stored() == FAST
    dialog.save_button.click()
    assert stored() == replace(FAST, max_brightness=0.4)
    assert operator.window.engine.status("A").active


def test_menu_shows_the_current_values_again(make: Make) -> None:
    operator = make(HEAD)
    for expected in (100, 30):
        open_settings(operator)
        dialog = operator.window.wash_dialog
        assert dialog is not None
        assert dialog.max_brightness.value() == expected
        dialog.max_brightness.setValue(30)
        dialog.close()


def test_bar_and_open_menu_show_the_same_brightness(make: Make) -> None:
    operator = make(HEAD, replace(HEAD, name="B"))
    open_settings(operator)
    dialog = operator.window.wash_dialog
    assert dialog is not None
    operator.bar().brightness.setValue(40)
    assert dialog.max_brightness.value() == 40
    dialog.fade_in.setValue(3)  # Reports all values.
    assert operator.window.engine.settings("A").max_brightness == 0.4
    dialog.max_brightness.setValue(70)
    assert operator.bar().brightness.value() == 70
    operator.card("B").select_button.click()
    operator.bar().brightness.setValue(20)  # The menu belongs to A.
    assert dialog.max_brightness.value() == 70
