"""Dimensions of the simulated stage, and where a moving head and the camera point to.

Origin: middle of the front edge of the stage, on the floor of the hall. x to the right as seen from
the hall, y to the back of the stage, z up. Meters.
"""

import math
from functools import cached_property

import numpy as np
from numpy.typing import NDArray

type Vector = NDArray[np.float64]

STAGE_WIDTH = 12.0
STAGE_DEPTH = 5.0
STAGE_HEIGHT = 0.8
TRUSS_DISTANCE = 1.5
"""In front of the stage."""
TRUSS_HEIGHT = 7.5
HEAD_X = {"W1": -3.0, "W2": 3.0}
"""The moving heads by name, spread evenly."""
CAMERA_DISTANCE = 2.5
"""In front of the stage: 1 m behind the truss."""
TARGET_HEIGHT = 1.3
"""The target of a followed person, `Person.y`, as the camera sees it, above the stage. Measured
with the detection on the simulated stage: 1.20 to 1.34 m."""
PERSON_HEIGHT = 1.9
PICTURE_WIDTH = 1920
PICTURE_HEIGHT = 1080
_MARGIN = 0.94
"""Share of the picture that the stage may fill."""


def head_position(name: str) -> Vector:
    return np.array([HEAD_X[name], -TRUSS_DISTANCE, TRUSS_HEIGHT])


def on_stage(x: float, y: float, height: float = TARGET_HEIGHT) -> Vector:
    return np.array([x, y, STAGE_HEIGHT + height])


def beam_direction(pan: float, tilt: float) -> Vector:
    """Tilt 0 points straight down, a positive tilt at pan 0 to the back of the stage."""
    p, t = math.radians(pan), math.radians(tilt)
    return np.array([math.sin(t) * math.sin(p), math.sin(t) * math.cos(p), -math.cos(t)])


def aim(position: Vector, target: Vector) -> tuple[float, float]:
    """Pan and tilt of a moving head at this position that light the target."""
    x, y, z = (target - position).tolist()
    return math.degrees(math.atan2(x, y)), math.degrees(math.atan2(math.hypot(x, y), -z))


def look(position: Vector, forward: Vector) -> NDArray[np.float64]:
    """Matrix from the world to a viewer: x to the right, y up, looking along negative z."""
    forward = forward / np.linalg.norm(forward)
    right = np.cross(forward, (0.0, 0.0, 1.0))
    right /= np.linalg.norm(right)
    matrix = np.eye(4)
    matrix[:3, :3] = right, np.cross(right, forward), -forward
    matrix[:3, 3] = -matrix[:3, :3] @ position
    return matrix


def perspective(
    half_width: float, aspect: float, near: float = 0.1, far: float = 80.0
) -> NDArray[np.float64]:
    """`half_width`: half of the visible width at the distance 1."""
    matrix = np.zeros((4, 4))
    matrix[0, 0] = 1 / half_width
    matrix[1, 1] = aspect / half_width
    matrix[2, 2:] = -(far + near) / (far - near), -2 * far * near / (far - near)
    matrix[3, 2] = -1
    return matrix


class Camera:
    """A fixed camera above the middle, aimed so that persons fit into the picture everywhere."""

    def __init__(self, distance: float = CAMERA_DISTANCE, height: float = TRUSS_HEIGHT) -> None:
        if not (0.5 <= distance <= 40 and 3 <= height <= 30):
            raise ValueError("the camera must be 0.5 to 40 m in front of the stage, 3 to 30 m high")
        self.position = np.array([0.0, -distance, height])
        self.aspect = PICTURE_WIDTH / PICTURE_HEIGHT
        half = STAGE_WIDTH / 2
        corners = np.array(
            [
                on_stage(x, y, z)
                for x in (-half, half)
                for y in (0.0, STAGE_DEPTH)
                for z in (0.0, PERSON_HEIGHT)
            ]
        )
        # The direction in the middle between the steepest and the flattest view.
        ways = corners - self.position
        slopes = np.arctan2(ways[:, 2], ways[:, 1])
        middle = (slopes.min() + slopes.max()) / 2
        self.view = look(self.position, np.array([0.0, math.cos(middle), math.sin(middle)]))
        seen = self._seen(corners)
        needed = np.abs(seen[:, :2] / -seen[:, 2:]) * (1, self.aspect)
        self.half_width = float(needed.max()) / _MARGIN

    @cached_property
    def projection(self) -> NDArray[np.float64]:
        return perspective(self.half_width, self.aspect)

    def project(self, points: Vector) -> Vector:
        """Relative positions in the picture of points with x, y and z."""
        seen = self._seen(np.atleast_2d(points))
        flat = seen[:, :2] / -seen[:, 2:] / self.half_width * (1, self.aspect)
        return (flat * (1, -1) + 1) / 2

    def _seen(self, points: Vector) -> Vector:
        return points @ self.view[:3, :3].T + self.view[:3, 3]
