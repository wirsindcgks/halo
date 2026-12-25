import pytest

from halo.core.area import add_corner, contains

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


def test_corners_clicked_in_order_give_their_polygon() -> None:
    area: tuple[tuple[float, float], ...] = ()
    for corner in SQUARE:
        area = add_corner(area, *corner)
    assert {*SQUARE} == {*area}
    assert contains(area, 0.25, 0.5) and contains(area, 0.5, 0.75)


def test_new_corner_is_inserted_into_the_closest_edge() -> None:
    assert add_corner(SQUARE, 0.5, 0.1) == (SQUARE[0], (0.5, 0.1), *SQUARE[1:])
    assert add_corner(SQUARE, 0.1, 0.5) == (*SQUARE, (0.1, 0.5))
