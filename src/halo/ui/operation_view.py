"""The main view during operation: the device bar above the camera picture."""

import math
from collections.abc import Collection
from dataclasses import dataclass
from functools import partial

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from halo.core.devices import MovingHead
from halo.core.engine import Engine
from halo.core.interfaces import Person
from halo.ui.device_bar import DeviceBar, Mode
from halo.ui.i18n import Translator
from halo.ui.video_view import VideoView

TARGET_RADIUS = 14


@dataclass(frozen=True)
class Target:
    """Where a wash is aimed at."""

    name: str
    position: tuple[float, float]
    selected: bool


class OperationVideo(VideoView):
    def __init__(self) -> None:
        super().__init__()
        self._targets: list[Target] = []
        self.persons: list[Person] = []
        self.followed: set[int] = set()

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
        if targets != self._targets:
            self._targets = targets
            self.update()

    def paint_overlay(self, painter: QPainter) -> None:
        for person in self.persons:
            box = person.box
            is_followed = person.id in self.followed
            colour = QColor(240, 160, 32) if is_followed else QColor(120, 220, 255)
            painter.setPen(QPen(colour, 4 if is_followed else 2))
            corners = (box.left, box.top), (box.right, box.bottom)
            painter.drawRect(QRectF(*(self.to_widget(*corner) for corner in corners)))
        for target in self._targets:
            at = self.to_widget(*target.position)
            colour = QColor(240, 160, 32) if target.selected else QColor(255, 255, 255)
            for pen in (QPen(Qt.GlobalColor.black, 5), QPen(colour, 2)):
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(at, TARGET_RADIUS, TARGET_RADIUS)
                painter.drawLine(at - QPointF(5, 0), at + QPointF(5, 0))
                painter.drawLine(at - QPointF(0, 5), at + QPointF(0, 5))
            self.paint_label(painter, at, TARGET_RADIUS + 4, target.name)


class OperationView(QWidget):
    """One moving head at a time is selected. Clicks in the picture belong to it."""

    settings_wanted = Signal(str)

    def __init__(self, translator: Translator, engine: Engine) -> None:
        super().__init__()
        self._text = translator.text
        self._engine = engine
        self._heads: dict[str, MovingHead] = {}
        self._profiles: Collection[str] = ()
        self._selected: str | None = None
        self._modes: dict[str, Mode] = {}
        self._active: set[str] = set()
        self.bar = DeviceBar(translator)
        self.video = OperationVideo()
        self.video.clicked.connect(self._click)
        self._hint = QLabel()
        self._hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout = QVBoxLayout(self)
        self.detection_status = QLabel()
        """The rate of the detection, at the top right."""
        top = QHBoxLayout()
        top.addWidget(self.bar, 1)
        top.addWidget(
            self.detection_status, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight
        )
        layout.addLayout(top)
        layout.addWidget(self.video, 1)
        self.message = QLabel()
        """For the state of the detection."""
        self.message.setStyleSheet("color: #e08000")
        self.message.setWordWrap(True)
        layout.addWidget(self._hint)
        layout.addWidget(self.message)

    def set_heads(self, heads: tuple[MovingHead, ...], profiles: Collection[str]) -> None:
        """Show these moving heads. The engine must already know them."""
        old, self._heads = list(self._heads), {head.name: head for head in heads}
        self._profiles = profiles
        if self._selected not in self._heads:
            self._selected = None
        self._modes = {name: mode for name, mode in self._modes.items() if name in self._heads}
        if list(self._heads) != old:
            self.bar.set_names(self._heads)
            for name, card in self.bar.cards.items():
                card.engage_clicked.connect(partial(self._switch, name))
                card.select_clicked.connect(partial(self._select, name))
                card.mode_clicked.connect(partial(self._choose_mode, name))
                card.settings_clicked.connect(partial(self.settings_wanted.emit, name))
                card.off_clicked.connect(partial(self._switch_off, name))
        self.refresh()

    def show_detection_rate(self, rate: int, is_slow: bool, hardware: str) -> None:
        key = "detection.slow" if is_slow else "detection.rate"
        text = self._text(key, rate=rate)
        if hardware:
            text += f" ({hardware})"
        if text != self.detection_status.text():
            self.detection_status.setText(text)
            self.detection_status.setStyleSheet(
                "background: #e08000; color: black; font-weight: bold; padding: 6px"
                if is_slow
                else "padding: 6px"
            )

    def refresh(self) -> None:
        """Show the current state of the engine."""
        targets: list[Target] = []
        followed: set[int] = set()
        for name, card in self.bar.cards.items():
            status = self._engine.status(name)
            if name in self._active and not status.active:
                # The wash has gone out. Choose again before a click lights it.
                self._modes.pop(name, None)
            if status.active:
                self._active.add(name)
            else:
                self._active.discard(name)
            selected = name == self._selected
            card.show_status(
                status, self._problem(name, status.problem), selected, self._modes.get(name)
            )
            if status.person is not None:
                followed.add(status.person)
            if status.position is not None:
                targets.append(Target(name, status.position, selected))
        self.video.show_targets(targets)
        self.video.followed = followed
        selected_head = self._heads.get(self._selected or "")
        self.video.show_area(() if selected_head is None else selected_head.area)
        mode = self._modes.get(self._selected or "")
        hints = {Mode.POSITION: "main.hint_position", Mode.PERSON: "main.hint_person"}
        self._hint.setText("" if mode is None else self._text(hints[mode]))

    def _problem(self, name: str, calibration: str) -> str:
        if self._heads[name].profile not in self._profiles:
            return self._text("card.no_profile")
        return self._text("card.not_calibrated") if calibration else ""

    def _switch(self, name: str) -> None:
        if self._engine.status(name).engaged:
            self._engine.disengage(name)
            self._modes.pop(name, None)
        else:
            self._engine.engage(name)
            self._selected = name
        self.refresh()

    def _select(self, name: str) -> None:
        self._selected = name
        self.refresh()

    def _choose_mode(self, name: str, mode: Mode) -> None:
        self._selected = name
        self._modes[name] = mode
        self.refresh()

    def _switch_off(self, name: str) -> None:
        self._engine.switch_off(name)
        self.refresh()

    def _click(self, x: float, y: float) -> None:
        name = self._selected
        if name is None or name not in self._modes:
            return
        if self._modes[name] is Mode.POSITION:
            self._engine.go_to(name, x, y)
        else:
            person = self.video.person_at(x, y)
            if person is not None:
                self._engine.follow(name, person.id)
        self.refresh()
