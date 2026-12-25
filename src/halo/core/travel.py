"""Calculates where a moving head should be, because it does not report its position."""

from collections.abc import Iterable, Sequence

from halo.core.devices import Range

TOLERANCE = 1e-6
"""In degrees, for positions that differ only by rounding."""


class _Axis:
    """Knows the lowest and the highest angle the axis can have at the moment."""

    def __init__(self, limits: Range, full_time: float) -> None:
        self._limits = limits
        self._speed = (limits[1] - limits[0]) / full_time
        self._between = limits

    def forget(self) -> None:
        self._between = self._limits

    def move(self, target: float, elapsed: float) -> bool:
        reach = self._speed * elapsed
        low, high = (at + min(max(target - at, -reach), reach) for at in self._between)
        self._between = low, high
        return max(abs(target - low), abs(target - high)) <= TOLERANCE


class Travel:
    """The way of one moving head. At the start its position is unknown: anywhere in its range."""

    def __init__(self, axes: Iterable[tuple[Range, float]]) -> None:
        """The range of every axis and the time in seconds it needs for all of it."""
        self._axes = [_Axis(limits, full_time) for limits, full_time in axes]

    def forget(self) -> None:
        """Something else has moved the moving head, so its position is unknown."""
        for axis in self._axes:
            axis.forget()

    def move(self, target: Sequence[float], elapsed: float) -> bool:
        """Go on towards the target for this time. Return whether every axis has reached it."""
        moves = zip(self._axes, target, strict=True)
        return all([axis.move(angle, elapsed) for axis, angle in moves])
