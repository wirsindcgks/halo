import pytest
from PySide6.QtWidgets import QApplication

from halo.core.settings import SourceKind, VideoSource
from halo.ui.i18n import Translator
from halo.ui.source_dialog import SourceDialog


@pytest.mark.parametrize(
    "source",
    [
        VideoSource(),
        VideoSource(SourceKind.DEVICE, "2"),
        VideoSource(SourceKind.RTSP, "rtsp://camera/1"),
        VideoSource(SourceKind.FILE, "a.mp4", repeat=False),
    ],
)
def test_dialog_shows_and_returns_the_source(qapp: QApplication, source: VideoSource) -> None:
    assert SourceDialog(Translator("en"), source).source() == source


def test_address_is_kept_per_kind(qapp: QApplication) -> None:
    dialog = SourceDialog(Translator("en"), VideoSource(SourceKind.RTSP, "rtsp://camera/1"))
    dialog.kind.setCurrentIndex(dialog.kind.findData(SourceKind.DEVICE))
    assert dialog.source() == VideoSource(SourceKind.DEVICE, "0")
    dialog.kind.setCurrentIndex(dialog.kind.findData(SourceKind.RTSP))
    assert dialog.source().address == "rtsp://camera/1"
