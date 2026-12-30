"""The settings of one wash, beside or below the picture. Changes apply at once and are stored
only on request. The maximum brightness is in the bar below the picture."""

from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from halo.core.settings import WashSettings
from halo.ui.head_card import ShortLabel, colour_bar
from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.theme import PADDING
from halo.ui.widgets import MAX_WIDTH, note, scrolling, segment, slider_box

TOUCH_HEIGHT = 44
WIDTH = 336
MAX_WAIT = 15.0
MAX_RESERVE = 5.0
MAX_FADE = 20.0


class WashPanel(QFrame):
    changed = Signal(object)
    save_clicked = Signal()
    close_clicked = Signal()

    def __init__(
        self,
        translator: Translator,
        name: str,
        colour: str,
        settings: WashSettings,
        *,
        calculated: bool = False,
    ) -> None:
        """`calculated`: Halo knows how fast the moving head is, so there is no fixed time."""
        super().__init__()
        self._text = translator.text
        self.name = name
        self.settings = settings
        self.calculated = calculated
        self.setProperty("panel", True)
        self.setFixedWidth(WIDTH)

        title = ShortLabel(self._text("wash.title", name=name))
        title.setObjectName("title")
        title.setToolTip(title.text())
        title.setStyleSheet("font-size: 17px; font-weight: bold")
        self.close_button = QPushButton(icon("cancel"), "")
        self.close_button.setToolTip(self._text("dialog.close"))
        self.close_button.setAccessibleName(self._text("dialog.close"))
        self.close_button.setFixedWidth(TOUCH_HEIGHT)
        self.close_button.setStyleSheet(
            "QPushButton:!hover:!focus { background: transparent; border-color: transparent; }"
        )
        self.close_button.clicked.connect(self.close_clicked)
        head = QHBoxLayout()
        head.setSpacing(12)
        head.addWidget(colour_bar(colour, 28))
        head.addWidget(title, 1)
        head.addWidget(self.close_button)

        content = QWidget()
        self._rows = QGridLayout(content)
        self._rows.setContentsMargins(0, 0, 0, 0)
        self._rows.setHorizontalSpacing(24)
        self._rows.setVerticalSpacing(12)
        self._parts: list[QWidget] = []
        self._row_of: dict[QDoubleSpinBox, QWidget] = {}
        # Larger values from the file stay possible.
        self.wait_time = self._row("wait_time", settings.wait_time, MAX_WAIT)
        self.reserve = self._row("reserve", settings.reserve, MAX_RESERVE)
        unused = self.wait_time if calculated else self.reserve
        self._row_of[unused].hide()
        self._parts.remove(self._row_of[unused])
        self.fade_in = self._row("fade_in", settings.fade_in, MAX_FADE)
        self.fade_out = self._row("fade_out", settings.fade_out, MAX_FADE)

        self.move_dark = QPushButton(icon("light_off"), self._text("wash.move_dark"))
        self.move_lit = QPushButton(icon("light_on"), self._text("wash.move_lit"))
        group = QButtonGroup(self)
        for button in (self.move_dark, self.move_lit):
            button.setCheckable(True)
            group.addButton(button)
        (self.move_lit if settings.move_lit else self.move_dark).setChecked(True)
        group.buttonToggled.connect(self._report)
        move = QWidget()
        move_rows = QVBoxLayout(move)
        move_rows.setContentsMargins(0, 0, 0, 0)
        move_rows.setSpacing(8)
        move_rows.addWidget(QLabel(self._text("wash.move")))
        move_rows.addWidget(segment((self.move_dark, self.move_lit)))
        self._parts.append(move)
        self._note = note(self._text("wash.note"))
        self._content = content
        self.save_button = QPushButton(icon("save"), self._text("wash.save"))
        self.save_button.clicked.connect(self.save_clicked)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(PADDING, PADDING, PADDING, PADDING)
        layout.setSpacing(12)
        layout.addLayout(head)
        self._scroll = scrolling(content)
        layout.addWidget(self._scroll, 1)
        layout.addWidget(self.save_button)
        for button in self.findChildren(QPushButton):
            button.setMinimumHeight(TOUCH_HEIGHT)
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.set_columns(1)
        escape = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        escape.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        escape.activated.connect(self.close_clicked)

    def set_columns(self, columns: int, fixed: bool = True) -> None:
        """`fixed`: beside the picture. Below it, the panel is as wide as the window."""
        while self._rows.takeAt(0) is not None:
            pass
        for index in range(len(self._parts) + 2):
            self._rows.setRowStretch(index, 0)
        for index, part in enumerate(self._parts):
            row, column = divmod(index, columns)
            self._rows.addWidget(part, row, column)
        last = -(-len(self._parts) // columns)
        self._rows.addWidget(self._note, last, 0, 1, columns)
        self._rows.setRowStretch(last + 1, 1)
        for column in range(2):
            self._rows.setColumnStretch(column, int(column < columns))
        self.setMinimumWidth(WIDTH if fixed else 0)
        self.setMaximumWidth(WIDTH if fixed else MAX_WIDTH)

    @property
    def full_height(self) -> int:
        """Enough to show everything without scrolling."""
        hidden = self._content.sizeHint().height() - self._scroll.sizeHint().height()
        return self.sizeHint().height() + hidden

    def _row(self, key: str, value: float, high: float) -> QDoubleSpinBox:
        row = QWidget()
        slider, box = slider_box(0, max(high, value), value, " s")
        box.setAccessibleName(self._text(f"wash.{key}"))
        box.valueChanged.connect(self._report)
        control = QHBoxLayout()
        control.setSpacing(12)
        control.addWidget(slider, 1)
        control.addWidget(box)
        layout = QVBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(QLabel(self._text(f"wash.{key}")))
        layout.addLayout(control)
        self._parts.append(row)
        row.setParent(self._rows.parentWidget())
        self._row_of[box] = row
        return box

    def _report(self) -> None:
        self.settings = replace(
            self.settings,
            wait_time=self.wait_time.value(),
            fade_in=self.fade_in.value(),
            fade_out=self.fade_out.value(),
            move_lit=self.move_lit.isChecked(),
            reserve=self.reserve.value(),
        )
        self.changed.emit(self.settings)
