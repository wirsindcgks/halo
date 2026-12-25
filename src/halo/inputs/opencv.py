"""Video from a local device, an RTSP camera or a file, read with OpenCV."""

import os
import time

import cv2
import numpy as np

from halo.core.interfaces import Frame, VideoInput, VideoInputError
from halo.core.settings import SourceKind, VideoSource

# On Linux, OpenCV points Qt to its own plugins, which do not fit PySide6.
for _name in ("QT_QPA_PLATFORM_PLUGIN_PATH", "QT_QPA_FONTDIR"):
    if "cv2" in os.environ.get(_name, ""):
        del os.environ[_name]

# TCP loses no parts of the picture, no buffer avoids delay. Only for streams: without the buffer, a
# file loses its first frame.
STREAM_OPTIONS = "rtsp_transport;tcp|fflags;nobuffer|flags;low_delay"
TIMEOUT_MS = 5000


class OpenCvInput(VideoInput):
    def __init__(self, source: VideoSource) -> None:
        self._source = source
        self._capture = _open(source)
        self._is_file = source.kind is SourceKind.FILE
        rate = self._capture.get(cv2.CAP_PROP_FPS) if self._is_file else 0.0
        self._interval = 1 / rate if 0 < rate <= 1000 else 0.04
        self._due = time.monotonic()

    def read(self) -> Frame | None:
        ok, image = self._capture.read()
        if not ok and self._is_file:
            if not self._source.repeat:
                return None
            self._capture.release()
            self._capture = _open(self._source)
            ok, image = self._capture.read()
        if not ok:
            raise VideoInputError(f"{self._source.shown_address}: no picture")
        if self._is_file:
            self._wait_until_due()
        return Frame(np.asarray(image, dtype=np.uint8), time.monotonic())

    def close(self) -> None:
        self._capture.release()

    def _wait_until_due(self) -> None:
        now = time.monotonic()
        if self._due > now:
            time.sleep(self._due - now)
        elif now - self._due > 1:
            self._due = now  # After a long pause, do not rush through the frames.
        self._due += self._interval


def _open(source: VideoSource) -> cv2.VideoCapture:
    # OpenCV reads the options from the environment each time it opens something.
    os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = (
        STREAM_OPTIONS if source.kind is SourceKind.RTSP else ""
    )
    match source.kind:
        case SourceKind.DEVICE if source.address.isdecimal():
            capture = cv2.VideoCapture(int(source.address))
            # Devices start with a small picture. They choose the closest size they support.
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
            capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        case SourceKind.RTSP if source.address.lower().startswith(("rtsp://", "rtsps://")):
            timeouts = [
                *(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, TIMEOUT_MS),
                *(cv2.CAP_PROP_READ_TIMEOUT_MSEC, TIMEOUT_MS),
            ]
            capture = cv2.VideoCapture(source.address, cv2.CAP_FFMPEG, timeouts)
        case SourceKind.FILE:
            capture = cv2.VideoCapture(source.address, cv2.CAP_FFMPEG)
        case _:
            raise VideoInputError(f"{source.shown_address}: not a valid address")
    if not capture.isOpened():
        capture.release()
        raise VideoInputError(f"{source.shown_address}: could not be opened")
    return capture
