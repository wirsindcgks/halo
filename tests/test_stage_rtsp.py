"""The simulated camera, seen through Halo's own video input."""

import socket
import threading
import time
from collections.abc import Iterator

import cv2
import numpy as np
import pytest

from halo.core.settings import SourceKind, VideoSource
from halo.inputs.opencv import OpenCvInput
from halo.tools.stage.rtsp import RtspServer


def picture() -> np.ndarray:
    image = np.zeros((1080, 1920, 3), np.uint8)
    image[:, 960:] = (200, 60, 20)
    cv2.circle(image, (400, 300), 100, (30, 200, 240), -1)
    return image


@pytest.fixture
def server() -> Iterator[RtspServer]:
    server = RtspServer(0)
    closing = threading.Event()

    def show() -> None:
        while not closing.wait(0.02):
            server.publish(picture())

    thread = threading.Thread(target=show)
    thread.start()
    yield server
    closing.set()
    thread.join()
    server.close()


def source(server: RtspServer) -> VideoSource:
    return VideoSource(SourceKind.RTSP, f"rtsp://127.0.0.1:{server.port}/stage")


def test_halo_reads_the_picture_and_can_come_back(server: RtspServer) -> None:
    for _ in range(2):
        video = OpenCvInput(source(server))
        for _ in range(5):
            frame = video.read()
            assert frame is not None
            assert frame.image.shape == (1080, 1920, 3)
            assert np.abs(frame.image.astype(int) - picture()).mean() < 2
        assert server.has_viewers
        video.close()
    end = time.perf_counter() + 5
    while server.has_viewers and time.perf_counter() < end:
        time.sleep(0.02)
    assert not server.has_viewers


def test_decoder_holds_back_no_pictures(
    server: RtspServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each thread of the decoder delays the picture by one more. The simulated camera cannot show
    this delay: its JPEG is always decoded at once, unlike the H.264 and H.265 of real cameras."""
    parameters: list[int] = []
    capture = cv2.VideoCapture

    def spy(address: str, backend: int, values: list[int]) -> cv2.VideoCapture:
        parameters.extend(values)
        return capture(address, backend, values)

    monkeypatch.setattr(cv2, "VideoCapture", spy)
    video = OpenCvInput(source(server))
    assert video.read() is not None
    video.close()
    options = dict(zip(parameters[::2], parameters[1::2], strict=True))
    assert options.get(cv2.CAP_PROP_N_THREADS) == 1


@pytest.mark.parametrize("data", [b"nonsense\r\n\r\n", b"x" * 40_000, b"PLAY\r\n\r\n", b""])
def test_garbage_does_not_stop_the_server(server: RtspServer, data: bytes) -> None:
    with socket.create_connection(("127.0.0.1", server.port)) as connection:
        try:
            connection.sendall(data)
        except OSError:
            pass  # Already refused.
    video = OpenCvInput(source(server))
    assert video.read() is not None
    video.close()


def test_viewer_that_wants_udp_is_told_no(server: RtspServer) -> None:
    with socket.create_connection(("127.0.0.1", server.port), timeout=5) as connection:
        connection.sendall(
            b"SETUP rtsp://x/stage RTSP/1.0\r\nCSeq: 7\r\n"
            b"Transport: RTP/AVP;unicast;client_port=5000-5001\r\n\r\n"
        )
        answer = connection.recv(1000)
    assert answer.startswith(b"RTSP/1.0 461") and b"CSeq: 7" in answer


def test_messages_of_a_viewer_never_pile_up(server: RtspServer) -> None:
    with socket.create_connection(("127.0.0.1", server.port), timeout=5) as connection:
        connection.sendall(b"PLAY rtsp://x/stage RTSP/1.0\r\nCSeq: 1\r\n\r\n")
        for _ in range(3000):  # 3 MB of reports, more than the buffers of a connection hold.
            connection.sendall(b"$\1\3\xfc" + bytes(1020))
            connection.setblocking(False)
            try:
                while connection.recv(1 << 20):
                    pass
            except BlockingIOError:
                pass
            connection.settimeout(5)


def test_used_port_is_an_error() -> None:
    first = RtspServer(0)
    with pytest.raises(OSError):
        RtspServer(first.port)
    first.close()
