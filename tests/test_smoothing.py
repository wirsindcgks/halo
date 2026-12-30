"""The motion filter with generated paths: 15 noisy detections and 40 outputs per second."""

from collections.abc import Callable

import numpy as np
import pytest
from numpy.typing import NDArray

from halo.core.smoothing import MotionFilter

NOISE = 0.004
DELAY = 0.08
"""From the camera picture to the result of the detection."""
WALK = 0.15
"""1.5 m/s on a stage 10 m wide, in picture widths per second."""

type Path = Callable[[float], float]


def follow(
    path: Path,
    seconds: float,
    smoothing: float = 0.5,
    lead_time: float = 0.0,
    beam: float | None = None,
) -> NDArray[np.float64]:
    """Return rows with the time, the true position and the output. `beam` is the radius of the beam
    in picture widths."""
    random = np.random.default_rng(1)
    motion = MotionFilter(smoothing, lead_time)
    motion.see(path(0.0), 0.5, 0.0)
    frame = 1
    rows: list[tuple[float, float, float]] = []
    for step in range(round(seconds * 40)):
        now = DELAY + step / 40
        while frame / 15 + DELAY <= now:
            at = frame / 15
            motion.see(path(at) + random.normal(0, NOISE), 0.5 + random.normal(0, NOISE), at)
            frame += 1
        expected, _ = motion.expected(now)
        x = rows[-1][2] if rows else expected
        x, _ = motion.move(now, 1.0 if beam is None else abs(expected - x) / beam)
        rows.append((now, path(now), x))
    return np.array(rows)


def test_standing_still_is_calm() -> None:
    rows = follow(lambda t: 0.5, 20)[80:]
    assert rows[:, 2].std() < 0.65 * NOISE
    assert np.abs(np.diff(rows[:, 2])).max() < 0.002  # 2 cm on a stage 10 m wide


def test_walking_is_even_and_without_lag() -> None:
    rows = follow(lambda t: 0.1 + WALK * t, 5)[80:]
    assert abs((rows[:, 2] - rows[:, 1]).mean()) < 0.006
    assert np.abs(rows[:, 2] - rows[:, 1]).max() < 0.012
    steps = np.diff(rows[:, 2]) * 40
    assert steps.std() < 0.2 * WALK
    assert steps.min() > 0


def test_turning_round_overshoots_little() -> None:
    def there_and_back(t: float) -> float:
        return 0.1 + WALK * (t if t < 3 else 6 - t)

    rows = follow(there_and_back, 5.5)
    assert rows[:, 2].max() < 0.1 + WALK * 3 + 0.03
    after = rows[rows[:, 0] > 4]
    assert np.abs(after[:, 2] - after[:, 1]).max() < 0.02


def test_stronger_smoothing_is_calmer_and_slower() -> None:
    def jump(t: float) -> float:
        return 0.3 if t < 2 else 0.4

    calm = [follow(lambda t: 0.5, 20, s)[80:, 2].std() for s in (0.0, 0.5, 1.0)]
    assert calm == sorted(calm, reverse=True)
    reached: list[float] = []
    for smoothing in (0.0, 0.5, 1.0):
        rows = follow(jump, 6, smoothing)
        reached.append(float(rows[(rows[:, 0] > 2) & (rows[:, 2] > 0.35), 0].min()))
    assert reached == sorted(reached)


def test_prediction_bridges_a_gap_and_comes_to_rest() -> None:
    motion = MotionFilter(0.5)
    for i in range(45):
        motion.see(0.2 + WALK * i / 15, 0.5, i / 15)
        motion.move(i / 15)
    end = 0.2 + WALK * 44 / 15
    x = [motion.move(44 / 15 + i / 40)[0] for i in range(1, 200)]
    assert x[12] == pytest.approx(end + WALK * 13 / 40, abs=0.02)
    assert x[-1] - end < 0.12
    assert abs(x[-1] - x[-40]) < 0.001


def test_frames_out_of_order_are_ignored() -> None:
    motion = MotionFilter(0.5)
    motion.see(0.5, 0.5, 1.0)
    motion.see(0.9, 0.9, 0.9)
    motion.see(0.9, 0.9, 1.0)
    assert motion.move(1.0) == pytest.approx((0.5, 0.5))


def test_standing_person_hardly_moves_the_light() -> None:
    rows = follow(lambda t: 0.5, 20)[80:]
    speed = np.abs(np.diff(rows[:, 2])).mean() * 40
    assert speed < 0.006  # 6 cm per second on a stage 10 m wide


def test_sprint_is_followed_closely() -> None:
    def sprint(t: float) -> float:
        return 0.2 + 0.35 * min(max(t - 2, 0.0), 1.6)

    rows = follow(sprint, 6)
    running = rows[(rows[:, 0] > 2) & (rows[:, 0] < 3.6)]
    assert np.abs(running[:, 2] - running[:, 1]).mean() < 0.022
    assert np.abs(rows[rows[:, 0] > 5, 2] - 0.76).max() < 0.01
    assert rows[:, 2].max() < 0.2 + 0.35 * 1.6 + 0.07


def test_slow_walk_is_not_mistaken_for_standing() -> None:
    rows = follow(lambda t: 0.3 + 0.03 * t, 8)[80:]
    assert np.abs(rows[:, 2] - rows[:, 1]).max() < 0.015


def test_lead_time_aims_ahead_of_a_walking_person() -> None:
    rows = follow(lambda t: 0.1 + WALK * t, 5, lead_time=0.2)[80:]
    assert (rows[:, 2] - rows[:, 1]).mean() == pytest.approx(WALK * 0.2, abs=0.008)


def test_lead_time_does_not_disturb_a_standing_person() -> None:
    rows = follow(lambda t: 0.5, 20, lead_time=0.5)[80:]
    assert np.abs(rows[:, 2] - 0.5).max() < 0.01


def stop(t: float) -> float:
    return 0.2 + WALK * min(t, 3.0)


@pytest.mark.parametrize(("beam", "fastest"), [(None, 0.15), (0.08, 0.15), (0.25, 0.08)])
def test_light_does_not_swing_back_visibly_after_a_stop(beam: float | None, fastest: float) -> None:
    rows = follow(stop, 7, lead_time=0.3, beam=beam)
    after = rows[rows[:, 0] > 3, 2]
    assert -np.diff(after).min() * 40 < fastest  # Without the slow return: 0.3.
    assert after.max() - stop(3) < WALK * 0.3 + 0.03


def test_light_that_is_ahead_after_a_stop_follows_the_next_walk_at_once() -> None:
    def go_on(t: float) -> float:
        return stop(t) + WALK * max(t - 5, 0.0)

    behind = [
        max(rows[rows[:, 0] > 5, 1] - rows[rows[:, 0] > 5, 2])
        for rows in (follow(go_on, 8, lead_time=0.3, beam=beam) for beam in (None, 0.25))
    ]
    assert behind[1] <= behind[0]


def test_person_who_turns_round_after_a_stop_is_not_left_behind() -> None:
    def turn(t: float) -> float:
        return stop(t) - WALK * max(t - 4, 0.0)

    rows = follow(turn, 6, lead_time=0.3, beam=0.25)
    late = rows[rows[:, 0] > 5]
    assert np.abs(late[:, 2] - late[:, 1]).max() < WALK * 0.3 + 0.02
