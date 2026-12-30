"""The setting of the recording, on the page of the camera."""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from halo.recording.settings import MIN_FREE_RANGE
from halo.ui.advanced_form import CONTROL_WIDTH
from halo.ui.i18n import Translator
from halo.ui.widgets import WheelBlocker, heading, setting, side_by_side, slider_box


class RecordingForm(QWidget):
    changed = Signal(float)
    """The free space in GB."""

    def __init__(self, translator: Translator, min_free_gb: float, folder: Path) -> None:
        super().__init__()
        text = translator.text
        slider, self.min_free = slider_box(*MIN_FREE_RANGE, min_free_gb, " GB", 0)
        self.min_free.valueChanged.connect(self.changed)
        rows = QVBoxLayout(self)
        rows.setContentsMargins(0, 14, 0, 0)
        rows.setSpacing(6)
        rows.addWidget(heading(text("record.title")))
        control = side_by_side(slider, self.min_free, stretch=0)
        detail = text("record.min_free_detail", folder=folder)
        rows.addWidget(setting(text("record.min_free"), control, CONTROL_WIDTH, detail))
        WheelBlocker(self)
