"""The settings of the detection."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from halo.core.settings import Acceleration, AdvancedSettings, ModelSize
from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.widgets import note, set_property, setting, side_by_side, slider_box

CONTROL_WIDTH = 340
RESOLUTIONS = (320, 480, 640, 800, 960, 1280)


class AdvancedForm(QWidget):
    def __init__(self, translator: Translator, settings: AdvancedSettings) -> None:
        super().__init__()
        self._text = translator.text
        self._rows = QVBoxLayout(self)
        self._rows.setContentsMargins(0, 0, 0, 0)
        self._rows.setSpacing(6)

        self._model = QComboBox()
        for size in ModelSize:
            self._model.addItem(self._text(f"advanced.model_{size}"), size)
        self._add("model", self._model)
        self._resolution = QComboBox()
        for resolution in sorted({*RESOLUTIONS, settings.resolution}):
            self._resolution.addItem(f"{resolution} px", resolution)
        self._add("resolution", self._resolution)
        self._acceleration = QComboBox()
        for option in Acceleration:
            self._acceleration.addItem(self._text(f"advanced.acceleration_{option}"), option)
        self._add("acceleration", self._acceleration)
        self._smoothing = self._slider("smoothing", 0, 100, " %", 0)
        self._lead_time = self._slider("lead_time", 0, 1, " s", 2)
        self._loss_time = self._slider("loss_time", 0.1, 10, " s", 1)
        self._min_rate = self._slider("min_rate", 1, 60, "", 0)
        explanation = note(self._text("advanced.note"))
        explanation.setContentsMargins(4, 6, 4, 6)
        self._rows.addWidget(explanation)
        self.reset_button = QPushButton(icon("reset"), self._text("advanced.reset"))
        set_property(self.reset_button, "quiet", True)
        self.reset_button.clicked.connect(lambda: self._show(AdvancedSettings()))
        self._rows.addWidget(self.reset_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.show_settings(settings)

    def settings(self) -> AdvancedSettings:
        return AdvancedSettings(
            model=ModelSize(self._model.currentData()),
            resolution=int(self._resolution.currentData()),
            acceleration=Acceleration(self._acceleration.currentData()),
            smoothing=self._smoothing.value() / 100,
            lead_time=self._lead_time.value(),
            loss_time=self._loss_time.value(),
            min_rate=self._min_rate.value(),
        )

    @property
    def is_changed(self) -> bool:
        return self.settings() != self._start

    def show_settings(self, settings: AdvancedSettings) -> None:
        self._show(settings)
        self._start = self.settings()

    def _show(self, settings: AdvancedSettings) -> None:
        self._smoothing.setValue(settings.smoothing * 100)
        self._lead_time.setValue(settings.lead_time)
        self._loss_time.setValue(settings.loss_time)
        self._min_rate.setValue(settings.min_rate)
        self._model.setCurrentIndex(self._model.findData(settings.model))
        self._resolution.setCurrentIndex(self._resolution.findData(settings.resolution))
        self._acceleration.setCurrentIndex(self._acceleration.findData(settings.acceleration))

    def _slider(
        self, key: str, low: float, high: float, suffix: str, decimals: int
    ) -> QDoubleSpinBox:
        slider, box = slider_box(low, high, low, suffix, decimals)
        self._add(key, side_by_side(slider, box, stretch=0), self._text(f"advanced.{key}_detail"))
        return box

    def _add(self, key: str, control: QWidget, detail: str = "") -> None:
        self._rows.addWidget(setting(self._text(f"advanced.{key}"), control, CONTROL_WIDTH, detail))
