"""The row with all moving heads: engage them and choose what they do."""

from collections.abc import Iterable
from enum import Enum, auto

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QPushButton,
    QScrollArea,
    QScroller,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from halo.core.engine import HeadStatus
from halo.ui.i18n import Translator

BUTTON_HEIGHT = 48
SHORTCUTS = 9

STYLE = """
QPushButton { font-size: 15px; padding: 4px 10px; }
#select:checked { background: #f0a020; color: black; }
#engage { font-weight: bold; }
#engage:checked { background: #2e8b57; color: white; }
#off { background: #c0392b; color: white; font-size: 22px; font-weight: bold; }
#card { border: 2px solid transparent; border-radius: 6px; }
#card[selected="true"] { border-color: #f0a020; }
"""


class Mode(Enum):
    POSITION = auto()
    PERSON = auto()


class HeadCard(QFrame):
    """The buttons of one moving head. `show_status` decides what they look like."""

    engage_clicked = Signal()
    select_clicked = Signal()
    mode_clicked = Signal(Mode)
    off_clicked = Signal()
    settings_clicked = Signal()

    def __init__(self, translator: Translator, name: str, number: int) -> None:
        super().__init__()
        self._text = translator.text
        self._key = f"  [{number}]" if number <= SHORTCUTS else ""
        self.setObjectName("card")
        self.select_button = QPushButton(name)
        self.select_button.setObjectName("select")
        self.select_button.setCheckable(True)
        self.settings_button = QPushButton("⚙")
        self.settings_button.setToolTip(self._text("card.settings"))
        self.settings_button.setAccessibleName(self._text("card.settings"))
        self.engage_button = QPushButton()
        self.engage_button.setObjectName("engage")
        self.engage_button.setCheckable(True)
        self.position_button = QPushButton(self._text("card.position"))
        self.position_button.setCheckable(True)
        self.person_button = QPushButton(self._text("card.person"))
        self.person_button.setCheckable(True)
        self.off_button = QPushButton("✕")
        self.off_button.setObjectName("off")
        self.off_button.setToolTip(self._text("card.off"))
        self.off_button.setAccessibleName(self._text("card.off"))

        self.select_button.clicked.connect(self.select_clicked)
        self.engage_button.clicked.connect(self.engage_clicked)
        self.position_button.clicked.connect(lambda: self.mode_clicked.emit(Mode.POSITION))
        self.person_button.clicked.connect(lambda: self.mode_clicked.emit(Mode.PERSON))
        self.off_button.clicked.connect(self.off_clicked)
        self.settings_button.clicked.connect(self.settings_clicked)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.settings_clicked)

        modes = QHBoxLayout()
        for button in (self.position_button, self.person_button, self.off_button):
            modes.addWidget(button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        top = QHBoxLayout()
        top.addWidget(self.select_button)
        top.addWidget(self.settings_button)
        layout.addLayout(top)
        layout.addWidget(self.engage_button)
        layout.addLayout(modes)
        for button in self.findChildren(QPushButton):
            button.setMinimumHeight(BUTTON_HEIGHT)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.settings_button.setFixedWidth(BUTTON_HEIGHT)
        self.setMinimumWidth(220)

    def show_status(
        self, status: HeadStatus, problem: str, selected: bool, mode: Mode | None
    ) -> None:
        """`problem` is a text that says why the moving head cannot be used, or empty."""
        if problem:
            text = problem
        elif status.engaged:
            text = self._text("card.engaged") + self._key
        elif status.released:
            text = self._text("card.engage") + self._key
        else:
            text = self._text("card.releasing")
        self.engage_button.setText(text)
        self.engage_button.setEnabled(not problem)
        self.engage_button.setChecked(status.engaged)
        self.select_button.setChecked(selected)
        if self.property("selected") != selected:
            self.setProperty("selected", selected)
            self.style().unpolish(self)
            self.style().polish(self)
        for button, own_mode in (
            (self.position_button, Mode.POSITION),
            (self.person_button, Mode.PERSON),
        ):
            button.setVisible(not status.active)
            button.setChecked(mode is own_mode)
        self.position_button.setEnabled(status.engaged)
        self.person_button.setEnabled(status.engaged)
        self.off_button.setVisible(status.active)


class DeviceBar(QScrollArea):
    """Can be scrolled sideways when there are many moving heads."""

    def __init__(self, translator: Translator) -> None:
        super().__init__()
        self._translator = translator
        self.cards: dict[str, HeadCard] = {}
        self.setStyleSheet(STYLE)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        QScroller.grabGesture(self.viewport(), QScroller.ScrollerGestureType.TouchGesture)
        for index in range(SHORTCUTS):
            shortcut = QShortcut(QKeySequence(Qt.Key.Key_1 + index), self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(lambda index=index: self._press_engage(index))

    def set_names(self, names: Iterable[str]) -> None:
        """Create the cards anew."""
        self.cards = {
            name: HeadCard(self._translator, name, number)
            for number, name in enumerate(names, start=1)
        }
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        for card in self.cards.values():
            layout.addWidget(card)
        layout.addStretch()
        self.setWidget(row)
        self.setFixedHeight(
            row.sizeHint().height() + self.horizontalScrollBar().sizeHint().height()
        )
        self.setVisible(bool(self.cards))

    def _press_engage(self, index: int) -> None:
        cards = list(self.cards.values())
        if index < len(cards):
            cards[index].engage_button.click()
