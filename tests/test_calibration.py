import itertools
import math
from collections.abc import Callable
from dataclasses import replace

import numpy as np
import pytest

from halo.core.calibration import CalibrationError, Interpolator
from halo.core.devices import CalibrationPoint, MovingHead
from halo.tools.stage.geometry import Camera, aim, beam_direction, on_stage

HEAD = MovingHead("A", pan_range=(-270, 270), tilt_range=(-135, 135), zoom_range=(5, 60))


def point(x: float, y: float, pan: float = 0, tilt: float = 0, zoom: float = 20):
    return CalibrationPoint(x, y, pan, tilt, zoom)


CORNERS = (
    point(0.1, 0.2, -40, 10, 12),
    point(0.9, 0.25, 35, 12, 14),
    point(0.15, 0.9, -60, 40, 25),
    point(0.85, 0.8, 55, 38, 22),
)
NINE = tuple(
    point(x, y, 80 * (x - 0.5) * (1 + y), 50 * y * y, 10 + 20 * y)
    for x in (0.1, 0.5, 0.9)
    for y in (0.1, 0.5, 0.9)
)


@pytest.mark.parametrize("points", [CORNERS, NINE])
def test_result_at_a_point_is_the_stored_value(points: tuple[CalibrationPoint, ...]) -> None:
    aim = Interpolator(points, HEAD)
    for p in points:
        assert aim(p.x, p.y) == pytest.approx((p.pan, p.tilt, p.zoom), abs=1e-9)


def test_result_is_close_to_a_curved_function_between_the_points() -> None:
    pan, tilt, zoom = Interpolator(NINE, HEAD)(0.3, 0.7)
    assert (pan, tilt, zoom) == pytest.approx((-27.2, 24.5, 24), abs=1.5)


def test_result_changes_smoothly() -> None:
    aim = Interpolator(NINE, HEAD)
    path = np.array([aim(x, 0.3 + 0.4 * x) for x in np.linspace(0.1, 0.9, 801)])
    steps = np.diff(path, axis=0)
    assert np.abs(steps).max() < 0.25  # no jump: 0.001 of the picture moves less than 0.25°
    assert np.abs(np.diff(steps, axis=0)).max() < 0.005  # no kink


@pytest.mark.parametrize(
    ("points", "key"),
    [
        (CORNERS[:3], "too_few"),
        ((), "too_few"),
        ((*CORNERS, point(0.1, 0.2005)), "too_close"),
        (tuple(point(0.2 * i, 0.1 + 0.1 * i) for i in range(5)), "on_line"),
        (tuple(point(0.2 * i, 0.5 + 0.001 * (i % 2)) for i in range(5)), "on_line"),
    ],
)
def test_unusable_points_give_a_clear_error(points: tuple[CalibrationPoint, ...], key: str) -> None:
    with pytest.raises(CalibrationError) as caught:
        Interpolator(points, HEAD)
    assert caught.value.key == key


def test_result_stays_within_the_range_of_the_device() -> None:
    head = MovingHead("A", pan_range=(-50, 45), tilt_range=(5, 30), zoom_range=(13, 20))
    aim = Interpolator(CORNERS, head)
    for x in np.linspace(-0.5, 1.5, 21):
        for y in np.linspace(-0.5, 1.5, 21):
            pan, tilt, zoom = aim(float(x), float(y))
            assert -50 <= pan <= 45
            assert 5 <= tilt <= 30
            assert 13 <= zoom <= 20


def calibrated(
    position: tuple[float, float, float],
    change: Callable[[CalibrationPoint], CalibrationPoint] = lambda p: p,
) -> tuple[CalibrationPoint, ...]:
    """Exact points on the simulated stage for a moving head at this position."""
    camera = Camera()
    points: list[CalibrationPoint] = []
    for x, y in itertools.product((-6, 0, 6), (0, 2.5, 5)):
        target = on_stage(x, y)
        [[u, v]] = camera.project(target).tolist()
        distance = float(np.linalg.norm(target - position))
        zoom = 2 * math.degrees(math.atan(1 / distance))
        points.append(change(point(u, v, *aim(np.array(position), target), zoom)))
    return tuple(points)


def turned_over(p: CalibrationPoint) -> CalibrationPoint:
    """The same direction with a negative tilt."""
    return replace(p, pan=p.pan - math.copysign(180, p.pan), tilt=-p.tilt)


