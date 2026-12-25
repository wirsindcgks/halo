"""The card of one moving head: what it does, and the buttons to change that."""

from enum import Enum, auto

from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtGui import QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from halo.core.engine import HeadStatus
from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.theme import DARK_TEXT, LIGHT_ON, MUTED, TEXT, WARNING

BUTTON_HEIGHT = 44
"""Large enough for a finger."""
SMALL_WIDTH = 220
WIDTH = 256
"""Of the selected card."""
SHORTCUTS = 9
LONGEST_PROGRAM = 12
"""Longer names of the lighting program do not fit on the card."""


class Mode(Enum):
    POSITION = auto()
    PERSON = auto()


class ShortLabel(QLabel):
    """Ends a text that is too long with dots, and never makes the card wider."""

    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())

    def sizeHint(self) -> QSize:
        return self.minimumSizeHint()

    def paintEvent(self, event: QPaintEvent) -> None:
        text = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width())
        painter = QPainter(self)
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignVCenter, text)


class HeadCard(QFrame):
    """`show_status` decides what the card looks like."""

    select_clicked = Signal()
    engage_clicked = Signal()
    """Engage or release."""
    light_clicked = Signal()
    mode_clicked = Signal(Mode)
    settings_clicked = Signal()
    dragged = Signal(QPoint)
    """The new place of the top left corner, while the cards are arranged."""
    dropped = Signal()

    def __init__(
        self, translator: Translator, name: str, program: str, number: int, colour: str
    ) -> None:
        super().__init__()
        self._text = translator.text
        self._name = name
        self._arranging = False
        self._grabbed: QPoint | None = None
        self._icons: dict[QPushButton, str] = {}
        is_short = 0 < len(program) <= LONGEST_PROGRAM
        self._released_text = (
            self._text("card.released", program=program)
            if is_short
            else self._text("card.released_other")
        )
        key = f"  [{number}]" if number <= SHORTCUTS else ""
        self.setObjectName("card")
        self.setStyleSheet(_style(colour))
        # A click beside the buttons must not choose a target in the picture behind the card.
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)

        self.select_button = QPushButton()
        self.select_button.setObjectName("select")
        self._state_icon = QLabel()
        name_label = ShortLabel(name)
        name_label.setObjectName("name")
        self.state_label = ShortLabel()
        """What the moving head does."""
        texts = QVBoxLayout()
        texts.setSpacing(0)
        texts.addWidget(name_label)
        texts.addWidget(self.state_label)
        inside = QHBoxLayout(self.select_button)
        inside.setContentsMargins(4, 0, 0, 0)
        inside.addWidget(self._state_icon)
        inside.addLayout(texts, 1)
        for label in (self._state_icon, name_label, self.state_label):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self.quick_button = QPushButton()
        """On a small card: the light, or engage."""
        self.settings_button = self._button("settings", "")
        self.settings_button.setToolTip(self._text("card.settings"))
        self.settings_button.setAccessibleName(self._text("card.settings"))
        self.position_button = self._button("position", self._text("card.position"))
        self.person_button = self._button("person", self._text("card.person"))
        for button in (self.position_button, self.person_button):
            button.setCheckable(True)
        self.light_button = self._button("light_off", "")
        back = self._text("card.release", program=program)
        self.release_button = self._button(
            "back", (back if is_short else self._text("card.release_other")) + key
        )
        self.engage_button = self._button("engage", self._text("card.engage") + key)

        self.select_button.clicked.connect(self.select_clicked)
        self.quick_button.clicked.connect(self._quick)
        self.settings_button.clicked.connect(self.settings_clicked)
        self.position_button.clicked.connect(lambda: self.mode_clicked.emit(Mode.POSITION))
        self.person_button.clicked.connect(lambda: self.mode_clicked.emit(Mode.PERSON))
        self.light_button.clicked.connect(self.light_clicked)
        self.release_button.clicked.connect(self.engage_clicked)
        self.engage_button.clicked.connect(self.engage_clicked)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.settings_clicked)

        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(self.select_button, 1)
        top.addWidget(self.quick_button)
        top.addWidget(self.settings_button)
        self._details = QWidget()
        grid = QGridLayout(self._details)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(6)
        grid.addWidget(self.position_button, 0, 0)
        grid.addWidget(self.person_button, 0, 1)
        for row, button in enumerate(
            (self.light_button, self.release_button, self.engage_button), start=1
        ):
            grid.addWidget(button, row, 0, 1, 2)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)
        layout.addLayout(top)
        layout.addWidget(self._details)
        for button in self.findChildren(QPushButton):
            button.setFixedHeight(BUTTON_HEIGHT)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setIconSize(QSize(20, 20))
        for button in (self.quick_button, self.settings_button):
            button.setFixedWidth(BUTTON_HEIGHT)

    @property
    def lamp(self) -> QPoint:
        """Where the cone of light starts. The same for a small and a large card."""
        return self.pos() + QPoint(SMALL_WIDTH // 2, BUTTON_HEIGHT // 2 + 6)

    @property
    def is_dragged(self) -> bool:
        return self._grabbed is not None

    def set_arranging(self, on: bool) -> None:
        """While the cards are arranged, the whole card is a handle and no button works."""
        self._arranging = on
        self._grabbed = None
        for child in (self.select_button, self.quick_button, self.settings_button, self._details):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, on)
        self.setCursor(Qt.CursorShape.SizeAllCursor if on else Qt.CursorShape.ArrowCursor)
        self._set_property("arranging", on)

    def show_status(
        self, status: HeadStatus, problem: str, selected: bool, mode: Mode | None
    ) -> None:
        """`problem` is a text that says why the moving head cannot be used, or empty."""
        shape, text = self._state(status, problem, mode)
        is_warning = bool(problem) or shape == "warning"
        if text != self.state_label.text():
            self.state_label.setText(text)
            self.select_button.setToolTip(f"{self._name}: {text}")
            self.select_button.setAccessibleName(f"{self._name}: {text}")
            self.state_label.setStyleSheet(f"color: {WARNING if is_warning else MUTED}")
            colour = WARNING if is_warning else TEXT
            self._state_icon.setPixmap(icon(shape, colour).pixmap(20, 20))
        self._set_property("selected", selected)
        self.setFixedWidth(WIDTH if selected else SMALL_WIDTH)

        light = status.active and status.light
        light_text = self._text("card.light_off" if light or not status.active else "card.light_on")
        self.light_button.setText(light_text)
        self._set_icon(self.light_button, "light_off" if light or not status.active else "light_on")
        self.light_button.setEnabled(status.active)
        self._quick_engages = not status.engaged
        quick_text = self._text("card.engage") if self._quick_engages else light_text
        self.quick_button.setToolTip(quick_text)
        self.quick_button.setAccessibleName(quick_text)
        if self._quick_engages:
            self._set_icon(self.quick_button, "engage")
            self.quick_button.setEnabled(not problem)
        else:
            # Shows the state and not what a click does, so that lit washes can be seen at once.
            self._set_icon(self.quick_button, "light_on" if light else "light_off", light)
            self.quick_button.setEnabled(status.active)

        self.quick_button.setHidden(selected)
        self.settings_button.setVisible(selected)
        self._details.setVisible(selected)
        self.engage_button.setHidden(status.engaged)
        self.engage_button.setEnabled(not problem)
        for button in (
            *(self.position_button, self.person_button),
            *(self.light_button, self.release_button),
        ):
            button.setVisible(status.engaged)
        self.position_button.setChecked(mode is Mode.POSITION)
        self.person_button.setChecked(mode is Mode.PERSON)

    def _state(self, status: HeadStatus, problem: str, mode: Mode | None) -> tuple[str, str]:
        """The icon and the text for what the moving head does."""
        if problem:
            return "warning", problem
        if not status.engaged:
            if status.released:
                return "released", self._released_text
            return "back", self._text("card.releasing")
        if not status.active:
            if mode is not None:
                key = "position" if mode is Mode.POSITION else "person"
                return key, self._text(f"card.click_{key}")
            if status.lost:
                return "warning", self._text("card.lost")
            return "position", self._text("card.choose")
        shape = "position" if status.person is None else "person"
        if not status.light:
            return shape, self._text(f"card.{shape}_dark")
        if status.moving:
            return "moving", self._text("card.moving")
        return shape, self._text(f"card.{shape}_lit")

    def _quick(self) -> None:
        (self.engage_clicked if self._quick_engages else self.light_clicked).emit()

    def _button(self, shape: str, text: str) -> QPushButton:
        button = QPushButton(text)
        self._set_icon(button, shape)
        return button

    def _set_icon(self, button: QPushButton, shape: str, is_lit: bool = False) -> None:
        key = f"{shape} {is_lit}"
        if self._icons.get(button) != key:
            self._icons[button] = key
            button.setIcon(icon(shape, LIGHT_ON) if is_lit else icon(shape))

    def _set_property(self, name: str, value: bool) -> None:
        if self.property(name) != value:
            self.setProperty(name, value)
            self.style().unpolish(self)
            self.style().polish(self)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._arranging and event.button() == Qt.MouseButton.LeftButton:
            self._grabbed = event.position().toPoint()
            self.raise_()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._grabbed is not None:
            self.dragged.emit(self.mapToParent(event.position().toPoint()) - self._grabbed)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._grabbed is not None:
            self._grabbed = None
            self.dropped.emit()


def _style(colour: str) -> str:
    return f"""
#card {{
    background: rgba(21, 23, 28, 232); border: 1px solid #4a505d; border-left: 5px solid {colour};
    border-radius: 8px;
}}
#card[selected="true"] {{ border-color: {colour}; }}
#card[arranging="true"] {{ border: 2px dashed white; border-left: 5px solid {colour}; }}
#card QPushButton {{ font-size: 14px; padding: 4px 6px; }}
#card QPushButton:checked {{ background: {colour}; border-color: {colour}; color: {DARK_TEXT}; }}
#card #select {{ background: transparent; border: 1px solid transparent; }}
#card #select:focus {{ border-color: {MUTED}; }}
#name {{ font-size: 15px; font-weight: bold; color: {TEXT}; }}
"""
