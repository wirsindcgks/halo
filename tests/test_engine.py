import threading
import time
from collections.abc import Iterator
from dataclasses import replace
from itertools import chain, count, cycle, pairwise, repeat

import numpy as np
import pytest
from fakes import FakeLightOutput, brightness

from halo.core.devices import CalibrationPoint, MovingHead
from halo.core.engine import ControlLoop, Engine
from halo.core.interfaces import Detection, Person
from halo.core.settings import AdvancedSettings, WashSettings
from halo.tools.stage.geometry import Camera, aim, on_stage

FAST = WashSettings(wait_time=0, fade_in=0, fade_out=0)
POINTS = tuple(
    CalibrationPoint(x, y, 100 * x, 50 * y, 20) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))
)
AREA = ((0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8))
A = MovingHead("A", points=POINTS, area=AREA, settings=FAST)
B = MovingHead("B", points=POINTS, settings=FAST)


CLOCK = (step * 0.025 for step in count())


def run(engine: Engine, steps: int = 5) -> None:
    for _ in range(steps):
        engine.update(next(CLOCK))


def make_engine(*heads: MovingHead) -> tuple[Engine, FakeLightOutput]:
    output = FakeLightOutput()
    engine = Engine(output)
    engine.set_heads(heads or (A, B))
    return engine, output


def test_every_moving_head_starts_disengaged_and_silent() -> None:
    engine, output = make_engine()
    run(engine)
    assert not engine.status("A").engaged
    assert output.sent == []


def test_position_is_sent_as_pan_tilt_and_zoom() -> None:
    engine, output = make_engine()
    engine.engage("A")
    assert engine.go_to("A", 0.5, 0.6)
    run(engine)
    device, values = output.sent[-1]
    assert device == "A"
    assert (values.pan, values.tilt, values.zoom) == pytest.approx((50, 30, 20))
    assert values.dimmer == 1
    assert engine.status("A").position == (0.5, 0.6)
    assert engine.status("A").active


def test_position_outside_the_area_is_ignored() -> None:
    engine, output = make_engine()
    engine.engage("A")
    assert not engine.go_to("A", 0.1, 0.5)
    run(engine)
    assert output.sent == []


def test_target_takes_control() -> None:
    engine, output = make_engine()
    engine.see([Person(1, Detection(0.4, 0.4, 0.6, 0.6, 0.9))], 0.0)
    assert engine.go_to("A", 0.5, 0.5) and engine.follow("B", 1)
    assert engine.status("A").engaged and engine.status("B").engaged
    run(engine)
    assert {name for name, _ in output.sent} == {"A", "B"}


def test_target_that_cannot_be_lit_does_not_take_control() -> None:
    engine, output = make_engine(A, replace(B, points=()))
    engine.see([Person(1, Detection(0.0, 0.4, 0.2, 0.6, 0.9))], 0.0)
    assert not engine.go_to("A", 0.1, 0.5)
    assert not engine.follow("A", 1) and not engine.follow("A", 2)
    assert not engine.go_to("B", 0.5, 0.5)
    run(engine)
    assert engine.all_released and output.sent == []


def test_target_during_the_release_takes_control_again() -> None:
    engine, output = make_engine(replace(A, settings=replace(FAST, fade_out=1)))
    engine.go_to("A", 0.5, 0.5)
    run(engine)
    engine.disengage("A")
    run(engine)
    assert not engine.status("A").released
    assert engine.go_to("A", 0.3, 0.5)
    run(engine, 100)
    assert output.released == []
    assert output.sent[-1][1].pan == pytest.approx(30) and output.sent[-1][1].dimmer == 1


def test_moving_heads_run_independently() -> None:
    engine, output = make_engine()
    engine.engage("A")
    engine.engage("B")
    engine.go_to("A", 0.5, 0.5)
    engine.go_to("B", 0.1, 0.1)
    run(engine)
    engine.disengage("A")
    run(engine)
    assert output.released == ["A"]
    assert engine.status("B").active
    assert output.sent[-1][0] == "B"


