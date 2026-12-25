"""Turns the jerky positions of the detection into an even motion."""

import math

import numpy as np
from numpy.typing import NDArray

MEASUREMENT_NOISE = 0.005
"""How much a detected position is off, in picture sizes."""
AGILITY_WEAK = 0.02
AGILITY_STRONG = 0.00005
"""How much the filter expects a person to change speed, for the weakest and the strongest
smoothing (spectral density of the acceleration, in picture sizes² per s³)."""
SPEED_NOISE = 0.2
"""How unsure the speed is at the start, in picture sizes per second."""
COAST_TIME = 0.5
"""Without new detections, the expected motion comes to rest with this time constant."""
BLEND_TIME = 0.1
"""Time constant that spreads the correction by a new detection over several outputs."""


class MotionFilter:
    """A Kalman filter for a position with a speed.

    `move` predicts the position for the current moment. So it bridges the time between two camera
    frames, the delay of the detection and short gaps.
    """

    def __init__(self, smoothing: float) -> None:
        """`smoothing` goes from 0 (follows at once) to 1 (very calm, but slower)."""
        self._agility = AGILITY_WEAK * (AGILITY_STRONG / AGILITY_WEAK) ** smoothing
        self._time: float | None = None
        # One row for the position and one for the speed, one column for x and one for y.
        self._state = np.zeros((2, 2))
        self._spread = np.zeros((2, 2))
        self._output: NDArray[np.float64] | None = None
        self._output_time = 0.0

    @property
    def last_seen(self) -> float:
        """Time stamp of the last frame with a detection."""
        return self._time or 0.0

    def see(self, x: float, y: float, timestamp: float) -> None:
        """Take over a detected position. `timestamp` is the one of its frame."""
        measured = np.array([x, y])
        if self._time is None:
            self._state[0] = measured
            self._spread = np.diag([MEASUREMENT_NOISE**2, SPEED_NOISE**2])
            self._time = timestamp
            return
        elapsed = timestamp - self._time
        if elapsed <= 0:
            return
        step = np.array([[1.0, elapsed], [0.0, 1.0]])
        growth = np.array([[elapsed**3 / 3, elapsed**2 / 2], [elapsed**2 / 2, elapsed]])
        state = step @ self._state
        spread = step @ self._spread @ step.T + self._agility * growth
        gain = spread[:, 0] / (spread[0, 0] + MEASUREMENT_NOISE**2)
        self._state = state + np.outer(gain, measured - state[0])
        self._spread = spread - np.outer(gain, spread[0])
        self._time = timestamp

    def move(self, now: float) -> tuple[float, float]:
        """Return the smooth position for this moment. Call it with increasing times."""
        if self._output is None:
            self._output = self._predict(now)
        else:
            # The output follows the prediction with a delay. Aiming ahead by the same time
            # cancels the delay for an even motion.
            share = 1 - math.exp(-max(now - self._output_time, 0.0) / BLEND_TIME)
            ahead = self._predict(now + BLEND_TIME)
            self._output = self._output + share * (ahead - self._output)
        self._output_time = now
        x, y = self._output.tolist()
        return x, y

    def _predict(self, now: float) -> NDArray[np.float64]:
        elapsed = max(now - self.last_seen, 0.0)
        coasted = COAST_TIME * (1 - math.exp(-elapsed / COAST_TIME))
        return self._state[0] + self._state[1] * coasted
