"""What the parts of Halo report to the recording."""

import json
import time
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fakes import FakeLightOutput, FakeVideoInput
from operation import AREA, FAST, POINTS

from halo.config.model import Config
from halo.core.devices import MovingHead
from halo.core.interfaces import Detection, Frame, LightValues, Person, VideoInput, VideoInputError
from halo.core.settings import AdvancedSettings, SourceKind, VideoSource
from halo.recording.engine import RecordedEngine
from halo.recording.recorder import RecordedOutput, Recorder

A = MovingHead("A", points=POINTS, area=AREA, settings=FAST)
B = replace(A, name="B", external_dimmer=True)
BOX = Detection(0.4, 0.4, 0.6, 0.6, 0.9)
UNSURE = Detection(0.1, 0.1, 0.2, 0.2, 0.15)


class Setup:
    def __init__(self, folder: Path) -> None:
        self.folder = folder / "Halo"
        self.recorder = Recorder(self.folder, folder / "recording.yaml")
        self.recorder.change_limit(1)
        self.output = FakeLightOutput()
        self.engine = RecordedEngine(self.output, self.recorder)
        self.engine.set_heads((A, B))

    def log(self) -> list[dict[str, Any]]:
        """Ends the recording."""
        self.recorder.close()
        [path] = self.folder.glob("*/log.jsonl")
        return [json.loads(line) for line in path.read_text("utf-8").splitlines()]

    def named(self, event: str) -> list[dict[str, Any]]:
        return [line for line in self.log() if line["event"] == event]


@pytest.fixture
def setup(tmp_path: Path) -> Iterator[Setup]:
    created = Setup(tmp_path)
    yield created
    created.recorder.close()


def frames(count: int, step: float = 0.05) -> list[Frame]:
    start = time.perf_counter()
    image = np.zeros((48, 64, 3), dtype=np.uint8)
    return [Frame(image, start + number * step) for number in range(count)]


def read_all(video: VideoInput) -> None:
    while video.read() is not None:
        pass


def wait_for(condition: Callable[[], bool]) -> None:
    end = time.perf_counter() + 10
    while not condition():
        assert time.perf_counter() < end, "timed out"
        time.sleep(0.01)


def test_nothing_is_stored_without_a_recording(setup: Setup) -> None:
    read_all(setup.recorder.watch(lambda: FakeVideoInput(frames(3)))())
    setup.engine.go_to("A", 0.5, 0.5)
    setup.engine.update(1.0)
    setup.recorder.close()
    assert not setup.folder.exists() and setup.output.sent
    assert not setup.recorder.is_recording and setup.recorder.elapsed == 0


def test_input_passes_everything_on(setup: Setup) -> None:
    setup.recorder.start()
    pictures = frames(3)
    video = setup.recorder.watch(lambda: FakeVideoInput(pictures))()
    assert [video.read() for _ in range(4)] == [*pictures, None]
    video.close()

    def lost() -> VideoInput:
        raise VideoInputError("gone")

    with pytest.raises(VideoInputError):
        setup.recorder.watch(lost)()
    assert len(setup.named("picture")) == 3


def test_video_has_the_rate_of_the_camera(setup: Setup) -> None:
    pictures = frames(40, step=0.02)
    video = setup.recorder.watch(lambda: FakeVideoInput(pictures))()
    for _ in range(20):
        video.read()
    setup.recorder.start()
    read_all(video)
    assert setup.named("video")[0]["rate"] == pytest.approx(50, abs=0.5)


def test_reconnected_camera_goes_on_in_another_video(setup: Setup) -> None:
    setup.recorder.start()
    connect = setup.recorder.watch(lambda: FakeVideoInput(frames(2)))
    read_all(connect())
    read_all(connect())
    assert [line["video"] for line in setup.named("picture")] == [
        *("video-1.mkv", "video-1.mkv", "video-2.mkv", "video-2.mkv"),
    ]


def test_old_camera_that_answers_late_is_not_recorded(setup: Setup) -> None:
    setup.recorder.start()
    connect_old = setup.recorder.watch(lambda: FakeVideoInput(frames(5)))
    connect_new = setup.recorder.watch(lambda: FakeVideoInput(frames(2)))
    new, old = connect_new(), connect_old()
    new.read()
    read_all(old)
    new.read()
    assert [line["video"] for line in setup.named("picture")] == ["video-1.mkv"] * 2


