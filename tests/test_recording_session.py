"""One recording: its files, its limits and what is left after a crash."""

import json
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest
from fakes import returning

from halo.config.model import Config
from halo.config.schema import from_data, read_yaml
from halo.core.interfaces import Frame
from halo.core.settings import AdvancedSettings, SourceKind, VideoSource
from halo.recording import session as module
from halo.recording.information import without_login
from halo.recording.session import Picture, Problem, Session
from halo.recording.settings import RecordingSettings, load_settings, save_settings

SIZE = (64, 48)


def picture(level: int = 0, connection: int = 1, size: tuple[int, int] = SIZE) -> Picture:
    image = np.full((size[1], size[0], 3), level, dtype=np.uint8)
    return Picture(Frame(image, time.perf_counter()), connection, 25.0)


def begin(folder: Path, config: Config | None = None, free: float = 0.0) -> Session:
    return Session(folder, config or Config(), {}, lambda: free)


def finish(session: Session) -> None:
    session.stop()
    session.join(10)
    assert not session.is_running


def log(folder: Path) -> list[dict[str, Any]]:
    [path] = folder.glob("*/log.jsonl")
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


def named(folder: Path, event: str) -> list[dict[str, Any]]:
    return [line for line in log(folder) if line["event"] == event]


def levels(path: Path) -> list[int]:
    video = cv2.VideoCapture(str(path))
    found: list[int] = []
    while True:
        ok, image = video.read()
        if not ok:
            return found
        found.append(round(float(np.mean(image))))


def wait_for(condition: Callable[[], bool]) -> None:
    end = time.perf_counter() + 10
    while not condition():
        assert time.perf_counter() < end, "timed out"
        time.sleep(0.01)


def test_pictures_are_in_the_video_and_in_the_log(tmp_path: Path) -> None:
    session = begin(tmp_path)
    pictures = [picture(level) for level in (30, 90, 150, 210)]
    for one in pictures:
        session.add_picture(one)
    finish(session)
    [video] = tmp_path.glob("*/*.mkv")
    assert levels(video) == pytest.approx([30, 90, 150, 210], abs=3)
    lines = named(tmp_path, "picture")
    assert [(line["video"], line["picture"]) for line in lines] == [
        ("video-1.mkv", index) for index in range(4)
    ]
    started = named(tmp_path, "start")[0]["clock"]
    times = [one.frame.timestamp - started for one in pictures]
    assert [line["time"] for line in lines] == pytest.approx(times, abs=1e-5)


def test_event_names_the_picture_it_belongs_to(tmp_path: Path) -> None:
    session = begin(tmp_path)
    first, second = picture(), picture()
    session.add_picture(first)
    session.add_picture(second)
    session.add("detection", time.perf_counter(), of=second.frame.timestamp, boxes=[])
    session.add("detection", time.perf_counter(), of=0.0, boxes=[])  # Before the recording.
    finish(session)
    known, unknown = named(tmp_path, "detection")
    assert (known["video"], known["picture"]) == ("video-1.mkv", 1)
    assert known["picture_time"] == named(tmp_path, "picture")[1]["time"]
    assert (unknown["video"], unknown["picture"]) == (None, None)


def test_other_connection_or_size_starts_another_video(tmp_path: Path) -> None:
    session = begin(tmp_path)
    for one in (picture(), picture(connection=2), picture(connection=2, size=(80, 60))):
        session.add_picture(one)
    finish(session)
    assert [(line["name"], line["width"], line["height"]) for line in named(tmp_path, "video")] == [
        *(("video-1.mkv", 64, 48), ("video-2.mkv", 64, 48), ("video-3.mkv", 80, 60)),
    ]
    assert [line["picture"] for line in named(tmp_path, "picture")] == [0, 0, 0]
    assert len(list(tmp_path.glob("*/*.mkv"))) == 3


def test_recordings_of_the_same_second_have_their_own_folders(tmp_path: Path) -> None:
    sessions = [begin(tmp_path) for _ in range(3)]
    for session in sessions:
        finish(session)
    assert len(list(tmp_path.iterdir())) == 3


@pytest.mark.parametrize(
    ("address", "shown"),
    [
        ("rtsp://admin:geheim@10.0.0.5:554/live", "rtsp://10.0.0.5:554"),
        ("rtsp://admin:ge/he@im@10.0.0.5/live", "rtsp://10.0.0.5"),
        ("rtsp://10.0.0.5/user=admin&password=geheim", "rtsp://10.0.0.5"),
        ("rtsp://10.0.0.5?user=admin&password=geheim", "rtsp://10.0.0.5"),
        ("admin:geheim@10.0.0.5", ""),
    ],
)
def test_login_of_the_camera_is_in_no_file(tmp_path: Path, address: str, shown: str) -> None:
    config = Config(
        video=VideoSource(SourceKind.RTSP, address), advanced=AdvancedSettings(loss_time=3)
    )
    session = begin(tmp_path, config)
    session.add_picture(picture())
    finish(session)
    for path in tmp_path.glob("*/*"):
        content = path.read_bytes()
        assert b"geheim" not in content and b"admin" not in content and b"he@im" not in content
    [path] = tmp_path.glob("*/configuration.yaml")
    stored = from_data(Config, read_yaml(path))
    assert stored == Config(video=VideoSource(SourceKind.RTSP, shown), advanced=config.advanced)


