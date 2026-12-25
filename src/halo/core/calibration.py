"""Calculates pan, tilt and zoom for a position in the picture from the calibration points."""

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from halo.core.devices import CalibrationPoint, MovingHead

MIN_POINTS = 4
MIN_DISTANCE = 0.005
"""Closer points are most likely one point that was set twice."""
MIN_SPREAD = 0.01
"""How far the points must be away from one common line."""
MAX_DEVIATION = 10.0
"""How far a point may be beside the perspective model, in degrees, so that the model is used."""
MIN_CLEARNESS = 0.02
"""How clearly the points must determine the perspective model; good points reach 0.1 and more."""
MAX_CONDITION = 100.0
"""How differently the model may stretch the picture; a real stage has less than 20."""

type _Array = NDArray[np.float64]


class CalibrationError(ValueError):
    """The points cannot be used. `key` tells the user interface which text to show."""

    def __init__(self, key: str, text: str) -> None:
        super().__init__(text)
        self.key = key


class Interpolator:
    """Smooth everywhere and exact at the calibration points."""

    def __init__(self, points: Sequence[CalibrationPoint], head: MovingHead) -> None:
        if len(points) < MIN_POINTS:
            raise CalibrationError("too_few", f"at least {MIN_POINTS} points are needed")
        places = np.array([(p.x, p.y) for p in points])
        distances = _distances(places, places)
        if distances[np.triu_indices(len(points), 1)].min() < MIN_DISTANCE:
            raise CalibrationError("too_close", "two points are on top of each other")
        spread = np.linalg.svd(places - places.mean(axis=0), compute_uv=False)
        if spread[1] / np.sqrt(len(points)) < MIN_SPREAD:
            raise CalibrationError("on_line", "all points are on one line")

        values = np.array([(p.pan, p.tilt, p.zoom) for p in points])
        try:
            self._values = _Perspective(places, values)
        except _NoPerspective:
            self._values = _Spline(places, values)
        ranges = np.array([head.pan_range, head.tilt_range, head.zoom_range])
        self._low, self._high = ranges.T

    def __call__(self, x: float, y: float) -> tuple[float, float, float]:
        """Return pan, tilt and zoom, within the ranges of the device."""
        pan, tilt, zoom = np.clip(self._values(x, y), self._low, self._high).tolist()
        return pan, tilt, zoom


class _Spline:
    """A thin-plate spline: knows nothing about the values, but meets them exactly."""

    def __init__(self, places: _Array, values: _Array) -> None:
        # Solve for the weights of the points and of a plane.
        count = len(places)
        plane = np.column_stack([np.ones(count), places])
        system = np.zeros((count + 3, count + 3))
        system[:count, :count] = _kernel(_distances(places, places))
        system[:count, count:] = plane
        system[count:, :count] = plane.T
        self._places = places
        self._weights = np.linalg.solve(system, np.vstack([values, np.zeros((3, values.shape[1]))]))

    def __call__(self, x: float, y: float) -> _Array:
        bends = _kernel(_distances(np.array([(x, y)]), self._places)[0])
        return np.concatenate([bends, (1.0, x, y)]) @ self._weights


class _NoPerspective(ValueError):
    """The values do not fit the perspective model."""


