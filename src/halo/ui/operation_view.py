"""The main view during operation: the cards of the moving heads on top of the camera
picture, and the bar for the selected ones."""

import math
import sys
from collections.abc import Collection, Iterable
from dataclasses import dataclass, replace
from enum import Enum, auto
from functools import cache, partial

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QEnterEvent,
    QFont,
    QFontMetricsF,
    QGuiApplication,
    QKeySequence,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QResizeEvent,
    QShortcut,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from halo.core.devices import MovingHead
from halo.core.engine import Engine
from halo.core.interfaces import Person
from halo.core.settings import WashSettings
from halo.ui.card_layer import CardLayer, Grid
from halo.ui.head_bar import SHORTCUTS, HeadBar, HintBar, Mode, Shown
from halo.ui.head_card import BUTTON_HEIGHT, HeadState, describe
from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.theme import (
    ACCENT,
    DARK_TEXT,
    DISABLED,
    GOOD,
    LIGHT_OFF,
    MARGIN,
    MUTED,
    PANEL_RADIUS,
    WARNING,
)
from halo.ui.video_view import VideoView
from halo.ui.wash_panel import WashPanel
from halo.ui.widgets import MAX_WIDTH, scrolling

LAMP_WIDTH = 4
NOTE_MS = 2000
"""How long the reason why a click did nothing stays in the picture."""
NOTE_SIZE = 6
ARROW = ((1.5, 1.5), (1.5, 18.5), (5.9, 14.6), (8.8, 21.2), (11.8, 19.9), (8.9, 13.4), (14.8, 13.1))
"""The outline of the mouse pointer. It points with the first corner."""
CURSOR_NAME_WIDTH = 110
"""Longer names are cut off at the mouse pointer."""
CURSOR_NAMES_WIDTH = 160
"""The same for several moving heads."""
BOX_RADIUS = 3
TAG_REACH = 6
WIDE = 860
NARROW = 600
"""From these widths on, a window is wide, or no longer narrow."""
SPACE = 8
MIN_WIDTH = 340
MIN_PICTURE = 180
COMFORTABLE_PICTURE = 260
"""The settings take the place of the bar rather than making the picture lower than this."""
ARRANGE_CONTENT = 48
"""The height of the icon and the text of "Arrange"."""
MIN_LIST = 72
GUIDE_HEIGHT = 300
"""The guide for the setup fits into a picture of this height."""
"""The name tags are small for a finger."""


@dataclass(frozen=True)
class Target:
    """Where a wash is aimed at."""

    name: str
    position: tuple[float, float]
    colour: str
    person: int | None = None
    lamp: QPointF | None = None
    """Where its cone of light starts, in the widget. The list of a narrow window has none."""


