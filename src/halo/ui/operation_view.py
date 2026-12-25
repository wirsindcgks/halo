"""The main view during operation: the cards of the moving heads on top of the camera picture."""

import math
from collections.abc import Collection, Mapping
from dataclasses import dataclass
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
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from halo.core.devices import MovingHead
from halo.core.engine import Engine
from halo.core.interfaces import Person
from halo.ui.card_layer import CardLayer
from halo.ui.head_card import SHORTCUTS, Mode
from halo.ui.i18n import Translator
from halo.ui.theme import LIGHT_OFF, MUTED, WARNING
from halo.ui.video_view import VideoView

LAMP_WIDTH = 4


@dataclass(frozen=True)
class Target:
    """Where a wash is aimed at."""

    name: str
    position: tuple[float, float]
    colour: str
    lamp: QPointF
    """Where its light comes from, in the widget."""


class OperationVideo(VideoView):
    def __init__(self) -> None:
        super().__init__()
        self.targets: list[Target] = []
        self.persons: list[Person] = []
        self.followed: dict[int, str] = {}
        """The colour of each person a wash follows."""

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

    def show_targets(self, targets: list[Target], followed: Mapping[int, str]) -> None:
        if targets != self.targets or followed != self.followed:
            self.targets = targets
            self.followed = dict(followed)
            self.update()

    def paint_overlay(self, painter: QPainter) -> None:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for person in self.persons:
            box = person.box
            colour = self.followed.get(person.id)
            pen = (
                QPen(QColor(255, 255, 255, 150), 1.5)
                if colour is None
                else QPen(QColor(colour), 2.5)
            )
            painter.setPen(pen)
            corners = (box.left, box.top), (box.right, box.bottom)
            painter.drawRect(QRectF(*(self.to_widget(*corner) for corner in corners)))
        radius = max(self.picture_rect().width() * 0.022, 10.0)
        for target in self.targets:
            self._paint_light(painter, target, radius)
        for target in self.targets:
            at = self.to_widget(*target.position)
            self.paint_label(painter, at, radius + 4, target.name)

    def _paint_light(self, painter: QPainter, target: Target, radius: float) -> None:
        """A cone from the lamp to a circle at the target."""
        at = self.to_widget(*target.position)
        circle = QPainterPath()
        circle.addEllipse(at, radius, radius)
        way = at - target.lamp
        length = math.hypot(way.x(), way.y())
        if length > radius:
            across = QPointF(-way.y(), way.x()) / length
            start, end = across * LAMP_WIDTH, across * radius
            cone = QPainterPath()
            cone.addPolygon(
                QPolygonF([target.lamp + start, at + end, at - end, target.lamp - start])
            )
            cone.closeSubpath()
            gradient = QLinearGradient(target.lamp, at)
            gradient.setColorAt(0, _transparent(target.colour, 180))
            gradient.setColorAt(1, _transparent(target.colour, 60))
            painter.fillPath(cone.subtracted(circle), gradient)
        painter.fillPath(circle, _transparent(target.colour, 80))
        painter.strokePath(circle, QPen(QColor(target.colour), 2.5))


def _transparent(colour: str, alpha: int) -> QColor:
    result = QColor(colour)
    result.setAlpha(alpha)
    return result


