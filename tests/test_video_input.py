import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from halo.core.interfaces import VideoInputError
from halo.core.settings import SourceKind, VideoSource
from halo.inputs.opencv import OpenCvInput

FPS = 25
FRAMES = 5


@pytest.fixture
def video(tmp_path: Path) -> str:
    """Five grey pictures, each brighter than the one before."""
    path = str(tmp_path / "Bühne.avi")
    writer = cv2.VideoWriter(path, cv2.VideoWriter.fourcc(*"MJPG"), FPS, (64, 48))
    for i in range(FRAMES):
        writer.write(np.full((48, 64, 3), 20 + i * 40, dtype=np.uint8))
    writer.release()
    return path


def levels(source: VideoSource, count: int) -> list[int]:
    video = OpenCvInput(source)
    found: list[int] = []
    for _ in range(count):
        frame = video.read()
        if frame is None:
            break
        found.append(round((float(frame.image.mean()) - 20) / 40))
    video.close()
    return found


def test_file_delivers_all_frames_and_ends(video: str) -> None:
    assert levels(VideoSource(SourceKind.FILE, video, repeat=False), 9) == [0, 1, 2, 3, 4]


def test_file_can_repeat(video: str) -> None:
    source = VideoSource(SourceKind.FILE, video, repeat=True)
    assert levels(source, 12) == [0, 1, 2, 3, 4, 0, 1, 2, 3, 4, 0, 1]


def test_file_plays_in_real_time(video: str) -> None:
    source = OpenCvInput(VideoSource(SourceKind.FILE, video, repeat=True))
    start = time.perf_counter()
    stamps = [frame.timestamp for _ in range(11) if (frame := source.read()) is not None]
    assert 0.38 <= time.perf_counter() - start < 0.8
    assert stamps == sorted(stamps)
    source.close()


@pytest.mark.parametrize(
    "source",
    [
        VideoSource(SourceKind.FILE, "missing.mp4"),
        VideoSource(SourceKind.DEVICE, "camera"),
        VideoSource(SourceKind.DEVICE, "97"),
        VideoSource(SourceKind.RTSP, "rtsp://127.0.0.1:9/none"),
        VideoSource(SourceKind.RTSP, "C:/not/an/address.mp4"),
        VideoSource(),
    ],
)
def test_missing_source_raises_an_error(
    source: VideoSource, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("halo.inputs.opencv.TIMEOUT_MS", 300)
    with pytest.raises(VideoInputError):
        OpenCvInput(source)


def test_file_without_video_raises_an_error(tmp_path: Path) -> None:
    path = tmp_path / "text.mp4"
    path.write_text("no video")
    with pytest.raises(VideoInputError):
        OpenCvInput(VideoSource(SourceKind.FILE, str(path)))


@pytest.mark.parametrize(
    ("address", "shown"),
    [
        ("rtsp://user:p@ss@10.0.0.2:554/a", "rtsp://10.0.0.2:554/a"),
        ("rtsp://10.0.0.2/a@b", "rtsp://10.0.0.2/a@b"),
        ("0", "0"),
    ],
)
def test_shown_address_has_no_password(address: str, shown: str) -> None:
    assert VideoSource(SourceKind.RTSP, address).shown_address == shown