def test_moving_head_without_a_usable_calibration_cannot_be_engaged() -> None:
    engine, _ = make_engine(MovingHead("A", points=POINTS[:3]))
    assert engine.status("A").problem == "too_few"
    engine.engage("A")
    assert not engine.status("A").engaged


def test_new_settings_do_not_interrupt_an_active_wash() -> None:
    engine, output = make_engine(A)
    engine.engage("A")
    engine.go_to("A", 0.5, 0.5)
    run(engine)
    dim = WashSettings(wait_time=0, fade_in=0, fade_out=0, max_brightness=0.4)
    engine.set_heads([MovingHead("A", points=POINTS, area=AREA, settings=dim)])
    run(engine)
    assert engine.status("A").active
    assert output.sent[-1][1].dimmer == 0.4


def test_removed_moving_head_is_released_at_once() -> None:
    engine, output = make_engine()
    engine.engage("A")
    engine.go_to("A", 0.5, 0.5)
    run(engine)
    engine.set_heads([B])
    assert output.sent[-1][1].dimmer == 0
    assert output.released == ["A"]


def test_all_moving_heads_can_be_released() -> None:
    engine, output = make_engine()
    for name in ("A", "B"):
        engine.engage(name)
        engine.go_to(name, 0.5, 0.5)
    run(engine)
    assert not engine.all_released
    engine.disengage_all()
    run(engine)
    assert engine.all_released
    assert sorted(output.released) == ["A", "B"]


def seen(number: int, x: float, y: float = 0.5) -> Person:
    return Person(number, Detection(x - 0.05, y - 0.2, x + 0.05, y + 0.2, 0.9))


def last_pan(output: FakeLightOutput, name: str) -> float:
    return next(values.pan for device, values in reversed(output.sent) if device == name)


def test_wash_follows_the_chosen_person() -> None:
    engine, output = make_engine()
    engine.engage("A")
    engine.see([seen(1, 0.3), seen(2, 0.7)], next(CLOCK))
    assert engine.follow("A", 1)
    run(engine)
    assert last_pan(output, "A") == pytest.approx(30)
    assert engine.status("A").person == 1
    for _ in range(80):
        engine.see([seen(2, 0.7), seen(1, 0.4)], next(CLOCK))
        run(engine, 1)
    assert last_pan(output, "A") == pytest.approx(40, abs=0.5)


def test_followed_person_behind_the_head_makes_pan_go_on() -> None:
    """The pan of the points reaches from -109° to 111°, and the person passes 180°."""
    camera, position = Camera(), (0.3, 2.2, 7.5)
    places = [(-6, 0), (6, 0), (-6, 5), (6, 5)]
    pictures = camera.project(np.array([on_stage(x, y) for x, y in places])).tolist()
    points = tuple(
        CalibrationPoint(u, v, *aim(np.array(position), on_stage(x, y)), 20)
        for (x, y), (u, v) in zip(places, pictures, strict=True)
    )
    engine, output = make_engine(MovingHead("A", points=points, settings=FAST))
    engine.engage("A")
    for step in range(200):
        [[u, v]] = camera.project(on_stage(-2 + step * 0.02, 1.0)).tolist()
        now = next(CLOCK)
        engine.see([seen(1, u, v)], now)
        if step == 0:
            engine.follow("A", 1)
        engine.update(now)
    pans = [values.pan for _, values in output.sent]
    assert max(abs(pan) for pan in pans) > 180
    assert max(abs(b - a) for a, b in pairwise(pans)) < 5


def test_two_washes_follow_the_same_or_different_persons() -> None:
    engine, output = make_engine()
    engine.see([seen(1, 0.3), seen(2, 0.7)], next(CLOCK))
    for name in ("A", "B"):
        engine.engage(name)
        assert engine.follow(name, 1)
    run(engine)
    assert last_pan(output, "A") == last_pan(output, "B") == pytest.approx(30)
    assert engine.follow("B", 2)
    run(engine)
    assert last_pan(output, "A") == pytest.approx(30)
    assert last_pan(output, "B") == pytest.approx(70)


