"""The window and the pictures of the simulated stage."""

import socket
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import QEvent, QEventLoop, Qt, QTimer
from PySide6.QtGui import QFocusEvent, QKeyEvent
from PySide6.QtWidgets import QApplication
from pythonosc.osc_message_builder import OscMessageBuilder

from halo.config.model import Config
from halo.config.schema import from_data, read_yaml
from halo.tools.osc_monitor import OscReceiver
from halo.tools.stage.__main__ import main, parse_arguments
from halo.tools.stage.geometry import Camera, aim
from halo.tools.stage.renderer import OffscreenRenderer, RendererError, use_opengl
from halo.tools.stage.rtsp import RtspServer
from halo.tools.stage.shapes import FIGURES, load_figure
from halo.tools.stage.simulation import Mode, Simulation
from halo.tools.stage.window import StageWindow
from halo.ui.i18n import Translator


@pytest.fixture
def window(qapp: QApplication) -> Iterator[StageWindow]:
    window = StageWindow(Translator("en"), OscReceiver(0), RtspServer(0), Camera())
    yield window
    window.close()


def wait_for(done: Callable[[], bool]) -> None:
    loop = QEventLoop()
    timer = QTimer()
    timer.timeout.connect(lambda: loop.quit() if done() or time.perf_counter() > end else None)
    end = time.perf_counter() + 5
    timer.start(10)
    loop.exec()
    assert done()


def press(window: StageWindow, key: Qt.Key, is_down: bool = True) -> None:
    kind = QEvent.Type.KeyPress if is_down else QEvent.Type.KeyRelease
    QApplication.sendEvent(window.view, QKeyEvent(kind, key, Qt.KeyboardModifier.NoModifier))


def test_osc_messages_reach_the_moving_heads(window: StageWindow) -> None:
    message = OscMessageBuilder("/fixture/W2/overrides/dimmer")
    message.add_arg(0.5, "f")
    wait_for(lambda: bool(window.status.text()))
    port = int(window.status.text().split("OSC: port ")[1].split("\n")[0])
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
        sender.sendto(b"nonsense", ("127.0.0.1", port))
        sender.sendto(message.build().dgram, ("127.0.0.1", port))
    wait_for(lambda: window.simulation.heads[1].dimmer == 0.5)
    wait_for(lambda: "W2: pan 0°, tilt 0°, zoom 20°, 50 %" in window.status.text())


def test_arrow_keys_move_only_persons_set_to_them(window: StageWindow) -> None:
    window.count_box.setCurrentIndex(1)
    first, second = window.simulation.persons
    window.mode_boxes[1].setCurrentIndex(window.mode_boxes[1].findData(Mode.MANUAL))
    places = (first.x, second.x, second.y)
    press(window, Qt.Key.Key_Right)
    press(window, Qt.Key.Key_Up)
    wait_for(lambda: second.x > places[1] and second.y > places[2])
    assert first.x == places[0]
    press(window, Qt.Key.Key_Up, is_down=False)
    assert second.steering == (1, 0)
    # Another window gets the focus while the key is down.
    QApplication.sendEvent(window.view, QFocusEvent(QEvent.Type.FocusOut))
    assert second.steering == (0, 0)


def test_number_of_persons_and_their_modes(window: StageWindow) -> None:
    assert len(window.simulation.persons) == 1
    assert [box.isEnabled() for box in window.mode_boxes] == [True, False, False]
    window.mode_boxes[2].setCurrentIndex(window.mode_boxes[2].findData(Mode.PATH))
    window.count_box.setCurrentIndex(2)
    modes = [person.mode for person in window.simulation.persons]
    assert modes == [Mode.STAND, Mode.STAND, Mode.PATH]


def test_missing_opengl_is_reported(window: StageWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(window.view, "isValid", lambda: False)
    window.show()
    wait_for(lambda: "cannot be drawn on this computer" in window.status.text())


def test_options() -> None:
    options, camera = parse_arguments([])
    assert (options.osc_port, options.rtsp_port) == (21600, 8554)
    assert tuple(camera.position) == (0, -2.5, 7.5)
    _, camera = parse_arguments(["--camera-distance", "7", "--camera-height", "6"])
    assert tuple(camera.position) == (0, -7, 6)
    with pytest.raises(SystemExit):
        parse_arguments(["--camera-distance", "0"])


def test_configuration_for_another_camera(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "halo.yaml"
    options = ["--camera-distance", "7", "--rtsp-port", "9000", "--write-config", str(path)]
    monkeypatch.setattr(sys, "argv", ["stage", *options])
    assert main() == 0
    config = from_data(Config, read_yaml(path))
    assert config.video.address == "rtsp://127.0.0.1:9000/stage"
    assert [head.name for head in config.heads] == ["W1", "W2"]


@pytest.mark.parametrize("name", FIGURES)
def test_figures_are_people_who_stand_on_the_floor(name: str) -> None:
    figure = load_figure(name)
    assert len(figure.poses) == 17
    assert figure.texture.exists()
    for pose in figure.poses:
        assert pose[:, 2].min() == pytest.approx(0, abs=0.01)
        assert 1.6 < pose[:, 2].max() < 1.9
        assert np.linalg.norm(pose[:, 3:6], axis=1) == pytest.approx(1, abs=0.01)
    assert figure.triangles.max() < len(figure.poses[0])


@pytest.fixture(scope="module")
def renderer(qapp: QApplication) -> OffscreenRenderer:
    use_opengl()
    try:
        return OffscreenRenderer()
    except RendererError as error:
        pytest.skip(str(error))


def test_camera_sees_the_light_where_it_should_be(renderer: OffscreenRenderer) -> None:
    simulation, camera = Simulation(), Camera()
    dark = renderer.camera_picture(simulation, camera).astype(int)
    assert dark.shape == (1080, 1920, 3)
    head = simulation.heads[1]
    target = np.array([2.0, 3.0, 0.8])
    pan, tilt = aim(head.position, target)
    for name, value in (("pan", pan), ("tilt", tilt), ("zoom", 12), ("dimmer", 1)):
        head.set(name, value)
    simulation.step(5)
    brighter = (renderer.camera_picture(simulation, camera).astype(int) - dark).mean(axis=2)
    [x, y] = (camera.project(target)[0] * (1920, 1080)).astype(int)
    assert brighter[y - 10 : y + 10, x - 10 : x + 10].mean() > 40
    [x, y] = (camera.project(np.array([-4.0, 1.0, 0.8]))[0] * (1920, 1080)).astype(int)
    assert abs(brighter[y - 10 : y + 10, x - 10 : x + 10].mean()) < 3


def test_pictures_of_a_calm_stage_differ_like_those_of_a_real_camera(
    renderer: OffscreenRenderer,
) -> None:
    """Halo takes a picture that never changes for a frozen camera."""
    simulation, camera = Simulation(), Camera()
    first = renderer.camera_picture(simulation, camera)
    assert (first != renderer.camera_picture(simulation, camera)).mean() > 0.2
