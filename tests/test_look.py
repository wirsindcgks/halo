"""Theme and icons."""

import re
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QEventLoop, QSize, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QWidget

import halo.ui
from halo.ui import icons
from halo.ui.theme import apply_theme


def test_windows_are_dark_whatever_the_system_uses(qapp: QApplication) -> None:
    before = (qapp.style().objectName(), qapp.palette())
    try:
        apply_theme(qapp)
        assert qapp.palette().window().color().lightness() < 50
        assert qapp.palette().windowText().color().lightness() > 200
    finally:
        qapp.setStyleSheet("")
        qapp.setStyle(before[0])
        qapp.setPalette(before[1])


def used_icons() -> set[str]:
    text = "".join(p.read_text("utf-8") for p in Path(halo.ui.__file__).parent.glob("*.py"))
    return set(re.findall(r'\bicon\("(\w+)"', text)) | set(icons._SHAPES)  # pyright: ignore


@pytest.mark.parametrize("name", sorted(used_icons()))
def test_every_icon_is_drawn(qapp: QApplication, name: str) -> None:
    image = icons.icon(name).pixmap(QSize(20, 20), QIcon.Mode.Normal).toImage()
    drawn = sum(
        image.pixelColor(x, y).alpha() > 100
        for x in range(image.width())
        for y in range(image.height())
    )
    assert drawn > 15


@pytest.mark.parametrize("system", ["win32", "linux", "darwin"])
@pytest.mark.parametrize("size", icons.APP_SIZES)
def test_icon_of_the_program_is_drawn_in_every_size(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch, size: int, system: str
) -> None:
    monkeypatch.setattr(sys, "platform", system)
    image = icons.app_icon().pixmap(QSize(size, size), 1.0).toImage()
    assert image.width() == size
    assert image.pixelColor(0, 0).alpha() == 0  # The corners are round.
    # Only macOS expects a margin around the tile.
    assert image.pixelColor(0, size // 2).alpha() == (0 if system == "darwin" else 255)
    colours = [image.pixelColor(x, y) for x in range(size) for y in range(size)]
    head = sum(min(c.red(), c.green(), c.blue()) > 200 for c in colours)
    cone = sum(c.blue() - c.red() > 60 for c in colours)
    assert head > size * size * 0.015
    assert cone > size * size * 0.03


def test_window_gets_the_icon_of_the_program_again(qapp: QApplication) -> None:
    window = QWidget()
    changes: list[QIcon] = []
    window.windowIconChanged.connect(changes.append)
    icons.set_app_icon_again(window, delay=0)
    assert not changes  # Only when the window answers.
    loop = QEventLoop()
    QTimer.singleShot(50, loop.quit)
    loop.exec()
    assert len(changes) == 1
    assert not window.windowIcon().isNull()
