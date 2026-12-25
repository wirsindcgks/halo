"""The window of the simulated stage. It connects the simulation, the camera and Halo's messages."""

import math
import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QFocusEvent, QKeyEvent, QMouseEvent, QWheelEvent
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from halo.tools.osc_monitor import OscReceiver
from halo.tools.stage.configuration import halo_configuration, write_configuration
from halo.tools.stage.geometry import Camera, look, perspective
from halo.tools.stage.renderer import Look, Renderer, RendererError
from halo.tools.stage.rtsp import RtspServer
from halo.tools.stage.simulation import MAX_PERSONS, Mode, Simulation
from halo.ui.i18n import Translator

INTERVAL_MS = 40
"""25 pictures per second, like the camera."""
LONGEST_STEP = 0.2
"""After a pause, for example of a sleeping computer, the simulation goes on from where it was."""
_CENTRE = np.array([0.0, 2.0, 2.6])
_VIEWS = {"hall": (0.0, 8.0, 17.0), "side": (55.0, 14.0, 17.0), "above": (0.0, 85.0, 15.0)}
"""Turned to the right, height (both in degrees) and distance."""
_KEYS = {
    Qt.Key.Key_Left: (-1, 0),
    Qt.Key.Key_Right: (1, 0),
    Qt.Key.Key_Up: (0, 1),
    Qt.Key.Key_Down: (0, -1),
}


class StageView(QOpenGLWidget):
    """Drag to turn, use the wheel to come closer. The keys control a person."""

    def __init__(self, simulation: Simulation, camera: Camera) -> None:
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(480, 270)
        self.work_light = 0.35
        self._problem = ""
        self._simulation = simulation
        self._camera = camera
        self._renderer: Renderer | None = None
        self._through_camera = False
        self._turn, self._height, self._distance = _VIEWS["side"]
        self._dragged_from = QPointF()
        self._pressed: set[int] = set()

    @property
    def problem(self) -> str:
        """Why nothing can be drawn, or empty."""
        if self.isVisible() and not self.isValid():  # Without OpenGL, Qt never calls initializeGL.
            return "OpenGL is not available"
        return self._problem

    def show_from(self, name: str) -> None:
        """One of `_VIEWS`, or "camera"."""
        self._through_camera = name == "camera"
        if not self._through_camera:
            self._turn, self._height, self._distance = _VIEWS[name]
        self.update()

    def publish(self, server: RtspServer) -> None:
        """Show what the camera sees to the viewers of the server."""
        if self._renderer is not None:
            self.makeCurrent()
            server.publish(
                self._renderer.camera_picture(self._simulation, self._camera, self.work_light)
            )
            self.doneCurrent()

    def initializeGL(self) -> None:
        try:
            self._renderer = Renderer()
        except RendererError as error:
            self._problem = str(error)

    def paintGL(self) -> None:
        if self._renderer is None:
            return
        ratio = self.devicePixelRatioF()
        size = max(round(self.width() * ratio), 1), max(round(self.height() * ratio), 1)
        self._renderer.draw(
            self._simulation,
            self._camera,
            self._look(size[0] / size[1]),
            size,
            self.defaultFramebufferObject(),
            hide_camera=self._through_camera,
        )

    def _look(self, aspect: float) -> Look:
        if self._through_camera:
            # Show at least what the camera sees, whatever shape the window has.
            half_width = self._camera.half_width * max(aspect / self._camera.aspect, 1)
            return Look(self._camera.view, perspective(half_width, aspect), self.work_light)
        turn, height = math.radians(self._turn), math.radians(self._height)
        way = np.array(
            [
                math.sin(turn) * math.cos(height),
                -math.cos(turn) * math.cos(height),
                math.sin(height),
            ]
        )
        view = look(_CENTRE + way * self._distance, -way)
        return Look(view, perspective(0.55, aspect), self.work_light)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self._dragged_from = event.position()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        way = event.position() - self._dragged_from
        self._dragged_from = event.position()
        self._turn -= way.x() * 0.3
        self._height = min(max(self._height + way.y() * 0.3, -5), 89)
        self.update()

    def wheelEvent(self, event: QWheelEvent) -> None:
        closer = 0.999 ** event.angleDelta().y()
        self._distance = min(max(self._distance * closer, 3), 40)
        self.update()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        self._change_key(event, is_pressed=True)

    def keyReleaseEvent(self, event: QKeyEvent) -> None:
        self._change_key(event, is_pressed=False)

    def focusOutEvent(self, event: QFocusEvent) -> None:
        # The release of the keys goes to another window.
        self._pressed.clear()
        self._steer()
        super().focusOutEvent(event)

    def _change_key(self, event: QKeyEvent, is_pressed: bool) -> None:
        if event.key() not in _KEYS:
            event.ignore()
        elif not event.isAutoRepeat():
            (self._pressed.add if is_pressed else self._pressed.discard)(event.key())
            self._steer()

    def _steer(self) -> None:
        ways = [way for key, way in _KEYS.items() if key in self._pressed]
        steering = (float(sum(x for x, _ in ways)), float(sum(y for _, y in ways)))
        for person in self._simulation.persons:
            person.steering = steering


