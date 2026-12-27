"""The main view during operation: the cards of the moving heads on top of the camera
picture, and the bar for the selected one."""

import math
from collections.abc import Callable, Collection
from dataclasses import dataclass, replace
from functools import partial

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QShortcut,
)
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from halo.core.devices import MovingHead
from halo.core.engine import Engine
from halo.core.interfaces import Person
from halo.ui.card_layer import CardLayer
from halo.ui.head_bar import SHORTCUTS, HeadBar, Mode, Shown
from halo.ui.head_card import describe
from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.theme import DARK_TEXT, GOOD, LIGHT_OFF, MUTED, WARNING
from halo.ui.video_view import VideoView

LAMP_WIDTH = 4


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

    def paint_overlay(self, painter: QPainter) -> None:
        radius = max(self.picture_rect().width() * 0.022, 10.0)
        for target in self.targets:
            if target.lamp is not None:
                self._paint_cone(painter, target, target.lamp, radius)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        followed = self.followed
        for person in self.persons:
            box = person.box
            rect = QRectF(self.to_widget(box.left, box.top), self.to_widget(box.right, box.bottom))
            colour = followed.get(person.id)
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
        selected_head = self._heads.get(self._selected or "")
        self.video.show_area(() if selected_head is None else selected_head.area)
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
            self._selected = name
            self.layer.cards[name].raise_()
        self.refresh()

    def release_all(self) -> None:
        self._engine.disengage_all()
        self.refresh()

    def _switch_light(self, name: str) -> None:
        self._engine.set_light(name, not self._engine.status(name).light)
        self.refresh()

    def _select(self, name: str) -> None:
        self._selected = name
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
        name = self._selected
        if name is None or self.layer.is_arranging:
            return
        person = None
        if self._modes.get(name, Mode.AUTOMATIC) is Mode.AUTOMATIC:
            person = self.video.person_at(x, y)
        if person is None:
            self._engine.go_to(name, x, y)
        else:
            self._engine.follow(name, person.id)
        self.refresh()
