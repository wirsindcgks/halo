"""Moving heads and persons on the simulated stage. Runs without a window and at any speed."""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path

import numpy as np

from halo.core.devices import MovingHead
from halo.outputs.profile import load_profiles
from halo.tools.stage.geometry import (
    HEAD_X,
    STAGE_DEPTH,
    STAGE_WIDTH,
    Vector,
    beam_direction,
    head_position,
    on_stage,
)

PROFILE = "Lightkey"
# Varytec Hero Wash 300 TW: pan 540°, tilt 220°, zoom 6° to 50°.
PAN_RANGE = (-270.0, 270.0)
TILT_RANGE = (-110.0, 110.0)
ZOOM_RANGE = (6.0, 50.0)
# Estimates, in degrees per second: the data sheet does not say how fast it moves.
PAN_SPEED = 180.0
TILT_SPEED = 150.0
ZOOM_SPEED = 45.0

WALKING_SPEED = 1.2
TURNING_SPEED = 360.0
EDGE = 0.3
"""Distance persons keep from the edges of the stage."""
MAX_PERSONS = 3


def _moving_heads() -> tuple[MovingHead, ...]:
    """The heads as Halo has to know them, with the addresses of Lightkey."""
    profiles, _ = load_profiles(Path(__file__).parent)  # No profiles of the user.
    profile = profiles[PROFILE]
    return tuple(
        MovingHead(
            name,
            pan_range=PAN_RANGE,
            tilt_range=TILT_RANGE,
            zoom_range=ZOOM_RANGE,
            pan_time=round((PAN_RANGE[1] - PAN_RANGE[0]) / PAN_SPEED, 1),
            tilt_time=round((TILT_RANGE[1] - TILT_RANGE[0]) / TILT_SPEED, 1),
            profile=PROFILE,
            addresses=profile.addresses(name),
        )
        for name in HEAD_X
    )


class Head:
    """Moves towards the wanted values as fast as the motors allow. The dimmer follows at once."""

    _LIMITS = {
        "pan": (*PAN_RANGE, PAN_SPEED),
        "tilt": (*TILT_RANGE, TILT_SPEED),
        "zoom": (*ZOOM_RANGE, ZOOM_SPEED),
    }

    def __init__(self, device: MovingHead) -> None:
        self.device = device
        self.position = head_position(device.name)
        self.dimmer = 0.0
        self._now = {"pan": 0.0, "tilt": 0.0, "zoom": 20.0}
        self._wanted = dict(self._now)

    @property
    def pan(self) -> float:
        return self._now["pan"]

    @property
    def tilt(self) -> float:
        return self._now["tilt"]

    @property
    def zoom(self) -> float:
        return self._now["zoom"]

    @property
    def direction(self) -> Vector:
        return beam_direction(self.pan, self.tilt)

    def set(self, name: str, value: float) -> None:
        if name == "dimmer":
            self.dimmer = float(min(max(value, 0.0), 1.0))
        else:
            low, high, _ = self._LIMITS[name]
            self._wanted[name] = float(min(max(value, low), high))

    def release(self) -> None:
        """No cue is running that could take over, so the light goes out."""
        self.dimmer = 0.0

    def step(self, elapsed: float) -> None:
        for name, (_, _, speed) in self._LIMITS.items():
            way = self._wanted[name] - self._now[name]
            self._now[name] += min(max(way, -speed * elapsed), speed * elapsed)

    def distance_to(self, point: Vector) -> float:
        """How far the middle of the beam passes the point, for automatic tests."""
        way = point - self.position
        along = max(float(way @ self.direction), 0.0)
        return float(np.linalg.norm(way - along * self.direction))


class Mode(Enum):
    STAND = auto()
    PATH = auto()
    MANUAL = auto()


@dataclass(frozen=True)
class _Role:
    home: tuple[float, float]
    path: tuple[tuple[float, float], ...]


# The paths cross in the middle of the stage. The first person also walks along the front edge.
_ROLES = (
    _Role((-2.5, 1.5), ((-5.0, 0.6), (5.0, 0.6), (5.0, 4.4), (-5.0, 4.4))),
    _Role((2.5, 2.5), ((4.5, 2.5), (-4.5, 2.5))),
    _Role((0.0, 3.5), ((-3.0, 1.0), (3.0, 4.0), (3.0, 1.0), (-3.0, 4.0))),
)


class Person:
    def __init__(self, role: _Role) -> None:
        self._path = role.path
        self._goal = 0
        self.x, self.y = role.home
        self.heading = 180.0
        """Clockwise from the back of the stage in degrees; 180 looks to the hall."""
        self.mode = Mode.STAND
        self.steering = (0.0, 0.0)
        """Wanted direction to the right and to the back, for `Mode.MANUAL`."""
        self.walked = 0.0
        """Meters, for the movement of the legs."""
        self.is_walking = False

    @property
    def target(self) -> Vector:
        """The place the light should hit."""
        return on_stage(self.x, self.y)

    def step(self, elapsed: float) -> None:
        reach = WALKING_SPEED * elapsed
        right, back = 0.0, 0.0
        if self.mode is Mode.PATH:
            right, back = self._path[self._goal][0] - self.x, self._path[self._goal][1] - self.y
            reach = min(reach, math.hypot(right, back))
            if math.hypot(right, back) <= WALKING_SPEED * elapsed:
                self._goal = (self._goal + 1) % len(self._path)
        elif self.mode is Mode.MANUAL:
            right, back = self.steering
        length = math.hypot(right, back)
        old = self.x, self.y
        if length > 0:
            half = STAGE_WIDTH / 2 - EDGE
            self.x = min(max(self.x + right / length * reach, -half), half)
            self.y = min(max(self.y + back / length * reach, EDGE), STAGE_DEPTH - EDGE)
            wanted = math.degrees(math.atan2(right, back))
            turn = (wanted - self.heading + 180) % 360 - 180
            most = TURNING_SPEED * elapsed
            self.heading = (self.heading + min(max(turn, -most), most)) % 360
        moved = math.dist(old, (self.x, self.y))
        self.walked += moved
        self.is_walking = moved > 0


class Simulation:
    def __init__(self) -> None:
        self.heads = tuple(Head(device) for device in _moving_heads())
        self._everyone = tuple(Person(role) for role in _ROLES)
        self.person_count = 1
        self._targets = {
            address: (head, name)
            for head in self.heads
            for name in ("pan", "tilt", "zoom", "dimmer", "release")
            if (address := getattr(head.device.addresses, name))
        }

    @property
    def persons(self) -> Sequence[Person]:
        return self._everyone[: self.person_count]

    def handle(self, address: str, values: Iterable[object]) -> bool:
        """Take over an OSC message. `False` when it is none for the moving heads."""
        if address not in self._targets:
            return False
        head, name = self._targets[address]
        if name == "release":
            head.release()
            return True
        match tuple(values):
            case (float() | int() as value,) if math.isfinite(value):
                head.set(name, float(value))
                return True
            case _:
                return False

    def step(self, elapsed: float) -> None:
        """Let this many seconds pass."""
        for head in self.heads:
            head.step(elapsed)
        for person in self.persons:
            person.step(elapsed)