def test_person_who_is_unknown_or_outside_the_area_cannot_be_followed() -> None:
    engine, output = make_engine()
    engine.engage("A")
    engine.see([seen(1, 0.1)], next(CLOCK))
    assert not engine.follow("A", 1)
    assert not engine.follow("A", 5)
    run(engine)
    assert output.sent == []


def test_choosing_the_same_person_again_changes_nothing() -> None:
    engine, output = make_engine()
    engine.engage("A")
    engine.see([seen(1, 0.3)], next(CLOCK))
    engine.follow("A", 1)
    run(engine)
    engine.follow("A", 1)
    before = len(output.sent)
    run(engine)
    assert all(values.dimmer == 1 for _, values in output.sent[before:])


def test_wash_moves_evenly_between_the_camera_frames() -> None:
    engine, output = make_engine(B)
    engine.engage("B")
    start = next(CLOCK)
    engine.see([seen(1, 0.2)], start)
    engine.follow("B", 1)
    for step in range(1, 121):  # 3 s with a detection in every 4th step
        now = start + step / 40
        if step % 4 == 0:
            engine.see([seen(1, 0.2 + 0.15 * step / 40)], now)
        engine.update(now)
    pans = [values.pan for _, values in output.sent[-40:]]
    steps = [later - earlier for earlier, later in pairwise(pans)]
    assert steps == pytest.approx([100 * 0.15 / 40] * 39, rel=0.1)


class Walk:
    """A wash that follows one person, with a detection for every 4th output."""

    def __init__(
        self, head: MovingHead, x: float, speed: float = 0.0, lead_time: float = 0.0
    ) -> None:
        self.engine, self.output = make_engine(head)
        self.engine.set_advanced(AdvancedSettings(loss_time=1.0, lead_time=lead_time))
        self.name = head.name
        self.x, self.speed = x, speed
        self.now = next(CLOCK) + 1000
        self.engine.engage(self.name)
        self.engine.see([seen(1, x)], self.now)
        self.engine.follow(self.name, 1)

    def go(self, seconds: float, visible: bool = True) -> list[float]:
        """Return the dimmer values that were sent meanwhile."""
        before = len(self.output.sent)
        for step in range(round(seconds * 40)):
            self.now += 1 / 40
            self.x += self.speed / 40
            if step % 4 == 0:
                self.engine.see([seen(1, self.x)] if visible else [], self.now)
            self.engine.update(self.now)
        return [brightness(values) for _, values in self.output.sent[before:]]


SLOW_FADE = WashSettings(wait_time=0, fade_in=0, fade_out=0.5)
SLOW = MovingHead("S", points=POINTS, area=AREA, settings=SLOW_FADE)


def test_short_gap_is_bridged_by_the_prediction() -> None:
    walk = Walk(SLOW, 0.3, speed=0.15)
    walk.go(1.5)
    before = last_pan(walk.output, "S")
    assert walk.go(0.5, visible=False) == [1.0] * 20
    assert last_pan(walk.output, "S") - before == pytest.approx(100 * 0.15 * 0.4, abs=1.5)
    assert set(walk.go(1)) == {1.0}
    assert last_pan(walk.output, "S") == pytest.approx(100 * walk.x, abs=1.5)


