"""The settings of the detection."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from halo.core.settings import Acceleration, AdvancedSettings, ModelSize
from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.widgets import WheelBlocker, note, setting, side_by_side, slider_box

CONTROL_WIDTH = 340
RESOLUTIONS = (320, 480, 640, 800, 960, 1280)


class AdvancedForm(QWidget):
    changed = Signal()
    changing = Signal()
    """A number, which may still change further."""

    def __init__(self, translator: Translator, settings: AdvancedSettings) -> None:
        super().__init__()
        self._text = translator.text
        self._rows = QVBoxLayout(self)
        self._rows.setContentsMargins(0, 0, 0, 0)
        self._rows.setSpacing(6)

        self.model = QComboBox()
        for size in ModelSize:
            self.model.addItem(self._text(f"advanced.model_{size}"), size)
        self._add("model", self.model)
        self.resolution = QComboBox()
        for resolution in sorted({*RESOLUTIONS, settings.resolution}):
            self.resolution.addItem(f"{resolution} px", resolution)
        self._add("resolution", self.resolution)
        self.acceleration = QComboBox()
        for option in Acceleration:
            self.acceleration.addItem(self._text(f"advanced.acceleration_{option}"), option)
        self._add("acceleration", self.acceleration)
        self.smoothing = self._slider("smoothing", 0, 100, " %", 0)
        self.lead_time = self._slider("lead_time", 0, 1, " s", 2)
        self.loss_time = self._slider("loss_time", 0.1, 10, " s", 1)
        self.min_rate = self._slider("min_rate", 1, 60, "", 0)
        explanation = note(self._text("advanced.note"))
        explanation.setContentsMargins(0, 6, 0, 6)
        self._rows.addWidget(explanation)
        self.reset_button = QPushButton(icon("reset"), self._text("advanced.reset"))
        self.reset_button.clicked.connect(self._reset)
        self._rows.addWidget(self.reset_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.show_settings(settings)
        for choice in (self.model, self.resolution, self.acceleration):
            choice.currentIndexChanged.connect(self.changed)
        for box in (self.smoothing, self.lead_time, self.loss_time, self.min_rate):
            box.valueChanged.connect(self.changing)
        WheelBlocker(self)

    def settings(self) -> AdvancedSettings:
        return AdvancedSettings(
            model=ModelSize(self.model.currentData()),
            resolution=int(self.resolution.currentData()),
            acceleration=Acceleration(self.acceleration.currentData()),
            smoothing=self.smoothing.value() / 100,
            lead_time=self.lead_time.value(),
            loss_time=self.loss_time.value(),
            min_rate=self.min_rate.value(),
        )

    @property
    def is_changed(self) -> bool:
        return self.settings() != self._start

    def show_settings(self, settings: AdvancedSettings) -> None:
        self._show(settings)
        self.mark_saved()

    def mark_saved(self) -> None:
        self._start = self.settings()

    def _reset(self) -> None:
        if self.settings() == AdvancedSettings():
            return
        if self.ask_to_reset():
            self._show(AdvancedSettings())
            self.changed.emit()

    def ask_to_reset(self) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(self._text("advanced.title"))
        box.setText(self._text("advanced.confirm_reset"))
        reset = box.addButton(
            self._text("advanced.reset_now"), QMessageBox.ButtonRole.DestructiveRole
        )
        cancel = box.addButton(self._text("dialog.cancel"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.exec()
        clicked = box.clickedButton()
        box.deleteLater()
        return clicked is reset

    def _show(self, settings: AdvancedSettings) -> None:
        self.blockSignals(True)  # Not one by one.
        self.smoothing.setValue(settings.smoothing * 100)
        self.lead_time.setValue(settings.lead_time)
        self.loss_time.setValue(settings.loss_time)
        self.min_rate.setValue(settings.min_rate)
        self.model.setCurrentIndex(self.model.findData(settings.model))
        self.resolution.setCurrentIndex(self.resolution.findData(settings.resolution))
        self.acceleration.setCurrentIndex(self.acceleration.findData(settings.acceleration))
        self.blockSignals(False)

    def _slider(
        self, key: str, low: float, high: float, suffix: str, decimals: int
    ) -> QDoubleSpinBox:
        slider, box = slider_box(low, high, low, suffix, decimals)
        self._add(key, side_by_side(slider, box, stretch=0), self._text(f"advanced.{key}_detail"))
        return box

    def _add(self, key: str, control: QWidget, detail: str = "") -> None:
        self._rows.addWidget(setting(self._text(f"advanced.{key}"), control, CONTROL_WIDTH, detail))