class OperationVideo(VideoView):
    def __init__(self) -> None:
        super().__init__()
        self.targets: list[Target] = []
        self.persons: list[Person] = []
        self.note: tuple[tuple[float, float], str] | None = None
        """Where the last click was, and why it did nothing."""
        self.grid: Grid | None = None
        """Shown while the cards are arranged."""
        self._note_timer = QTimer(self)
        self._note_timer.setSingleShot(True)
        self._note_timer.setInterval(NOTE_MS)
        self._note_timer.timeout.connect(self.clear_note)
        self._selected: tuple[str, ...] = ()
        self._colour: str | None = None
        self._mode = Mode.AUTOMATIC
        self._tags: list[tuple[QRectF, str]] = []
        """Where the names of the moving heads were painted."""
        self._mouse: QPointF | None = None
        self.setMouseTracking(True)

    def show_note(self, x: float, y: float, text: str) -> None:
        self.note = ((x, y), text)
        self._note_timer.start()
        self.update()

    def clear_note(self) -> None:
        self._note_timer.stop()
        if self.note is not None:
            self.note = None
            self.update()

    def show_next(self, selected: tuple[str, ...], colour: str | None, mode: Mode) -> None:
        """What the next click does. Without a colour, it cannot choose a target."""
        if (selected, colour, mode) != (self._selected, self._colour, self._mode):
            self._selected, self._colour, self._mode = selected, colour, mode
            self._show_cursor()
            self.update()

    @property
    def hovered(self) -> Person | None:
        """The person the next click would choose."""
        if self._mouse is None or self._colour is None or self._mode is not Mode.AUTOMATIC:
            return None
        return self.choice_at(*self.to_picture(self._mouse))

    def target_at(self, x: float, y: float) -> Target | None:
        """The target whose name tag is there, unless all selected moving heads are aimed at it."""
        at = self.to_widget(x, y)
        for reach in (0, TAG_REACH):  # The name itself counts more than the space around another.
            for tag, name in reversed(self._tags):  # The one painted last is on top.
                if tag.adjusted(-reach, -reach, reach, reach).contains(at):
                    named = next((target for target in self.targets if target.name == name), None)
                    if named is None or named.name not in self._selected:
                        return named
                    # Then the click stands for its own place, to correct the position.
                    return None if self.aimed_at(named).issuperset(self._selected) else named
        return None

    def aimed_at(self, target: Target) -> set[str]:
        """The moving heads that have this target."""
        return {
            other.name
            for other in self.targets
            if other.person == target.person
            and (target.person is not None or other.position == target.position)
        }

    def choice_at(self, x: float, y: float) -> Person | None:
        """The person a click there means: in their box, or on a name above it."""
        person = self.person_at(x, y)
        target = self.target_at(x, y)
        if person is None and target is not None:
            person = next((p for p in self.persons if p.id == target.person), None)
        return person

    def _show_cursor(self) -> None:
        if self._colour is None or not self._selected:
            self.unsetCursor()
        else:
            width = CURSOR_NAME_WIDTH if len(self._selected) == 1 else CURSOR_NAMES_WIDTH
            self.setCursor(_named_arrow(_joined(self._selected), self._colour, width))

    def enterEvent(self, event: QEnterEvent) -> None:
        self._move_mouse(event.position())
        super().enterEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self._move_mouse(event.position())

    def _move_mouse(self, at: QPointF) -> None:
        self._mouse = at
        self.update()

    def leaveEvent(self, event: QEvent) -> None:
        self._mouse = None
        self.update()
        super().leaveEvent(event)

    @property
    def followed(self) -> dict[int, str]:
        """The colour of each person a wash follows."""
        result: dict[int, str] = {}
        for target in self.targets:
            # A lit wash counts more than a dark one.
            if target.person is not None and result.get(target.person, LIGHT_OFF) == LIGHT_OFF:
                result[target.person] = target.colour
        return result

    def person_at(self, x: float, y: float) -> Person | None:
        """The person whose box contains the position; with several, the one with the closest
        centre."""
        hits = [
            p
            for p in self.persons
            if p.box.left <= x <= p.box.right and p.box.top <= y <= p.box.bottom
        ]
        return min(hits, key=lambda p: math.dist((p.x, p.y), (x, y)), default=None)

    def show_persons(self, persons: list[Person]) -> None:
        if persons != self.persons:
            self.persons = persons
            self.update()

    def show_targets(self, targets: list[Target]) -> None:
        if targets != self.targets:
            self.targets = targets
            self.update()

    def show_grid(self, grid: Grid | None) -> None:
        if grid != self.grid:
            self.grid = grid
            self.update()

    def _paint_grid(self, painter: QPainter, grid: Grid) -> None:
        """Faint, so that the picture stays easy to see behind it."""
        width, height = self.width(), self.height()
        painter.setPen(QPen(QColor(255, 255, 255, 16), 1))
        for x in grid.columns:
            painter.drawLine(QPointF(x, 0), QPointF(x, height))
        for y in grid.rows:
            painter.drawLine(QPointF(0, y), QPointF(width, y))
        painter.setPen(QPen(QColor(255, 255, 255, 50), 1))
        painter.drawLine(QPointF(grid.middle, 0), QPointF(grid.middle, height))
        if grid.pair is not None:
            painter.setPen(QPen(_transparent(ACCENT, 170), 1))
            painter.drawLine(*grid.pair)

    def paint_overlay(self, painter: QPainter) -> None:
        if self.grid is not None:
            self._paint_grid(painter, self.grid)
        radius = max(self.picture_rect().width() * 0.022, 10.0)
        for target in self.targets:
            if target.lamp is not None:
                self._paint_cone(painter, target, target.lamp, radius)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        followed = self.followed
        hovered = self.hovered  # Needs the names that were painted before.
        self._tags = []
        for person in self.persons:
            box = person.box
            rect = QRectF(self.to_widget(box.left, box.top), self.to_widget(box.right, box.bottom))
            colour = followed.get(person.id)
            names = [target for target in self.targets if target.person == person.id]
            # The one a click would choose has the colour of the first selected moving head.
            chosen = self._colour if person is hovered else None
            here = {target.name for target in names}
            if chosen is not None and not here.issuperset(self._selected):
                painter.fillRect(rect, _transparent(chosen, 35))
            if colour is None:
                _paint_box(painter, rect, QColor(chosen or "#d5d8de"))
            else:
                self._paint_marked(painter, rect, colour, names)
        visible = {person.id for person in self.persons}
        places: dict[int | tuple[float, float], list[Target]] = {}
        for target in self.targets:
            if target.person not in visible:
                # Each moving head predicts the way of a person on its own, so the positions differ.
                place = target.position if target.person is None else target.person
                places.setdefault(place, []).append(target)
        for targets in places.values():
            at = self.to_widget(*targets[0].position)
            rect = QRectF(at.x() - radius, at.y() - radius, 2 * radius, 2 * radius)
            lit = (target.colour for target in targets if target.colour != LIGHT_OFF)
            self._paint_marked(painter, rect, next(lit, LIGHT_OFF), targets)
        if self.note is not None:
            self._paint_note(painter, self.to_widget(*self.note[0]), self.note[1])

    def _paint_note(self, painter: QPainter, at: QPointF, text: str) -> None:
        """A cross at the click, and the reason beside it."""
        size = NOTE_SIZE
        painter.setPen(QPen(QColor(WARNING), 3))
        painter.drawLine(at + QPointF(-size, -size), at + QPointF(size, size))
        painter.drawLine(at + QPointF(-size, size), at + QPointF(size, -size))
        font = painter.font()
        font.setBold(True)
        painter.setFont(font)
        self.paint_label(painter, at, size + 8, text)

    def _paint_marked(
        self, painter: QPainter, rect: QRectF, colour: str, targets: list[Target]
    ) -> None:
        """A box with the names of the moving heads above it."""
        _paint_box(painter, rect, QColor(colour))
        font = painter.font()
        font.setBold(True)
        painter.setFont(font)
        left = rect.left() - 1
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for target in targets:
            size = painter.fontMetrics().size(0, target.name)
            tag = QRectF(left, 0, size.width() + 12, size.height() + 4)
            tag.moveBottom(rect.top() - 4)
            tag.moveTop(max(tag.top(), 0.0))
            self._tags.append((tag, target.name))
            shape = QPainterPath()
            shape.addRoundedRect(tag, 4, 4)
            painter.fillPath(shape, QColor(target.colour))
            painter.setPen(QColor(DARK_TEXT))
            painter.drawText(tag, Qt.AlignmentFlag.AlignCenter, target.name)
            left = tag.right() + 4

    def _paint_cone(self, painter: QPainter, target: Target, lamp: QPointF, radius: float) -> None:
        at = self.to_widget(*target.position)
        way = at - lamp
        length = math.hypot(way.x(), way.y())
        if length <= radius:
            return
        across = QPointF(-way.y(), way.x()) / length
        start, end = across * LAMP_WIDTH, across * radius
        cone = QPainterPath()
        cone.addPolygon(QPolygonF([lamp + start, at + end, at - end, lamp - start]))
        cone.closeSubpath()
        gradient = QLinearGradient(lamp, at)
        gradient.setColorAt(0, _transparent(target.colour, 90))
        gradient.setColorAt(1, _transparent(target.colour, 25))
        painter.fillPath(cone, gradient)


