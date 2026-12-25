import numpy as np
import pytest

from halo.core.calibration import CalibrationError, Interpolator
from halo.core.devices import CalibrationPoint, MovingHead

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


def test_plane_values_are_exact_everywhere() -> None:
    points = tuple(point(p.x, p.y, 100 * p.x - 20 * p.y, 30 * p.y, 10 + 5 * p.x) for p in CORNERS)
    aim = Interpolator(points, HEAD)
    assert aim(0.4, 0.6) == pytest.approx((28, 18, 12))
    assert aim(0.0, 1.0) == pytest.approx((-20, 30, 10))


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
