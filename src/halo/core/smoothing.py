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
AGILITY_SPRINT = 0.04
"""The same while the person moves differently than expected, for example starts to run."""
SURPRISE = (2.0, 4.0)
"""How much the detections have to be off to the same side for that, in units of the noise."""
SURPRISE_TIME = 0.15
"""Time constant for finding out that a person moves differently than expected."""
SPEED_NOISE = 0.2
"""How unsure the speed is at the start, in picture sizes per second."""
STEADY_TIME = 0.15
"""So long after a frame, the expected motion goes on evenly. Covers the usual time between two
detections, so that the light does not slow down before each one."""
COAST_TIME = 0.5
"""After it, the expected motion comes to rest with this time constant."""
BLEND_TIME = 0.1
"""Time constant that spreads the correction by a new detection over several outputs."""
BLEND_TIME_FAST = 0.05
FAST = (0.08, 0.2)
"""Between these speeds, the shorter blend time takes over, in picture sizes per second."""
WALKING = (0.01, 0.06)
"""Between these speeds, standing changes to walking, in picture sizes per second."""
LEADING = (0.03, 0.08)
"""Between these speeds, the lead time sets in. Later than walking, because it also makes the
trembling of the box larger."""
PACE_TIME = 0.6
"""Time constant of the usual speed. A person whose speed is far below it is stopping."""
STOPPING = (0.5, 0.9)
"""Between these shares of the usual speed, the lead time sets in. So it is gone long before the
person stands."""
TURNED = (0.4, 0.8)
"""The same for the speed in another direction, from which on the person has turned. Less is only
the estimate, which swings back a little after a stop."""
RETURN_TIME = 0.4
"""After a stop, the light is ahead of the person and moves back with this time constant."""
RETURN_TIME_LIT = 4.0
"""The same while the person is well lit, so that nobody sees it."""
WELL_LIT = (0.4, 0.6)
"""Between these distances from the middle of the beam, a person is not well lit any more, in shares
of its radius. A beam is even up to about 0.8, and a person is about 0.5 m wide."""
REST_DISTANCE = 0.02
"""How far the light can be off until it follows a standing person at full speed, in picture sizes.
Smaller differences come from the trembling box and from arms."""

REAPPEAR_NOISE = 0.015
"""How much the first positions after a gap are off, in picture sizes: often, the box does not have
the whole person yet."""
REAPPEAR_AGILITY = 0.02
"""How much a person who is not seen is expected to change speed, as `AGILITY_WEAK`."""
TURN = 0.5
"""The same for a person who was moving: somebody who runs can turn round. In shares of the way they
would have gone on."""
REACH = 3.0
"""How far from the expected position a person can appear again, in units of its uncertainty."""
MAX_REACH = 0.25
"""The same in picture sizes, however long the gap is."""