def test_detection_with_the_closer_look(setup: Setup) -> None:
    setup.recorder.start()
    pictures = frames(1)
    read_all(setup.recorder.watch(lambda: FakeVideoInput(pictures))())
    place = Detection(0.3, 0.3, 0.7, 0.7, 0.0)
    at = pictures[0].timestamp
    setup.recorder.look_closer(at, [UNSURE], [place])
    setup.recorder.take_detection(at, [UNSURE, BOX], [Person(7, BOX)])
    setup.recorder.take_detection(at + 1, [BOX], [])  # Without a closer look.
    first, second = setup.named("detection")
    assert (first["video"], first["picture"]) == ("video-1.mkv", 0)
    assert first["time"] >= first["picture_time"]
    assert first["boxes"] == [
        {"box": [0.1, 0.1, 0.2, 0.2], "confidence": 0.15, "closer": False},
        {"box": [0.4, 0.4, 0.6, 0.6], "confidence": 0.9, "closer": True},
    ]
    assert first["looked_at"] == [[0.3, 0.3, 0.7, 0.7]]
    assert first["persons"] == [{"person": 7, "box": [0.4, 0.4, 0.6, 0.6], "confidence": 0.9}]
    assert second["boxes"][0]["closer"] is False and second["looked_at"] == []


def test_heads_are_logged_with_each_update(setup: Setup) -> None:
    setup.recorder.start()
    now = time.perf_counter()
    person = Person(7, BOX)
    setup.engine.see([person], now)
    setup.engine.follow("A", 7)
    setup.engine.go_to("B", 0.3, 0.3)
    for number in range(4):
        setup.engine.update(now + number / 40)
    lines = setup.named("light")
    assert len(lines) == 4
    assert lines[1]["time"] - lines[0]["time"] == pytest.approx(1 / 40, abs=1e-4)
    a, b = lines[-1]["heads"]["A"], lines[-1]["heads"]["B"]
    assert (a["state"], a["person"], a["dimmer"]) == ("lit", 7, 1)
    assert a["target"] == pytest.approx([0.5, person.y], abs=1e-4) and a["pan"] == pytest.approx(50)
    assert a["tilt"] == pytest.approx(50 * person.y, abs=1e-3) and a["zoom"] == pytest.approx(20)
    assert (b["state"], b["person"], b["dimmer"]) == ("lit", None, None)
    assert b["target"] == [0.3, 0.3] and b["pan"] == pytest.approx(30)


def test_state_of_a_head(setup: Setup) -> None:
    slow = replace(FAST, wait_time=1, fade_in=1, fade_out=1)
    setup.engine.set_heads((replace(A, settings=slow),))
    setup.recorder.start()
    now = [time.perf_counter()]

    def step(seconds: float) -> None:
        now[0] += seconds
        setup.engine.update(now[0])

    step(0)
    setup.engine.engage("A")
    step(0.1)
    setup.engine.go_to("A", 0.5, 0.5)
    step(0.1)
    step(1)
    step(1)
    setup.engine.set_light("A", False)
    step(1)
    setup.engine.set_light("A", True)
    step(1)
    setup.engine.disengage("A")
    step(0.5)
    step(1)
    heads = [line["heads"]["A"] for line in setup.named("light")]
    assert [head["state"] for head in heads] == [
        *("released", "ready", "moving", "lit", "lit", "dark", "lit", "releasing", "released"),
    ]
    # Nothing was sent, so there are no values.
    assert heads[0]["pan"] is None and heads[1]["pan"] is None and heads[2]["pan"] == 50
    assert heads[7]["dimmer"] == pytest.approx(0.5)


def test_lost_person_is_logged_with_the_reason(setup: Setup) -> None:
    setup.engine.set_advanced(AdvancedSettings(loss_time=1, lead_time=0))
    setup.recorder.start()
    now = time.perf_counter()
    setup.engine.see([Person(7, BOX)], now)
    setup.engine.follow("A", 7)
    setup.engine.update(now)
    setup.engine.update(now + 1.5)
    # Walks out of the allowed area of A.
    for number in range(10):
        x = 0.6 + number * 0.05
        at = now + 2 + number * 0.1
        setup.engine.see([Person(8, Detection(x - 0.1, 0.4, x + 0.1, 0.6, 0.9))], at)
        if number == 0:
            assert setup.engine.follow("A", 8)
        setup.engine.update(at)
    log = setup.log()
    gone, outside = [line for line in log if line["event"] == "person_lost"]
    assert (gone["head"], gone["person"], gone["reason"]) == ("A", 7, "not_seen")
    assert gone["last_seen"] == pytest.approx(gone["time"] - 1.5, abs=1e-4)
    assert (outside["person"], outside["reason"]) == (8, "outside_area")
    assert outside["target"][0] == pytest.approx(0.8)  # The edge of the area.
    states = [line["heads"]["A"]["state"] for line in log if line["event"] == "light"]
    assert states[1] == "lost" and states[-1] == "lost"


