"""One recording: a folder with the video, the log and the configuration."""

import json
import logging
import os
import shutil
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from queue import Empty, SimpleQueue
from typing import TextIO

import cv2
import yaml

from halo.config.model import Config
from halo.config.schema import to_data
from halo.core.interfaces import Frame
from halo.recording.information import describe_system, safe_config

WAITING_BYTES = 200_000_000
"""So many bytes of pictures may wait for the disk. What does not fit is left out."""
WAITING_EVENTS = 20_000
SYNC = 2.0
"""How often everything is forced onto the disk, in seconds. Until then, a power cut loses it."""
KNOWN_PICTURES = 500
"""For so many pictures, the number is remembered for the detections that follow."""
GB = 1024**3
"""As Windows counts them."""


class Problem(StrEnum):
    """Why a recording has ended by itself."""

    DISK_FULL = "disk_full"
    FAILED = "failed"


@dataclass(frozen=True)
class Picture:
    frame: Frame
    connection: int
    """Another connection to a camera gets another video file."""
    rate: float
    """Pictures per second, for a new video file."""


@dataclass(frozen=True)
class _Event:
    name: str
    time: float
    values: Mapping[str, object]
    of: float | None = None
    """The time stamp of the picture it belongs to."""


class _DiskFull(Exception):
    pass


