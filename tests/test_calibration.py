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


CAMERA = Camera()


def calibrated(
    position: tuple[float, float, float],
    change: Callable[[CalibrationPoint], CalibrationPoint] = lambda p: p,
    camera: Camera = CAMERA,
) -> tuple[CalibrationPoint, ...]:
    """Exact points on the simulated stage for a moving head at this position."""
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
    points: tuple[CalibrationPoint, ...],
    position: tuple[float, float, float],
    camera: Camera = CAMERA,
) -> list[tuple[float, float, float]]:
    interpolate = Interpolator(points, HEAD)
    results: list[tuple[float, float, float]] = []
    for x, y in itertools.product(np.linspace(-5.7, 5.7, 20), (0.4, 1.7, 3.3, 4.6)):
        way = on_stage(x, y) - position
        distance = float(np.linalg.norm(way))
        pan, tilt, zoom = interpolate(*camera.project(on_stage(x, y))[0].tolist())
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


def test_flat_view_of_a_low_camera() -> None:
    camera = Camera(20, 3)
    assert_hits_the_stage(calibrated(IN_FRONT, camera=camera), IN_FRONT, camera)


def walk(
    points: tuple[CalibrationPoint, ...], places: list[tuple[float, float]], head: MovingHead = HEAD
) -> list[tuple[float, float]]:
    """Follow a person above whom the moving head hangs. Checks that the light stays on them."""
    interpolate = Interpolator(points, head)
    results: list[tuple[float, float]] = []
    last: tuple[float, float, float] | None = None
    for x, y in places:
        target = on_stage(x, y)
        [[u, v]] = CAMERA.project(target).tolist()
        last = interpolate(u, v, last)
        way = target - ABOVE
        assert beam_direction(*last[:2]) == pytest.approx(way / np.linalg.norm(way), abs=1e-6)
        results.append(last[:2])
    return results


def largest_step(results: list[tuple[float, float]]) -> float:
    return float(np.abs(np.diff(np.array(results), axis=0)).max())


ALONG_THE_EDGE = [(float(x), 1.0) for x in np.linspace(-3, 3, 200)]
"""Pan goes from one side to the other and passes 180° when the tilt stays positive."""


def test_followed_person_makes_pan_go_on_instead_of_turning_back() -> None:
    back_and_forth = ALONG_THE_EDGE + ALONG_THE_EDGE[::-1]
    results = walk(calibrated(ABOVE), back_and_forth)
    assert max(abs(pan) for pan, _ in results) > 180
    assert largest_step(results) < 3


def test_followed_person_does_not_turn_the_head_when_tilt_has_both_signs() -> None:
    points = calibrated(ABOVE, lambda p: p if p.pan >= 0 else turned_over(p))
    circle = [
        (ABOVE[0] + 2 * math.sin(a), ABOVE[1] + 2 * math.cos(a)) for a in np.linspace(0, -6.2, 300)
    ]
    assert largest_step(walk(points, circle)) < 3


def test_pan_turns_back_only_at_the_end_of_its_range() -> None:
    head = replace(HEAD, pan_range=(-180, 180))
    results = walk(calibrated(ABOVE), ALONG_THE_EDGE, head)
    assert all(-180 <= pan <= 180 for pan, _ in results)
    assert largest_step(results) > 300


def test_equal_zoom_at_all_points_is_the_zoom_everywhere() -> None:
    interpolate = Interpolator(calibrated(IN_FRONT, lambda p: replace(p, zoom=15)), HEAD)
    for x in np.linspace(0.1, 0.9, 20):
        assert interpolate(float(x), 0.5)[2] == pytest.approx(15)


def test_one_badly_aimed_point_does_not_spoil_the_others() -> None:
    points = list(calibrated(IN_FRONT))
    points[4] = replace(points[4], tilt=points[4].tilt + 5)
    interpolate = Interpolator(points, HEAD)
    assert interpolate(points[4].x, points[4].y)[1] == pytest.approx(points[4].tilt)
    for x, y in itertools.product(np.linspace(-5, 5, 11), (0.5, 4.5)):
        target = on_stage(x, y)
        pan, tilt, _ = interpolate(*CAMERA.project(target)[0].tolist())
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


def evenly(places: tuple[tuple[float, float], ...], pan: float, tilt: float):
    return tuple(point(x, y, pan * x, tilt * y) for x, y in places)


GRID = tuple((x, y) for x in (0.0, 0.5, 1.0) for y in (0.0, 0.5, 1.0))


@pytest.mark.parametrize(
    "points",
    [
        evenly(GRID[::2], 100, 50),  # one direction at two places
        evenly(((0.1, 0.5), (0.4, 0.5), (0.9, 0.5), (0.5, 0.9)), 100, 50),  # all but one on a line
        evenly(GRID, 160, 100),  # points far beside the model
        evenly(GRID, 400, 50),  # more than one turn
    ],
)
def test_values_that_change_evenly_do_so_without_perspective(
    points: tuple[CalibrationPoint, ...],
) -> None:
    pan = points[-1].pan / points[-1].x
    tilt = points[-1].tilt / points[-1].y
    head = replace(HEAD, pan_range=(-1000, 1000))
    result = Interpolator(points, head)(0.3, 0.6)
    assert result == pytest.approx((0.3 * pan, 0.6 * tilt, 20))