def _transparent(colour: str, alpha: int) -> QColor:
    result = QColor(colour)
    result.setAlpha(alpha)
    return result


def _paint_box(painter: QPainter, rect: QRectF, colour: QColor) -> None:
    """A fine line, with a dark edge for light pictures."""
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for shown, width in ((QColor(0, 0, 0, 90), 3.0), (colour, 1.5)):
        painter.setPen(QPen(shown, width))
        painter.drawRoundedRect(rect, BOX_RADIUS, BOX_RADIUS)


def _joined(names: Iterable[str]) -> str:
    return " + ".join(names)


@cache
def _named_arrow(name: str, colour: str, width: int) -> QCursor:
    """The usual arrow with the names of the moving heads a click would aim."""
    font = QFont()
    font.setPixelSize(12)
    font.setBold(True)
    metrics = QFontMetricsF(font)
    text = metrics.elidedText(name, Qt.TextElideMode.ElideRight, width)
    tag = QRectF(16, 16, math.ceil(metrics.horizontalAdvance(text)) + 12, 18)
    scale = 2  # Sharp on screens with a high resolution.
    pixmap = QPixmap(round(tag.right() + 1) * scale, round(tag.bottom() + 1) * scale)
    pixmap.setDevicePixelRatio(scale)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    # Like the pointer of the system, so that it does not change its look beside the picture.
    inside, edge = ("#000000", "#ffffff") if sys.platform == "darwin" else ("#ffffff", "#000000")
    pen = QPen(QColor(edge), 1.3)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(QColor(inside))
    painter.drawPolygon(QPolygonF([QPointF(x, y) for x, y in ARROW]))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(colour))
    painter.drawRoundedRect(tag, 4, 4)
    painter.setFont(font)
    painter.setPen(QColor(DARK_TEXT))
    painter.drawText(tag, Qt.AlignmentFlag.AlignCenter, text)
    painter.end()
    return QCursor(pixmap, 1, 1)


