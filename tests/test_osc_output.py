import socket
import time
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from pythonosc.osc_message import OscMessage

from halo.core.devices import Addresses, MovingHead
from halo.core.interfaces import LightValues
from halo.outputs.osc import OscOutput
from halo.outputs.profile import NumberType, OscProfile, ValueFormat, load_profiles

VALUES = LightValues(pan=90.0, tilt=-45.0, zoom=20.0, dimmer=0.5)


class Receiver:
    def __init__(self) -> None:
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._socket.bind(("127.0.0.1", 0))
        self._socket.settimeout(2)
        self.port: int = self._socket.getsockname()[1]

    def receive(self, count: int) -> list[tuple[str, list[object]]]:
        messages = [OscMessage(self._socket.recv(4096)) for _ in range(count)]
        return [(message.address, list(message.params)) for message in messages]

    def is_silent(self) -> bool:
        self._socket.settimeout(0.1)
        try:
            self._socket.recv(4096)
        except TimeoutError:
            return True
        return False

    def close(self) -> None:
        self._socket.close()


@pytest.fixture
def receiver() -> Iterator[Receiver]:
    receiver = Receiver()
    yield receiver
    receiver.close()


def profile(receiver: Receiver, release: str = "/{name}/clear") -> OscProfile:
    return OscProfile(
        "Test",
        port=receiver.port,
        pan=ValueFormat("/{name}/pan"),
        tilt=ValueFormat("/{name}/tilt"),
        zoom=ValueFormat("/{name}/zoom"),
        dimmer=ValueFormat("/{name}/dimmer"),
        release=release,
    )


def head(profile: OscProfile, name: str = "Wash left", **values: object) -> MovingHead:
    return MovingHead(
        name,
        profile=profile.name,
        addresses=profile.addresses(name),
        **values,  # type: ignore[arg-type]
    )


def sent_numbers(receiver: Receiver, profile: OscProfile, head: MovingHead) -> list[object]:
    output = OscOutput({profile.name: profile}, [head])
    output.send(head.name, VALUES)
    output.close()
    return [params[0] for _, params in receiver.receive(4)]


def test_values_are_sent_to_the_addresses_of_the_device(receiver: Receiver) -> None:
    used = profile(receiver)
    output = OscOutput({"Test": used}, [head(used), head(used, "Other")])
    output.send("Wash left", VALUES)
    assert receiver.receive(4) == [
        ("/Wash_left/pan", [90.0]),
        ("/Wash_left/tilt", [-45.0]),
        ("/Wash_left/zoom", [20.0]),
        ("/Wash_left/dimmer", [0.5]),
    ]
    output.close()


def test_missing_dimmer_value_is_not_sent(receiver: Receiver) -> None:
    used = profile(receiver)
    output = OscOutput({"Test": used}, [head(used)])
    output.send("Wash left", replace(VALUES, dimmer=None))
    addresses = [address for address, _ in receiver.receive(3)]
    assert addresses == ["/Wash_left/pan", "/Wash_left/tilt", "/Wash_left/zoom"]
    assert receiver.is_silent()
    output.close()


def test_edited_address_is_used_and_an_empty_one_is_left_out(receiver: Receiver) -> None:
    used = profile(receiver)
    addresses = Addresses(pan="/my/pan", dimmer="/my/dimmer")
    output = OscOutput({"Test": used}, [MovingHead("A", profile="Test", addresses=addresses)])
    output.send("A", VALUES)
    assert receiver.receive(2) == [("/my/pan", [90.0]), ("/my/dimmer", [0.5])]
    assert receiver.is_silent()
    output.close()


def test_values_are_converted_to_the_range_and_type_of_the_profile(receiver: Receiver) -> None:
    used = OscProfile(
        "Test",
        port=receiver.port,
        pan=ValueFormat("/pan", range=(0.0, 1.0)),
        tilt=ValueFormat("/tilt", scale=2.0),
        zoom=ValueFormat("/zoom", range=(255.0, 0.0), type=NumberType.INT),
        dimmer=ValueFormat("/dimmer", range=(0.0, 100.0), type=NumberType.INT),
    )
    device = head(used, pan_range=(-180.0, 180.0), tilt_range=(-90.0, 90.0), zoom_range=(10, 60))
    assert sent_numbers(receiver, used, device) == [0.75, -90.0, 204, 50]


