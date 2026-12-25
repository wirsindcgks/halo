import threading
import time
from itertools import count

import pytest
from fakes import FakeLightOutput

from halo.core.devices import CalibrationPoint, MovingHead
from halo.core.engine import ControlLoop, Engine
from halo.core.settings import WashSettings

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


def test_loop_catches_up_after_a_short_delay() -> None:
    times: list[float] = []
    enough = threading.Event()

    def update(now: float) -> None:
        times.append(now)
        if len(times) % 4 == 0:
            time.sleep(0.04)  # longer than one interval
        if len(times) >= 41:
            enough.set()

    loop = ControlLoop(update)
    assert enough.wait(5)
    loop.close()
    # 40 steps at 40 per second take 1 s; without catching up, the 10 delays would add 0.15 s.
    assert times[40] - times[0] < 1.1


def test_loop_updates_evenly_and_survives_an_error() -> None:
    times: list[float] = []
    enough = threading.Event()

    def update(now: float) -> None:
        times.append(now)
        if len(times) == 3:
            raise RuntimeError("only once")
        if len(times) >= 21:
            enough.set()

    loop = ControlLoop(update)
    assert enough.wait(5)
    loop.close()
    number = len(times)
    time.sleep(0.06)
    assert len(times) == number
    assert 0.4 < times[20] - times[0] < 0.8  # 20 steps at 40 per second
