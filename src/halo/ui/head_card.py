"""The card of one moving head on the picture: what it does, and one button for quick use."""

from dataclasses import dataclass

from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout

from halo.core.engine import HeadStatus
from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.theme import BORDER, LIGHT_ON, MUTED, PANEL_RADIUS, TEXT, WARNING
from halo.ui.widgets import MAX_WIDTH

BUTTON_HEIGHT = 44
"""Large enough for a finger."""
WIDTH = 248
"""The same in every state, so that no button moves."""
HEIGHT = BUTTON_HEIGHT + 12


def colour_bar(colour: str, height: int) -> QFrame:
    """The straight mark in the colour of a moving head."""
    bar = QFrame()
    bar.setObjectName("mark")
    bar.setFixedSize(4, height)
    bar.setStyleSheet(f"background: {colour}; border: none")
    return bar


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


@dataclass(frozen=True)
class HeadState:
    """What a moving head does, in words."""

    text: str
    is_warning: bool = False


def describe(translator: Translator, status: HeadStatus, problem: str) -> HeadState:
    """`problem` is a text that says why the moving head cannot be used, or empty."""
    if problem:
        return HeadState(problem, is_warning=True)
    if not status.engaged:
        key = "released" if status.released else "releasing"
    elif status.lost:  # Also while the wash stays lit where the person disappeared.
        return HeadState(translator.text("card.lost"), is_warning=True)
    elif not status.active:
        key = "choose"
    else:
        kind = "position" if status.person is None else "person"
        if not status.light:
            key = f"{kind}_dark"
        else:
            key = "moving" if status.moving else f"{kind}_lit"
    return HeadState(translator.text(f"card.{key}"))


def show_state(label: QLabel, state: HeadState) -> None:
    if label.text() != state.text:
        label.setText(state.text)
        label.setToolTip(state.text)
        label.setStyleSheet(f"color: {WARNING if state.is_warning else MUTED}")


class HeadCard(QFrame):
    """`show_status` decides what the card looks like."""

    select_clicked = Signal()
    engage_clicked = Signal()
    light_clicked = Signal()
    settings_clicked = Signal()
    dragged = Signal(QPoint)
    """The new place of the top left corner, while the cards are arranged."""
    dropped = Signal()

    def __init__(self, translator: Translator, name: str, colour: str) -> None:
        super().__init__()
        self._text = translator.text
        self._name = name
        self._arranging = False
        self._grabbed: QPoint | None = None
        self._shown: tuple[bool, bool] | None = None
        self.setObjectName("card")
        self.setStyleSheet(_style(colour))
        # A click beside the buttons must not choose a target in the picture behind the card.
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)

        self.select_button = QPushButton()
        self.select_button.setObjectName("select")
        self.select_button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        name_label = ShortLabel(name)
        name_label.setObjectName("name")
        self.state_label = ShortLabel()
        texts = QVBoxLayout(self.select_button)
        texts.setContentsMargins(4, 0, 0, 0)
        texts.setSpacing(0)
        for label in (name_label, self.state_label):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            texts.addWidget(label)
        self.quick_button = QPushButton()
        """Takes control, or switches the light."""
        self.quick_button.setIconSize(QSize(20, 20))
        for button in (self.select_button, self.quick_button):
            button.setFixedHeight(BUTTON_HEIGHT)
            # A click leaves no frame behind: only the colour shows what is selected.
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.select_button.clicked.connect(self.select_clicked)
        self.quick_button.clicked.connect(self._quick)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.settings_clicked)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(9, 5, 5, 5)
        layout.setSpacing(4)
        layout.addWidget(colour_bar(colour, 32))
        layout.addWidget(self.select_button, 1)
        layout.addWidget(self.quick_button)
        self.setFixedSize(WIDTH, HEIGHT)

    def set_wide(self, wide: bool) -> None:
        """In the list below the picture, a card is as wide as the window."""
        self.setMinimumWidth(WIDTH)
        self.setMaximumWidth(MAX_WIDTH if wide else WIDTH)
        self.resize(WIDTH, HEIGHT)
        # No picture is behind the list, and the mouse wheel must reach it to scroll.
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation, not wide)

    @property
    def lamp(self) -> QPoint:
        """Where the cone of light starts."""
        return self.geometry().center()

    @property
    def is_dragged(self) -> bool:
        return self._grabbed is not None

    def set_arranging(self, on: bool) -> None:
        """While the cards are arranged, the whole card is a handle and no button works."""
        self._arranging = on
        self._grabbed = None
        for button in (self.select_button, self.quick_button):
            button.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, on)
        self.setCursor(Qt.CursorShape.SizeAllCursor if on else Qt.CursorShape.ArrowCursor)
        self._set_property("arranging", on)

    def show_status(self, status: HeadStatus, state: HeadState, selected: bool) -> None:
        show_state(self.state_label, state)
        title = f"{self._name}: {state.text}"
        if self.select_button.toolTip() != title:
            self.select_button.setToolTip(title)
            self.select_button.setAccessibleName(title)
        self._set_property("selected", selected)
        light = status.active and status.light
        if self._shown != (status.engaged, light):
            self._shown = status.engaged, light
            self._show_quick(status.engaged, light)
        self.quick_button.setEnabled(status.active or not status.engaged)
        # Without the dimmer, Halo cannot switch the light.
        self.quick_button.setHidden(status.external_dimmer if status.engaged else state.is_warning)

    def _show_quick(self, engaged: bool, light: bool) -> None:
        if not engaged:
            text = self._text("card.engage")
            self.quick_button.setText(text)
            self.quick_button.setIcon(QIcon())
            self.quick_button.setMinimumWidth(BUTTON_HEIGHT)
            self.quick_button.setMaximumWidth(WIDTH)
        else:
            text = self._text("card.light_off" if light else "card.light_on")
            self.quick_button.setText("")
            # Shows the state and not what a click does, so that lit washes can be seen at once.
            self.quick_button.setIcon(icon("light_on", LIGHT_ON) if light else icon("light_off"))
            self.quick_button.setFixedWidth(BUTTON_HEIGHT)
        self.quick_button.setToolTip(text)
        self.quick_button.setAccessibleName(text)

    def _quick(self) -> None:
        engaged = self._shown is not None and self._shown[0]
        (self.light_clicked if engaged else self.engage_clicked).emit()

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
    background: rgba(31, 34, 39, 242); border: 1px solid {BORDER};
    border-radius: {PANEL_RADIUS}px;
}}
#card[selected="true"] {{ background: rgba(40, 44, 51, 250); border-color: {colour}; }}
#card[arranging="true"] {{ border: 1px dashed {TEXT}; }}
#card QPushButton {{ font-size: 14px; padding: 4px 8px; }}
#card #select {{ background: transparent; border: 1px solid transparent; }}
#card #select:focus {{ border-color: {MUTED}; }}
#card[arranging="true"] #select {{ border-color: transparent; }}
#name {{ font-size: 15px; font-weight: bold; color: {TEXT}; }}
"""
