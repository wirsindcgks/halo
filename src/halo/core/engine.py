"""Runs all moving heads: turns positions in the picture into light values."""

import itertools
import logging
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from halo.core.area import contains, nearest_inside
from halo.core.calibration import CalibrationError, Interpolator, angle_between
from halo.core.control import Aim, HeadControl
from halo.core.devices import MovingHead, Range
from halo.core.interfaces import LightOutput, Person
from halo.core.settings import AdvancedSettings, WashSettings
from halo.core.smoothing import MotionFilter
from halo.core.travel import Travel

UPDATES_PER_SECOND = 40
LEAVING_TIME = 0.3
"""A person has left the allowed area when all detections for so long were outside, in seconds. A
trembling box at the edge or a single wrong detection is no reason to switch off."""
CONFIRMED = (3, 0.15)
"""A new person can take the place of a missing one after so many detections in a row and so many
seconds. Single wrong detections must not attract a wash."""
PERSON_SMOOTHING = 0.5
"""Of the estimate that decides who is who; the same for all moving heads."""
REMEMBERED = 5.0
"""So much longer than the loss time, the engine remembers a person, in seconds. It has to be longer
than in the tracker, so that nobody who comes back with the old number counts as new."""
_AT_ONCE = WashSettings(wait_time=0.0, fade_in=0.0, fade_out=0.0)


@dataclass(frozen=True)
class HeadStatus:
    engaged: bool
    released: bool
    """Whether the lighting software controls the moving head. Neither engaged nor released: it is
    fading out before the release."""
    active: bool
    """Whether the wash has a target, also while its light is switched off."""
    moving: bool
    """Whether it is on the way to a new target."""
    light: bool
    """Whether the operator wants light at the target."""
    lost: bool
    """The last target was a person who disappeared or left the allowed area. After somebody has
    disappeared, the wash stays active at their last position."""
    position: tuple[float, float] | None
    """The current target in the picture."""
    person: int | None
    """The person the wash follows."""
    external_dimmer: bool
    """Whether the lighting software controls the dimmer, so that Halo only aims."""
    problem: str
    """Why the moving head cannot be used: the key of a `CalibrationError`, or empty."""


def _axes(head: MovingHead) -> tuple[tuple[Range, float], ...]:
    return (head.pan_range, head.pan_time), (head.tilt_range, head.tilt_time)


def _travel(head: MovingHead) -> Travel | None:
    return Travel(_axes(head)) if head.is_timed else None


class _Known:
    """A person who is or was detected, no matter whether a wash follows them."""

    def __init__(self, person: Person, now: float) -> None:
        self.motion = MotionFilter(PERSON_SMOOTHING)
        self.first_seen = now
        self.first_place = person.x, person.y
        self._row_start = now
        self._row = 0
        """Number of the latest detections without a gap."""
        self.established = False
        """Was detected often enough at some time."""
        self.has_replaced = False
        """Has taken the place of a missing person."""
        self.is_replaced = False
        """Is missing, and somebody has taken their place."""

    def see(self, person: Person, now: float, last_frame: float) -> None:
        if self.motion.last_seen != last_frame:
            self._row_start, self._row = now, 0
        self._row += 1
        self.is_replaced = False
        self.motion.see(person.x, person.y, now)
        self.established = self.established or self.is_confirmed

    @property
    def is_confirmed(self) -> bool:
        count, seconds = CONFIRMED
        return self._row >= count and self.motion.last_seen - self._row_start >= seconds


class _Head:
    def __init__(self, head: MovingHead, output: LightOutput) -> None:
        self.control = HeadControl(head.name, output, head.settings, _travel(head))
        self.position: tuple[float, float] | None = None
        self.person: int | None = None
        self.motion: MotionFilter | None = None
        """The motion of the person."""
        self.outside_since: float | None = None
        """Since when all detections were outside the area: the time stamp of the first one."""
        self.lost = False
        self.aim: Aim | None = None
        """For the current target."""
        self.head = head
        self.configure(head)

    def configure(self, head: MovingHead) -> None:
        if head.settings != self.head.settings:
            self.control.settings = head.settings
        if _axes(head) != _axes(self.head):
            self.control.travel = _travel(head)
        self.control.external_dimmer = head.external_dimmer
        self.head = head
        self.problem = ""
        self.interpolator: Interpolator | None = None
        try:
            self.interpolator = Interpolator(head.points, head)
        except CalibrationError as error:
            self.problem = error.key

    def see_person(self, person: Person, timestamp: float) -> None:
        if self.motion is None:
            return
        self.motion.see(person.x, person.y, timestamp)
        if contains(self.head.area, person.x, person.y):
            self.outside_since = None
        elif self.outside_since is None:
            self.outside_since = timestamp
        elif timestamp - self.outside_since >= LEAVING_TIME:
            self.lose_person()

    def beside(self, x: float, y: float) -> float:
        """How far this position is from the middle of the beam, in shares of its radius."""
        if self.interpolator is None or self.aim is None:
            return 1.0
        zoom = self.aim[2]
        angle = angle_between(self.aim, self.interpolator(x, y, self.aim))
        return angle / (zoom / 2) if zoom > 0 else 1.0

    def change_person(self, number: int, motion: MotionFilter) -> None:
        """The person has turned up again with another number."""
        if self.motion is not None:
            self.person = number
            self.motion.continue_with(motion)

    def stay(self, now: float) -> None:
        """The person was not seen for too long. The wash stays where they should be."""
        if self.motion is not None:
            self.follow_to(*self.motion.expected(now))
        self.person = None
        self.motion = None
        self.lost = True

    def lose_person(self) -> None:
        """The person has left the allowed area."""
        self.person = None
        self.motion = None
        self.lost = True
        self.control.switch_off()

    def disengage(self) -> None:
        self.lost = False
        self.control.disengage()

    def aim_at(self, x: float, y: float) -> Aim | None:
        """Pan, tilt and zoom for this position, or `None` when it is not allowed."""
        if self.interpolator is None or not contains(self.head.area, x, y):
            return None
        return self.interpolator(x, y)

    def follow_to(self, x: float, y: float) -> None:
        """The target has moved. Outside the allowed area, the wash waits at the edge."""
        if self.interpolator is None:  # The new calibration cannot be used.
            self.lose_person()
            return
        self.position = nearest_inside(self.head.area, x, y)
        self.aim = self.interpolator(*self.position, self.aim)
        self.control.track(self.aim)


