"""Operates the main window like a person at the lighting desk."""

import time
from collections.abc import Callable
from pathlib import Path

import numpy as np
from fakes import FakeLightOutput
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from halo.config.model import Config
from halo.config.store import ConfigStore
from halo.core.devices import CalibrationPoint, MovingHead
from halo.core.interfaces import DetectorError, Frame, PersonDetector
from halo.core.settings import AdvancedSettings, WashSettings
from halo.ui.head_bar import HeadBar
from halo.ui.head_card import HeadCard
from halo.ui.i18n import Translator
from halo.ui.main_window import MainWindow

FAST = WashSettings(wait_time=0, fade_in=0, fade_out=0)
POINTS = tuple(CalibrationPoint(x, y, 100 * x, 50 * y, 20) for x in (0, 1) for y in (0, 1))
AREA = ((0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8))
A = MovingHead("A", points=POINTS, area=AREA, settings=FAST, profile="Lightkey")
B = MovingHead("B", points=POINTS, settings=FAST, profile="Lightkey")


class Operator:
    def __init__(self, directory: Path, *heads: MovingHead) -> None:
        self.output = FakeLightOutput()
        self.detector: PersonDetector | None = None
        self.window = MainWindow(
            Translator("en"),
            ConfigStore(directory),
            lambda _: self.output,
            self._load,
            recordings=directory / "recordings",
        )
        self.window.change_config(Config(heads=heads))
        self.window.resize(1000, 700)
        self.window.show()
        self.picture = Frame(np.zeros((90, 160, 3), dtype=np.uint8), 0.0)
        self.refresh()

    def _load(self, settings: AdvancedSettings, directory: Path) -> PersonDetector:
        if self.detector is None:
            raise DetectorError("no model here")
        return self.detector

    def refresh(self) -> None:
        self.window.refresh()
        self.window.video.show_frame(self.picture)

    def card(self, name: str) -> HeadCard:
        self.refresh()
        return self.window.cards.cards[name]

    def bar(self) -> HeadBar:
        self.refresh()
        return self.window.bar

    def click(self, x: float, y: float) -> None:
        self.refresh()
        at = self.window.video.to_widget(x, y).toPoint()
        QTest.mouseClick(self.window.video, Qt.MouseButton.LeftButton, pos=at)
        self.refresh()

    def point_at(self, x: float, y: float) -> None:
        """Moves the mouse in the picture. `QTest.mouseMove` moves the real pointer, and on some
        computers the event comes too late or never."""
        self.refresh()
        view = self.window.video
        at = QPointF(view.to_widget(x, y).toPoint())
        none = Qt.MouseButton.NoButton
        keys = Qt.KeyboardModifier.NoModifier
        everywhere = QPointF(view.mapToGlobal(at))
        event = QMouseEvent(QEvent.Type.MouseMove, at, everywhere, none, none, keys)
        QApplication.sendEvent(view, event)

    def wait_for(self, condition: Callable[[], bool]) -> None:
        end = time.perf_counter() + 3
        while not condition():
            assert time.perf_counter() < end, "timed out"
            QTest.qWait(10)

    def last_pan(self, name: str) -> float | None:
        return next((v.pan for n, v in reversed(self.output.sent) if n == name), None)

    def last_dimmer(self, name: str) -> float | None:
        return next((v.dimmer for n, v in reversed(self.output.sent) if n == name), None)


type Make = Callable[..., Operator]
