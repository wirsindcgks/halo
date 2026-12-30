"""The choice of the camera or a video file, in the settings."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from halo.core.settings import SourceKind, VideoSource
from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.widgets import Switch, WheelBlocker, note, setting, side_by_side

CONTROL_WIDTH = 340


class SourceForm(QWidget):
    changed = Signal()
    changing = Signal()
    """A number, which may still change further."""

    def __init__(self, translator: Translator, source: VideoSource) -> None:
        super().__init__()
        self._text = translator.text
        self.kind = QComboBox()
        for kind in SourceKind:
            self.kind.addItem(self._text(f"source.{kind}"), kind)
        self.device = QSpinBox()
        self.device.setRange(0, 99)
        self.device.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.rtsp = QLineEdit()
        self.rtsp.setPlaceholderText("rtsp://192.168.0.10:554/stream")
        self.file = QLineEdit()
        browse = QPushButton(icon("folder"), self._text("source.browse"))
        browse.clicked.connect(self._browse)
        self.repeat = Switch(self._text("source.repeat"))

        rows = QVBoxLayout(self)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(6)
        rows.addWidget(setting(self._text("source.kind"), self.kind, CONTROL_WIDTH))
        address = self._text("source.address")
        file = side_by_side(self.file, browse, stretch=0)
        self._rows: tuple[tuple[SourceKind, QFrame], ...] = (
            (SourceKind.DEVICE, setting(self._text("source.number"), self.device, 86)),
            (SourceKind.RTSP, setting(address, self.rtsp, CONTROL_WIDTH)),
            (SourceKind.FILE, setting(self._text("source.file"), file, CONTROL_WIDTH)),
            (SourceKind.FILE, setting(self._text("source.repeat"), self.repeat)),
        )
        for _, row in self._rows:
            rows.addWidget(row)
        self.incomplete_note = note(self._text("source.incomplete"))
        self.incomplete_note.setContentsMargins(4, 6, 4, 6)
        rows.addWidget(self.incomplete_note)
        self.kind.currentIndexChanged.connect(self._show_rows)
        self.show_source(source)
        for edit in (self.rtsp, self.file):
            edit.textChanged.connect(self._show_rows)
            edit.editingFinished.connect(self.changed)
        self.kind.currentIndexChanged.connect(self.changed)
        self.repeat.toggled.connect(self.changed)
        self.device.valueChanged.connect(self.changing)
        WheelBlocker(self)

    def show_source(self, source: VideoSource) -> None:
        self.blockSignals(True)
        self.kind.setCurrentIndex(self.kind.findData(source.kind))
        self.repeat.setChecked(source.repeat)
        if source.kind is SourceKind.DEVICE and source.address.isdecimal():
            self.device.setValue(int(source.address))
        elif source.kind is SourceKind.RTSP:
            self.rtsp.setText(source.address)
        elif source.kind is SourceKind.FILE:
            self.file.setText(source.address)
        self._show_rows()
        self.blockSignals(False)
        self.mark_saved()

    def mark_saved(self) -> None:
        self._start = self.source()

    @property
    def is_changed(self) -> bool:
        return self.source() != self._start

    @property
    def is_complete(self) -> bool:
        """Whether a camera can be opened with it, or none is wanted."""
        source = self.source()
        return source.kind is SourceKind.NONE or bool(source.address)

    def _show_rows(self) -> None:
        chosen = SourceKind(self.kind.currentData())
        for kind, row in self._rows:
            row.setVisible(kind is chosen)
        self.incomplete_note.setVisible(not self.is_complete)

    def source(self) -> VideoSource:
        kind = SourceKind(self.kind.currentData())
        address = {
            SourceKind.NONE: "",
            SourceKind.DEVICE: str(self.device.value()),
            SourceKind.RTSP: self.rtsp.text().strip(),
            SourceKind.FILE: self.file.text().strip(),
        }[kind]
        repeat = self.repeat.isChecked() if kind is SourceKind.FILE else True
        return VideoSource(kind, address, repeat)

    def _browse(self) -> None:
        name, _ = QFileDialog.getOpenFileName(self, self._text("source.title"), self.file.text())
        if name:
            self.file.setText(name)
            self.changed.emit()