class Size(Enum):
    """How much room the window has."""

    WIDE = auto()
    """The settings are beside the picture."""
    MEDIUM = auto()
    """The bar has two rows, and the settings are below it."""
    NARROW = auto()
    """The cards are a list below the picture."""


MIN_HEIGHTS = {Size.WIDE: 360, Size.MEDIUM: 400, Size.NARROW: 520}


class OperationView(QWidget):
    """The bar and clicks in the picture belong to the selected moving heads."""

    settings_saved = Signal(str)
    """The current settings of the moving head are to be stored."""
    card_moved = Signal(str, object)
    arranging_done = Signal()
    click_done = Signal(float, float, object, str, str)
    """For the recording: the place, the selected moving heads, the mode and why it was refused."""

    def __init__(self, translator: Translator, engine: Engine) -> None:
        super().__init__()
        self.needs_setup = False
        """The guide is shown, because no moving head can be used yet."""
        self._translator = translator
        self._text = translator.text
        self._engine = engine
        self._heads: dict[str, MovingHead] = {}
        self._profiles: Collection[str] = ()
        self._selected: tuple[str, ...] = ()
        """In the order they were selected. The mode of the first one applies to all."""
        self._modes: dict[str, Mode] = {}
        """Without an entry, it is automatic. A choice ends with the release."""
        self._waiting: str | None = None
        """The moving head whose calibration opens as soon as all are released."""
        self.video = OperationVideo()
        self.video.clicked.connect(self._click)
        self.layer = CardLayer(translator, self.video)
        self.layer.moved.connect(self.card_moved)
        self.bar = HeadBar(translator)
        self.bar.control_clicked.connect(self._switch_selected)
        self.bar.settings_clicked.connect(self._toggle_settings)
        self.bar.mode_clicked.connect(self._choose_mode)
        self.bar.brightness_changed.connect(self._change_brightness)
        self.done_button = QPushButton(icon("check"), self._text("arrange.done"))
        """Ends the arranging of the cards."""
        self.done_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.done_button.clicked.connect(self.arranging_done)
        self.done_button.setMinimumHeight(BUTTON_HEIGHT)
        self.done_button.setProperty("primary", True)
        self.done_button.setIcon(icon("check", DARK_TEXT))
        self.done_button.hide()
        self._hint_bar = HintBar(self.done_button)
        self._bars = QStackedWidget()
        self._bars.addWidget(self.bar)
        self._bars.addWidget(self._hint_bar)
        self._bars.setFixedHeight(self.bar.height())
        self.arrange_button = QToolButton()
        """The main window says what it does."""
        self.arrange_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.arrange_button.setIconSize(QSize(20, 20))
        self.arrange_button.setMinimumSize(BUTTON_HEIGHT, BUTTON_HEIGHT)
        policy = QSizePolicy.Policy
        self.arrange_button.setSizePolicy(policy.Fixed, policy.Preferred)  # As high as the bar.
        # Without the padding, the icon would be at the top, far away from its text.
        beside = (self.bar.height() - ARRANGE_CONTENT) // 2
        self.arrange_button.setStyleSheet(
            f"QToolButton {{ padding: {beside}px 14px; border-radius: {PANEL_RADIUS}px; }}"
        )
        controls = QHBoxLayout()
        controls.setSpacing(8)
        controls.addWidget(self._bars, 1)
        controls.addWidget(self.arrange_button)
        self.panel: WashPanel | None = None
        """The open settings. They always belong to the only selected moving head."""
        self.detection_dot = QLabel("●")
        self.detection_status = QLabel()
        """Whether the detection works. The main window shows both at the top."""
        self.detection_short = QLabel()
        """In a narrow window, only the warning is shown."""
        self.detection_short.setStyleSheet(f"color: {WARNING}; font-weight: bold")
        self.message = QLabel()
        """For the state of the detection."""
        self.message.setStyleSheet(f"color: {WARNING}; padding: 0 10px 6px 10px")
        self.message.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(MARGIN, 0, MARGIN, MARGIN)
        layout.setSpacing(SPACE)
        self._middle = QHBoxLayout()
        # As far from everything around the picture as the picture is from the window.
        self._middle.setSpacing(MARGIN)
        self._middle.setContentsMargins(0, 0, 0, MARGIN - SPACE)
        self._middle.addWidget(self.video, 1)
        cards = QWidget()
        self._card_rows = QVBoxLayout(cards)
        self._card_rows.setContentsMargins(0, 0, 0, 0)
        self._card_rows.setSpacing(6)
        self._card_rows.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._card_list = scrolling(cards)
        self._card_list.hide()
        self._below = QVBoxLayout()
        """For the settings, when there is no room beside the picture."""
        layout.addLayout(self._middle, 1)
        layout.addLayout(controls)
        layout.addWidget(self._card_list, 1)
        layout.addLayout(self._below)
        self._layout = layout
        self._size = Size.WIDE
        self.setMinimumSize(MIN_WIDTH, MIN_HEIGHTS[Size.WIDE])
        layout.addWidget(self.message)
        for index in range(SHORTCUTS):
            shortcut = QShortcut(QKeySequence(Qt.Key.Key_1 + index), self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(lambda index=index: self._press_number(index))

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        """Arrange everything for the size of the window."""
        width, height = self.width(), self.height()
        size = Size.NARROW if width < NARROW else Size.MEDIUM if width < WIDE else Size.WIDE
        if size is not self._size:
            self._size = size
            # Explicit, because otherwise a wide layout would keep the window from getting narrow.
            self.setMinimumSize(MIN_WIDTH, MIN_HEIGHTS[size])
            if size is Size.NARROW and self.layer.is_arranging:
                self.arranging_done.emit()
            self.bar.set_rows({Size.WIDE: 1, Size.MEDIUM: 2, Size.NARROW: 3}[size])
            self.layer.show_list(self._card_rows if size is Size.NARROW else None)
            self._place_panel()
        # Before there are moving heads, the picture with the guide gets all the room.
        narrow = size is Size.NARROW and bool(self.layer.cards)
        lowest = MIN_HEIGHTS[size] + (
            GUIDE_HEIGHT - MIN_PICTURE if self.needs_setup and narrow else 0
        )
        self.setMinimumHeight(lowest)
        panel = None if size is Size.WIDE else self.panel
        shows_bars = True
        if panel is not None:
            bars = self.bar.height() + SPACE
            wanted = panel.full_height
            free = height - 2 * MARGIN
            shows_bars = size is Size.MEDIUM and free - bars - wanted >= COMFORTABLE_PICTURE
            if size is Size.MEDIUM:
                panel.setFixedHeight(min(wanted, free - MIN_PICTURE))
        self._bars.setVisible(shows_bars)
        self.arrange_button.setVisible(shows_bars and not narrow and bool(self.layer.cards))
        style = Qt.ToolButtonStyle
        wide = size is Size.WIDE
        self.arrange_button.setToolButtonStyle(
            style.ToolButtonTextUnderIcon if wide else style.ToolButtonIconOnly
        )
        self._card_list.setVisible(narrow and panel is None)
        if narrow:
            # The same height without a selection, so that the picture does not jump.
            rest = height - self.bar.height() - MIN_LIST - 2 * MARGIN - SPACE
            wanted = GUIDE_HEIGHT if self.needs_setup else min(round(width * 9 / 16), rest)
            self.video.setFixedHeight(max(wanted, MIN_PICTURE))
        else:
            self.video.setMinimumHeight(MIN_PICTURE)
            self.video.setMaximumHeight(MAX_WIDTH)
        self._fit_bars()
        self._layout.setStretchFactor(self._middle, 0 if narrow else 1)
        self._layout.setStretchFactor(self._below, 1 if narrow and panel is not None else 0)

    def _fit_bars(self) -> None:
        """In a narrow window, a hint is only as high as its text: the cards get the room."""
        height = self.bar.height()
        if self._size is Size.NARROW and self._bars.currentWidget() is self._hint_bar:
            margins = 2 * self._layout.contentsMargins().left()
            height = self._hint_bar.heightForWidth(self.width() - margins)
        self._bars.setFixedHeight(height)

    def _place_panel(self) -> None:
        if self.panel is None:
            return
        self._middle.removeWidget(self.panel)
        self._below.removeWidget(self.panel)
        wide = self._size is Size.WIDE
        self.panel.setMinimumHeight(0)
        self.panel.setMaximumHeight(MAX_WIDTH)
        self.panel.set_columns(2 if self._size is Size.MEDIUM else 1, fixed=wide)
        (self._middle if wide else self._below).addWidget(self.panel)

    def set_heads(self, heads: tuple[MovingHead, ...], profiles: Collection[str]) -> None:
        """Show these moving heads. The engine must already know them."""
        self._heads = {head.name: head for head in heads}
        self._profiles = profiles
        self._selected = tuple(name for name in self._selected if name in self._heads)
        self._modes = {name: mode for name, mode in self._modes.items() if name in self._heads}
        if self.layer.set_heads(heads):
            for name, card in self.layer.cards.items():
                card.engage_clicked.connect(partial(self._switch, name))
                card.light_clicked.connect(partial(self._switch_light, name))
                card.select_clicked.connect(partial(self._click_card, name))
                card.settings_clicked.connect(partial(self.open_settings, name))
        self._update_panel()
        self.refresh()

    def set_arranging(self, on: bool) -> None:
        self.layer.set_arranging(on)
        if on:
            self.close_settings()
        self.done_button.setVisible(on)
        self.refresh()

    def set_waiting(self, name: str | None) -> None:
        """Until the calibration of this moving head opens, none can be taken over."""
        if name == self._waiting:
            return
        self._waiting = name
        if name is not None:
            self.close_settings()  # In a small window, they are in the place of the hint.
        self.refresh()

    def show_detection(self, rate: int, is_running: bool, is_slow: bool, hardware: str) -> None:
        if is_slow:
            text = self._text("detection.slow", rate=rate)
            colour = WARNING
        elif is_running:
            text = self._text("detection.good")
            colour = GOOD
        else:
            text = self._text("detection.none")
            colour = DISABLED
        details = self._text("detection.rate", rate=rate)
        if hardware:
            details += f" ({hardware})"
        self.detection_status.setToolTip(details)
        self.detection_dot.setToolTip(details)
        self.detection_short.setText(self._text("detection.short", rate=rate) if is_slow else "")
        if text != self.detection_status.text():
            self.detection_status.setText(text)
            weight = "bold" if is_slow else "normal"
            shown = WARNING if is_slow else MUTED
            self.detection_status.setStyleSheet(f"color: {shown}; font-weight: {weight}")
            self.detection_dot.setStyleSheet(f"color: {colour}")

    def refresh(self) -> None:
        """Show the current state of the engine."""
        self._fit()
        self.layer.arrange()
        targets: list[Target] = []
        parts: dict[str, Shown] = {}
        for index, (name, card) in enumerate(self.layer.cards.items()):
            status = self._engine.status(name)
            problem = self._problem(name, status.problem)
            state = describe(self._translator, status, problem)
            selected = name in self._selected
            card.show_status(status, state, selected)
            if self._waiting is not None:
                card.quick_button.setEnabled(False)
            if selected:
                parts[name] = Shown(
                    name=name,
                    colour=self.layer.colours[name],
                    number=index + 1,
                    state=state,
                    engaged=status.engaged,
                    usable=not problem,
                    mode=self._mode,
                    brightness=self._engine.settings(name).max_brightness,
                    settings_open=self.panel is not None,
                    external_dimmer=status.external_dimmer,
                )
            if status.position is not None:
                colour = self.layer.colours[name] if status.light else LIGHT_OFF
                lamp = None if self.layer.is_list else QPointF(card.lamp)
                targets.append(Target(name, status.position, colour, status.person, lamp))
        shown = _together([parts[name] for name in self._selected])
        self.bar.show_head(shown)
        self.video.show_targets(targets)
        self.video.show_grid(self.layer.grid)
        # One that cannot be used goes nowhere.
        usable = tuple(name for name in self._selected if parts[name].usable)
        areas = [self._heads[name].area for name in usable or self._selected]
        self.video.show_area(*(areas or [()]))
        can_choose = not self.layer.is_arranging and self._waiting is None
        self.video.show_next(
            usable,
            shown.colour if shown is not None and shown.usable and can_choose else None,
            self._mode,
        )
        self._show_hint(shown)

    def _show_hint(self, shown: Shown | None) -> None:
        if self.layer.is_arranging:
            self._hint_bar.show_texts(self._text("bar.arranging"), self._text("main.hint_arrange"))
        elif self._waiting is not None:
            detail = self._text("main.hint_releasing", name=self._waiting)
            self._hint_bar.show_texts(self._text("bar.releasing"), detail)
        elif shown is None:
            if self.needs_setup:
                self._hint_bar.show_texts(self._text("bar.setup"), self._text("main.hint_setup"))
            else:
                self._hint_bar.show_texts(self._text("bar.none"), self._text("main.hint_select"))
        elif not shown.usable:
            self.bar.show_hint("")
        else:
            key = "automatic" if shown.mode is Mode.AUTOMATIC else "position"
            self.bar.show_hint(self._text(f"main.hint_{key}"))
        self._bars.setCurrentWidget(
            self.bar
            if shown is not None and not self.layer.is_arranging and self._waiting is None
            else self._hint_bar
        )
        self._fit_bars()

    def _toggle_settings(self) -> None:
        if self.panel is not None:
            self.close_settings()
        elif len(self._selected) == 1:
            self.open_settings(self._selected[0])

    def open_settings(self, name: str) -> None:
        """Does not cover the picture, so that the operation can go on."""
        if self.layer.is_arranging or self._waiting is not None:
            return
        if self._heads[name].external_dimmer:  # None of them has an effect.
            self._select(name)
            return
        self.close_settings()
        panel = WashPanel(
            self._translator,
            name,
            self.layer.colours[name],
            self._engine.settings(name),
            calculated=self._heads[name].is_timed,
        )
        panel.changed.connect(partial(self._change_settings, name))
        panel.save_clicked.connect(partial(self.settings_saved.emit, name))
        panel.close_clicked.connect(self.close_settings)
        self.panel = panel
        self._place_panel()
        panel.show()
        self._select(name)

    def close_settings(self) -> None:
        if self.panel is not None:
            self._leave_panel()
            self.panel.hide()
            self._middle.removeWidget(self.panel)
            self._below.removeWidget(self.panel)
            self.panel.deleteLater()
            self.panel = None
            self.refresh()

    def _update_panel(self) -> None:
        """The moving heads or the selection may have changed."""
        if self.panel is None:
            return
        if len(self._selected) != 1 or self._heads[self._selected[0]].external_dimmer:
            self.close_settings()
            return
        name = self._selected[0]
        now = self._engine.settings(name)
        shown = replace(self.panel.settings, max_brightness=now.max_brightness)
        timed = self._heads[name].is_timed
        if (self.panel.name, shown, self.panel.calculated) != (name, now, timed):
            self.open_settings(name)

    def _change_settings(self, name: str, settings: WashSettings) -> None:
        # The brightness is in the bar.
        brightness = self._engine.settings(name).max_brightness
        self._engine.change_settings(name, replace(settings, max_brightness=brightness))

    def _leave_panel(self) -> None:
        """The number keys control the moving heads again, instead of writing into a field."""
        if self.panel is not None and self.panel.isAncestorOf(self.focusWidget()):
            self.setFocus()

    def _problem(self, name: str, calibration: str) -> str:
        if self._heads[name].profile not in self._profiles:
            return self._text("card.no_profile")
        return self._text("card.not_calibrated") if calibration else ""

    @property
    def _mode(self) -> Mode:
        """What a click chooses, for all selected moving heads."""
        first = self._selected[0] if self._selected else ""
        return self._modes.get(first, Mode.AUTOMATIC)

    def _press_number(self, index: int) -> None:
        names = list(self._heads)
        if index < len(names):
            self._switch(names[index])

    def _switch(self, name: str) -> None:
        """Take or release control."""
        if self._waiting is not None:
            return
        status = self._engine.status(name)
        if status.engaged:
            self._release(name)
        elif not self._problem(name, status.problem):
            self._engine.engage(name)
            self._select(name)
        self.refresh()

    def _switch_selected(self) -> None:
        """Take control of those that are still free. When there is none, release all."""
        if self._waiting is not None:
            return
        if len(self._selected) == 1:
            self._switch(self._selected[0])
            return
        self.video.clear_note()
        states = {name: self._engine.status(name) for name in self._selected}
        free = [
            name
            for name, status in states.items()
            if not status.engaged and not self._problem(name, status.problem)
        ]
        for name in free:
            self._engine.engage(name)
        if not free:
            for name, status in states.items():
                if status.engaged:
                    self._release(name)
        self.refresh()

    def _release(self, name: str) -> None:
        self._engine.disengage(name)
        self._modes.pop(name, None)
        if name in self._selected:
            self._deselect(name)

    def release_all(self) -> None:
        self._engine.disengage_all()
        self._modes.clear()
        self._deselect(*self._selected)
        self.refresh()

    def _switch_light(self, name: str) -> None:
        self._engine.set_light(name, not self._engine.status(name).light)
        self.refresh()

    def _click_card(self, name: str) -> None:
        """With Shift, the others stay selected."""
        shift = Qt.KeyboardModifier.ShiftModifier
        if not QGuiApplication.keyboardModifiers() & shift:
            self._select(name)
        elif name in self._selected:
            self._deselect(name)
            self.refresh()
        else:
            # The first one can leave the selection without changing the mode of the others.
            if self._selected:
                self._modes[name] = self._mode
            self._select(*self._selected, name)

    def _select(self, *names: str) -> None:
        """The last one is new."""
        self._selected = names
        self._leave_panel()
        self._update_panel()
        self.video.clear_note()  # It was about the moving head before.
        self.layer.cards[names[-1]].raise_()
        self.refresh()

    def _deselect(self, *names: str) -> None:
        """After a release, an accidental click in the picture must not take control again."""
        self._selected = tuple(name for name in self._selected if name not in names)
        self._update_panel()
        self.video.clear_note()

    def _choose_mode(self, mode: Mode) -> None:
        self._modes.update(dict.fromkeys(self._selected, mode))
        self.refresh()

    def _change_brightness(self, value: float) -> None:
        for name in self._selected:
            if self._heads[name].external_dimmer:
                continue
            settings = replace(self._engine.settings(name), max_brightness=value)
            self._engine.change_settings(name, settings)
        self.refresh()

    def _click(self, x: float, y: float) -> None:
        self._leave_panel()
        reason = self._choose_target(x, y)
        self.click_done.emit(x, y, self._selected, self._mode.name.lower(), reason)
        if reason:
            self.video.show_note(x, y, reason)
        else:
            self.video.clear_note()
        self.refresh()

    def _choose_target(self, x: float, y: float) -> str:
        """Returns why the click cannot be used, or an empty text."""
        if not self._heads:
            return ""  # The guide says what to do.
        if self.layer.is_arranging:
            return self._text("click.arranging")
        if self._waiting is not None:
            return self._text("click.releasing")
        if not self._selected:
            return self._text("click.not_selected")
        person = self.video.choice_at(x, y) if self._mode is Mode.AUTOMATIC else None
        there: set[str] = set()
        if person is None:
            other = self.video.target_at(x, y)
            if other is not None:
                x, y = other.position  # The name stands for the place below it.
                there = self.video.aimed_at(other)
        # One that cannot be used does not stop the others.
        refused: dict[str, list[str]] = {}
        for name in self._selected:
            if name in there:  # Aiming it again would darken it, or end the following.
                self._engine.set_light(name, True)
                continue
            reason = self._aim(name, x, y, person)
            if reason:
                refused.setdefault(reason, []).append(name)
        if len(refused) == 1 and len(*refused.values()) == len(self._selected):
            return next(iter(refused))
        return "\n".join(f"{', '.join(names)}: {reason}" for reason, names in refused.items())

    def _aim(self, name: str, x: float, y: float, person: Person | None) -> str:
        """Returns why this moving head cannot be aimed there, or an empty text."""
        problem = self._problem(name, self._engine.status(name).problem)
        if problem:
            return problem
        if person is None:
            return "" if self._engine.go_to(name, x, y) else self._text("click.outside")
        # The person can also have gone since the picture was drawn.
        followed = self._engine.follow(name, person.id)
        return "" if followed else self._text("click.person_not_possible")


def _together(parts: list[Shown]) -> Shown | None:
    """What the bar shows for the selected moving heads."""
    if len(parts) < 2:
        return parts[0] if parts else None
    usable = [part for part in parts if part.usable]
    # The brightness only belongs to those whose dimmer Halo controls.
    levels = [part.brightness for part in parts if not part.external_dimmer] or [0.0]
    states = dict.fromkeys(part.state.text for part in parts)
    return replace(
        parts[0],
        name=_joined(part.name for part in parts),
        number=0,
        state=HeadState(" / ".join(states), any(part.state.is_warning for part in parts)),
        # As long as one is free, the button takes control.
        engaged=any(part.engaged for part in parts) and all(part.engaged for part in usable),
        usable=bool(usable),
        several=True,
        brightness=levels[0],
        external_dimmer=all(part.external_dimmer for part in parts),
        brightness_range=(min(levels), max(levels)),
    )