class Engine:
    """All methods may be called from any thread and return at once."""

    def __init__(self, output: LightOutput) -> None:
        self._output = output
        self._heads: dict[str, _Head] = {}
        self._persons: dict[int, Person] = {}
        self._known: dict[int, _Known] = {}
        self._seen_at = 0.0
        self._advanced = AdvancedSettings()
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

    def set_advanced(self, settings: AdvancedSettings) -> None:
        """Another smoothing or lead time applies to persons who are chosen from now on."""
        with self._lock:
            self._advanced = settings

    def status(self, name: str) -> HeadStatus:
        with self._lock:
            entry = self._heads[name]
            control = entry.control
            active = control.is_active
            return HeadStatus(
                engaged=control.is_engaged,
                released=control.is_released,
                active=active,
                moving=control.is_moving,
                light=control.is_light_on,
                lost=entry.lost,
                position=entry.position if active else None,
                person=entry.person if active else None,
                external_dimmer=control.external_dimmer,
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
            self._heads[name].disengage()

    def disengage_all(self) -> None:
        with self._lock:
            for entry in self._heads.values():
                entry.disengage()

    def go_to(self, name: str, x: float, y: float) -> bool:
        """Light this position in the picture, and take control for it if necessary. `False` when it
        is not allowed; then nothing changes."""
        with self._lock:
            return self._start(self._heads[name], x, y, person=None)

    def follow(self, name: str, person_id: int) -> bool:
        """Light this person and follow them, and take control for it if necessary. `False` when
        that is not possible; then nothing changes."""
        with self._lock:
            entry = self._heads[name]
            person = self._persons.get(person_id)
            if person is None:
                return False
            if entry.control.is_active and entry.person == person_id:
                entry.control.set_light(True)
                return True
            return self._start(entry, person.x, person.y, person_id)

    def see(self, persons: Iterable[Person], timestamp: float) -> None:
        """Take over the persons found in the frame with this time stamp."""
        with self._lock:
            self._persons = {person.id: person for person in persons}
            for number, person in self._persons.items():
                known = self._known.get(number)
                if known is None:
                    known = self._known[number] = _Known(person, timestamp)
                known.see(person, timestamp, self._seen_at)
            self._seen_at = timestamp
            self._replace_missing(timestamp)
            for entry in self._heads.values():
                person = self._persons.get(entry.person or 0)
                if person is not None:
                    entry.see_person(person, timestamp)

    def _replace_missing(self, now: float) -> None:
        """Let new persons take the place of missing ones who most probably are the same."""
        oldest = now - self._advanced.loss_time
        self._known = {
            number: known
            for number, known in self._known.items()
            if known.motion.last_seen >= oldest - REMEMBERED
        }
        followed = {entry.person for entry in self._heads.values()}
        missing: list[int] = []
        new: list[int] = []
        for number, known in self._known.items():
            if number in self._persons:
                if known.is_confirmed and not known.has_replaced:
                    new.append(number)
            elif known.motion.last_seen >= oldest and not known.is_replaced:
                if known.established or number in followed:
                    missing.append(number)
        pairs: list[tuple[float, int, int]] = []
        for old, number in itertools.product(missing, new):
            motion, person = self._known[old].motion, self._known[number]
            if person.first_seen <= motion.last_seen:
                continue  # Both were there at the same time.
            misfit = motion.misfit(*person.first_place, person.first_seen)
            if misfit is not None:
                pairs.append((misfit, old, number))
        done: set[int] = set()
        for _, old, number in sorted(pairs):
            if old in done or number in done:
                continue
            done |= {old, number}
            self._known[old].is_replaced = True
            self._known[number].has_replaced = True
            for entry in self._heads.values():
                if entry.person == old:
                    entry.change_person(number, self._known[number].motion)

    def _start(self, entry: _Head, x: float, y: float, person: int | None) -> bool:
        aim = entry.aim_at(x, y)
        if aim is None:
            return False
        entry.control.engage()
        entry.position = (x, y)
        entry.person = person
        entry.motion = None
        entry.outside_since = None
        entry.lost = False
        if person is not None:
            entry.motion = MotionFilter(self._advanced.smoothing, self._advanced.lead_time)
            entry.motion.see(x, y, self._seen_at)
        entry.aim = aim
        entry.control.go_to(aim)
        return True

    def set_light(self, name: str, on: bool) -> None:
        """Switch only the light. The wash goes on following its target in the dark."""
        with self._lock:
            self._heads[name].control.set_light(on)

    def update(self, now: float) -> None:
        """Send the values of all moving heads for this moment."""
        with self._lock:
            for entry in self._heads.values():
                self._follow_motion(entry, now)
                entry.control.update(now)

    def _follow_motion(self, entry: _Head, now: float) -> None:
        if entry.motion is None or not entry.control.is_active:
            return
        if now - entry.motion.last_seen > self._advanced.loss_time:
            entry.stay(now)
        else:
            beside = entry.beside(*entry.motion.expected(now))
            entry.follow_to(*entry.motion.move(now, beside))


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
