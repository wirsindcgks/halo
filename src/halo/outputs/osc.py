"""Light output by OSC over UDP."""

import socket
from collections.abc import Iterable, Mapping

from pythonosc.osc_message_builder import OscMessageBuilder

from halo.core.devices import MovingHead, Range
from halo.core.interfaces import LightOutput, LightValues
from halo.outputs.profile import NumberType, OscProfile, ValueFormat


class OscOutput(LightOutput):
    """Devices that are unknown or have a missing profile are ignored."""

    def __init__(self, profiles: Mapping[str, OscProfile], heads: Iterable[MovingHead]) -> None:
        self._profiles = profiles
        self.set_heads(heads)
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._socket.setblocking(False)

    def set_heads(self, heads: Iterable[MovingHead]) -> None:
        """Use the new addresses and ranges from now on. Sends nothing."""
        profiles = self._profiles
        self._targets = {
            head.name: (head, profiles[head.profile]) for head in heads if head.profile in profiles
        }

    def send(self, device: str, values: LightValues) -> None:
        if device not in self._targets:
            return
        head, profile = self._targets[device]
        to = head.addresses
        full = (0.0, 1.0)
        for address, value, form, limits, invert in (
            (to.pan, values.pan, profile.pan, head.pan_range, head.invert_pan),
            (to.tilt, values.tilt, profile.tilt, head.tilt_range, head.invert_tilt),
            (to.zoom, values.zoom, profile.zoom, head.zoom_range, False),
            (to.dimmer, values.dimmer, profile.dimmer, full, False),
        ):
            self._send(profile, address, convert(value, form, limits, invert))

    def release(self, device: str) -> None:
        if device in self._targets:
            head, profile = self._targets[device]
            self._send(profile, head.addresses.release)

    def close(self) -> None:
        self._socket.close()

    def _send(self, profile: OscProfile, address: str, *values: int | float) -> None:
        if not address:
            return
        message = OscMessageBuilder(address)
        for value in values:
            message.add_arg(value, "i" if isinstance(value, int) else "f")
        try:
            self._socket.sendto(message.build().dgram, (profile.host, profile.port))
        except OSError:
            pass  # The target is away. The next message may arrive again.


def convert(value: float, form: ValueFormat, limits: Range, invert: bool) -> int | float:
    """Convert a value of Halo to what the target program expects."""
    low, high = limits
    value = min(max(value, low), high)
    if form.range is None:
        result = (-value if invert else value) * form.scale
    else:
        part = (value - low) / (high - low)
        start, end = form.range
        result = start + (1 - part if invert else part) * (end - start)
    return round(result) if form.type is NumberType.INT else result
