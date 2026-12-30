import pytest

from halo.core.area import closest_edge, contains, crosses_itself, nearest_inside

SQUARE = ((0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8))
L_SHAPE = ((0.1, 0.1), (0.9, 0.1), (0.9, 0.4), (0.4, 0.4), (0.4, 0.9), (0.1, 0.9))


@pytest.mark.parametrize(
    ("area", "point", "inside"),
    [
        (SQUARE, (0.5, 0.5), True),
        (SQUARE, (0.1, 0.5), False),
        (SQUARE, (0.9, 0.5), False),
        (SQUARE, (0.5, 0.1), False),
        (SQUARE, (0.1, 0.2), False),
        (SQUARE[::-1], (0.5, 0.5), True),
        (L_SHAPE, (0.2, 0.8), True),
        (L_SHAPE, (0.8, 0.2), True),
        (L_SHAPE, (0.7, 0.7), False),
    ],
)
def test_point_inside_the_area(
    area: tuple[tuple[float, float], ...], point: tuple[float, float], inside: bool
) -> None:
    assert contains(area, *point) is inside


@pytest.mark.parametrize("area", [(), SQUARE[:1], SQUARE[:2]])
def test_without_a_complete_area_the_whole_picture_is_allowed(
    area: tuple[tuple[float, float], ...],
) -> None:
    assert contains(area, 0.99, 0.01)


def test_closest_edge_is_found_with_its_distance() -> None:
    assert closest_edge(SQUARE, 0.5, 0.1) == (0, pytest.approx(0.1))
    assert closest_edge(SQUARE, 0.1, 0.5) == (3, pytest.approx(0.1))
    assert closest_edge(L_SHAPE, 0.6, 0.41) == (2, pytest.approx(0.01))


@pytest.mark.parametrize(
    ("area", "crosses"),
    [
        ((), False),
        (SQUARE[:3], False),
        (SQUARE, False),
        (L_SHAPE, False),
        ((SQUARE[0], SQUARE[2], SQUARE[1], SQUARE[3]), True),
        ((*L_SHAPE[:3], (0.05, 0.5), *L_SHAPE[4:]), True),
    ],
)
def test_crossing_edges_are_found(area: tuple[tuple[float, float], ...], crosses: bool) -> None:
    assert crosses_itself(area) is crosses


@pytest.mark.parametrize(
    ("place", "nearest"),
    [
        ((0.5, 0.5), (0.5, 0.5)),
        ((0.9, 0.5), (0.8, 0.5)),
        ((0.5, 0.0), (0.5, 0.2)),
        ((1.0, 1.0), (0.8, 0.8)),
    ],
)
def test_nearest_position_inside(place: tuple[float, float], nearest: tuple[float, float]) -> None:
    square = ((0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8))
    assert nearest_inside(square, *place) == pytest.approx(nearest)
    assert nearest_inside((), *place) == place
