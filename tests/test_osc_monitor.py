import re
import time

import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from halo.core.devices import MovingHead
from halo.core.interfaces import LightValues
from halo.outputs.osc import OscOutput
from halo.outputs.profile import OscProfile, ValueFormat
from halo.tools.osc_monitor import MonitorWindow, OscReceiver, RateCounter, parse_arguments
from halo.ui.i18n import Translator


def test_rate_counts_the_messages_of_the_last_second() -> None:
    rates = RateCounter()
    for i in range(80):
        rates.add("/pan", i / 40)
    rates.add("/zoom", 0.0)
    assert rates.rate("/pan", now=1.99) == 40
    assert rates.rate("/zoom", now=1.99) == 0
    assert rates.rate("/pan", now=10.0) == 0


def test_port_is_selectable() -> None:
    assert parse_arguments([]).port == 21600
    assert parse_arguments(["--port", "9000"]).port == 9000


def test_window_shows_every_message_and_the_rate_per_address(qapp: QApplication) -> None:
    receiver = OscReceiver(0)
    window = MonitorWindow(Translator("en"), receiver)
    profile = OscProfile(
        "Test", receiver.port, pan=ValueFormat("/{name}/pan"), release="/{name}/clear"
    )
    head = MovingHead("A", profile="Test", addresses=profile.addresses("A"))
    output = OscOutput({"Test": profile}, [head])
    output.send("A", LightValues(12.5, 0, 20, 0))
    output.send("A", LightValues(13.5, 0, 20, 0))
    output.release("A")
    output.close()
    end = time.perf_counter() + 3
    while window.log.toPlainText().count("\n") < 2 and time.perf_counter() < end:
        QTest.qWait(10)
    lines = window.log.toPlainText().splitlines()
    assert [re.sub(r"^\d\d:\d\d:\d\d\.\d{3}  ", "", line) for line in lines] == [
        "/A/pan  12.5",
        "/A/pan  13.5",
        "/A/clear  ",
    ]
    assert [[window.cell(row, column) for column in range(4)] for row in range(2)] == [
        ["/A/pan", "13.5", "2", "2"],
        ["/A/clear", "", "1", "1"],
    ]
    window.close()


def test_invalid_packet_is_shown_and_does_not_stop_the_monitor(qapp: QApplication) -> None:
    import socket

    receiver = OscReceiver(0)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
        sender.sendto(b"nonsense", ("127.0.0.1", receiver.port))
    end = time.perf_counter() + 3
    messages = receiver.receive()
    while not messages and time.perf_counter() < end:
        time.sleep(0.01)
        messages = receiver.receive()
    assert [(m.address, m.values) for m in messages] == [("?", (b"nonsense",))]
    receiver.close()


def test_used_port_is_an_error() -> None:
    first = OscReceiver(0)
    with pytest.raises(OSError):
        OscReceiver(first.port)
    first.close()
