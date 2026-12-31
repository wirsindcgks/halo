"""Writes the icon of the program as files, for Halo.app on macOS and the shortcut on Windows.

Run it after a change of the drawings: python -m halo.tools.icon_files
"""

import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QGuiApplication, QImage

from halo.ui.icons import draw_app_icon

ICO = Path(__file__).parent.parent / "ui" / "images" / "app.ico"
ICNS = Path(__file__).parents[3] / "Halo.app" / "Contents" / "Resources" / "Halo.icns"

ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
ICNS_SIZES = {
    b"icp4": 16,
    b"ic11": 32,
    b"icp5": 32,
    b"ic12": 64,
    b"ic07": 128,
    b"ic13": 256,
    b"ic08": 256,
    b"ic14": 512,
    b"ic09": 512,
    b"ic10": 1024,
}
"""The kinds of pictures in the file and their size in pixels. Most sizes are there twice: for
normal screens, and for screens with twice the resolution."""

_PNG = b"\x89PNG\r\n\x1a\n"


def contents() -> dict[Path, bytes]:
    """What belongs into the files."""
    return {ICO: _ico(), ICNS: _icns()}


def images(data: bytes) -> list[QImage]:
    """The pictures in one of the files."""
    return [QImage.fromData(_PNG + part) for part in data.split(_PNG)[1:]]


def _png(size: int, margin: bool) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    draw_app_icon(size, margin).save(buffer, "PNG")  # pyright: ignore[reportCallIssue, reportArgumentType]
    return bytes(data.data())


def _ico() -> bytes:
    pictures = [_png(size, margin=False) for size in ICO_SIZES]
    directory = struct.pack("<3H", 0, 1, len(pictures))
    position = len(directory) + 16 * len(pictures)
    for size, picture in zip(ICO_SIZES, pictures, strict=True):
        side = size % 256  # 0 stands for 256.
        directory += struct.pack("<4B2H2I", side, side, 0, 0, 1, 32, len(picture), position)
        position += len(picture)
    return directory + b"".join(pictures)


def _icns() -> bytes:
    body = b""
    for kind, size in ICNS_SIZES.items():
        picture = _png(size, margin=True)
        body += kind + struct.pack(">I", 8 + len(picture)) + picture
    return b"icns" + struct.pack(">I", 8 + len(body)) + body


def main() -> int:
    _app = QGuiApplication(sys.argv)
    for path, data in contents().items():
        path.write_bytes(data)
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