def test_operations_are_logged(setup: Setup) -> None:
    setup.recorder.start()
    engine = setup.engine
    engine.engage("A")
    assert engine.go_to("A", 0.5, 0.5) and not engine.go_to("A", 0.9, 0.9)
    assert not engine.follow("A", 99)
    engine.set_light("A", False)
    engine.change_settings("A", replace(FAST, max_brightness=0.4))
    engine.disengage("A")
    engine.disengage_all()
    setup.recorder.click(0.9, 0.8, ("A", "B"), "automatic", "Not allowed")
    lines = [
        {key: value for key, value in line.items() if key != "time"}
        for line in setup.log()
        if line["event"] not in ("start", "end", "camera", "detection_state")
    ]
    assert lines[:5] == [
        {"event": "engage", "head": "A"},
        {"event": "go_to", "head": "A", "x": 0.5, "y": 0.5, "accepted": True},
        {"event": "go_to", "head": "A", "x": 0.9, "y": 0.9, "accepted": False},
        {"event": "follow", "head": "A", "person": 99, "accepted": False},
        {"event": "set_light", "head": "A", "on": False},
    ]
    assert lines[5]["event"] == "change_settings"
    assert lines[5]["settings"]["max_brightness"] == 0.4
    assert lines[6:] == [
        {"event": "release", "head": "A"},
        {"event": "release_all"},
        {
            **{"event": "click", "x": 0.9, "y": 0.8, "heads": ["A", "B"]},
            **{"mode": "automatic", "refused": "Not allowed"},
        },
    ]


def test_calibration_values_are_logged_and_sent(setup: Setup) -> None:
    setup.recorder.start()
    output = RecordedOutput(setup.output, setup.recorder)
    values = LightValues(1, 2, 3, None)
    output.send("A", values)
    output.release("A")
    assert setup.output.sent == [("A", values)] and setup.output.released == ["A"]
    log = setup.log()
    sent = next(line for line in log if line["event"] == "calibration")
    assert (sent["head"], sent["pan"], sent["tilt"]) == ("A", 1, 2)
    assert (sent["zoom"], sent["dimmer"]) == (3, None)
    assert any(line["event"] == "calibration_release" for line in log)


def test_changes_of_configuration_and_state_are_logged_once(setup: Setup) -> None:
    secret = VideoSource(SourceKind.RTSP, "rtsp://me:geheim@host/1")
    setup.recorder.change_config(Config(video=secret))
    setup.recorder.observe(camera="live", detection={"hardware": "CPU"})
    setup.recorder.start()
    setup.recorder.change_config(Config(video=secret))
    changed = Config(video=replace(secret, address="rtsp://me:geheim@other/1"))
    setup.recorder.change_config(changed)
    for camera in ("live", "failed", "failed", "live"):
        setup.recorder.observe(camera=camera, detection={"hardware": "CPU"})
    setup.recorder.observe(camera="live", detection={"hardware": "GPU"})
    log = setup.log()
    [config] = [line for line in log if line["event"] == "configuration"]
    assert config["configuration"]["video"]["address"] == "rtsp://other"
    cameras = [line["state"] for line in log if line["event"] == "camera"]
    assert cameras == ["live", "failed", "live"]
    states = [line["hardware"] for line in log if line["event"] == "detection_state"]
    assert states == ["CPU", "GPU"]
    [information] = setup.folder.glob("*/information.json")
    stored = json.loads(information.read_text("utf-8"))
    assert stored["detection"]["hardware"] == "CPU"
    assert stored["detection"]["model"] == "nano" and stored["commit"]


def test_recording_can_be_started_again(setup: Setup) -> None:
    for _ in range(2):
        setup.recorder.start()
        setup.recorder.start()  # Is already running.
        assert setup.recorder.is_recording
        setup.recorder.stop()
        assert not setup.recorder.is_recording
    setup.recorder.close()
    assert len(list(setup.folder.iterdir())) == 2


def test_problem_is_reported_once_with_the_limit(tmp_path: Path) -> None:
    (tmp_path / "Halo").write_text("")
    recorder = Recorder(tmp_path / "Halo", tmp_path / "recording.yaml")
    recorder.start()
    wait_for(lambda: not recorder.is_recording)
    session = recorder.take_failed()
    assert session is not None and session.problem is not None
    assert recorder.take_failed() is None
    recorder.close()


def test_limit_is_stored(tmp_path: Path) -> None:
    path = tmp_path / "recording.yaml"
    recorder = Recorder(tmp_path / "Halo", path)
    assert recorder.min_free_gb == 10
    recorder.change_limit(42)
    assert Recorder(tmp_path / "Halo", path).min_free_gb == 42
