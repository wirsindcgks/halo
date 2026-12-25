"""A small RTSP server that shows pictures as a network camera does.

JPEG over RTP (RFC 2435), sent inside the RTSP connection, which is how Halo asks for it. Only for
programs on this computer.
"""

import re
import select
import socket
import struct
import threading
import time
from collections.abc import Iterator

import cv2
import numpy as np
from numpy.typing import NDArray

PORT = 8554
JPEG_QUALITY = 90
_PACKET = 7000
"""Bytes of a picture per packet. FFmpeg accepts packets of up to 8 kB."""
_MAX_REQUEST = 16_384
_TIMEOUT = 5.0
"""For a viewer that does not take the pictures any more, in seconds."""


class RtspServer:
    """Raises `OSError` when the port is in use. Every viewer has its own thread."""

    def __init__(self, port: int = PORT) -> None:
        self._listener = socket.create_server(("127.0.0.1", port))
        self.port: int = self._listener.getsockname()[1]
        self._changed = threading.Condition()
        self._image: NDArray[np.uint8] | None = None
        self._number = 0
        self._viewers = 0
        self._closing = False
        threading.Thread(target=self._accept, name="rtsp", daemon=True).start()

    @property
    def has_viewers(self) -> bool:
        return self._viewers > 0

    def publish(self, image: NDArray[np.uint8]) -> None:
        """Show this picture (blue, green, red) from now on. Do not change it afterwards."""
        with self._changed:
            self._image = image
            self._number += 1
            self._changed.notify_all()

    def close(self) -> None:
        with self._changed:
            self._closing = True
            self._changed.notify_all()
        self._listener.close()

    def _accept(self) -> None:
        while True:
            try:
                connection, _ = self._listener.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(connection,), daemon=True).start()

    def _serve(self, connection: socket.socket) -> None:
        with connection:
            try:
                connection.settimeout(60)
                self._answer(connection)
            except (OSError, ValueError):
                pass  # The viewer is gone or does not speak RTSP.

    def _answer(self, connection: socket.socket) -> None:
        for method, url, headers in _requests(connection):
            extra, body = "", ""
            status = "200 OK"
            match method:
                case "OPTIONS":
                    extra = "Public: OPTIONS, DESCRIBE, SETUP, PLAY, TEARDOWN, GET_PARAMETER\r\n"
                case "DESCRIBE":
                    body = (
                        "v=0\r\no=- 0 0 IN IP4 127.0.0.1\r\ns=Simulated stage\r\n"
                        "c=IN IP4 127.0.0.1\r\nt=0 0\r\nm=video 0 RTP/AVP 26\r\na=control:video\r\n"
                    )
                    extra = f"Content-Base: {url.rstrip('/')}/\r\nContent-Type: application/sdp\r\n"
                case "SETUP" if "RTP/AVP/TCP" in headers.get("transport", ""):
                    extra = "Transport: RTP/AVP/TCP;unicast;interleaved=0-1\r\n"
                case "SETUP":
                    status = "461 Unsupported Transport"
                case "PLAY" | "GET_PARAMETER" | "TEARDOWN":
                    pass
                case _:
                    status = "501 Not Implemented"
            sequence = headers.get("cseq", "0")
            connection.sendall(
                f"RTSP/1.0 {status}\r\nCSeq: {sequence}\r\nSession: 1\r\n{extra}"
                f"Content-Length: {len(body)}\r\n\r\n{body}".encode()
            )
            if method == "PLAY":
                self._play(connection)
                return
            if method == "TEARDOWN":
                return

    def _play(self, connection: socket.socket) -> None:
        connection.settimeout(_TIMEOUT)
        with self._changed:
            self._viewers += 1
        try:
            self._send_pictures(connection)
        finally:
            with self._changed:
                self._viewers -= 1

    def _send_pictures(self, connection: socket.socket) -> None:
        shown = 0
        sequence = 0
        while True:
            with self._changed:
                while self._number == shown and not self._closing:
                    self._changed.wait()
                if self._closing or self._image is None:
                    return
                image, shown = self._image, self._number
            # Reports and signs of life of the viewer do not matter, but unread they would block it.
            while select.select([connection], [], [], 0)[0]:
                if not connection.recv(4096):
                    return
            packets = rtp_packets(image, sequence, int(time.perf_counter() * 90_000))
            sequence += len(packets)
            connection.sendall(b"".join(b"$\0" + struct.pack(">H", len(p)) + p for p in packets))


def _requests(connection: socket.socket) -> Iterator[tuple[str, str, dict[str, str]]]:
    """Method, address and headers of each request until the viewer closes the connection."""
    data = b""
    while True:
        while b"\r\n\r\n" not in data:
            if len(data) > _MAX_REQUEST:
                raise ValueError("request too long")
            received = connection.recv(4096)
            if not received:
                return
            data += received
        head, data = data.split(b"\r\n\r\n", 1)
        first, *lines = head.decode("latin-1").split("\r\n")
        found = re.fullmatch(r"(\w+) (\S+) RTSP/1\.\d", first)
        if found is None:
            raise ValueError("not RTSP")
        pairs = [line.partition(":") for line in lines]
        yield found[1], found[2], {name.strip().lower(): text.strip() for name, _, text in pairs}


def rtp_packets(image: NDArray[np.uint8], sequence: int, timestamp: int) -> list[bytes]:
    """The picture as JPEG in RTP packets. Width and height must be multiples of 8, below 2048."""
    options = [
        *(cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY),
        *(cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_420),
    ]
    _, encoded = cv2.imencode(".jpg", image, options)
    tables, scan = _split_jpeg(encoded.tobytes())
    height, width = image.shape[:2]
    packets: list[bytes] = []
    for offset in range(0, len(scan), _PACKET):
        part = scan[offset : offset + _PACKET]
        is_last = offset + _PACKET >= len(scan)
        header = struct.pack(
            ">BBHII",
            *(0x80, 26 | (0x80 if is_last else 0)),
            *((sequence + len(packets)) & 0xFFFF, timestamp & 0xFFFFFFFF, 1),
        )
        # Type 1: 4:2:0. Quality 255: the quantization tables come with the first packet.
        header += struct.pack(">IBBBB", offset, 1, 255, width // 8, height // 8)
        if offset == 0:
            header += struct.pack(">BBH", 0, 0, len(tables)) + tables
        packets.append(header + part)
    return packets


def _split_jpeg(data: bytes) -> tuple[bytes, bytes]:
    """The quantization tables and the compressed picture without the headers."""
    tables: dict[int, bytes] = {}
    place = 2
    while True:
        marker, length = data[place + 1], int.from_bytes(data[place + 2 : place + 4])
        content = data[place + 4 : place + 2 + length]
        place += 2 + length
        if marker == 0xDB:
            for start in range(0, len(content), 65):
                tables[content[start]] = content[start + 1 : start + 65]
        elif marker == 0xDA:
            return tables[0] + tables[1], data[place:-2]
