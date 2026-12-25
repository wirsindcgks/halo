"""Dialog for the settings that are not needed in everyday use."""

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QWidget,
)

from halo.core.settings import Acceleration, AdvancedSettings, ModelSize
from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.widgets import ok_cancel, slider_box

RESOLUTIONS = (320, 480, 640, 800, 960, 1280)


class AdvancedDialog(QDialog):
    def __init__(
        self, translator: Translator, settings: AdvancedSettings, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._text = translator.text
        self.setWindowTitle(self._text("advanced.title"))
        self.setMinimumWidth(560)
        self._form = QFormLayout(self)

        self._smoothing = self._slider("smoothing", 0, 100, " %", 0)
        self._loss_time = self._slider("loss_time", 0.1, 10, " s", 1)
        self._min_rate = self._slider("min_rate", 1, 60, "", 0)
        self._model = QComboBox()
        for size in ModelSize:
            self._model.addItem(self._text(f"advanced.model_{size}"), size)
        self._form.addRow(self._text("advanced.model"), self._model)
        self._resolution = QComboBox()
        for resolution in sorted({*RESOLUTIONS, settings.resolution}):
            self._resolution.addItem(f"{resolution} px", resolution)
        self._form.addRow(self._text("advanced.resolution"), self._resolution)
        self._acceleration = QComboBox()
        for option in Acceleration:
            self._acceleration.addItem(self._text(f"advanced.acceleration_{option}"), option)
        self._form.addRow(self._text("advanced.acceleration"), self._acceleration)
        note = QLabel(self._text("advanced.note"))
        note.setWordWrap(True)
        self._form.addRow(note)
        self.reset_button = QPushButton(icon("reset"), self._text("advanced.reset"))
        self.reset_button.setAutoDefault(False)
        self.reset_button.clicked.connect(lambda: self._show(AdvancedSettings()))
        self._form.addRow(self.reset_button)
        self._form.addRow(ok_cancel(self, translator))
        self._show(settings)

    def settings(self) -> AdvancedSettings:
        return AdvancedSettings(
            model=ModelSize(self._model.currentData()),
            resolution=int(self._resolution.currentData()),
            acceleration=Acceleration(self._acceleration.currentData()),
            smoothing=self._smoothing.value() / 100,
            loss_time=self._loss_time.value(),
            min_rate=self._min_rate.value(),
        )

    def _show(self, settings: AdvancedSettings) -> None:
        self._smoothing.setValue(settings.smoothing * 100)
        self._loss_time.setValue(settings.loss_time)
        self._min_rate.setValue(settings.min_rate)
        self._model.setCurrentIndex(self._model.findData(settings.model))
        self._resolution.setCurrentIndex(self._resolution.findData(settings.resolution))
        self._acceleration.setCurrentIndex(self._acceleration.findData(settings.acceleration))

    def _slider(
        self, key: str, low: float, high: float, suffix: str, decimals: int
    ) -> QDoubleSpinBox:
        slider, box = slider_box(low, high, low, suffix, decimals)
        row = QHBoxLayout()
        row.addWidget(slider, 1)
        row.addWidget(box)
        self._form.addRow(self._text(f"advanced.{key}"), row)
        return box
