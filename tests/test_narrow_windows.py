"""The windows adapt to their width."""

import pytest
from operation import AREA, FAST, POINTS, Make, Operator
from PySide6.QtCore import QPoint, QPointF, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QScrollArea, QWidget
from test_calibration_view import Setup
from test_settings_view import Settings

from halo.core.devices import MovingHead
from halo.ui.settings_view import Page

HEADS = tuple(
    MovingHead(name, points=POINTS, area=AREA, settings=FAST, profile="Lightkey")
    for name in ("A", "B", "C", "D")
)
SIZES = [(1280, 720), (1000, 700), (800, 600), (640, 480), (480, 800), (300, 300)]


def resize(operator: Operator, width: int, height: int) -> None:
    operator.window.resize(width, height)
    QApplication.processEvents()
    operator.refresh()
    QApplication.processEvents()


def place(part: QWidget) -> QRect:
    return QRect(part.mapTo(part.window(), QPoint(0, 0)), part.size())


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("settings_open", [False, True])
def test_everything_important_is_visible(
    make: Make, size: tuple[int, int], settings_open: bool
) -> None:
    operator = make(*HEADS)
    operator.card("A").quick_button.click()
    if settings_open:
        operator.bar().settings_button.click()
    resize(operator, *size)
    window = operator.window
    parts: list[QWidget] = [window.video, window.release_all_button]
    if window.wash_panel is not None:
        parts += [window.wash_panel, window.wash_panel.save_button]
    else:
        bar = window.bar
        parts += [bar, bar.control_button, bar.brightness, bar.automatic_button]
    for part in parts:
        assert part.isVisible()
        assert window.rect().contains(place(part))
    for first in parts[:1]:
        for other in parts[1:]:
            assert not place(first).intersects(place(other))


def test_cards_are_a_list_below_the_picture_in_a_narrow_window(make: Make) -> None:
    operator = make(*HEADS)
    resize(operator, 480, 900)
    video = place(operator.window.video)
    cards = [place(operator.card(name)) for name in "ABCD"]
    assert all(card.top() > video.bottom() for card in cards)
    assert [card.top() for card in cards] == sorted({card.top() for card in cards})
    assert not operator.window.arrange_action.isEnabled()
    operator.card("B").quick_button.click()
    operator.click(0.5, 0.5)
    assert operator.window.engine.status("B").position is not None
    resize(operator, 1000, 700)
    video = place(operator.window.video)
    assert all(video.contains(place(operator.card(name))) for name in "ABCD")
    assert operator.window.arrange_action.isEnabled()


def turn_wheel(part: QWidget) -> None:
    """Through the window, because Qt does not pass on an event that is sent to a widget."""
    window = part.window()
    at = QPointF(part.mapTo(window, part.rect().center()))
    QTest.wheelEvent(window.windowHandle(), at, QPoint(0, -120))
    QApplication.processEvents()


def test_list_of_cards_scrolls(make: Make) -> None:
    """Also with the pointer on a card or on one of its buttons."""
    operator = make(*HEADS)
    card = operator.card("A")
    card.select_button.click()
    resize(operator, 480, 640)
    area = operator.window._operation._card_list  # pyright: ignore[reportPrivateUsage]
    assert isinstance(area, QScrollArea)
    bar = area.verticalScrollBar()
    assert bar.maximum() > 0
    for part in (card, card.select_button, card.quick_button):
        bar.setValue(0)
        turn_wheel(part)
        operator.refresh()
        assert bar.value() > 0
    bar.setValue(0)
    end = QPoint(bar.width() // 2, bar.height() - 2)
    QTest.mouseClick(bar, Qt.MouseButton.LeftButton, pos=end)
    operator.refresh()
    assert bar.value() > 0


def test_hint_leaves_the_room_to_the_cards(make: Make) -> None:
    operator = make(*HEADS)
    resize(operator, 480, 760)
    video, first = place(operator.window.video), place(operator.card("A"))
    assert first.top() - video.bottom() < 110
    hint = operator.window._operation._hint_bar  # pyright: ignore[reportPrivateUsage]
    hint.show_texts("Title", "A long text that needs more than one line. " * 4)
    before = hint.heightForWidth(460)
    hint.show_texts("Title", "Short")
    assert hint.heightForWidth(460) < before
    operator.card("A").select_button.click()
    resize(operator, 480, 760)
    assert place(operator.window.video) == video
    assert place(operator.window.bar).bottom() < place(operator.card("A")).top()


def test_narrow_window_ends_arranging(make: Make) -> None:
    operator = make(*HEADS)
    operator.window.arrange_action.trigger()
    assert operator.window.cards.is_arranging
    resize(operator, 480, 900)
    assert not operator.window.cards.is_arranging
    operator.card("B").select_button.click()
    assert operator.bar().isVisible()


def test_settings_take_the_place_of_the_controls_in_a_narrow_window(make: Make) -> None:
    operator = make(*HEADS)
    operator.card("A").select_button.click()
    resize(operator, 480, 900)
    height = operator.window.video.height()
    operator.bar().settings_button.click()
    resize(operator, 480, 900)
    assert operator.window.video.height() == height
    assert not operator.window.bar.isVisible()
    assert operator.window.wash_panel is not None
    operator.window.wash_panel.close_clicked.emit()
    resize(operator, 480, 900)
    assert operator.window.bar.isVisible() and operator.card("D").isVisible()


def test_settings_can_be_narrow(qapp: QApplication) -> None:
    settings = Settings()
    settings.window.resize(420, 700)
    qapp.processEvents()
    assert settings.window.width() == 420
    settings.window.heads_button.click()
    assert settings.window.page is Page.HEADS
    settings.window.rows[1].edit_button.click()
    qapp.processEvents()
    form = settings.window.form
    assert form is not None
    for part in (form.name, form.address_button, settings.window.save_button):
        assert place(part).left() >= 0 and place(part).right() < settings.window.width()
    assert settings.window.delete_button.accessibleName()


def test_controls_of_the_calibration_are_below_the_picture(qapp: QApplication) -> None:
    window = Setup().window
    window.resize(480, 800)
    qapp.processEvents()
    assert window.width() == 480
    assert place(window.pan).top() > place(window.view).bottom()
    assert place(window.done_button).bottom() < place(window.edit_points).top()
    window.resize(1000, 700)
    qapp.processEvents()
    assert place(window.pan).left() > place(window.view).right()
    assert place(window.done_button).top() > place(window.pan).bottom()
