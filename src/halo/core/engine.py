"""Runs all moving heads: turns positions in the picture into light values."""

import logging
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from halo.core.area import contains
from halo.core.calibration import CalibrationError, Interpolator
from halo.core.control import HeadControl
from halo.core.devices import MovingHead
from halo.core.interfaces import LightOutput
from halo.core.settings import WashSettings

UPDATES_PER_SECOND = 40
_AT_ONCE = WashSettings(wait_time=0.0, fade_in=0.0, fade_out=0.0)


@dataclass(frozen=True)
class HeadStatus:
    engaged: bool
    released: bool
    """Whether the lighting software controls the moving head. Neither engaged nor released: it is
    fading out before the release."""
    active: bool
    position: tuple[float, float] | None
    """The current target in the picture."""
    problem: str
    """Why the moving head cannot be used: the key of a `CalibrationError`, or empty."""


class _Head:
    def __init__(self, head: MovingHead, output: LightOutput) -> None:
        self.control = HeadControl(head.name, output, head.settings)
        self.position: tuple[float, float] | None = None
        self.configure(head)

    def configure(self, head: MovingHead) -> None:
        self.head = head
        self.control.settings = head.settings
        self.problem = ""
        self.interpolator: Interpolator | None = None
        try:
            self.interpolator = Interpolator(head.points, head)
        except CalibrationError as error:
            self.problem = error.key


class Engine:
    """All methods may be called from any thread and return at once."""

    def __init__(self, output: LightOutput) -> None:
        self._output = output
        self._heads: dict[str, _Head] = {}
        self._lock = threading.RLock()

    def set_heads(self, heads: Iterable[MovingHead]) -> None:
        """Use the new settings. Moving heads that are gone are released at once."""
        with self._lock:
            old, self._heads = self._heads, {}
            for head in heads:
                known = old.pop(head.name, None)
                if known is None:
                    known = _Head(head, self._output)
                elif known.head != head:
                    known.configure(head)
                self._heads[head.name] = known
            for removed in old.values():
                removed.control.settings = _AT_ONCE
                removed.control.disengage()
                removed.control.update(time.perf_counter())

    def status(self, name: str) -> HeadStatus:
        with self._lock:
            entry = self._heads[name]
            control = entry.control
            active = control.is_active
            return HeadStatus(
                engaged=control.is_engaged,
                released=control.is_released,
                active=active,
                position=entry.position if active else None,
                problem=entry.problem,
            )

    @property
    def all_released(self) -> bool:
        with self._lock:
            return all(entry.control.is_released for entry in self._heads.values())

    def settings(self, name: str) -> WashSettings:
        with self._lock:
            return self._heads[name].control.settings

    def change_settings(self, name: str, settings: WashSettings) -> None:
        """Use other settings until `set_heads` brings changed ones."""
        with self._lock:
            self._heads[name].control.settings = settings

    def engage(self, name: str) -> None:
        with self._lock:
            if not self._heads[name].problem:
                self._heads[name].control.engage()

    def disengage(self, name: str) -> None:
        with self._lock:
            self._heads[name].control.disengage()

    def disengage_all(self) -> None:
        with self._lock:
            for entry in self._heads.values():
                entry.control.disengage()

    def go_to(self, name: str, x: float, y: float) -> bool:
        """Light this position in the picture. `False` when it is not allowed."""
        with self._lock:
            entry = self._heads[name]
            if entry.interpolator is None or not contains(entry.head.area, x, y):
                return False
            entry.position = (x, y)
            entry.control.go_to(entry.interpolator(x, y))
            return entry.control.is_engaged

    def switch_off(self, name: str) -> None:
        with self._lock:
            self._heads[name].control.switch_off()

    def update(self, now: float) -> None:
        """Send the values of all moving heads for this moment."""
        with self._lock:
            for entry in self._heads.values():
                entry.control.update(now)


class ControlLoop:
    """Calls `update` evenly in its own thread, undisturbed by a busy user interface."""

    def __init__(
        self,
        update: Callable[[float], None],
        clock: Callable[[], float] = time.perf_counter,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._update = update
        self._clock = clock
        self._sleep = sleep
        self._closing = False
        self._thread = threading.Thread(target=self._run, name="control", daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._closing = True
        self._thread.join(timeout=1)

    def _run(self) -> None:
        interval = 1 / UPDATES_PER_SECOND
        due = self._clock()
        while not self._closing:
            now = self._clock()
            try:
                self._update(now)
            except Exception:
                logging.getLogger(__name__).exception("update failed")
            # After a long delay, go on from now: a burst of late messages would help nobody.
            due = (now if now > due + interval else due) + interval
            self._sleep(max(due - self._clock(), 0))
