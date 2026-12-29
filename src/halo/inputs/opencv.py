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

# TCP loses no parts of the picture. Set once here and not for each source, because changing the
# environment while other threads run is not safe. No "fflags;nobuffer": it costs files their first
# frame, and `FrameReader` empties the buffer anyway.
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp|flags;low_delay")

TIMEOUT_MS = 5000


class OpenCvInput(VideoInput):
    def __init__(self, source: VideoSource) -> None:
        self._source = source
        self._capture = _open(source)
        self._is_file = source.kind is SourceKind.FILE
        rate = self._capture.get(cv2.CAP_PROP_FPS) if self._is_file else 0.0
        self._interval = 1 / rate if 0 < rate <= 1000 else 0.04
        self._due = time.perf_counter()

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
        return Frame(np.asarray(image, dtype=np.uint8), time.perf_counter())

    def close(self) -> None:
        self._capture.release()

    def _wait_until_due(self) -> None:
        now = time.perf_counter()
        if self._due > now:
            time.sleep(self._due - now)
        elif now - self._due > 1:
            self._due = now  # After a long pause, do not rush through the frames.
        self._due += self._interval


def _open(source: VideoSource) -> cv2.VideoCapture:
    match source.kind:
        case SourceKind.DEVICE if source.address.isdecimal():
            capture = cv2.VideoCapture(int(source.address))
            # Devices start with a small picture. They choose the closest size they support.
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
            capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        case SourceKind.RTSP if source.address.lower().startswith(("rtsp://", "rtsps://")):
            options = [
                *(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, TIMEOUT_MS),
                *(cv2.CAP_PROP_READ_TIMEOUT_MSEC, TIMEOUT_MS),
                # Each thread of the decoder holds back one picture. By default, OpenCV uses one per
                # processor core, up to 16: more than half a second. The variable above cannot
                # change that.
                *(cv2.CAP_PROP_N_THREADS, 1),
            ]
            capture = cv2.VideoCapture(source.address, cv2.CAP_FFMPEG, options)
        case SourceKind.FILE:
            capture = cv2.VideoCapture(source.address, cv2.CAP_FFMPEG)
        case _:
            raise VideoInputError(f"{source.shown_address}: not a valid address")
    if not capture.isOpened():
        capture.release()
        raise VideoInputError(f"{source.shown_address}: could not be opened")
    return capture
