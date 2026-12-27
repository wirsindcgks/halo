"""The main view during operation: the cards of the moving heads on top of the camera
picture, and the bar for the selected one."""

import math
from collections.abc import Callable, Collection
from dataclasses import dataclass, replace
from functools import cache, partial

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QEnterEvent,
    QKeySequence,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QShortcut,
)
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from halo.core.devices import MovingHead
from halo.core.engine import Engine
from halo.core.interfaces import Person
from halo.ui.card_layer import CardLayer, Grid
from halo.ui.head_bar import SHORTCUTS, HeadBar, Mode, Shown
from halo.ui.head_card import describe
from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.theme import ACCENT, DARK_TEXT, GOOD, LIGHT_OFF, MUTED, WARNING
from halo.ui.video_view import VideoView

LAMP_WIDTH = 4
NOTE_MS = 2000
"""How long the reason why a click did nothing stays in the picture."""
NOTE_SIZE = 6
CURSOR_SIZE = 32
TAG_REACH = 6
"""The name tags are small for a finger."""


@dataclass(frozen=True)
class Target:
    """Where a wash is aimed at."""

    name: str
    position: tuple[float, float]
    colour: str
    person: int | None = None
    lamp: QPointF | None = None
    """Where its cone of light starts, in the widget. Only for the selected moving head."""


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
        self._selected: str | None = None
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

    def show_next(self, selected: str | None, colour: str | None, mode: Mode) -> None:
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
        return self.person_at(*self.to_picture(self._mouse))

    def name_at(self, x: float, y: float) -> str | None:
        """The other moving head whose name tag is there. The box of a person comes first."""
        if self.person_at(x, y) is not None:
            return None
        at = self.to_widget(x, y)
        for tag, name in reversed(self._tags):  # The one painted last is on top.
            reach = TAG_REACH
            if name != self._selected and tag.adjusted(-reach, -reach, reach, reach).contains(at):
                return name
        return None

    def _show_cursor(self) -> None:
        over_name = (
            self._mouse is not None
            and not self.picture_rect().isEmpty()
            and self.name_at(*self.to_picture(self._mouse)) is not None
        )
        if over_name:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        elif self._colour is None:
            self.unsetCursor()
        else:
            self.setCursor(_cross(self._colour))

    def enterEvent(self, event: QEnterEvent) -> None:
        self._move_mouse(event.position())
        super().enterEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self._move_mouse(event.position())

    def _move_mouse(self, at: QPointF) -> None:
        self._mouse = at
        self._show_cursor()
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
            self._show_cursor()  # A name can move away from under the mouse.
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
        self._tags = []
        followed = self.followed
        hovered = self.hovered
        for person in self.persons:
            box = person.box
            rect = QRectF(self.to_widget(box.left, box.top), self.to_widget(box.right, box.bottom))
            colour = followed.get(person.id)
            if person is hovered and self._colour is not None:
                painter.fillRect(rect, _transparent(self._colour, 60))
                painter.setPen(QPen(QColor(self._colour), 6))
                painter.drawRect(rect)
            if colour is None:
                painter.setPen(QPen(QColor(255, 255, 255, 150), 1.5))
                painter.drawRect(rect)
            else:
                names = [target for target in self.targets if target.person == person.id]
                self._paint_marked(painter, rect, colour, names)
        visible = {person.id for person in self.persons}
        for target in self.targets:
            if target.person not in visible:
                at = self.to_widget(*target.position)
                rect = QRectF(at.x() - radius, at.y() - radius, 2 * radius, 2 * radius)
                self._paint_marked(painter, rect, target.colour, [target])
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
        """A box with the names of the moving heads on its top edge."""
        painter.setPen(QPen(QColor(colour), 2.5))
        painter.drawRect(rect)
        font = painter.font()
        font.setBold(True)
        painter.setFont(font)
        left = rect.left() - 1
        for target in targets:
            size = painter.fontMetrics().size(0, target.name)
            tag = QRectF(left, 0, size.width() + 12, size.height() + 4)
            tag.moveBottom(rect.top())
            tag.moveTop(max(tag.top(), 0.0))
            self._tags.append((tag, target.name))
            painter.fillRect(tag, QColor(target.colour))
            painter.setPen(QColor(DARK_TEXT))
            painter.drawText(tag, Qt.AlignmentFlag.AlignCenter, target.name)
            left = tag.right() + 2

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


