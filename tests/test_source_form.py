import pytest
from PySide6.QtWidgets import QApplication

from halo.core.settings import SourceKind, VideoSource
from halo.ui.i18n import Translator
from halo.ui.source_form import SourceForm


@pytest.mark.parametrize(
    "source",
    [
        VideoSource(),
        VideoSource(SourceKind.DEVICE, "2"),
        VideoSource(SourceKind.RTSP, "rtsp://camera/1"),
        VideoSource(SourceKind.FILE, "a.mp4", repeat=False),
    ],
)
def test_form_shows_and_returns_the_source(qapp: QApplication, source: VideoSource) -> None:
    assert SourceForm(Translator("en"), source).source() == source


def test_address_is_kept_per_kind(qapp: QApplication) -> None:
    form = SourceForm(Translator("en"), VideoSource(SourceKind.RTSP, "rtsp://camera/1"))
    form.kind.setCurrentIndex(form.kind.findData(SourceKind.DEVICE))
    assert form.source() == VideoSource(SourceKind.DEVICE, "0")
    form.kind.setCurrentIndex(form.kind.findData(SourceKind.RTSP))
    assert form.source().address == "rtsp://camera/1"
