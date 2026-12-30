"""The bar below the picture, with the controls of the selected moving heads."""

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
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from halo.ui.head_card import BUTTON_HEIGHT, HeadState, ShortLabel, colour_bar, show_state
from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.theme import BORDER, DARK_TEXT, DISABLED, MUTED, PANEL, PANEL_RADIUS, TEXT
from halo.ui.widgets import heading, segment

SHORTCUTS = 9


class Mode(Enum):
    """What a click in the picture chooses."""

    AUTOMATIC = auto()
    """A person who is clicked, otherwise the position."""
    POSITION = auto()


@dataclass(frozen=True)
class Shown:
    """The selected moving head, or several together."""

    name: str
    colour: str
    number: int
    """Its number key, or 0 for several."""
    state: HeadState
    engaged: bool
    usable: bool
    mode: Mode
    brightness: float
    """From 0 to 1."""
    settings_open: bool = False
    several: bool = False
    brightness_range: tuple[float, float] | None = None
    """The lowest and the highest one of several."""
    external_dimmer: bool = False
    """The lighting software controls the dimmer, so the brightness and the settings of the fades
    have no effect."""


class HintBar(QFrame):
    """In the place of the bar while no moving head is selected or the cards are arranged."""

    def __init__(self, button: QPushButton) -> None:
        super().__init__()
        self.setProperty("panel", True)
        self._title = heading("")
        self._detail = QLabel()
        self._detail.setProperty("note", True)
        self._detail.setWordWrap(True)
        self._texts = texts = QVBoxLayout()
        texts.setSpacing(4)
        texts.addStretch()
        texts.addWidget(self._title)
        texts.addWidget(self._detail)
        texts.addStretch()
        self._row = layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 8, 16, 8)
        layout.setSpacing(16)
        layout.addLayout(texts, 1)
        layout.addWidget(button)

    def show_texts(self, title: str, detail: str) -> None:
        if detail == self._detail.text():
            return
        self._title.setText(title)
        self._detail.setText(detail)
        for layout in (self._texts, self._row):
            layout.invalidate()  # While this is hidden, Qt keeps the height of the old text.