class OperationView(QWidget):
    """One moving head at a time is selected. Clicks in the picture belong to it."""

    settings_wanted = Signal(str)
    card_moved = Signal(str, object)

    def __init__(self, translator: Translator, engine: Engine) -> None:
        super().__init__()
        self._text = translator.text
        self._engine = engine
        self._heads: dict[str, MovingHead] = {}
        self._profiles: Collection[str] = ()
        self._selected: str | None = None
        self._is_open = False
        """Whether the card of the selected moving head shows all buttons."""
        self._modes: dict[str, Mode] = {}
        self._active: set[str] = set()
        self.video = OperationVideo()
        self.video.clicked.connect(self._click)
        self.layer = CardLayer(translator, self.video)
        self.layer.moved.connect(self.card_moved)
        self.hint = QLabel()
        self.hint.setStyleSheet(f"color: {MUTED}; padding: 6px 10px")
        self.hint.setMinimumWidth(1)  # A long text must not make the window wider.
        self.detection_status = QLabel()
        """The rate of the detection. Not in the toolbar, which hides what does not fit."""
        self.message = QLabel()
        """For the state of the detection."""
        self.message.setStyleSheet(f"color: {WARNING}; padding: 0 10px 6px 10px")
        self.message.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.video, 1)
        bottom = QHBoxLayout()
        bottom.addWidget(self.hint, 1)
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
                card.mode_clicked.connect(partial(self._choose_mode, name))
                card.settings_clicked.connect(partial(self.settings_wanted.emit, name))
        self.refresh()

    def set_arranging(self, on: bool) -> None:
        self.layer.set_arranging(on)
        self.refresh()

    def show_detection_rate(self, rate: int, is_slow: bool, hardware: str) -> None:
        key = "detection.slow" if is_slow else "detection.rate"
        text = self._text(key, rate=rate)
        if hardware:
            text += f" ({hardware})"
        if text != self.detection_status.text():
            self.detection_status.setText(text)
            self.detection_status.setStyleSheet(
                "background: #b02020; color: white; font-weight: bold; padding: 6px"
                if is_slow
                else f"color: {MUTED}; padding: 6px"
            )

    def refresh(self) -> None:
        """Show the current state of the engine."""
        targets: list[Target] = []
        followed: dict[int, str] = {}
        for name, card in self.layer.cards.items():
            status = self._engine.status(name)
            if name in self._active and not status.active:
                # The target has ended. Choose again before a click lights it.
                self._modes.pop(name, None)
            if status.active:
                self._active.add(name)
            else:
                self._active.discard(name)
            problem = self._problem(name, status.problem)
            selected = name == self._selected
            is_open = selected and self._is_open
            card.show_status(status, problem, selected, is_open, self._modes.get(name))
            colour = self.layer.colours[name] if status.light else LIGHT_OFF
            if status.person is not None and followed.get(status.person, LIGHT_OFF) == LIGHT_OFF:
                followed[status.person] = colour  # A lit wash counts more than a dark one.
            if status.position is not None:
                targets.append(Target(name, status.position, colour, QPointF(card.lamp)))
        self.layer.arrange()
        self.video.show_targets(targets, followed)
        selected_head = self._heads.get(self._selected or "")
        self.video.show_area(() if selected_head is None else selected_head.area)
        self.hint.setText(self._hint())

    def _hint(self) -> str:
        if self.layer.is_arranging:
            return self._text("main.hint_arrange")
        name = self._selected
        if name is None:
            return self._text("main.hint_select") if self._heads else ""
        status = self._engine.status(name)
        if self._problem(name, status.problem):
            return ""
        if not status.engaged:
            return self._text("main.hint_engage", name=name)
        mode = self._modes.get(name)
        if mode is None:
            return self._text("main.hint_choose", name=name)
        return self._text(
            "main.hint_position" if mode is Mode.POSITION else "main.hint_person", name=name
        )

    def _problem(self, name: str, calibration: str) -> str:
        if self._heads[name].profile not in self._profiles:
            return self._text("card.no_profile")
        return self._text("card.not_calibrated") if calibration else ""

    def _press_number(self, index: int) -> None:
        names = list(self._heads)
        if index < len(names):
            self._switch(names[index])

    def _switch(self, name: str) -> None:
        status = self._engine.status(name)
        if status.engaged:
            self._engine.disengage(name)
            self._modes.pop(name, None)
        elif not self._problem(name, status.problem):
            self._engine.engage(name)
            # So that the next click in the picture is enough to light a position.
            self._modes[name] = Mode.POSITION
            self._make_target(name)
        self.refresh()

    def _switch_light(self, name: str) -> None:
        self._engine.set_light(name, not self._engine.status(name).light)
        self.refresh()

    def _select(self, name: str) -> None:
        """Open the card. A second click makes it small again, to free the picture."""
        self._is_open = self._selected != name or not self._is_open
        self._selected = name
        self.layer.cards[name].raise_()
        self.refresh()

    def _make_target(self, name: str) -> None:
        """Clicks in the picture belong to this moving head now. Its card stays as it is."""
        if self._selected != name:
            self._selected = name
            self._is_open = False
        self.layer.cards[name].raise_()

    def _choose_mode(self, name: str, mode: Mode) -> None:
        self._make_target(name)
        self._modes[name] = mode
        self.refresh()

    def _click(self, x: float, y: float) -> None:
        name = self._selected
        if name is None or name not in self._modes or self.layer.is_arranging:
            return
        if self._modes[name] is Mode.POSITION:
            self._engine.go_to(name, x, y)
        else:
            person = self.video.person_at(x, y)
            if person is not None:
                self._engine.follow(name, person.id)
        self.refresh()
