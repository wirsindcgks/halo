"""The bar below the picture, with the controls of the selected moving head."""

from dataclasses import dataclass
from enum import Enum, auto
from functools import partial

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
)

from halo.ui.head_card import BUTTON_HEIGHT, HeadState, ShortLabel, show_state
from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.theme import BORDER, DARK_TEXT, DISABLED, MUTED, TEXT

SHORTCUTS = 9


class Mode(Enum):
    """What a click in the picture chooses."""

    AUTOMATIC = auto()
    """A person who is clicked, otherwise the position."""
    POSITION = auto()


@dataclass(frozen=True)
class Shown:
    """The selected moving head."""

    name: str
    colour: str
    number: int
    state: HeadState
    engaged: bool
    usable: bool
    mode: Mode
    brightness: float
    """From 0 to 1."""


class HeadBar(QFrame):
    """Nothing in it moves or disappears: what cannot be used is disabled."""

    control_clicked = Signal()
    """Take or release control."""
    mode_clicked = Signal(Mode)
    brightness_changed = Signal(float)
    settings_clicked = Signal()

    def __init__(self, translator: Translator) -> None:
        super().__init__()
        self._text = translator.text
        self._colour: str | None = None
        self.setObjectName("bar")
        self.name_label = ShortLabel()
        self.name_label.setObjectName("name")
        self.state_label = ShortLabel()
        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addStretch()
        texts.addWidget(self.name_label)
        texts.addWidget(self.state_label)
        texts.addStretch()

        self.automatic_button = QPushButton(icon("person"), self._text("bar.automatic"))
        self.automatic_button.setToolTip(self._text("bar.automatic_tip"))
        self.position_button = QPushButton(icon("position"), self._text("bar.position"))
        self.position_button.setToolTip(self._text("bar.position_tip"))
        self._modes = QButtonGroup(self)
        modes = QHBoxLayout()
        modes.setSpacing(0)
        for button, mode in (
            (self.automatic_button, Mode.AUTOMATIC),
            (self.position_button, Mode.POSITION),
        ):
            button.setCheckable(True)
            button.clicked.connect(partial(self.mode_clicked.emit, mode))
            self._modes.addButton(button)
            modes.addWidget(button)

        self.brightness = QSlider(Qt.Orientation.Horizontal)
        self.brightness.setRange(0, 100)
        self.brightness.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.brightness.setFixedHeight(BUTTON_HEIGHT)
        self.brightness.setMinimumWidth(90)
        self.brightness.setToolTip(self._text("wash.note"))
        self.brightness.setAccessibleName(self._text("wash.max_brightness"))
        self.brightness.valueChanged.connect(self._change_brightness)
        self.percent_label = QLabel()
        self.percent_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.settings_button = QPushButton(icon("settings"), "")
        self.settings_button.setToolTip(self._text("card.settings"))
        self.settings_button.setAccessibleName(self._text("card.settings"))
        self.settings_button.clicked.connect(self.settings_clicked)
        self.control_button = QPushButton()
        self.control_button.clicked.connect(self.control_clicked)

        for button in self._buttons:
            button.setFixedHeight(BUTTON_HEIGHT)
            button.setIconSize(QSize(20, 20))
        self.settings_button.setFixedWidth(BUTTON_HEIGHT)
        # Wide enough for both texts, so that the other controls stay at their places.
        widths: list[int] = []
        for engaged in (False, True):
            self._show_control(engaged, SHORTCUTS)
            widths.append(self.control_button.sizeHint().width())
        self.control_button.setFixedWidth(max(widths) + 12)

        grid = QGridLayout(self)
        grid.setContentsMargins(12, 8, 12, 8)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(2)
        grid.addLayout(texts, 0, 0, 2, 1)
        grid.addWidget(QLabel(self._text("bar.click")), 0, 1)
        grid.addLayout(modes, 1, 1)
        heading = QHBoxLayout()
        heading.addWidget(ShortLabel(self._text("wash.max_brightness")), 1)
        heading.addWidget(self.percent_label)
        grid.addLayout(heading, 0, 2)
        grid.addWidget(self.brightness, 1, 2)
        grid.addWidget(self.settings_button, 1, 3)
        grid.addWidget(self.control_button, 1, 4)
        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(2, 3)
        grid.setColumnMinimumWidth(0, 100)
        # The height with all texts, so that the picture above never changes its size.
        example = HeadState(self._text("card.released"))
        self.show_head(Shown("W1", BORDER, 1, example, False, True, Mode.AUTOMATIC, 1.0))
        for label in self.findChildren(QLabel):
            label.ensurePolished()
        self.setFixedHeight(self.sizeHint().height())
        self.show_head(None)

    @property
    def _buttons(self) -> tuple[QPushButton, ...]:
        return (
            *(self.automatic_button, self.position_button),
            *(self.settings_button, self.control_button),
        )

    def show_head(self, head: Shown | None) -> None:
        colour = BORDER if head is None else head.colour
        if colour != self._colour:
            self._colour = colour
            self.setStyleSheet(_style(colour))
        name = "" if head is None else head.name
        if self.name_label.text() != name:
            self.name_label.setText(name)
            self.name_label.setToolTip(name)
        show_state(self.state_label, HeadState("") if head is None else head.state)
        for button in (self.automatic_button, self.position_button):
            button.setEnabled(head is not None and head.engaged)
        mode = Mode.AUTOMATIC if head is None else head.mode
        (self.automatic_button if mode is Mode.AUTOMATIC else self.position_button).setChecked(True)
        percent = 0 if head is None else round(head.brightness * 100)
        if self.brightness.value() != percent:
            self.brightness.blockSignals(True)
            self.brightness.setValue(percent)
            self.brightness.blockSignals(False)
        self.percent_label.setText("" if head is None else f"{percent} %")
        self.brightness.setEnabled(head is not None)
        self.settings_button.setEnabled(head is not None)
        engaged = head is not None and head.engaged
        self._show_control(engaged, 0 if head is None else head.number)
        self.control_button.setEnabled(engaged or (head is not None and head.usable))

    def _show_control(self, engaged: bool, number: int) -> None:
        text = self._text("card.release" if engaged else "card.engage")
        if 1 <= number <= SHORTCUTS:
            text += f"  [{number}]"
        if self.control_button.text() != text:
            self.control_button.setText(text)
            self.control_button.setIcon(icon("back" if engaged else "engage"))

    def _change_brightness(self, percent: int) -> None:
        self.brightness_changed.emit(percent / 100)


def _style(colour: str) -> str:
    return f"""
#bar {{ border: none; border-left: 5px solid {colour}; }}
#bar QLabel {{ color: {MUTED}; }}
#bar QPushButton {{ font-size: 14px; padding: 4px 8px; }}
#bar QPushButton:checked {{ background: {colour}; border-color: {colour}; color: {DARK_TEXT}; }}
#bar QPushButton:checked:disabled {{
    background: {BORDER}; border-color: {BORDER}; color: {DISABLED};
}}
#bar QSlider::sub-page:enabled, #bar QSlider::handle:enabled {{ background: {colour}; }}
#bar #name {{ font-size: 17px; font-weight: bold; color: {TEXT}; }}
"""
