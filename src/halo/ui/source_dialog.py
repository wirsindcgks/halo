"""Dialog to choose the camera or a video file."""

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from halo.core.settings import SourceKind, VideoSource
from halo.ui.i18n import Translator


class SourceDialog(QDialog):
    def __init__(
        self, translator: Translator, source: VideoSource, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._text = translator.text
        self.setWindowTitle(self._text("source.title"))
        self.setMinimumWidth(480)

        self.kind = QComboBox()
        for kind in SourceKind:
            self.kind.addItem(self._text(f"source.{kind}"), kind)
        self.device = QSpinBox()
        self.device.setRange(0, 99)
        self.rtsp = QLineEdit()
        self.rtsp.setPlaceholderText("rtsp://192.168.0.10:554/stream")
        self.file = QLineEdit()
        self.repeat = QCheckBox(self._text("source.repeat"))
        self.repeat.setChecked(source.repeat)
        if source.kind is SourceKind.DEVICE and source.address.isdecimal():
            self.device.setValue(int(source.address))
        elif source.kind is SourceKind.RTSP:
            self.rtsp.setText(source.address)
        elif source.kind is SourceKind.FILE:
            self.file.setText(source.address)

        browse = QPushButton(self._text("source.browse"))
        browse.clicked.connect(self._browse)
        file_row = QHBoxLayout()
        file_row.addWidget(self.file)
        file_row.addWidget(browse)
        file_page = QWidget()
        file_layout = QVBoxLayout(file_page)
        file_layout.setContentsMargins(0, 0, 0, 0)
        file_layout.addLayout(file_row)
        file_layout.addWidget(self.repeat)

        # The pages are in the order of `SourceKind`.
        pages = QStackedWidget()
        for page in (QWidget(), self.device, self.rtsp, file_page):
            pages.addWidget(page)
        self.kind.currentIndexChanged.connect(pages.setCurrentIndex)
        self.kind.setCurrentIndex(self.kind.findData(source.kind))

        buttons = QDialogButtonBox()
        accept = buttons.addButton(self._text("dialog.ok"), QDialogButtonBox.ButtonRole.AcceptRole)
        accept.setDefault(True)
        buttons.addButton(self._text("dialog.cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        form = QFormLayout(self)
        form.addRow(self._text("source.kind"), self.kind)
        form.addRow(self._text("source.address"), pages)
        form.addRow(buttons)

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