class MotionFilter:
    """A Kalman filter for a position with a speed.

    `move` predicts the position for the current moment. So it bridges the time between two camera
    frames, the delay of the detection and short gaps.

    Noise is off to all sides, a person who starts, stops or turns always to the same one. So the
    filter becomes quick when the detections are off to the same side for a moment. And while the
    person stands, the output hardly follows small changes.

    When the person stops, the output is ahead of them, because Halo sees the stop too late. It then
    moves back slowly, and hardly at all while they are well lit.
    """

    def __init__(self, smoothing: float, lead_time: float = 0.0) -> None:
        """`smoothing` goes from 0 (follows at once) to 1 (very calm, but slower). `lead_time` is
        how far ahead of a walking person `move` aims, in seconds."""
        self._lead_time = lead_time
        self._agility = AGILITY_WEAK * (AGILITY_STRONG / AGILITY_WEAK) ** smoothing
        self._time: float | None = None
        # One row for the position and one for the speed, one column for x and one for y.
        self._state = np.zeros((2, 2))
        self._spread = np.zeros((2, 2))
        self._surprise = np.zeros(2)
        """How much the last detections were off to the same side, in units of the noise."""
        self._pace: NDArray[np.float64] = np.zeros(2)
        """The usual speed lately, with its direction."""
        self._heading: NDArray[np.float64] = np.zeros(2)
        """The direction in which the person walked last."""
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
        spread = step @ self._spread @ step.T
        error = measured - state[0]
        expected = spread[0, 0] + self._agility * growth[0, 0] + MEASUREMENT_NOISE**2
        share = 1 - math.exp(-elapsed / SURPRISE_TIME)
        self._surprise += share * (error / math.sqrt(expected) - self._surprise)
        sprint = _ramp(math.hypot(*self._surprise.tolist()), *SURPRISE)
        agility = self._agility + sprint * (AGILITY_SPRINT - self._agility)
        spread = spread + agility * growth
        gain = spread[:, 0] / (spread[0, 0] + MEASUREMENT_NOISE**2)
        self._state = state + np.outer(gain, error)
        self._spread = spread - np.outer(gain, spread[0])
        self._time = timestamp

    def move(self, now: float, beside: float = 1.0) -> tuple[float, float]:
        """Return the smooth position for this moment. Call it with increasing times. `beside` says
        how far the person is from the middle of the beam, in shares of its radius."""
        if self._output is None:
            self._output = self._predict(now)
        else:
            # The output follows the prediction with a delay. Aiming ahead by the same time
            # cancels the delay for an even motion.
            elapsed = max(now - self._output_time, 0.0)
            velocity = self._state[1]
            speed = math.hypot(*velocity.tolist())
            self._pace += (1 - math.exp(-elapsed / PACE_TIME)) * (velocity - self._pace)
            pace = math.hypot(*self._pace.tolist())
            even = _ramp(speed / max(pace, 1e-9), *STOPPING)
            walking = _ramp(speed, *WALKING)
            blend_time = BLEND_TIME + _ramp(speed, *FAST) * (BLEND_TIME_FAST - BLEND_TIME)
            lead_time = _ramp(speed, *LEADING) * even * self._lead_time
            way = self._predict(now, blend_time + lead_time) - self._output
            if pace > LEADING[1]:
                self._heading = self._pace / pace
            share = 1 - math.exp(-elapsed / blend_time)
            share *= max(walking, _ramp(math.hypot(*way.tolist()), 0.0, REST_DISTANCE))
            ahead = -float(way @ self._heading)
            if ahead > 0:
                slowly = self._way_back(elapsed, blend_time, even, walking, beside)
                way = way + max(1 - slowly / share, 0.0) * ahead * self._heading if share else way
            self._output = self._output + share * way
        self._output_time = now
        x, y = self._output.tolist()
        return x, y

    def _way_back(
        self, elapsed: float, blend_time: float, even: float, walking: float, beside: float
    ) -> float:
        """Which share of the way back the output goes now. After a stop, the light is too far
        ahead, and going back at once looks restless."""
        velocity, heading = self._state[1], self._heading
        forward = max(float(velocity @ heading), 0.0)
        turned = math.hypot(*(velocity - forward * heading).tolist())
        pace = math.hypot(*self._pace.tolist())
        stopping = _ramp(pace, *LEADING) * (1 - even)
        stopping *= 1 - _ramp(turned / max(pace, 1e-9), *TURNED)
        lit = 1 - _ramp(beside, *WELL_LIT)
        return_time = RETURN_TIME * (RETURN_TIME_LIT / RETURN_TIME) ** lit
        slow = max(stopping, lit * (1 - walking))
        return 1 - math.exp(-elapsed / (blend_time * (return_time / blend_time) ** slow))

    def expected(self, now: float) -> tuple[float, float]:
        """Where the person should be at this moment, without the lead time."""
        x, y = self._predict(now).tolist()
        return x, y

    def misfit(self, x: float, y: float, now: float) -> float | None:
        """How badly a detection at this moment fits the person who is not seen any more, or `None`
        when it is too far away. Of several persons, the lowest value is the most probable one."""
        elapsed = max(now - self.last_seen, 0.0)
        step = np.array([1.0, elapsed])
        variance = float(step @ self._spread @ step) + REAPPEAR_NOISE**2
        variance += REAPPEAR_AGILITY * elapsed**3 / 3
        variance += (TURN * math.hypot(*self._state[1].tolist()) * elapsed) ** 2
        deviation = min(math.sqrt(variance), MAX_REACH / REACH)
        distance = math.dist((x, y), self.expected(now)) / deviation
        if distance > REACH:
            return None
        # -2 log of the density of the normal distribution, without the constant part.
        return distance**2 + 4 * math.log(deviation)

    def continue_with(self, other: "MotionFilter") -> None:
        """The person has turned up again as the one of the other filter. The output goes there
        without a jump."""
        self._time = other._time
        self._state = other._state.copy()
        self._spread = other._spread.copy()
        self._surprise = other._surprise.copy()

    def _predict(self, now: float, ahead: float = 0.0) -> NDArray[np.float64]:
        """Where the person is `ahead` seconds after `now`, at the speed left by then."""
        elapsed = max(now - self.last_seen, 0.0)
        left = math.exp(-max(elapsed - STEADY_TIME, 0.0) / COAST_TIME)
        gone = min(elapsed, STEADY_TIME) + COAST_TIME * (1 - left)
        return self._state[0] + self._state[1] * (gone + left * ahead)


def _ramp(value: float, low: float, high: float) -> float:
    """Rise smoothly from 0 at `low` to 1 at `high`."""
    share = min(max((value - low) / (high - low), 0.0), 1.0)
    return share * share * (3 - 2 * share)
