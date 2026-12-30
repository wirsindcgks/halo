import pytest

from halo.core.interfaces import TARGET_SHARE, Detection
from halo.tracking.tracker import Tracker

RATE = 12
"""The minimum frame rate of the detection."""


def person(x: float, y: float = 0.5, confidence: float = 0.9) -> Detection:
    """A standing person in a wide picture."""
    return Detection(x - 0.03, y - 0.2, x + 0.03, y + 0.2, confidence)


def test_person_keeps_its_id_while_walking() -> None:
    tracker = Tracker()
    ids = {p.id for i in range(60) for p in tracker.update([person(0.1 + 0.8 * i / 60)], i / RATE)}
    assert len(ids) == 1


def test_two_persons_have_different_ids_independent_of_the_order() -> None:
    tracker = Tracker()
    first = tracker.update([person(0.2), person(0.7)], 0.0)
    second = tracker.update([person(0.7), person(0.2)], 0.1)
    by_place = {round(p.x, 1): p.id for p in first}
    assert len(set(by_place.values())) == 2
    assert {round(p.x, 1): p.id for p in second} == by_place


def test_short_gap_does_not_change_the_id() -> None:
    tracker = Tracker()
    [before] = tracker.update([person(0.2)], 0.0)
    for i in range(1, 12):
        tracker.update([person(0.2 + 0.01 * i)], i / RATE)
    for i in range(12, 18):
        assert tracker.update([], i / RATE) == []
    [after] = tracker.update([person(0.2 + 0.01 * 18)], 18 / RATE)
    assert after.id == before.id


def test_person_after_a_long_gap_is_a_new_one() -> None:
    tracker = Tracker()
    [before] = tracker.update([person(0.5)], 0.0)
    tracker.update([], 5.0)
    [after] = tracker.update([person(0.5)], 5.1)
    assert after.id != before.id


def test_unsure_detection_continues_a_track_but_starts_none() -> None:
    tracker = Tracker()
    assert tracker.update([person(0.5, confidence=0.2)], 0.0) == []
    [first] = tracker.update([person(0.5)], 0.1)
    [second] = tracker.update([person(0.505, confidence=0.2)], 0.2)
    assert second.id == first.id


def test_persons_keep_their_ids_when_they_pass_each_other() -> None:
    tracker = Tracker()
    ids: list[tuple[int, int]] = []
    for i in range(48):
        x = 0.2 + 0.6 * i / 47
        found = tracker.update([person(x, 0.48), person(1 - x, 0.53)], i / RATE)
        left_to_right = min(found, key=lambda p: p.y)
        other = max(found, key=lambda p: p.y)
        ids.append((left_to_right.id, other.id))
    assert set(ids) == {ids[0]}


def test_target_is_the_chest() -> None:
    [found] = Tracker().update([Detection(0.2, 0.1, 0.4, 0.7, 0.9)], 0.0)
    assert (found.x, found.y) == pytest.approx((0.3, 0.3))


def test_numbers_are_not_used_again_by_a_new_tracker() -> None:
    [first] = Tracker().update([person(0.5)], 0.0)
    [second] = Tracker().update([person(0.5)], 0.0)
    assert first.id != second.id


def test_lost_person_is_remembered_for_the_given_time() -> None:
    tracker = Tracker()
    tracker.keep_lost = 4.0
    [before] = tracker.update([person(0.5)], 0.0)
    tracker.update([], 3.0)
    [after] = tracker.update([person(0.5)], 3.5)
    assert after.id == before.id


def test_running_person_keeps_the_id_at_a_low_rate() -> None:
    """At first, the speed is unknown, and the boxes do not overlap."""
    tracker = Tracker()
    ids = {p.id for i in range(8) for p in tracker.update([person(0.1 + 0.08 * i)], i / 7)}
    assert len(ids) == 1


def test_box_far_away_is_another_person() -> None:
    tracker = Tracker()
    [first] = tracker.update([person(0.2)], 0.0)
    [second] = tracker.update([person(0.5)], 0.1)
    assert first.id != second.id


def test_second_box_around_the_same_person_starts_no_track() -> None:
    tracker = Tracker()
    [before] = tracker.update([person(0.5)], 0.0)
    wide = Detection(0.42, 0.3, 0.53, 0.7, 0.6)
    [after] = tracker.update([person(0.5, confidence=0.55), wide], 0.1)
    assert after.id == before.id
    assert after.x == pytest.approx(0.5)


def test_two_new_boxes_around_the_same_person_are_one_person() -> None:
    assert len(Tracker().update([person(0.5), person(0.505, confidence=0.8)], 0.0)) == 1


