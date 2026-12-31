"""The icons: simple line drawings in a field of 24 x 24."""

import sys
from functools import cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt, QTimer
from PySide6.QtGui import QIcon, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget

from halo.ui.theme import DARK_TEXT, DISABLED, TEXT

SIZES = (20, 30, 40, 60)
"""In pixels, for screens with different scaling."""

APP_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256, 512)
LARGEST_SMALL = 48
"""Up to this size, the icon of the program has fewer details and thicker lines."""
_IMAGES = Path(__file__).parent / "images"
_TILE = QRectF(100, 100, 824, 824)
"""The icon of the program without the margin that only macOS expects."""

_BULB = '<path d="M9 18h6M10 21h4M8.5 15a6.5 6.5 0 1 1 7 0c-.7.5-1 1.2-1 2h-5c0-.8-.3-1.5-1-2z"/>'
_SHAPES = {
    "add": '<path d="M12 5v14M5 12h14"/>',
    "area": '<path d="M4 6l15-2 2 14-16 2z"/>',
    "arrange": '<path d="M12 3v18M3 12h18M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3"/>',
    "back": '<path d="M9 14 4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/>',
    "calibrate": '<path d="M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4"/>'
    '<circle cx="12" cy="12" r="2"/>',
    "camera": '<rect x="2.5" y="6" width="13" height="12" rx="2"/>'
    '<path d="m15.5 11 6-3.5v9l-6-3.5"/>',
    "cancel": '<path d="M6 6l12 12M18 6 6 18"/>',
    "check": '<path d="m5 12 5 5 9-10"/>',
    "delete": '<path d="M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14"/>',
    "edit": '<path d="M4 20l1-5L16 4l4 4L9 19z"/>',
    "engage": '<path d="M8 14V6.5a1.5 1.5 0 0 1 3 0V11M11 11V4.5a1.5 1.5 0 0 1 3 0V11"/>'
    '<path d="M14 11V6a1.5 1.5 0 0 1 3 0v5M17 10a1.5 1.5 0 0 1 3 0v5a6.5 6.5 0 0 1-6.5 6.5h-1"/>'
    '<path d="M12.5 21.5c-2.5 0-4-1-5.3-3l-2.9-4a1.5 1.5 0 0 1 2.5-1.6L8 14.5"/>',
    "folder": '<path d="M3 6h6l2 3h10v10H3z"/>',
    "head": '<path d="M5 3h14M12 3v3M5 15V9a3 3 0 0 1 3-3h8a3 3 0 0 1 3 3v6"/>'
    '<circle cx="12" cy="15.5" r="4.5"/>',
    "light_on": _BULB,
    "light_off": '<path d="M9 18h6M10 21h4M8.5 15a6.5 6.5 0 0 1-1.7-8.9'
    'M10 3.8a6.5 6.5 0 0 1 7.9 8.7M3 3l18 18"/>',
    "live": '<circle cx="12" cy="12" r="2.5"/><path d="M7.5 7.5a6.4 6.4 0 0 0 0 9'
    'M16.5 7.5a6.4 6.4 0 0 1 0 9M4.6 4.6a10.5 10.5 0 0 0 0 14.8M19.4 4.6a10.5 10.5 0 0 1 0 14.8"/>',
    "moving": '<path d="M4 12h12M11 7l5 5-5 5M20 5v14"/>',
    "next": '<path d="m9 5 7 7-7 7"/>',
    "previous": '<path d="m15 5-7 7 7 7"/>',
    "person": '<circle cx="12" cy="6" r="3.2"/><path d="M5.5 21v-4a6.5 6.5 0 0 1 13 0v4"/>',
    "position": '<circle cx="12" cy="12" r="7"/><path d="M12 2v6M12 16v6M2 12h6M16 12h6"/>',
    "released": '<circle cx="12" cy="12" r="8"/><path d="M6.5 6.5l11 11"/>',
    "reset": '<path d="M4 5v5h5M4.5 10a8 8 0 1 1-.5 4"/>',
    "save": '<path d="M4 4h13l3 3v13H4zM8 4v5h7V4M8 20v-6h8v6"/>',
    "settings": '<circle cx="12" cy="12" r="3"/>'
    '<path d="M18.8 10.2L21.7 10.5L21.7 13.5L18.8 13.8L18.1 15.5L19.9 17.8L17.8 19.9L15.5 18.1L'
    "13.8 18.8L13.5 21.7L10.5 21.7L10.2 18.8L8.5 18.1L6.2 19.9L4.1 17.8L5.9 15.5L"
    "5.2 13.8L2.3 13.5L2.3 10.5L5.2 10.2L5.9 8.5L4.1 6.2L6.2 4.1L8.5 5.9L"
    '10.2 5.2L10.5 2.3L13.5 2.3L13.8 5.2L15.5 5.9L17.8 4.1L19.9 6.2L18.1 8.5z"/>',
    "warning": '<path d="M12 4 2.5 20h19zM12 10v5M12 17.5v.1"/>',
}


@cache
def icon(name: str, colour: str = TEXT, checked: str = DARK_TEXT) -> QIcon:
    """The icon changes its colour itself on a checked or disabled button."""
    result = QIcon()
    for size in SIZES:
        for shown, mode, state in (
            (colour, QIcon.Mode.Normal, QIcon.State.Off),
            (checked, QIcon.Mode.Normal, QIcon.State.On),
            (DISABLED, QIcon.Mode.Disabled, QIcon.State.Off),
            (DISABLED, QIcon.Mode.Disabled, QIcon.State.On),
        ):
            result.addPixmap(_draw(name, shown, size), mode, state)
    return result


def _draw(name: str, colour: str, size: int) -> QPixmap:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{colour}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        f"{_SHAPES[name]}</svg>"
    )
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    return pixmap


def app_icon() -> QIcon:
    """The icon of the program: a moving head with its cone of light."""
    result = QIcon()
    for size in APP_SIZES:
        result.addPixmap(QPixmap.fromImage(draw_app_icon(size, margin=sys.platform == "darwin")))
    return result


def draw_app_icon(size: int, margin: bool) -> QImage:
    """The icon of the program in one size, with the margin that macOS expects or without."""
    name = "app_small.svg" if size <= LARGEST_SMALL else "app.svg"
    renderer = QSvgRenderer(str(_IMAGES / name))
    if not margin:
        renderer.setViewBox(_TILE)
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    return image


def set_app_icon_again(window: QWidget, delay: int = 1000) -> None:
    """Set the icon of the program once more, `delay` milliseconds after the start.

    The taskbar of Windows asks a new window for its icon. If the window is too busy to answer, the
    taskbar shows a substitute until the icon is set again.
    """
    QTimer.singleShot(delay, window, lambda: window.setWindowIcon(app_icon()))
