"""Where a moving head should be, calculated from its speed."""

import pytest

from halo.core.travel import Travel


def make(at: tuple[float, float] | None = (0, 0)) -> Travel:
    """Pan moves at 180° per second, tilt at 90°."""
    travel = Travel((((-270, 270), 3), ((-90, 90), 2)))
    if at is not None:
        assert travel.move(at, 100)
    return travel


def time_to(travel: Travel, aim: tuple[float, float]) -> float:
    steps = next(step for step in range(1000) if travel.move(aim, 0.01 if step else 0))
    return steps * 0.01


@pytest.mark.parametrize(
    ("aim", "seconds"), [((36, 0), 0.2), ((-36, 9), 0.2), ((36, -45), 0.5), ((0, 0), 0)]
)
def test_slower_axis_decides(aim: tuple[float, float], seconds: float) -> None:
    assert time_to(make(), aim) == pytest.approx(seconds, abs=0.011)


def test_new_target_starts_from_the_calculated_position() -> None:
    travel = make()
    assert not travel.move((180, 0), 0.5)  # Now at 90°.
    assert time_to(travel, (54, 0)) == pytest.approx(0.2, abs=0.011)


def test_unknown_position_can_be_anywhere_in_the_range() -> None:
    assert time_to(make(None), (270, 0)) == pytest.approx(3, abs=0.011)
    assert time_to(make(None), (0, 0)) == pytest.approx(1.5, abs=0.011)
    travel = make()
    travel.forget()
    assert time_to(travel, (-270, 0)) == pytest.approx(3, abs=0.011)