class Session:
    """`add`, `add_picture` and `stop` may be called from any thread and never wait."""

    def __init__(
        self,
        parent: Path,
        config: Config,
        detection: Mapping[str, object],
        min_free_gb: Callable[[], float],
    ) -> None:
        self.started = time.perf_counter()
        self.problem: Problem | None = None
        self.detail = ""
        """The text of the error."""
        self._start_time = datetime.now().astimezone()
        self._parent = parent
        self._config = config
        self._detection = detection
        self._min_free_gb = min_free_gb
        self._queue: SimpleQueue[_Event | Picture | None] = SimpleQueue()
        self._lock = threading.Lock()
        self._waiting = 0
        """Bytes of the pictures in the queue."""
        self._lost_events = 0
        self._ended = False
        self._pictures = 0
        self._left_out = 0
        self._folder = parent
        self._log: TextIO | None = None
        self._video: cv2.VideoWriter | None = None
        self._video_path = parent
        self._videos = 0
        self._shape: tuple[int, int, int] = (0, 0, 0)
        """Connection, width and height of the current video."""
        self._index = 0
        self._numbers: OrderedDict[float, tuple[str, int]] = OrderedDict()
        """Time stamps of the last pictures, with their video and their number in it."""
        # A daemon, so that a disk that hangs cannot keep Halo from closing.
        self._thread = threading.Thread(target=self._run, name="recording", daemon=True)
        self._thread.start()

    @property
    def is_running(self) -> bool:
        return not self._ended

    def add(self, name: str, at: float, /, *, of: float | None = None, **values: object) -> None:
        """`at` and `of` are times of `time.perf_counter()`; `of` names a picture."""
        if self._ended:
            return
        if self._queue.qsize() >= WAITING_EVENTS:
            with self._lock:
                self._lost_events += 1
            return
        self._queue.put(_Event(name, at, values, of))

    def add_picture(self, picture: Picture) -> None:
        if self._ended:
            return
        size = picture.frame.image.nbytes
        with self._lock:
            fits = self._waiting == 0 or self._waiting + size <= WAITING_BYTES
            if fits:
                self._waiting += size
            else:
                self._left_out += 1
        if fits:
            self._queue.put(picture)
        else:
            self.add("picture_left_out", picture.frame.timestamp)

    def stop(self) -> None:
        """What is already waiting is still written."""
        self._queue.put(None)

    def join(self, timeout: float) -> None:
        self._thread.join(timeout)

    # Everything below runs in the thread of the recording.

    def _run(self) -> None:
        reason = "stopped"
        try:
            self._open()
            self._write_all()
        except _DiskFull:
            self.problem = Problem.DISK_FULL
            reason = self.problem
        except Exception as error:  # Whatever happens, the light must go on.
            logging.getLogger(__name__).exception("recording failed")
            self.detail = str(error)
            self.problem = Problem.FAILED
            reason = self.problem
        self._ended = True
        try:
            self._close(reason)
        except Exception as error:
            logging.getLogger(__name__).exception("recording could not be finished")
            self.detail = self.detail or str(error)
            self.problem = self.problem or Problem.FAILED
        while not self._queue.empty():  # The pictures need a lot of memory.
            self._queue.get()

    def _open(self) -> None:
        self._parent.mkdir(parents=True, exist_ok=True)
        self._check_space(self._parent)
        name = self._start_time.strftime("%Y-%m-%d %H-%M-%S")
        self._folder = _new_folder(self._parent, name)
        config = yaml.safe_dump(
            to_data(safe_config(self._config)), allow_unicode=True, sort_keys=False
        )
        (self._folder / "configuration.yaml").write_text(config, encoding="utf-8")
        self._log = (self._folder / "log.jsonl").open("w", encoding="utf-8", newline="\n")
        self._write("start", self.started, clock=self.started, date=self._start_time.isoformat())
        information = {
            "started": self._start_time.isoformat(),
            **describe_system(),
            "detection": dict(self._detection),
        }
        text = json.dumps(information, ensure_ascii=False, indent=2)
        (self._folder / "information.json").write_text(text + "\n", encoding="utf-8")

    def _write_all(self) -> None:
        due = time.perf_counter() + SYNC
        while True:
            try:
                item = self._queue.get(timeout=max(due - time.perf_counter(), 0.0))
            except Empty:
                pass
            else:
                if item is None:
                    return
                if isinstance(item, Picture):
                    self._write_picture(item)
                else:
                    self._write_event(item)
            if time.perf_counter() >= due:
                self._report_lost()
                self._sync()
                self._check_space(self._folder)
                due = time.perf_counter() + SYNC

    def _write_picture(self, picture: Picture) -> None:
        image = picture.frame.image
        height, width = image.shape[:2]
        shape = (picture.connection, width, height)
        if self._video is None or shape != self._shape:
            self._open_video(shape, picture)
        assert self._video is not None
        self._video.write(image)
        with self._lock:
            self._waiting -= image.nbytes
        place = self._video_path.name, self._index
        self._numbers[picture.frame.timestamp] = place
        if len(self._numbers) > KNOWN_PICTURES:
            self._numbers.popitem(last=False)
        self._write("picture", picture.frame.timestamp, video=place[0], picture=place[1])
        self._index += 1
        self._pictures += 1

    def _open_video(self, shape: tuple[int, int, int], picture: Picture) -> None:
        self._close_video()
        self._videos += 1
        self._index = 0
        self._shape = shape
        self._video_path = self._folder / f"video-{self._videos}.mkv"
        _, width, height = shape
        # MPEG-4 cannot store every rate with more digits.
        rate = round(min(max(picture.rate, 1.0), 240.0), 2)
        self._video = cv2.VideoWriter(
            str(self._video_path),
            cv2.CAP_FFMPEG,
            cv2.VideoWriter.fourcc(*"mp4v"),
            rate,
            (width, height),
        )
        if not self._video.isOpened():
            raise OSError(f"{self._video_path.name}: could not be created")
        self._write(
            "video",
            picture.frame.timestamp,
            name=self._video_path.name,
            width=width,
            height=height,
            rate=rate,
        )

    def _close_video(self) -> None:
        if self._video is not None:
            self._video.release()
            self._video = None
            _force_to_disk(self._video_path)

    def _write_event(self, event: _Event) -> None:
        values = dict(event.values)
        if event.of is not None:
            video, number = self._numbers.get(event.of, (None, None))
            values = {
                "picture_time": self._relative(event.of),
                "video": video,
                "picture": number,
                **values,
            }
        self._write(event.name, event.time, **values)

    def _write(self, name: str, at: float, /, **values: object) -> None:
        assert self._log is not None
        line = {"time": self._relative(at), "event": name, **values}
        self._log.write(json.dumps(line, ensure_ascii=False, separators=(",", ":")) + "\n")

    def _relative(self, at: float) -> float:
        return round(at - self.started, 5)

    def _report_lost(self) -> None:
        with self._lock:
            count, self._lost_events = self._lost_events, 0
        if count:
            self._write("events_left_out", time.perf_counter(), count=count)

    def _sync(self) -> None:
        assert self._log is not None
        self._log.flush()
        os.fsync(self._log.fileno())
        if self._video is not None:
            _force_to_disk(self._video_path)

    def _check_space(self, folder: Path) -> None:
        if shutil.disk_usage(folder).free < self._min_free_gb() * GB:
            raise _DiskFull

    def _close(self, reason: str) -> None:
        try:
            self._close_video()
        finally:
            if self._log is not None:
                with self._log:
                    self._report_lost()
                    self._write(
                        "end",
                        time.perf_counter(),
                        reason=reason,
                        pictures=self._pictures,
                        left_out=self._left_out,
                    )
                    self._sync()


def _new_folder(parent: Path, name: str) -> Path:
    number = 1
    while True:
        folder = parent / (name if number == 1 else f"{name} ({number})")
        try:
            folder.mkdir()
            return folder
        except FileExistsError:
            number += 1


def _force_to_disk(path: Path) -> None:
    """OpenCV has the file open and offers no way to do this itself."""
    with path.open("rb+") as file:
        os.fsync(file.fileno())
