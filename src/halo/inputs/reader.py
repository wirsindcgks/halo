"""Reads a video input in the background and keeps only the newest frame."""

import threading
from collections.abc import Callable
from enum import Enum, auto

from halo.core.interfaces import Frame, VideoInput, VideoInputError


class ReaderState(Enum):
    OPENING = auto()
    LIVE = auto()
    ENDED = auto()
    """The video file has ended."""
    FAILED = auto()
    """The source is missing or was lost."""


class FrameReader:
    """All methods return at once and may be called from any thread, except `wait_newer`."""

    def __init__(self, open_input: Callable[[], VideoInput]) -> None:
        self._open_input = open_input
        self._changed = threading.Condition()
        self._latest: Frame | None = None
        self._state = ReaderState.OPENING
        self._closing = False
        # A daemon, because opening or reading a lost camera can take several seconds.
        threading.Thread(target=self._run, name="video", daemon=True).start()

    @property
    def latest(self) -> Frame | None:
        return self._latest

    @property
    def state(self) -> ReaderState:
        return self._state

    def wait_newer(self, than: Frame | None, timeout: float) -> Frame | None:
        """Wait for another frame than the given one; `None` when there is none in time."""
        with self._changed:
            self._changed.wait_for(lambda: self._latest is not than, timeout)
            return self._latest if self._latest is not than else None

    def close(self) -> None:
        """Stop reading. The thread releases the source as soon as it can."""
        self._closing = True

    def _run(self) -> None:
        try:
            video = self._open_input()
        except VideoInputError:
            self._state = ReaderState.FAILED
            return
        try:
            while not self._closing:
                frame = video.read()
                if frame is None:
                    self._state = ReaderState.ENDED
                    return
                with self._changed:
                    self._latest = frame
                    self._state = ReaderState.LIVE
                    self._changed.notify_all()
        except VideoInputError:
            self._state = ReaderState.FAILED
        finally:
            video.close()
