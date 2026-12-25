"""The settings menu of one wash. Changes apply at once and are stored only on request."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QWidget,
)

from halo.core.settings import WashSettings
from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.widgets import slider_box

TOUCH_HEIGHT = 44
MAX_WAIT = 15.0
MAX_FADE = 20.0


class WashDialog(QDialog):
    changed = Signal(object)
    save_clicked = Signal()

    def __init__(
        self,
        translator: Translator,
        name: str,
        settings: WashSettings,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._text = translator.text
        self.setWindowTitle(self._text("wash.title", name=name))
        self.setMinimumWidth(520)
        self._grid = QGridLayout(self)
        percent = settings.max_brightness * 100
        # Larger values from the file stay possible.
        wait_limit = max(MAX_WAIT, settings.wait_time)
        self.wait_time = self._row("wait_time", settings.wait_time, wait_limit, " s", 1)
        self.max_brightness = self._row("max_brightness", percent, 100, " %", 0)
        fade_limit = max(MAX_FADE, settings.fade_in, settings.fade_out)
        self.fade_in = self._row("fade_in", settings.fade_in, fade_limit, " s", 1)
        self.fade_out = self._row("fade_out", settings.fade_out, fade_limit, " s", 1)

        self.move_dark = QPushButton(icon("light_off"), self._text("wash.move_dark"))
        self.move_lit = QPushButton(icon("light_on"), self._text("wash.move_lit"))
        group = QButtonGroup(self)
        moves = QHBoxLayout()
        for button in (self.move_dark, self.move_lit):
            button.setCheckable(True)
            group.addButton(button)
            moves.addWidget(button)
        (self.move_lit if settings.move_lit else self.move_dark).setChecked(True)
        group.buttonToggled.connect(self._report)
        row = self._grid.rowCount()
        self._grid.addWidget(QLabel(self._text("wash.move")), row, 0)
        self._grid.addLayout(moves, row, 1, 1, 2)

        note = QLabel(self._text("wash.note"))
        note.setWordWrap(True)
        self._grid.addWidget(note, row + 1, 0, 1, 3)
        self.save_button = QPushButton(icon("save"), self._text("wash.save"))
        self.save_button.clicked.connect(self.save_clicked)
        close = QPushButton(icon("check"), self._text("dialog.close"))
        close.clicked.connect(self.close)
        buttons = QHBoxLayout()
        buttons.addWidget(self.save_button)
        buttons.addWidget(close)
        self._grid.addLayout(buttons, row + 2, 0, 1, 3)
        for button in self.findChildren(QPushButton):
            button.setMinimumHeight(TOUCH_HEIGHT)
            button.setAutoDefault(False)

    def _row(
        self, key: str, value: float, high: float, suffix: str, decimals: int
    ) -> QDoubleSpinBox:
        slider, box = slider_box(0, high, value, suffix, decimals)
        slider.setMinimumHeight(TOUCH_HEIGHT)
        box.setMinimumHeight(TOUCH_HEIGHT)
        box.valueChanged.connect(self._report)
        row = self._grid.rowCount()
        self._grid.addWidget(QLabel(self._text(f"wash.{key}")), row, 0)
        self._grid.addWidget(slider, row, 1)
        self._grid.addWidget(box, row, 2)
        return box

    def _report(self) -> None:
        self.changed.emit(
            WashSettings(
                wait_time=self.wait_time.value(),
                max_brightness=self.max_brightness.value() / 100,
                fade_in=self.fade_in.value(),
                fade_out=self.fade_out.value(),
                move_lit=self.move_lit.isChecked(),
            )
        )