def test_long_loss_fades_out_and_ends_tracking() -> None:
    walk = Walk(SLOW, 0.5)
    walk.go(1)
    assert set(walk.go(0.9, visible=False)) == {1.0}
    fade = walk.go(1.0, visible=False)
    assert 0 < fade[len(fade) // 2] < 1
    assert fade[-1] == 0
    assert 20 <= len(fade) <= 26  # 0.1 s rest of the loss time and 0.5 s fade
    assert walk.go(1) == []  # also when the person comes back
    status = walk.engine.status("S")
    assert (status.engaged, status.active, status.person) == (True, False, None)
    assert walk.output.released == []


def test_leaving_the_area_fades_out_and_ends_tracking() -> None:
    walk = Walk(SLOW, 0.6, speed=0.15)
    sent = walk.go(3)
    assert sent[-1] == 0
    assert last_pan(walk.output, "S") == pytest.approx(80, abs=2)
    walk.speed = -0.15
    assert walk.go(2) == []
    assert not walk.engine.status("S").active


def test_person_who_turns_round_at_the_edge_stays_lit() -> None:
    walk = Walk(SLOW, 0.3, speed=0.35, lead_time=0.3)
    walk.go(1)
    dimmers = walk.go((0.79 - walk.x) / 0.35)
    walk.speed = -0.35
    dimmers += walk.go(1)
    assert set(dimmers) == {1.0}
    pans = [values.pan for _, values in walk.output.sent]
    assert max(pans) == pytest.approx(80)  # It waits at the edge and never aims outside.
    assert walk.engine.status("S").person == 1


@pytest.mark.parametrize("outside", [1, 2])
def test_short_time_outside_the_area_keeps_the_light_on(outside: int) -> None:
    walk = Walk(SLOW, 0.78)
    walk.go(1)
    walk.x = 0.82
    dimmers = walk.go(outside * 0.1)
    walk.x = 0.78
    dimmers += walk.go(1)
    assert set(dimmers) == {1.0}
    assert walk.engine.status("S").person == 1


def test_trembling_box_at_the_edge_keeps_the_light_on() -> None:
    walk = Walk(SLOW, 0.79)
    walk.go(1)
    dimmers: list[float] = []
    for x in (0.81, 0.82, 0.79) * 10:
        walk.x = x
        dimmers += walk.go(0.1)
    assert set(dimmers) == {1.0}


def test_person_outside_the_area_fades_out_after_a_moment() -> None:
    walk = Walk(SLOW, 0.78)
    walk.go(1)
    walk.x = 0.83
    assert set(walk.go(0.3)) == {1.0}
    assert walk.go(0.7)[-1] == 0
    status = walk.engine.status("S")
    assert (status.active, status.lost) == (False, True)


def test_wash_at_a_position_does_not_need_a_person() -> None:
    engine, output = make_engine(B)
    engine.engage("B")
    engine.go_to("B", 0.5, 0.5)
    for _ in range(100):
        engine.see([], next(CLOCK))
        run(engine, 1)
    assert output.sent[-1][1].dimmer == 1


def test_position_ends_following() -> None:
    engine, output = make_engine()
    engine.engage("A")
    engine.see([seen(1, 0.3)], next(CLOCK))
    engine.follow("A", 1)
    run(engine)
    engine.go_to("A", 0.6, 0.5)
    engine.see([seen(1, 0.4)], next(CLOCK))
    run(engine)
    assert last_pan(output, "A") == pytest.approx(60)
    assert engine.status("A").person is None


def test_wash_follows_in_the_dark_until_the_light_is_switched_on() -> None:
    walk = Walk(SLOW, 0.3, speed=0.15)
    walk.go(1)
    walk.engine.set_light("S", False)
    assert walk.go(1)[-1] == 0
    status = walk.engine.status("S")
    assert (status.active, status.light, status.person) == (True, False, 1)
    assert last_pan(walk.output, "S") == pytest.approx(100 * walk.x, abs=1.5)
    walk.engine.set_light("S", True)
    assert walk.go(0.2)[-1] == 1


def test_choosing_the_same_person_again_switches_the_light_on() -> None:
    walk = Walk(SLOW, 0.5)
    walk.go(1)
    walk.engine.set_light("S", False)
    walk.go(1)
    walk.engine.follow("S", 1)
    assert walk.go(0.2)[-1] == 1


def test_person_lost_in_the_dark_ends_the_target() -> None:
    walk = Walk(SLOW, 0.5)
    walk.go(1)
    walk.engine.set_light("S", False)
    walk.go(1)
    walk.go(1.5, visible=False)
    status = walk.engine.status("S")
    assert (status.active, status.lost) == (False, True)
    walk.engine.set_light("S", True)
    assert walk.go(1) == []
    walk.engine.follow("S", 1)
    assert not walk.engine.status("S").lost
    assert walk.go(1)[-1] == 1


def test_lost_is_forgotten_after_the_release() -> None:
    walk = Walk(SLOW, 0.5)
    walk.go(1)
    walk.go(2, visible=False)
    assert walk.engine.status("S").lost
    walk.engine.disengage("S")
    walk.go(1)
    assert not walk.engine.status("S").lost


def test_moving_the_card_keeps_the_temporary_settings() -> None:
    engine, _ = make_engine(A)
    dim = replace(FAST, max_brightness=0.4)
    engine.change_settings("A", dim)
    engine.set_heads([replace(A, card=(0.5, 0.0))])
    assert engine.settings("A") == dim


def paced_steps(oversleep: Iterator[float], number: int) -> list[float]:
    """The times between the updates when each sleep takes longer than it should."""
    now = 0.0
    times: list[float] = []
    enough = threading.Event()

    def sleep(seconds: float) -> None:
        nonlocal now
        if enough.is_set():
            time.sleep(0.001)
            return
        now += seconds + next(oversleep)

    def update(at: float) -> None:
        times.append(at)
        if len(times) > number:
            enough.set()

    loop = ControlLoop(update, clock=lambda: now, sleep=sleep)
    assert enough.wait(5)
    loop.close()
    return [later - earlier for earlier, later in pairwise(times[: number + 1])]


def test_loop_keeps_its_rate_when_the_computer_sleeps_a_little_too_long() -> None:
    steps = paced_steps(cycle([0.004, 0.0, 0.009]), 30)
    assert sum(steps) == pytest.approx(30 / 40, abs=0.01)


def test_loop_sends_no_burst_after_a_long_delay() -> None:
    steps = paced_steps(chain([0.0, 0.0, 0.5], repeat(0.0)), 20)
    assert min(steps) == pytest.approx(1 / 40)


def test_loop_runs_in_the_background_and_survives_an_error() -> None:
    times: list[float] = []
    enough = threading.Event()

    def update(now: float) -> None:
        times.append(now)
        if len(times) == 3:
            raise RuntimeError("only once")
        if len(times) >= 6:
            enough.set()

    loop = ControlLoop(update)
    assert enough.wait(5)
    loop.close()
    number = len(times)
    time.sleep(0.06)
    assert len(times) == number


def test_moving_head_with_an_external_dimmer_is_only_aimed() -> None:
    head = replace(B, external_dimmer=True, settings=WashSettings())
    engine, output = make_engine(head)
    engine.engage("B")
    engine.go_to("B", 0.5, 0.5)
    run(engine, 1)
    assert output.sent[-1][1].pan == pytest.approx(50)
    assert engine.status("B").external_dimmer
    engine.set_heads([])
    assert output.released == ["B"]
    assert {values.dimmer for _, values in output.sent} == {None}


def test_changed_choice_of_the_dimmer_applies_to_a_known_moving_head() -> None:
    engine, output = make_engine(B)
    engine.set_heads([replace(B, external_dimmer=True)])
    engine.engage("B")
    engine.go_to("B", 0.5, 0.5)
    run(engine)
    assert {values.dimmer for _, values in output.sent} == {None}


def test_lost_person_with_an_external_dimmer_is_reported() -> None:
    engine, output = make_engine(replace(A, external_dimmer=True))
    engine.engage("A")
    engine.see([seen(1, 0.5)], 0)
    assert engine.follow("A", 1)
    engine.update(0)
    for step in range(1, 40):
        engine.see([seen(1, 0.95)], step * 0.025)
        engine.update(step * 0.025)
    status = engine.status("A")
    assert (status.engaged, status.active, status.lost) == (True, False, True)
    assert output.sent[-1][1].pan <= 80  # It stays inside the allowed area.
    assert {values.dimmer for _, values in output.sent} == {None}
    assert output.released == []