class StageWindow(QMainWindow):
    def __init__(
        self, translator: Translator, receiver: OscReceiver, server: RtspServer, camera: Camera
    ) -> None:
        super().__init__()
        self.simulation = Simulation()
        self._translator = translator
        self._receiver = receiver
        self._server = server
        self._camera = camera
        self._last = time.perf_counter()
        self.setWindowTitle(translator.text("stage.title"))
        self.resize(1280, 720)

        self.view = StageView(self.simulation, camera)
        self.view_box = self._box(
            {n: f"stage.view_{n}" for n in ("side", "hall", "above", "camera")}
        )
        self.view_box.currentIndexChanged.connect(
            lambda: self.view.show_from(self.view_box.currentData())
        )
        self.count_box = self._box({n: "" for n in range(1, MAX_PERSONS + 1)})
        self.count_box.currentIndexChanged.connect(self._change_persons)
        modes = {mode: f"stage.mode_{mode.name.lower()}" for mode in Mode}
        self.mode_boxes = [self._box(modes) for _ in range(MAX_PERSONS)]
        for box in self.mode_boxes:
            box.currentIndexChanged.connect(self._change_persons)
        light = QSlider(Qt.Orientation.Horizontal)
        light.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        light.setRange(0, 100)
        light.setValue(round(self.view.work_light * 100))
        light.valueChanged.connect(self._change_light)
        save = QPushButton(translator.text("stage.save"))
        save.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        save.clicked.connect(self._save)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        keys = QLabel(translator.text("stage.keys"))
        keys.setWordWrap(True)

        form = QFormLayout()
        form.addRow(translator.text("stage.view"), self.view_box)
        form.addRow(translator.text("stage.persons"), self.count_box)
        for number, box in enumerate(self.mode_boxes, 1):
            form.addRow(translator.text("stage.person", number=number), box)
        form.addRow(translator.text("stage.work_light"), light)
        side = QVBoxLayout()
        side.addLayout(form)
        side.addWidget(keys)
        side.addWidget(save)
        side.addWidget(self.status)
        side.addStretch()
        panel = QWidget()
        panel.setLayout(side)
        panel.setFixedWidth(290)
        both = QHBoxLayout()
        both.addWidget(self.view, 1)
        both.addWidget(panel)
        centre = QWidget()
        centre.setLayout(both)
        self.setCentralWidget(centre)
        self.view.setFocus()
        self._change_persons()

        timer = QTimer(self)
        timer.setTimerType(Qt.TimerType.PreciseTimer)
        timer.timeout.connect(self._advance)
        timer.start(INTERVAL_MS)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._receiver.close()
        self._server.close()
        super().closeEvent(event)

    def _box(self, entries: dict[Mode, str] | dict[str, str] | dict[int, str]) -> QComboBox:
        box = QComboBox()
        # Without the focus, so that the arrow keys always control the person.
        box.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for value, key in entries.items():
            box.addItem(self._translator.text(key) if key else str(value), value)
        return box

    def _advance(self) -> None:
        for message in self._receiver.receive():
            self.simulation.handle(message.address, message.values)
        now = time.perf_counter()
        self.simulation.step(min(now - self._last, LONGEST_STEP))
        self._last = now
        if self._server.has_viewers:
            self.view.publish(self._server)
        self.view.update()
        self._show_status()

    def _show_status(self) -> None:
        text = self._translator.text
        connected = "stage.connected" if self._server.has_viewers else "stage.not_connected"
        lines = [
            text("stage.camera", port=self._server.port, state=text(connected)),
            text("stage.osc", port=self._receiver.port),
            "",
        ]
        for head in self.simulation.heads:
            lines.append(
                text(
                    "stage.head",
                    name=head.device.name,
                    pan=round(head.pan),
                    tilt=round(head.tilt),
                    zoom=round(head.zoom),
                    dimmer=round(head.dimmer * 100),
                )
            )
        if self.view.problem:
            lines = [text("stage.no_opengl", problem=self.view.problem)]
        self.status.setText("\n".join(lines))

    def _change_persons(self) -> None:
        self.simulation.person_count = self.count_box.currentData()
        for i, box in enumerate(self.mode_boxes):
            box.setEnabled(i < self.simulation.person_count)
        for person, box in zip(self.simulation.persons, self.mode_boxes, strict=False):
            person.mode = box.currentData()

    def _change_light(self, percent: int) -> None:
        self.view.work_light = percent / 100

    def _save(self) -> None:
        text = self._translator.text
        name, _ = QFileDialog.getSaveFileName(
            self, text("stage.save"), "stage-simulation.yaml", "YAML (*.yaml)"
        )
        if not name:
            return
        try:
            write_configuration(halo_configuration(self._camera, self._server.port), Path(name))
        except OSError as error:
            QMessageBox.critical(self, text("stage.title"), str(error))
