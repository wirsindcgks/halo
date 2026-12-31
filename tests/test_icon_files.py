"""The icon as a file, for the app on macOS and the shortcut on Windows."""

import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QFileInfo
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from halo.tools import icon_files, shortcut


def difference(one: QImage, other: QImage) -> float:
    """The mean difference of the colours, from 0 to 255. Systems draw the edges differently."""
    kind = QImage.Format.Format_RGBA8888_Premultiplied
    first, second = (bytes(i.convertToFormat(kind).constBits()) for i in (one, other))
    return sum(abs(a - b) for a, b in zip(first, second, strict=True)) / len(first)


@pytest.mark.parametrize("path", [icon_files.ICNS, icon_files.ICO], ids=lambda p: p.suffix)
def test_files_show_the_current_icon(qapp: QApplication, path: Path) -> None:
    current = icon_files.contents()[path]
    saved, drawn = icon_files.images(path.read_bytes()), icon_files.images(current)
    assert [i.width() for i in saved] == [i.width() for i in drawn]
    for one, other in zip(saved, drawn, strict=True):
        if one.width() <= 256:  # Larger ones take long to compare and show the same.
            assert difference(one, other) < 2, "run python -m halo.tools.icon_files"


def test_icon_for_windows_can_be_read(qapp: QApplication) -> None:
    assert QImage(str(icon_files.ICO)).width() > 0


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows has shortcuts")
def test_shortcut_leads_to_the_start_file_and_has_the_icon(tmp_path: Path) -> None:
    folder = tmp_path / "Bühne 1"
    folder.mkdir()
    target = folder / "Halo.bat"
    target.touch()
    link = folder / "Halo.lnk"
    for _ in range(2):  # The second one replaces the first one.
        shortcut.write(link, target, icon_files.ICO)
    assert Path(QFileInfo(str(link)).symLinkTarget()).samefile(target)
    assert str(icon_files.ICO).encode("utf-16-le") in link.read_bytes()