@cache
def _cross(colour: str) -> QCursor:
    """A cross in the colour of a moving head, with a dark edge for light pictures."""
    pixmap = QPixmap(CURSOR_SIZE, CURSOR_SIZE)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    middle, gap, end = CURSOR_SIZE // 2, 4, CURSOR_SIZE // 2 - 3
    for shown, width in ((DARK_TEXT, 6), (colour, 3)):
        painter.setPen(QPen(QColor(shown), width))
        for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            painter.drawLine(
                *(middle + x * gap, middle + y * gap, middle + x * end, middle + y * end)
            )
    painter.end()
    return QCursor(pixmap, middle, middle)


class OperationView(QWidget):
    """One moving head at a time is selected. The bar and clicks in the picture belong to it."""

    settings_wanted = Signal(str)
    brightness_changed = Signal(str, float)
    card_moved = Signal(str, object)
    arranging_done = Signal()

    def __init__(self, translator: Translator, engine: Engine) -> None:
        super().__init__()
        self._translator = translator
        self._text = translator.text
        self._engine = engine
        self._heads: dict[str, MovingHead] = {}
        self._profiles: Collection[str] = ()
        self._selected: str | None = None
        self._modes: dict[str, Mode] = {}
        """Without an entry, it is automatic."""
        self.video = OperationVideo()
        self.video.clicked.connect(self._click)
        self.layer = CardLayer(translator, self.video)
        self.layer.moved.connect(self.card_moved)
        self.bar = HeadBar(translator)
        self.bar.control_clicked.connect(self._for_selected(self._switch))
        self.bar.settings_clicked.connect(self._for_selected(self.settings_wanted.emit))
        self.bar.mode_clicked.connect(self._choose_mode)
        self.bar.brightness_changed.connect(self._change_brightness)
        self.hint = QLabel()
        self.hint.setStyleSheet(f"color: {MUTED}; padding: 6px 10px")
        self.hint.setMinimumWidth(1)  # A long text must not make the window wider.
        self.done_button = QPushButton(icon("check"), self._text("arrange.done"))
        """Ends the arranging of the cards."""
        self.done_button.clicked.connect(self.arranging_done)
        self.done_button.hide()
        self.detection_status = QLabel()
        """Whether the detection works. Not in the toolbar, which hides what does not fit."""
        self.message = QLabel()
        """For the state of the detection."""
        self.message.setStyleSheet(f"color: {WARNING}; padding: 0 10px 6px 10px")
        self.message.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.video, 1)
        layout.addWidget(self.bar)
        bottom = QHBoxLayout()
        bottom.addWidget(self.hint, 1)
        bottom.addWidget(self.done_button)
        bottom.addWidget(self.detection_status)
        layout.addLayout(bottom)
        layout.addWidget(self.message)
        for index in range(SHORTCUTS):
            shortcut = QShortcut(QKeySequence(Qt.Key.Key_1 + index), self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(lambda index=index: self._press_number(index))

    def set_heads(self, heads: tuple[MovingHead, ...], profiles: Collection[str]) -> None:
        """Show these moving heads. The engine must already know them."""
        self._heads = {head.name: head for head in heads}
        self._profiles = profiles
        if self._selected not in self._heads:
            self._selected = None
        self._modes = {name: mode for name, mode in self._modes.items() if name in self._heads}
        if self.layer.set_heads(heads):
            for name, card in self.layer.cards.items():
                card.engage_clicked.connect(partial(self._switch, name))
                card.light_clicked.connect(partial(self._switch_light, name))
                card.select_clicked.connect(partial(self._select, name))
                card.settings_clicked.connect(partial(self.settings_wanted.emit, name))
        self.refresh()

    def set_arranging(self, on: bool) -> None:
        self.layer.set_arranging(on)
        self.done_button.setVisible(on)
        self.refresh()

    def show_detection(self, rate: int, is_running: bool, is_slow: bool, hardware: str) -> None:
        if is_slow:
            text = self._text("detection.slow", rate=rate)
            style = "background: #b02020; color: white; font-weight: bold; padding: 6px"
        elif is_running:
            text = self._text("detection.good")
            style = f"color: {GOOD}; padding: 6px 10px"
        else:
            text = self._text("detection.none")
            style = f"color: {MUTED}; padding: 6px 10px"
        details = self._text("detection.rate", rate=rate)
        if hardware:
            details += f" ({hardware})"
        self.detection_status.setToolTip(details)
        if text != self.detection_status.text():
            self.detection_status.setText(text)
            self.detection_status.setStyleSheet(style)

    def refresh(self) -> None:
        """Show the current state of the engine."""
        self.layer.arrange()
        targets: list[Target] = []
        shown: Shown | None = None
        for index, (name, card) in enumerate(self.layer.cards.items()):
            status = self._engine.status(name)
            problem = self._problem(name, status.problem)
            state = describe(self._translator, status, problem)
            selected = name == self._selected
            card.show_status(status, state, selected)
            if selected:
                shown = Shown(
                    name=name,
                    colour=self.layer.colours[name],
                    number=index + 1,
                    state=state,
                    engaged=status.engaged,
                    usable=not problem,
                    mode=self._modes.get(name, Mode.AUTOMATIC),
                    brightness=self._engine.settings(name).max_brightness,
                )
            if status.position is not None:
                colour = self.layer.colours[name] if status.light else LIGHT_OFF
                lamp = QPointF(card.lamp) if selected else None
                targets.append(Target(name, status.position, colour, status.person, lamp))
        self.bar.show_head(shown)
        self.video.show_targets(targets)
        self.video.show_grid(self.layer.grid)
        selected_head = self._heads.get(self._selected or "")
        self.video.show_area(() if selected_head is None else selected_head.area)
        can_choose = shown is not None and shown.engaged and not self.layer.is_arranging
        self.video.show_next(
            self._selected,
            shown.colour if shown is not None and can_choose else None,
            Mode.AUTOMATIC if shown is None else shown.mode,
        )
        self.hint.setText(self._hint(shown))

    def _hint(self, shown: Shown | None) -> str:
        if self.layer.is_arranging:
            return self._text("main.hint_arrange")
        if shown is None:
            return self._text("main.hint_select") if self._heads else ""
        if not shown.usable:
            return ""
        if not shown.engaged:
            return self._text("main.hint_engage", name=shown.name)
        key = "automatic" if shown.mode is Mode.AUTOMATIC else "position"
        return self._text(f"main.hint_{key}", name=shown.name)

    def _problem(self, name: str, calibration: str) -> str:
        if self._heads[name].profile not in self._profiles:
            return self._text("card.no_profile")
        return self._text("card.not_calibrated") if calibration else ""

    def _for_selected(self, action: Callable[[str], object]) -> Callable[[], None]:
        def run() -> None:
            if self._selected is not None:
                action(self._selected)

        return run

    def _press_number(self, index: int) -> None:
        names = list(self._heads)
        if index < len(names):
            self._switch(names[index])

    def _switch(self, name: str) -> None:
        """Take or release control."""
        status = self._engine.status(name)
        if status.engaged:
            self._engine.disengage(name)
        elif not self._problem(name, status.problem):
            self._engine.engage(name)
            # The next click in the picture is enough to light a position or a person.
            self._modes.pop(name, None)
            self._select(name)
        self.refresh()

    def release_all(self) -> None:
        self._engine.disengage_all()
        self.refresh()

    def _switch_light(self, name: str) -> None:
        self._engine.set_light(name, not self._engine.status(name).light)
        self.refresh()

    def _select(self, name: str) -> None:
        self._selected = name
        self.video.clear_note()  # It was about the moving head before.
        self.layer.cards[name].raise_()
        self.refresh()

    def _choose_mode(self, mode: Mode) -> None:
        if self._selected is not None:
            self._modes[self._selected] = mode
            self.refresh()

    def _change_brightness(self, value: float) -> None:
        name = self._selected
        if name is not None:
            settings = replace(self._engine.settings(name), max_brightness=value)
            self._engine.change_settings(name, settings)
            self.brightness_changed.emit(name, value)
            self.refresh()

    def _click(self, x: float, y: float) -> None:
        other = None if self.layer.is_arranging else self.video.name_at(x, y)
        if other is not None:
            self._select(other)
            return
        reason = self._choose_target(x, y)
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
        name = self._selected
        if name is None:
            return self._text("click.not_engaged")
        status = self._engine.status(name)
        if not status.engaged:
            return self._problem(name, status.problem) or self._text("click.not_engaged")
        person = None
        if self._modes.get(name, Mode.AUTOMATIC) is Mode.AUTOMATIC:
            person = self.video.person_at(x, y)
        if person is None:
            return "" if self._engine.go_to(name, x, y) else self._text("click.outside")
        # The person can also have gone since the picture was drawn.
        followed = self._engine.follow(name, person.id)
        return "" if followed else self._text("click.person_not_possible")