def test_other_addresses_stay() -> None:
    for source in (
        VideoSource(),
        VideoSource(SourceKind.DEVICE, "0"),
        VideoSource(SourceKind.FILE, "C:/a/b@c.avi"),
    ):
        assert without_login(source) == source
    stream = VideoSource(SourceKind.FILE, "http://me:secret@host/x")
    assert without_login(stream).address == "http://host"


def test_slow_disk_leaves_out_pictures_and_never_waits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    go_on = threading.Event()
    monkeypatch.setattr(module, "WAITING_BYTES", 3 * SIZE[0] * SIZE[1] * 3)
    monkeypatch.setattr(module, "WAITING_EVENTS", 20)
    monkeypatch.setattr(Session, "_open", lambda self: go_on.wait(10) and original(self))  # pyright: ignore
    session = begin(tmp_path)
    start = time.perf_counter()
    for _ in range(10):
        session.add_picture(picture())
    for number in range(50):
        session.add("light", 0.0, number=number)
    assert time.perf_counter() - start < 1
    go_on.set()
    finish(session)
    assert len(named(tmp_path, "picture")) == 3
    left_out = named(tmp_path, "picture_left_out")
    assert len(left_out) == 7 and all(line["time"] > 0 for line in left_out)
    [lost] = named(tmp_path, "events_left_out")
    assert lost["count"] + len(named(tmp_path, "light")) == 50
    end = named(tmp_path, "end")[0]
    assert (end["pictures"], end["left_out"]) == (3, 7)


original = Session._open  # pyright: ignore[reportPrivateUsage]


def test_full_disk_stops_the_recording(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "SYNC", 0.05)
    limit = [0.0]
    session = Session(tmp_path, Config(), {}, lambda: limit[0])
    session.add_picture(picture())
    wait_for(lambda: bool(list(tmp_path.glob("*/*.mkv"))))
    assert session.is_running and session.problem is None
    limit[0] = shutil.disk_usage(tmp_path).free + 1e12
    wait_for(lambda: not session.is_running)
    session.join(10)
    assert session.problem is Problem.DISK_FULL
    assert named(tmp_path, "end")[0]["reason"] == "disk_full"
    [video] = tmp_path.glob("*/*.mkv")
    assert len(levels(video)) == 1
    session.add_picture(picture())  # Does nothing any more.
    session.add("light", 0.0)


def test_full_disk_leaves_no_folder_at_the_start(tmp_path: Path) -> None:
    session = begin(tmp_path / "Halo", free=1e18)
    wait_for(lambda: not session.is_running)
    assert session.problem is Problem.DISK_FULL
    assert not list(tmp_path.glob("Halo/*"))


def test_error_stops_the_recording(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "file").write_text("")
    session = begin(tmp_path / "file")
    wait_for(lambda: not session.is_running)
    assert session.problem is Problem.FAILED and session.detail

    class Broken:
        isOpened = returning(False)
        release = returning(None)

    monkeypatch.setattr(cv2, "VideoWriter", returning(Broken()))
    session = begin(tmp_path / "other")
    session.add_picture(picture())
    wait_for(lambda: not session.is_running)
    assert session.problem is Problem.FAILED


CRASH = """
import os, sys, time
from pathlib import Path
import numpy as np
from halo.config.model import Config
from halo.core.interfaces import Frame
from halo.recording.session import Picture, Session

session = Session(Path(sys.argv[1]), Config(), {}, lambda: 0.0)
random = np.random.default_rng(1)
for number in range(400):  # 16 seconds of video
    image = random.integers(0, 255, (48, 64, 3), dtype=np.uint8)
    session.add_picture(Picture(Frame(image, time.perf_counter()), 1, 25.0))
time.sleep(3)  # Longer than the pause between two times of saving.
os._exit(1)
"""


def test_crash_leaves_a_readable_recording(tmp_path: Path) -> None:
    subprocess.run([sys.executable, "-c", CRASH, str(tmp_path)], timeout=60, check=False)
    [video] = tmp_path.glob("*/*.mkv")
    assert len(levels(video)) >= 400 - 6 * 25  # At most the last seconds are missing.
    assert len(named(tmp_path, "picture")) == 400
    assert not named(tmp_path, "end")


def test_settings_are_kept_and_broken_ones_ignored(tmp_path: Path) -> None:
    path = tmp_path / "new" / "recording.yaml"
    assert load_settings(path) == RecordingSettings(min_free_gb=10)
    save_settings(path, RecordingSettings(min_free_gb=25))
    assert load_settings(path) == RecordingSettings(min_free_gb=25)
    for text in ("min_free_gb: many", "min_free_gb: 0", "]"):
        path.write_text(text)
        assert load_settings(path) == RecordingSettings()
