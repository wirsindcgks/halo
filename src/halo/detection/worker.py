"""Runs the person detection in the background, always on the newest frame."""

import threading
import time
from collections import deque
from collections.abc import Callable
from enum import Enum, auto

from halo.core.interfaces import Detection, DetectorError, Frame, PersonDetector
from halo.inputs.reader import FrameReader

WAIT = 0.1
"""How often the thread looks for a new reader or the end of the program, in seconds."""


class WorkerState(Enum):
    WAITING = auto()
    """No picture yet."""
    LOADING = auto()
    """The libraries or the model are being loaded."""
    RUNNING = auto()
    FAILED = auto()
    """`problem` says why."""


class DetectionWorker:
    """`on_result` is called in the thread of the worker with each frame and its persons, and
    `missing` before it."""

    def __init__(
        self,
        load: Callable[[], PersonDetector],
        on_result: Callable[[Frame, list[Detection]], None],
        missing: Callable[[list[Detection], float], list[Detection]] = lambda found, now: [],
        prepare: Callable[[], None] = lambda: None,
    ) -> None:
        """`missing` gets the persons found in a frame and its time stamp, and returns the places
        where the detector has to look closer. `prepare` runs at once, without waiting for a
        picture, and does what makes `load` faster."""
        self._load = load
        self._prepare = prepare
        self._missing = missing
        self._on_result = on_result
        self._reader: FrameReader | None = None
        self._state = WorkerState.WAITING
        self._closing = False
        self._finished: deque[float] = deque(maxlen=200)
        self.problem = ""
        self.detector: PersonDetector | None = None
        """The one in use, for its `hardware` and `fallback`."""
        # A daemon, because loading a model cannot be interrupted.
        self._thread = threading.Thread(target=self._run, name="detection", daemon=True)
        self._thread.start()

    @property
    def state(self) -> WorkerState:
        return self._state

    @property
    def rate(self) -> int:
        """Number of detections in the last second."""
        now = time.perf_counter()
        return sum(now - at <= 1 for at in tuple(self._finished))

    def set_reader(self, reader: FrameReader | None) -> None:
        self._reader = reader

    def set_detector(self, load: Callable[[], PersonDetector]) -> None:
        """Load another model with the next picture."""
        self._load = load

    def close(self) -> None:
        self._closing = True
        self._thread.join(timeout=1)

    def _run(self) -> None:
        self._state = WorkerState.LOADING
        try:
            self._prepare()
        except Exception:  # `load` needs the same and reports the problem.
            pass
        self._state = WorkerState.WAITING
        loaded = None
        last: Frame | None = None
        while not self._closing:
            reader = self._reader
            if reader is None:
                threading.Event().wait(WAIT)
                continue
            frame = reader.wait_newer(last, WAIT)
            if frame is None:
                continue
            last = frame
            if loaded is not self._load:
                loaded = self._load
                self._state = WorkerState.LOADING
                try:
                    self.detector = loaded()
                except DetectorError as error:
                    self.detector = None
                    self._fail(error)
            if self.detector is None:
                continue
            try:
                persons = self.detector.detect(frame)
                if reader is self._reader:
                    for place in self._missing(persons, frame.timestamp):
                        person = self.detector.look_closer(frame, place)
                        if person is not None:
                            persons = [*persons, person]
                self._finished.append(time.perf_counter())
                if reader is self._reader:  # else the camera has changed meanwhile
                    self._on_result(frame, persons)
                self._state = WorkerState.RUNNING
            except Exception as error:  # Whatever happens, position mode must go on.
                self._fail(error)

    def _fail(self, error: Exception) -> None:
        self.problem = str(error)
        self._state = WorkerState.FAILED
