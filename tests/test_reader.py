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
