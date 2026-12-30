"""The sequence every moving head goes through: move dark, wait, fade in, fade out.

When the lighting software controls the dimmer, only the aim is left: no waiting and no fades."""

from enum import Enum, auto

from halo.core.interfaces import LightOutput, LightValues
from halo.core.settings import WashSettings
from halo.core.travel import Travel

type Aim = tuple[float, float, float]
"""Pan, tilt and zoom."""

TOLERANCE = 1e-9
"""For times and levels that differ only by rounding."""


class _Phase(Enum):
    IDLE = auto()
    """Dark; nothing is sent."""
    WAITING = auto()
    """Dark at the new position until the wash has arrived. Never with an external dimmer."""
    LIT = auto()
    """At the target: fading in or at full brightness, or dark while the light is switched off."""
    FADING_OUT = auto()


class _Then(Enum):
    """What follows after fading out."""

    IDLE = auto()
    MOVE = auto()
    RELEASE = auto()


class HeadControl:
    """Controls one moving head. The operator's methods only set what `update` does next."""

    def __init__(
        self,
        name: str,
        output: LightOutput,
        settings: WashSettings,
        travel: Travel | None = None,
    ) -> None:
        self.settings = settings
        self.travel = travel
        """Calculates when the wash has arrived. Without it, a fixed time has to pass."""
        self._name = name
        self._output = output
        self._external_dimmer = False
        self._engaged = False
        self._used = False
        self._light = True
        self._phase = _Phase.IDLE
        self._then = _Then.IDLE
        self._aim: Aim = (0.0, 0.0, 0.0)
        self._next_aim = self._aim
        self._level = 0.0
        self._sent_aim: Aim | None = None
        """Where the wash is or moves to; `None` while the lighting software controls it."""
        self._departed = False
        """Whether the new target was sent."""
        self._waiting_since: float | None = None
        """Start of the fixed time, or of the reserve after the calculated arrival."""
        self._last_update: float | None = None

    @property
    def external_dimmer(self) -> bool:
        """Whether the lighting software controls the dimmer."""
        return self._external_dimmer

    @external_dimmer.setter
    def external_dimmer(self, external: bool) -> None:
        if external == self._external_dimmer:
            return
        self._external_dimmer = external
        self._level = 0.0
        if external:
            self._light = True
            if self._phase is _Phase.WAITING:
                self._phase = _Phase.LIT
            elif self._phase is _Phase.FADING_OUT and self._then is _Then.MOVE:
                self._aim_at_once(self._next_aim)

    @property
    def is_engaged(self) -> bool:
        return self._engaged

    @property
    def is_active(self) -> bool:
        """Whether the wash lights a target or is on the way to one."""
        if self._phase is _Phase.FADING_OUT:
            return self._then is _Then.MOVE
        return self._phase is not _Phase.IDLE

    @property
    def is_moving(self) -> bool:
        """Whether the wash is on the way to a new target."""
        return self.is_active and self._phase is not _Phase.LIT

    @property
    def is_light_on(self) -> bool:
        """Whether the operator wants light at the target. It is still dark on the way."""
        return self._light

    @property
    def is_released(self) -> bool:
        """Whether the lighting software controls the moving head."""
        return not self._engaged and not self._used

    def engage(self) -> None:
        self._engaged = True
        if self._then is _Then.RELEASE:
            self._then = _Then.IDLE

    def disengage(self) -> None:
        self._engaged = False
        if self._used:
            self._fade_out(_Then.RELEASE)

    def go_to(self, aim: Aim) -> None:
        """Light a new target. Move there dark or with the light on, depending on the settings."""
        if not self._engaged:
            return
        self._used = True
        was_light_on, self._light = self._light, True
        if self._external_dimmer:
            self._aim_at_once(aim)
        elif self._phase is _Phase.LIT and self.settings.move_lit and was_light_on:
            self._aim = aim
        elif self._phase in (_Phase.LIT, _Phase.FADING_OUT):
            self._next_aim = aim
            self._fade_out(_Then.MOVE)
        else:
            self._start_waiting(aim)

    def track(self, aim: Aim) -> None:
        """The current target has moved. Follow it without fading."""
        if self._phase is _Phase.FADING_OUT:
            if self._then is _Then.MOVE:
                self._next_aim = aim
        elif self.is_active:
            self._aim = aim

    def set_light(self, on: bool) -> None:
        """Switch only the light. The wash keeps its target and goes on following it."""
        if self.is_active and not self._external_dimmer:
            self._light = on

    def switch_off(self) -> None:
        """Fade out and end the target. With an external dimmer, the wash stays where it is."""
        if self._engaged and self.is_active:
            self._fade_out(_Then.IDLE)

    def update(self, now: float) -> None:
        """Send the values for this moment. Call it evenly, about 40 times per second."""
        elapsed = 0.0 if self._last_update is None else now - self._last_update
        self._last_update = now
        arrived = self._travel(elapsed)
        match self._phase:
            case _Phase.IDLE:
                pass
            case _Phase.WAITING:
                if self._waiting_since is None and (arrived or self.travel is None):
                    self._waiting_since = now
                self._send()
                self._departed = True
                wait = self.settings.wait_time if self.travel is None else self.settings.reserve
                if (
                    self._waiting_since is not None
                    and now - self._waiting_since >= wait - TOLERANCE
                ):
                    self._phase = _Phase.LIT
            case _Phase.LIT:
                if self._external_dimmer:
                    pass  # The level stays 0, so that no fade delays the next step.
                elif self._light:
                    step = self._fade_step(self.settings.fade_in, elapsed)
                    self._level = min(self._level + step, self.settings.max_brightness)
                else:
                    self._level -= self._fade_step(self.settings.fade_out, elapsed)
                    if self._level <= TOLERANCE:
                        self._level = 0.0
                self._send()
            case _Phase.FADING_OUT:
                self._level -= self._fade_step(self.settings.fade_out, elapsed)
                if self._level > TOLERANCE:
                    self._send()
                    return
                self._level = 0.0
                self._send()
                self._finish_fade_out()

    def _fade_out(self, then: _Then) -> None:
        self._phase = _Phase.FADING_OUT
        self._then = then

    def _finish_fade_out(self) -> None:
        self._phase = _Phase.IDLE
        if self._then is _Then.MOVE:
            self._start_waiting(self._next_aim)
        elif self._then is _Then.RELEASE:
            self._output.release(self._name)
            self._used = False
            self._sent_aim = None
            if self.travel is not None:
                self.travel.forget()
        self._then = _Then.IDLE

    def _aim_at_once(self, aim: Aim) -> None:
        self._aim = aim
        self._phase = _Phase.LIT
        self._then = _Then.IDLE

    def _start_waiting(self, aim: Aim) -> None:
        self._aim = aim
        self._phase = _Phase.WAITING
        self._departed = False
        self._waiting_since = None

    def _travel(self, elapsed: float) -> bool:
        """Go on with the calculated move. Return whether the wash has reached its target.

        A moving target counts as reached at the place that was sent last.
        """
        if self.travel is None or self._sent_aim is None:
            return False
        return self.travel.move(self._sent_aim[:2], elapsed) and self._departed

    def _fade_step(self, fade_time: float, elapsed: float) -> float:
        """How much the level changes. A fade over the full brightness takes the fade time."""
        full = self.settings.max_brightness
        return full * elapsed / fade_time if fade_time > 0 and full > 0 else 1.0

    def _send(self) -> None:
        self._sent_aim = self._aim
        pan, tilt, zoom = self._aim
        dimmer = None if self._external_dimmer else self._level
        self._output.send(self._name, LightValues(pan, tilt, zoom, dimmer))