def test_inverted_axes_are_mirrored(receiver: Receiver) -> None:
    device = head(profile(receiver), invert_pan=True, invert_tilt=True)
    assert sent_numbers(receiver, profile(receiver), device) == [-90.0, 45.0, 20.0, 0.5]


def test_values_stay_within_the_range_of_the_device(receiver: Receiver) -> None:
    device = head(
        profile(receiver), pan_range=(-45.0, 60.0), tilt_range=(0.0, 90.0), zoom_range=(25.0, 40.0)
    )
    assert sent_numbers(receiver, profile(receiver), device) == [60.0, 0.0, 25.0, 0.5]


def test_release_sends_one_message_without_a_value(receiver: Receiver) -> None:
    used = profile(receiver)
    output = OscOutput({"Test": used}, [head(used)])
    output.release("Wash left")
    assert receiver.receive(1) == [("/Wash_left/clear", [])]
    output.close()


def test_release_without_an_address_sends_nothing(receiver: Receiver) -> None:
    used = profile(receiver, release="")
    output = OscOutput({"Test": used}, [head(used)])
    output.release("Wash left")
    assert receiver.is_silent()
    output.close()


def test_creating_and_closing_sends_nothing(receiver: Receiver) -> None:
    used = profile(receiver)
    OscOutput({"Test": used}, [head(used)]).close()
    assert receiver.is_silent()


def test_missing_target_does_not_stop_the_program(receiver: Receiver) -> None:
    used = profile(receiver)
    receiver.close()
    output = OscOutput({"Test": used}, [head(used), MovingHead("Lost", profile="gone")])
    start = time.perf_counter()
    for _ in range(20):
        output.send("Wash left", VALUES)
        output.send("Lost", VALUES)
        output.send("unknown", VALUES)
        output.release("unknown")
    assert time.perf_counter() - start < 0.5
    output.close()


def test_lightkey_profile_is_included(tmp_path: Path) -> None:
    profiles, problems = load_profiles(tmp_path / "none")
    assert problems == []
    lightkey = profiles["Lightkey"]
    assert (lightkey.host, lightkey.port) == ("127.0.0.1", 21600)
    assert lightkey.addresses("Wash left") == Addresses(
        pan="/fixture/Wash_left/overrides/panAngle",
        tilt="/fixture/Wash_left/overrides/tiltAngle",
        zoom="/fixture/Wash_left/overrides/zoomAngle",
        dimmer="/fixture/Wash_left/overrides/dimmer",
        release="/fixture/Wash_left/overrides/clear",
    )


def test_own_profiles_are_added_and_replace_included_ones(tmp_path: Path) -> None:
    (tmp_path / "a.yaml").write_text(
        "name: Desk\nport: 9000\npan: {address: '/{name}/p', type: int, range: [0, 255]}"
    )
    (tmp_path / "b.yaml").write_text("name: Lightkey\nhost: 10.0.0.5\nport: 21600")
    profiles, problems = load_profiles(tmp_path)
    assert problems == []
    assert profiles["Desk"].pan == ValueFormat("/{name}/p", NumberType.INT, (0.0, 255.0))
    assert profiles["Lightkey"].host == "10.0.0.5"


@pytest.mark.parametrize(
    "text",
    [
        "name: [",
        "name: ''\nport: 1",
        "name: A\nport: 70000",
        "name: A\nport: 1\nhost: my-mac",
        "name: A\nport: 1\npan: {address: pan}",
        "name: A\nport: 1\npan: {address: '/{nmae}'}",
        "name: A\nport: 1\nrelease: clear",
    ],
)
def test_broken_profile_is_reported_and_left_out(tmp_path: Path, text: str) -> None:
    (tmp_path / "bad.yaml").write_text(text)
    profiles, [problem] = load_profiles(tmp_path)
    assert "bad.yaml" in problem
    assert set(profiles) == {"Lightkey"}