def test_person_without_a_sure_box_is_missing_at_the_expected_place() -> None:
    tracker = Tracker()
    for i in range(12):
        tracker.update([person(0.2 + 0.01 * i), person(0.8)], i / RATE)
    [place] = tracker.missing([person(0.8), person(0.32, confidence=0.2)], 12 / RATE)
    assert (place.left + place.right) / 2 == pytest.approx(0.32, abs=0.01)
    assert tracker.missing([person(0.8), person(0.32)], 12 / RATE) == []


def test_missing_person_is_not_expected_far_away() -> None:
    """Nobody walks on evenly for two seconds without being seen."""
    tracker = Tracker()
    for i in range(12):
        tracker.update([person(0.2 + 0.02 * i)], i / RATE)
    [place] = tracker.missing([], 11 / RATE + 1.9)
    assert (place.left + place.right) / 2 < 0.2 + 0.02 * 11 + 0.15


def test_only_the_persons_seen_last_are_missing_when_there_are_many() -> None:
    tracker = Tracker()
    for i in range(6):
        tracker.update([person(0.1), person(0.3), person(0.5), person(0.7)], i / RATE)
    tracker.update([person(0.5), person(0.7)], 6 / RATE)
    places = tracker.missing([], 7 / RATE)
    assert sorted(round((p.left + p.right) / 2, 1) for p in places) == [0.5, 0.7]


def test_something_taken_for_a_person_once_is_not_missing() -> None:
    tracker = Tracker()
    tracker.update([person(0.5)], 0.0)
    assert tracker.missing([], 0.1) == []


def test_the_same_box_continues_only_one_track() -> None:
    tracker = Tracker()
    tracker.update([person(0.5), person(0.56)], 0.0)
    assert len(tracker.update([person(0.53), person(0.531, confidence=0.6)], 0.1)) == 1


def follow_heights(heights: list[float], top: float = 0.3) -> list[float]:
    """The height of the target in the picture for a box with these heights, at 12 per second."""
    tracker = Tracker()
    targets: list[float] = []
    for i, height in enumerate(heights):
        [found] = tracker.update([Detection(0.45, top, 0.55, top + height, 0.9)], i / RATE)
        targets.append(found.y)
    return targets


def test_missing_legs_hardly_move_the_target() -> None:
    targets = follow_heights([0.4] * 36 + [0.4, 0.4, 0.4, 0.4, 0.3, 0.3] * 20)[36:]
    assert max(targets) - min(targets) < 0.015  # The centre of the box would jump by 0.05.


def test_shadow_below_the_feet_hardly_moves_the_target() -> None:
    targets = follow_heights([0.4] * 36 + [0.6] * 4 + [0.4] * 36)[35:]
    assert max(targets) - min(targets) < 0.015
    lasting = follow_heights([0.4] * 60 + [0.6] * 12)[59:]
    assert max(lasting) - min(lasting) < 0.05  # The centre of the box would move by 0.1.


@pytest.mark.parametrize(("before", "after"), [(0.4, 0.25), (0.25, 0.4)])
def test_target_adapts_when_a_person_sits_down_or_stands_up(before: float, after: float) -> None:
    targets = follow_heights([before] * 60 + [after] * 120)
    assert targets[59] == pytest.approx(0.3 + TARGET_SHARE * before, abs=0.001)
    assert targets[-1] == pytest.approx(0.3 + TARGET_SHARE * after, abs=0.01)


def test_target_stays_on_a_person_who_walks_to_the_back() -> None:
    tracker = Tracker()
    for i in range(60):  # 5 s, and only three quarters as tall in the end
        top, height = 0.5 - 0.3 * i / 60, 0.4 - 0.1 * i / 60
        box = Detection(0.45, top, 0.55, top + height, 0.9)
        [found] = tracker.update([box], i / RATE)
        assert found.box == box
        assert abs(found.y - (top + TARGET_SHARE * height)) < 0.1 * height


def test_target_follows_the_top_of_the_box_at_once() -> None:
    tracker = Tracker()
    tracker.update([Detection(0.45, 0.3, 0.55, 0.7, 0.9)], 0.0)
    [found] = tracker.update([Detection(0.45, 0.32, 0.55, 0.72, 0.9)], 0.1)
    assert found.y == pytest.approx(0.32 + TARGET_SHARE * 0.4)


@pytest.mark.parametrize("change", [-0.5, -0.25, -0.1, -0.05, -0.03, 0.03, 0.05, 0.1, 0.25, 0.5])
def test_jump_of_the_lower_edge_cannot_pull_the_target_along(change: float) -> None:
    *_, before, after = follow_heights([0.4] * 60 + [0.4 * (1 + change)])
    assert abs(after - before) < 0.02 * 0.4
