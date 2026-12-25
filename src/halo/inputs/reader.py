"""Reads a video input in the background and keeps only the newest frame."""

import threading
import time
from collections.abc import Callable
from enum import Enum, auto

import numpy as np

from halo.core.interfaces import Frame, VideoInput, VideoInputError

FROZEN_AFTER = 2.0
"""Seconds without a new picture until a camera counts as frozen."""
RETRY = 2.0
"""Pause before a lost camera is opened again, in seconds."""


class ReaderState(Enum):
    OPENING = auto()
    LIVE = auto()
    FROZEN = auto()
    """The camera delivers nothing, or the same picture again and again."""
    ENDED = auto()
    """The video file has ended."""
    FAILED = auto()
    """The source is missing or was lost. A camera is opened again until it works."""


class FrameReader:
    """All methods return at once and may be called from any thread, except `wait_newer`."""

    def __init__(
        self,
        open_input: Callable[[], VideoInput],
        is_live: bool = False,
        frozen_after: float = FROZEN_AFTER,
        retry: float = RETRY,
    ) -> None:
        """`is_live`: a camera and not a file. Only a camera can freeze or come back."""
        self._open_input = open_input
        self._is_live = is_live
        self._frozen_after = frozen_after
        self._retry = retry
        self._changed = threading.Condition()
        self._latest: Frame | None = None
        self._state = ReaderState.OPENING
        self._received = 0.0
        self._closing = threading.Event()
        # A daemon, because opening or reading a lost camera can take several seconds.
        threading.Thread(target=self._run, name="video", daemon=True).start()

    @property
    def latest(self) -> Frame | None:
        return self._latest

    @property
    def state(self) -> ReaderState:
        # Found here and not in the thread, which waits as long as the camera delivers nothing.
        is_old = time.perf_counter() - self._received > self._frozen_after
        if self._is_live and is_old and self._state is ReaderState.LIVE:
            return ReaderState.FROZEN
        return self._state

    def wait_newer(self, than: Frame | None, timeout: float) -> Frame | None:
        """Wait for another frame than the given one; `None` when there is none in time."""
        with self._changed:
            self._changed.wait_for(lambda: self._latest is not than, timeout)
            return self._latest if self._latest is not than else None

    def close(self) -> None:
        """Stop reading. The thread releases the source as soon as it can."""
        self._closing.set()

    def _run(self) -> None:
        while not self._closing.is_set():
            try:
                self._read_all()
                return
            except VideoInputError:
                self._state = ReaderState.FAILED
            if not self._is_live:
                return
            self._closing.wait(self._retry)

    def _read_all(self) -> None:
        video = self._open_input()
        try:
            while not self._closing.is_set():
                frame = video.read()
                if frame is None:
                    self._state = ReaderState.ENDED
                    return
                if self._is_live and _is_same(frame, self._latest):
                    continue
                with self._changed:
                    self._latest = frame
                    self._received = time.perf_counter()
                    self._state = ReaderState.LIVE
                    self._changed.notify_all()
        finally:
            video.close()


def _is_same(frame: Frame, other: Frame | None) -> bool:
    """The noise of a working camera makes every picture different."""
    if other is None:
        return False
    # Some of the pixels are enough to tell most pictures apart, and much faster.
    return np.array_equal(frame.image[::16, ::16], other.image[::16, ::16]) and np.array_equal(
        frame.image, other.image
    )