def assert_hits_the_stage(
    points: tuple[CalibrationPoint, ...], position: tuple[float, float, float]
) -> list[tuple[float, float, float]]:
    interpolate = Interpolator(points, HEAD)
    results: list[tuple[float, float, float]] = []
    for x, y in itertools.product(np.linspace(-5.7, 5.7, 20), (0.4, 1.7, 3.3, 4.6)):
        way = on_stage(x, y) - position
        distance = float(np.linalg.norm(way))
        pan, tilt, zoom = interpolate(*Camera().project(on_stage(x, y))[0].tolist())
        assert beam_direction(pan, tilt) == pytest.approx(way / distance, abs=1e-6)
        assert zoom == pytest.approx(2 * math.degrees(math.atan(1 / distance)))
        results.append((pan, tilt, zoom))
    return results


IN_FRONT = (-3.0, -1.5, 7.5)
ABOVE = (0.3, 2.2, 7.5)


def test_exact_points_give_exact_results_between_them() -> None:
    results = assert_hits_the_stage(calibrated(IN_FRONT), IN_FRONT)
    assert all(-90 < pan < 90 and tilt > 0 for pan, tilt, _ in results)


def test_pan_stays_in_the_turn_of_the_points() -> None:
    points = calibrated(IN_FRONT, lambda p: replace(p, pan=p.pan + 180))
    interpolate = Interpolator(points, HEAD)
    plain = Interpolator(calibrated(IN_FRONT), HEAD)
    for x in np.linspace(0.1, 0.9, 50):
        assert interpolate(float(x), 0.6)[0] == pytest.approx(plain(float(x), 0.6)[0] + 180)


def test_negative_tilt_of_the_points_is_kept() -> None:
    results = assert_hits_the_stage(calibrated(IN_FRONT, turned_over), IN_FRONT)
    assert all(tilt < 0 for _, tilt, _ in results)


def test_tilt_changes_its_sign_below_a_moving_head_as_at_the_points() -> None:
    points = calibrated(ABOVE, lambda p: p if p.pan >= 0 else turned_over(p))
    assert {p.tilt > 0 for p in points} == {True, False}
    results = assert_hits_the_stage(points, ABOVE)
    pans = [pan for pan, _, _ in results]
    assert max(pans) - min(pans) <= 180


def test_one_badly_aimed_point_does_not_spoil_the_others() -> None:
    points = list(calibrated(IN_FRONT))
    points[4] = replace(points[4], tilt=points[4].tilt + 5)
    interpolate = Interpolator(points, HEAD)
    assert interpolate(points[4].x, points[4].y)[1] == pytest.approx(points[4].tilt)
    for x, y in itertools.product(np.linspace(-5, 5, 11), (0.5, 4.5)):
        target = on_stage(x, y)
        pan, tilt, _ = interpolate(*Camera().project(target)[0].tolist())
        way = target - IN_FRONT
        cosine = beam_direction(pan, tilt) @ way / np.linalg.norm(way)
        assert math.degrees(math.acos(min(cosine, 1.0))) < 5


BESIDE_A_LINE = (*(point(x, 0.5, 60 * x, 20 + x) for x in (0.1, 0.4, 0.9)), point(0.5, 0.9, 30, 40))
APART = tuple(replace(p, pan=pan) for p, pan in zip(CORNERS, (-250, 200, 0, 50), strict=True))
SAME_DIRECTION = tuple(point(x, y, 100 * x, 50 * y) for x in (0, 1) for y in (0, 1))
BOTH_SIDES = tuple(
    replace(p, pan=pan, tilt=tilt)
    for p, pan, tilt in zip(CORNERS, (-100, 100, -90, 90), (-20, 30, -40, 50), strict=True)
)


@pytest.mark.parametrize("points", [BESIDE_A_LINE, APART, SAME_DIRECTION, BOTH_SIDES])
def test_values_without_perspective_are_still_interpolated(
    points: tuple[CalibrationPoint, ...],
) -> None:
    interpolate = Interpolator(points, HEAD)
    for p in points:
        assert interpolate(p.x, p.y) == pytest.approx((p.pan, p.tilt, p.zoom), abs=1e-9)
    a, b = points[0], points[-1]
    path = np.array(
        [interpolate(a.x + s * (b.x - a.x), a.y + s * (b.y - a.y)) for s in np.linspace(0, 1, 200)]
    )
    assert np.abs(np.diff(path, axis=0)).max() < 10  # no jump


def test_values_that_change_evenly_do_so_without_perspective() -> None:
    assert Interpolator(SAME_DIRECTION, HEAD)(0.3, 0.6) == pytest.approx((30, 30, 20))