class HeadBar(QFrame):
    """Nothing in it moves or disappears during the operation: what cannot be used is disabled.
    Only the width of the window decides how many rows it has."""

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
        for button, mode in (
            (self.automatic_button, Mode.AUTOMATIC),
            (self.position_button, Mode.POSITION),
        ):
            button.setCheckable(True)
            button.clicked.connect(partial(self.mode_clicked.emit, mode))
            self._modes.addButton(button)

        modes = segment((self.automatic_button, self.position_button))
        modes.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

        self.brightness = QSlider(Qt.Orientation.Horizontal)
        self.brightness.setRange(0, 100)
        self.brightness.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.brightness.setFixedHeight(BUTTON_HEIGHT)
        self.brightness.setMinimumWidth(90)
        self.brightness.setToolTip(self._text("wash.note"))
        self.brightness.setAccessibleName(self._text("wash.max_brightness"))
        self.brightness.valueChanged.connect(self._change_brightness)
        # Several can have different values. A click then sets the one shown, also without a change.
        self.brightness.sliderReleased.connect(
            lambda: self._change_brightness(self.brightness.value())
        )
        self.percent_label = QLabel()
        self.percent_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.settings_button = QPushButton(icon("settings"), "")
        self.settings_button.setToolTip(self._text("card.settings"))
        self.settings_button.setAccessibleName(self._text("card.settings"))
        self.settings_button.setCheckable(True)
        self.settings_button.clicked.connect(self.settings_clicked)
        self.control_button = QPushButton()
        self.control_button.clicked.connect(self.control_clicked)

        for button in self._buttons:
            button.setFixedHeight(BUTTON_HEIGHT)
            button.setIconSize(QSize(20, 20))
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.settings_button.setFixedWidth(BUTTON_HEIGHT)
        # Wide enough for both texts, so that the other controls stay at their places.
        widths: list[int] = []
        for engaged in (False, True):
            self._show_control(engaged, SHORTCUTS)
            widths.append(self.control_button.sizeHint().width())
        self.control_button.setFixedWidth(max(widths) + 12)

        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(16, 10, 16, 12)
        self._grid.setHorizontalSpacing(16)
        self._grid.setVerticalSpacing(2)
        self._mark = colour_bar(BORDER, 40)
        self._who = QWidget()
        who = QHBoxLayout(self._who)
        who.setContentsMargins(0, 0, 0, 0)
        who.setSpacing(12)
        who.addWidget(self._mark)
        who.addLayout(texts, 1)
        self._click_label = QLabel(self._text("bar.click"))
        self._modes_frame = modes
        self._above = QWidget()
        above = QHBoxLayout(self._above)
        above.setContentsMargins(0, 0, 0, 0)
        self.brightness_label = ShortLabel(self._text("wash.max_brightness"))
        above.addWidget(self.brightness_label, 1)
        above.addWidget(self.percent_label)
        self.hint = ShortLabel()
        self.hint.setObjectName("hint")
        self.set_rows(1)
        # The height with all texts, so that the picture above never changes its size.
        example = HeadState(self._text("card.released"))
        self.show_head(Shown("W1", BORDER, 1, example, False, True, Mode.AUTOMATIC, 1.0))
        for label in self.findChildren(QLabel):
            label.ensurePolished()
        self._fix_height()
        self.show_head(None)

    def set_rows(self, rows: int) -> None:
        """How many rows the controls take: 1 in a wide window, up to 3 in a narrow one."""
        grid = self._grid
        while grid.takeAt(0) is not None:
            pass
        for index in range(5):
            grid.setColumnStretch(index, 0)
            grid.setColumnMinimumWidth(index, 0)
            grid.setRowMinimumHeight(index, 0)
        # Row, column, height and width of each part.
        parts = (self._who, self._click_label, self._modes_frame, self._above, self.brightness)
        parts += (self.settings_button, self.control_button, self.hint)
        if rows == 1:
            places = ((0, 0, 2, 1), (0, 1, 1, 1), (1, 1, 1, 1), (0, 2, 1, 1), (1, 2, 1, 1))
            places += ((1, 3, 1, 1), (1, 4, 1, 1), (2, 0, 1, 5))
            stretches = {0: 2, 2: 3}
            grid.setColumnMinimumWidth(0, 100)
        elif rows == 2:
            places = ((0, 0, 1, 2), None, (1, 0, 2, 1), (1, 1, 1, 3), (2, 1, 1, 3))
            places += ((0, 2, 1, 1), (0, 3, 1, 1), (3, 0, 1, 4))
            stretches = {0: 3, 1: 2}
        else:
            places = ((0, 0, 1, 1), None, (1, 0, 1, 3), (2, 0, 1, 3), (3, 0, 1, 3))
            places += ((0, 1, 1, 1), (0, 2, 1, 1), None)  # The hint would be cut off.
            stretches = {0: 1}
        for part, place in zip(parts, places, strict=True):
            part.setVisible(place is not None)
            if place is not None:
                grid.addWidget(part, *place)
        for column, stretch in stretches.items():
            grid.setColumnStretch(column, stretch)
        if rows < 3:
            grid.setRowMinimumHeight(rows + 1, 24)
        grid.setVerticalSpacing(2 if rows == 1 else 8)
        self._fix_height()

    def _fix_height(self) -> None:
        self._grid.invalidate()
        self.setFixedHeight(self._grid.sizeHint().height())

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
            self._mark.setStyleSheet(f"background: {colour}; border: none")
        name = "" if head is None else head.name
        if self.name_label.text() != name:
            self.name_label.setText(name)
            self.name_label.setToolTip(name)
        show_state(self.state_label, HeadState("") if head is None else head.state)
        for button in (self.automatic_button, self.position_button):
            button.setEnabled(head is not None and head.usable)
        mode = Mode.AUTOMATIC if head is None else head.mode
        (self.automatic_button if mode is Mode.AUTOMATIC else self.position_button).setChecked(True)
        external = head is not None and head.external_dimmer
        self._show_dimmer(external)
        has_dimmer = head is not None and not external
        percent = round(head.brightness * 100) if head is not None and has_dimmer else 0
        if self.brightness.value() != percent:
            self.brightness.blockSignals(True)
            self.brightness.setValue(percent)
            self.brightness.blockSignals(False)
        self.percent_label.setText(_percent(head) if head is not None and has_dimmer else "")
        self.brightness.setEnabled(has_dimmer)
        self.settings_button.setEnabled(has_dimmer and head is not None and not head.several)
        self.settings_button.setChecked(head is not None and head.settings_open)
        engaged = head is not None and head.engaged
        self._show_control(engaged, 0 if head is None else head.number)
        self.control_button.setEnabled(engaged or (head is not None and head.usable))

    def show_hint(self, text: str) -> None:
        """What to do next with the moving head."""
        if self.hint.text() != text:
            self.hint.setText(text)
            self.hint.setToolTip(text)

    def _show_dimmer(self, external: bool) -> None:
        text = self._text("bar.external_dimmer" if external else "wash.max_brightness")
        if self.brightness_label.text() == text:
            return
        self.brightness_label.setText(text)
        tip = self._text("bar.external_dimmer_tip") if external else ""
        self.brightness_label.setToolTip(tip)
        self.brightness.setToolTip(tip or self._text("wash.note"))
        self.settings_button.setToolTip(tip or self._text("card.settings"))

    def _show_control(self, engaged: bool, number: int) -> None:
        text = self._text("card.release" if engaged else "card.engage")
        if 1 <= number <= SHORTCUTS:
            text += f"  [{number}]"
        if self.control_button.text() != text:
            self.control_button.setText(text)
            self.control_button.setIcon(icon("back" if engaged else "engage"))

    def _change_brightness(self, percent: int) -> None:
        self.brightness_changed.emit(percent / 100)


def _percent(head: Shown) -> str:
    low, high = head.brightness_range or (head.brightness, head.brightness)
    percents = dict.fromkeys((round(low * 100), round(high * 100)))
    return "–".join(str(percent) for percent in percents) + " %"


def _style(colour: str) -> str:
    return f"""
#bar {{
    background: {PANEL}; border: 1px solid {BORDER}; border-radius: {PANEL_RADIUS}px;
}}
#bar QLabel {{ color: {MUTED}; }}
#bar QPushButton {{ font-size: 14px; padding: 4px 8px; }}
#bar QPushButton:checked {{ background: {colour}; border-color: {colour}; color: {DARK_TEXT}; }}
#bar QPushButton:checked:disabled {{
    background: {BORDER}; border-color: {BORDER}; color: {DISABLED};
}}
#bar QSlider::sub-page:enabled {{ background: {colour}; }}
#bar #name {{ font-size: 17px; font-weight: bold; color: {TEXT}; }}
"""
