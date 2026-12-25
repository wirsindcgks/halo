import threading
import time
from collections.abc import Callable

import numpy as np
import pytest

from halo.core.interfaces import Frame, VideoInput, VideoInputError
from halo.inputs.reader import FrameReader, ReaderState


def make_frame(number: int) -> Frame:
    return Frame(np.full((4, 6, 3), number, dtype=np.uint8), float(number))


class SteppedInput(VideoInput):
    """Delivers a frame each time the test allows it."""

    def __init__(self, frames: int, error: bool = False) -> None:
        self.allowed = threading.Semaphore(0)
        self.closed = threading.Event()
        self._frames = frames
        self._error = error
        self._number = 0

    def read(self) -> Frame | None:
        self.allowed.acquire(timeout=5)
        self._number += 1
        if self._number <= self._frames:
            return make_frame(self._number)
        if self._error:
            raise VideoInputError("lost")
        return None

    def close(self) -> None:
        self.closed.set()


def wait_for(condition: Callable[[], bool]) -> None:
    end = time.perf_counter() + 3
    while not condition():
        assert time.perf_counter() < end, "timed out"
        time.sleep(0.005)


def test_reader_keeps_only_the_newest_frame() -> None:
    video = SteppedInput(3)
    reader = FrameReader(lambda: video)
    assert reader.latest is None
    video.allowed.release(3)
    wait_for(lambda: reader.latest is not None and reader.latest.timestamp == 3)
    assert reader.state is ReaderState.LIVE
    reader.close()


def test_opening_a_slow_source_does_not_block() -> None:
    go_on = threading.Event()

    def open_slowly() -> VideoInput:
        go_on.wait(5)
        return SteppedInput(0)

    start = time.perf_counter()
    reader = FrameReader(open_slowly)
    assert reader.state is ReaderState.OPENING
    reader.close()
    assert time.perf_counter() - start < 1
    go_on.set()


def test_source_is_released_when_it_opens_after_close() -> None:
    go_on = threading.Event()
    video = SteppedInput(0)

    def open_slowly() -> VideoInput:
        go_on.wait(5)
        return video

    reader = FrameReader(open_slowly)
    reader.close()
    go_on.set()
    assert video.closed.wait(3)


def test_end_of_the_video_keeps_the_last_picture() -> None:
    video = SteppedInput(1)
    reader = FrameReader(lambda: video)
    video.allowed.release(2)
    wait_for(lambda: reader.state is ReaderState.ENDED)
    assert reader.latest is not None
    assert video.closed.wait(3)


@pytest.mark.parametrize("missing", [True, False])
def test_missing_or_lost_source_is_reported(missing: bool) -> None:
    video = SteppedInput(0, error=True)

    def open_input() -> VideoInput:
        if missing:
            raise VideoInputError("missing")
        return video

    reader = FrameReader(open_input)
    video.allowed.release()
    wait_for(lambda: reader.state is ReaderState.FAILED)
    reader.close()


def test_waiting_for_a_newer_frame() -> None:
    video = SteppedInput(2)
    reader = FrameReader(lambda: video)
    assert reader.wait_newer(None, timeout=0.01) is None
    video.allowed.release()
    first = reader.wait_newer(None, timeout=3)
    assert first is not None and first.timestamp == 1
    assert reader.wait_newer(first, timeout=0.01) is None
    video.allowed.release()
    second = reader.wait_newer(first, timeout=3)
    assert second is not None and second.timestamp == 2
    reader.close()


class Camera(VideoInput):
    """A live camera that delivers the picture of the test all the time."""

    def __init__(self) -> None:
        self.number = 1
        self.changes = False
        self.error = False

    def read(self) -> Frame | None:
        time.sleep(0.002)
        if self.error:
            raise VideoInputError("lost")
        self.number += self.changes
        return make_frame(self.number % 250)

    def close(self) -> None:
        pass


def test_lost_camera_is_opened_again() -> None:
    opened: list[Camera] = []

    def open_input() -> VideoInput:
        if len(opened) == 1 and opened[0].error:
            opened[0].error = False
            raise VideoInputError("still missing")
        opened.append(Camera())
        opened[-1].changes = True
        return opened[-1]

    reader = FrameReader(open_input, is_live=True, retry=0.05)
    wait_for(lambda: reader.state is ReaderState.LIVE)
    opened[0].error = True
    wait_for(lambda: reader.state is ReaderState.FAILED)
    old = reader.latest
    wait_for(lambda: reader.state is ReaderState.LIVE and reader.latest is not old)
    assert len(opened) == 2
    reader.close()


def test_closing_ends_the_attempts_to_open_the_camera() -> None:
    attempts: list[float] = []

    def open_input() -> VideoInput:
        attempts.append(time.perf_counter())
        raise VideoInputError("missing")

    reader = FrameReader(open_input, is_live=True, retry=0.02)
    wait_for(lambda: len(attempts) >= 3)
    reader.close()
    time.sleep(0.05)
    count = len(attempts)
    time.sleep(0.1)
    assert len(attempts) == count


def test_camera_that_repeats_the_same_picture_is_frozen() -> None:
    camera = Camera()
    camera.changes = True
    reader = FrameReader(lambda: camera, is_live=True, frozen_after=0.2)
    wait_for(lambda: reader.state is ReaderState.LIVE)
    camera.changes = False
    wait_for(lambda: reader.state is ReaderState.FROZEN)
    frozen = reader.latest
    # The detection must not take the old picture for a new one.
    assert reader.wait_newer(frozen, timeout=0.05) is None
    camera.changes = True
    wait_for(lambda: reader.state is ReaderState.LIVE)
    assert reader.latest is not frozen
    reader.close()


def test_camera_that_delivers_nothing_is_frozen() -> None:
    video = SteppedInput(2)
    reader = FrameReader(lambda: video, is_live=True, frozen_after=0.1)
    video.allowed.release()
    wait_for(lambda: reader.state is ReaderState.LIVE)
    wait_for(lambda: reader.state is ReaderState.FROZEN)
    video.allowed.release()
    wait_for(lambda: reader.state is ReaderState.LIVE)
    reader.close()


def test_still_picture_in_a_file_is_not_frozen() -> None:
    reader = FrameReader(Camera, frozen_after=0.02)
    wait_for(lambda: reader.state is ReaderState.LIVE)
    first = reader.latest
    time.sleep(0.1)
    assert reader.state is ReaderState.LIVE
    assert reader.latest is not first
    reader.close()
