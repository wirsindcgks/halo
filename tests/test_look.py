"""Theme and icons."""

import re
from pathlib import Path

import pytest
from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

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
