"""What the rest of Halo knows of the recording. Without one, nearly nothing happens here."""

import itertools
import logging
import statistics
import time
from collections import deque
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path

from halo.config.model import Config
from halo.config.schema import to_data
from halo.core.devices import MovingHead
from halo.core.interfaces import Detection, Frame, LightOutput, LightValues, Person, VideoInput
from halo.recording.information import safe_config
from halo.recording.session import Picture, Session
from halo.recording.settings import RecordingSettings, load_settings, save_settings

USUAL_RATE = 25.0
"""For the video, as long as too few pictures have arrived to know the one of the camera."""
FINISH_TIME = 10.0
"""How long Halo waits for the disk when it closes, in seconds."""


def rounded(*values: float) -> list[float]:
    """Positions in the picture: more digits would only make the log larger."""
    return [round(value, 5) for value in values]


def _corners(box: Detection) -> list[float]:
    return rounded(box.left, box.top, box.right, box.bottom)


class Recorder:
    """`start`, `stop`, `close` and the changes come from the main thread, the rest from any."""

    def __init__(self, folder: Path, settings_path: Path) -> None:
        self.folder = folder
        self._settings_path = settings_path
        self._settings = load_settings(settings_path)
        self._session: Session | None = None
        self._finishing: list[Session] = []
        """Those that still write or whose problem nobody has seen."""
        self._config = Config()
        self._camera = ""
        self._detection: dict[str, object] = {}
        self._watched = 0
        """The number of the current source."""
        self._looked: tuple[float, int, list[Detection]] = (0.0, 0, [])
        """The last closer look: time stamp, number of boxes before it, and the places."""

    @property
    def min_free_gb(self) -> float:
        return self._settings.min_free_gb

    def change_limit(self, min_free_gb: float) -> None:
        self._settings = RecordingSettings(min_free_gb)
        try:
            save_settings(self._settings_path, self._settings)
        except OSError:  # It is still used until Halo is closed.
            logging.getLogger(__name__).exception("setting not saved")

    @property
    def is_recording(self) -> bool:
        session = self._session
        return session is not None and session.is_running

    @property
    def elapsed(self) -> float:
        session = self._session
        if session is None or not session.is_running:
            return 0.0
        return time.perf_counter() - session.started

    def start(self) -> None:
        if self.is_recording:
            return
        self.stop()
        advanced = self._config.advanced
        detection = {
            "model": advanced.model.value,
            "resolution": advanced.resolution,
            "acceleration": advanced.acceleration.value,
            **self._detection,
        }
        self._session = Session(self.folder, self._config, detection, lambda: self.min_free_gb)
        self.add("camera", state=self._camera)
        self.add("detection_state", **self._detection)

    def stop(self) -> None:
        if self._session is not None:
            session, self._session = self._session, None
            session.stop()
            self._finishing.append(session)

    def close(self) -> None:
        """Wait until everything is written."""
        self.stop()
        end = time.perf_counter() + FINISH_TIME
        for session in self._finishing:
            session.join(max(end - time.perf_counter(), 0.0))

    def take_failed(self) -> Session | None:
        """A recording that has ended by itself. Each one is returned once."""
        if self._session is not None and not self._session.is_running:
            self.stop()
        for session in tuple(self._finishing):
            if not session.is_running:
                self._finishing.remove(session)
                if session.problem is not None:
                    return session
        return None

    def add(self, event: str, at: float | None = None, /, **values: object) -> None:
        session = self._session
        if session is not None:
            session.add(event, time.perf_counter() if at is None else at, of=None, **values)

    def relative(self, at: float) -> float:
        """A time as it stands in the log."""
        session = self._session
        return 0.0 if session is None else round(at - session.started, 5)

    def watch(self, open_input: Callable[[], VideoInput]) -> Callable[[], VideoInput]:
        """Record this source from now on, instead of the one before."""
        self._watched += 1
        source = self._watched

        def connect() -> VideoInput:
            return RecordedInput(open_input(), take)

        def take(picture: Picture) -> None:
            session = self._session
            # The old source can still deliver something while the new one is already open.
            if session is not None and source == self._watched:
                session.add_picture(picture)

        return connect

    def change_config(self, config: Config) -> None:
        if config == self._config:
            return
        self._config = config
        self.add("configuration", configuration=to_data(safe_config(config)))

    def observe(self, camera: str, detection: Mapping[str, object]) -> None:
        """The current state, as often as you like. Only changes are written."""
        if camera != self._camera:
            self._camera = camera
            self.add("camera", state=camera)
        if detection != self._detection:
            self._detection = dict(detection)
            self.add("detection_state", **self._detection)

    def look_closer(self, timestamp: float, found: list[Detection], at: list[Detection]) -> None:
        """The detection has found these boxes in the picture and now looks closer at places."""
        self._looked = timestamp, len(found), at

    def take_detection(
        self, timestamp: float, found: list[Detection], persons: list[Person]
    ) -> None:
        """The result for a picture, after `look_closer`. Its boxes are the last ones."""
        session = self._session
        if session is None:
            return
        ready = time.perf_counter()
        looked, before, places = self._looked
        if looked != timestamp:
            before, places = len(found), []
        session.add(
            "detection",
            ready,
            of=timestamp,
            boxes=[
                {
                    "box": _corners(box),
                    "confidence": round(box.confidence, 4),
                    "closer": index >= before,
                }
                for index, box in enumerate(found)
            ],
            looked_at=[_corners(place) for place in places],
            persons=[
                {
                    "person": person.id,
                    "box": _corners(person.box),
                    "confidence": round(person.box.confidence, 4),
                }
                for person in persons
            ],
        )

    def click(self, x: float, y: float, heads: tuple[str, ...], mode: str, refused: str) -> None:
        self.add("click", x=x, y=y, heads=heads, mode=mode, refused=refused)


_connections = itertools.count(1)


class RecordedInput(VideoInput):
    """Passes on every picture of a video input, and also gives it to the recording."""

    def __init__(self, video: VideoInput, take: Callable[[Picture], None]) -> None:
        self._video = video
        self._take = take
        self._connection = next(_connections)
        self._times: deque[float] = deque(maxlen=50)

    def read(self) -> Frame | None:
        frame = self._video.read()
        if frame is not None:
            self._times.append(frame.timestamp)
            self._take(Picture(frame, self._connection, self._rate()))
        return frame

    def close(self) -> None:
        self._video.close()

    def _rate(self) -> float:
        if len(self._times) < 10:
            return USUAL_RATE
        # The mean would suffer from a pause.
        interval = statistics.median(
            after - before for before, after in itertools.pairwise(self._times)
        )
        return 1 / interval if interval > 0 else USUAL_RATE


class RecordedOutput(LightOutput):
    """For the calibration, which sends its values without the engine."""

    def __init__(self, output: LightOutput, recorder: Recorder) -> None:
        self._output = output
        self._recorder = recorder

    def set_heads(self, heads: Iterable[MovingHead]) -> None:
        self._output.set_heads(heads)

    def send(self, device: str, values: LightValues) -> None:
        self._output.send(device, values)
        self._recorder.add(
            "calibration",
            head=device,
            pan=values.pan,
            tilt=values.tilt,
            zoom=values.zoom,
            dimmer=values.dimmer,
        )

    def release(self, device: str) -> None:
        self._output.release(device)
        self._recorder.add("calibration_release", head=device)

    def close(self) -> None:
        self._output.close()
