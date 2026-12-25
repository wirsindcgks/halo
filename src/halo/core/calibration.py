"""Calculates pan, tilt and zoom for a position in the picture from the calibration points."""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from halo.core.devices import MovingHead

MIN_POINTS = 4
MIN_DISTANCE = 0.005
"""Closer points are most likely one point that was set twice."""
MIN_SPREAD = 0.01
"""How far the points must be away from one common line."""


@dataclass(frozen=True)
class CalibrationPoint:
    """Pan, tilt and zoom that light this position in the picture."""

    x: float
    y: float
    pan: float
    tilt: float
    zoom: float


class CalibrationError(ValueError):
    """The points cannot be used. `key` tells the user interface which text to show."""

    def __init__(self, key: str, text: str) -> None:
        super().__init__(text)
        self.key = key


class Interpolator:
    """A thin-plate spline: smooth everywhere and exact at the calibration points."""

    def __init__(self, points: Sequence[CalibrationPoint], head: MovingHead) -> None:
        if len(points) < MIN_POINTS:
            raise CalibrationError("too_few", f"at least {MIN_POINTS} points are needed")
        self._places = np.array([(p.x, p.y) for p in points])
        distances = _distances(self._places, self._places)
        if distances[np.triu_indices(len(points), 1)].min() < MIN_DISTANCE:
            raise CalibrationError("too_close", "two points are on top of each other")
        spread = np.linalg.svd(self._places - self._places.mean(axis=0), compute_uv=False)
        if spread[1] / np.sqrt(len(points)) < MIN_SPREAD:
            raise CalibrationError("on_line", "all points are on one line")

        # Solve for the weights of the points and of a plane, so that the points are met exactly.
        count = len(points)
        plane = np.column_stack([np.ones(count), self._places])
        system = np.zeros((count + 3, count + 3))
        system[:count, :count] = _kernel(distances)
        system[:count, count:] = plane
        system[count:, :count] = plane.T
        values = np.zeros((count + 3, 3))
        values[:count] = [(p.pan, p.tilt, p.zoom) for p in points]
        self._weights = np.linalg.solve(system, values)
        ranges = np.array([head.pan_range, head.tilt_range, head.zoom_range])
        self._low, self._high = ranges.T

    def __call__(self, x: float, y: float) -> tuple[float, float, float]:
        """Return pan, tilt and zoom, within the ranges of the device."""
        bends = _kernel(_distances(np.array([(x, y)]), self._places)[0])
        result = np.concatenate([bends, (1.0, x, y)]) @ self._weights
        pan, tilt, zoom = np.clip(result, self._low, self._high).tolist()
        return pan, tilt, zoom


def _distances(a: NDArray[np.float64], b: NDArray[np.float64]) -> NDArray[np.float64]:
    return np.hypot(a[:, None, 0] - b[None, :, 0], a[:, None, 1] - b[None, :, 1])


def _kernel(distances: NDArray[np.float64]) -> NDArray[np.float64]:
    """r² log r, which is 0 at r = 0."""
    return distances**2 * np.log(np.where(distances > 0, distances, 1.0))