class _Perspective:
    """How a camera and a moving head see targets at the same height.

    The way of the beam to the target is a linear function of (x, y, 1), except for its length. A
    spline corrects what is left at the points, such as the distortion of the lens.
    """

    def __init__(self, places: _Array, values: _Array) -> None:
        pans, tilts, zooms = values.T
        self._middle = (pans.min() + pans.max()) / 2
        """Of the pan values. The pan stays around it, so that it never makes a full turn."""
        self._sign = 0 if tilts.min() < 0 < tilts.max() else -1 if tilts.min() < 0 else 1
        """Of the tilt at the points, 0 for both."""
        directions = _directions(pans, tilts)
        for direction, pan, tilt in zip(directions, pans, tilts, strict=True):
            same_pan, same_tilt = self._pan_and_tilt(direction)
            # With tilt 0, every pan is the same direction.
            if not np.isclose(same_tilt, tilt) or (tilt != 0 and not np.isclose(same_pan, pan)):
                raise _NoPerspective("one turn of the pan does not have all points")

        # Around 0 and with a size of about 1, the equations are easier to solve exactly.
        self._center = places.mean(axis=0)
        self._scale = 1 / places.std()
        positions = np.array([self._position(x, y) for x, y in places])
        self._matrix = _fit_directions(positions, directions)
        ways = positions @ self._matrix.T
        lengths = np.linalg.norm(ways, axis=1)
        # The zoom that lights a fixed width: its tangent times the length is linear as well.
        self._width: _Array = np.linalg.lstsq(
            positions, np.tan(np.radians(zooms / 2)) * lengths, rcond=None
        )[0]
        self._correction: _Spline | None = None
        found = np.array([self._direction_and_zoom(x, y) for x, y in places])
        cosines = np.sum(found[:, :3] * directions, axis=1)
        if cosines.min() < np.cos(np.radians(MAX_DEVIATION)):
            raise _NoPerspective("a point is far beside the model")
        self._correction = _Spline(places, np.column_stack([directions, zooms]) - found)

    def __call__(self, x: float, y: float) -> _Array:
        result = self._direction_and_zoom(x, y)
        return np.array([*self._pan_and_tilt(result[:3]), result[3]])

    def _position(self, x: float, y: float) -> _Array:
        return np.array([*((x, y) - self._center) * self._scale, 1.0])

    def _direction_and_zoom(self, x: float, y: float) -> _Array:
        position = self._position(x, y)
        way = self._matrix @ position
        length = np.linalg.norm(way)
        zoom = 2 * np.degrees(np.arctan(self._width @ position / length))
        result = np.array([*way / length, zoom])
        return result if self._correction is None else result + self._correction(x, y)

    def _pan_and_tilt(self, direction: _Array) -> tuple[float, float]:
        """Of all pairs for this direction, the one on the side of the points."""
        x, y, z = direction.tolist()
        pan, tilt = np.degrees(np.arctan2(x, y)), np.degrees(np.arctan2(np.hypot(x, y), z))
        if self._sign < 0:
            pan, tilt = pan + 180, -tilt
        turn = 360 if self._sign else 180
        turns = round((self._middle - pan) / turn)
        if turn == 180 and turns % 2:
            tilt = -tilt
        return float(pan + turns * turn), float(tilt)


def _directions(pans: _Array, tilts: _Array) -> _Array:
    """Unit vectors. The third axis is the one of the pan movement, where the tilt is 0."""
    p, t = np.radians(pans), np.radians(tilts)
    return np.column_stack([np.sin(t) * np.sin(p), np.sin(t) * np.cos(p), np.cos(t)])


def _fit_directions(positions: _Array, directions: _Array) -> _Array:
    """The matrix that turns the positions into ways along the directions."""
    # The cross product of both is 0. It grows with the length of the way, which is only known
    # after a first solution, so repeat with weights that make up for it.
    crosses = np.array(
        [((0, -z, y), (z, 0, -x), (-y, x, 0)) for x, y, z in directions.tolist()], dtype=float
    )
    equations = crosses[:, :, :, None] * positions[:, None, None, :]
    weights: _Array = np.ones(len(positions))
    matrix: _Array = np.eye(3)
    for _ in range(5):
        system: _Array = (equations * weights[:, None, None, None]).reshape(-1, 9)
        _, sizes, rows = np.linalg.svd(system)
        if sizes[7] < MIN_CLEARNESS * sizes[0]:
            raise _NoPerspective("several matrices fit the points")
        matrix = rows[8].reshape(3, 3)
        ways: _Array = positions @ matrix.T
        along: _Array = np.sum(ways * directions, axis=1)
        if along.sum() < 0:
            matrix, along = -matrix, -along
        if along.min() <= 0:
            raise _NoPerspective("a point is behind the moving head")
        weights = along.mean() / np.linalg.norm(ways, axis=1)
    if np.linalg.cond(matrix) > MAX_CONDITION:
        raise _NoPerspective("different positions have the same direction")
    return matrix


def _distances(a: _Array, b: _Array) -> _Array:
    return np.hypot(a[:, None, 0] - b[None, :, 0], a[:, None, 1] - b[None, :, 1])


def _kernel(distances: _Array) -> _Array:
    """r² log r, which is 0 at r = 0."""
    return distances**2 * np.log(np.where(distances > 0, distances, 1.0))
