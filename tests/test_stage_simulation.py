"""Geometry, movement and configuration of the simulated stage."""

import itertools
import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from fakes import FakeLightOutput

from halo.config.model import Config
from halo.config.schema import from_data, read_yaml
from halo.core.area import contains
from halo.core.calibration import Interpolator
from halo.core.devices import CalibrationPoint
from halo.core.engine import Engine
from halo.core.interfaces import LightValues
from halo.outputs.osc import OscOutput
from halo.outputs.profile import load_profiles
from halo.tools.osc_monitor import OscReceiver
from halo.tools.stage.configuration import halo_configuration, write_configuration
from halo.tools.stage.geometry import (
    STAGE_HEIGHT,
    Camera,
    aim,
    beam_direction,
    head_position,
    on_stage,
)
from halo.tools.stage.simulation import Head, Mode, Simulation

EXAMPLE = Path(__file__).parent.parent / "examples" / "stage-simulation.yaml"
PLACES = [(x, y) for x in np.linspace(-5.7, 5.7, 9) for y in np.linspace(0.3, 4.7, 7)]


def head(name: str = "W1") -> Head:
    return next(head for head in Simulation().heads if head.device.name == name)


def test_directions_of_a_hanging_head() -> None:
    assert beam_direction(0, 0) == pytest.approx((0, 0, -1))
    assert beam_direction(0, 90) == pytest.approx((0, 1, 0), abs=1e-9)
    assert beam_direction(90, 90) == pytest.approx((1, 0, 0), abs=1e-9)


@pytest.mark.parametrize(("x", "y"), [(-6, 0), (0, 2.5), (6, 5)])
def test_aim_hits_the_target(x: float, y: float) -> None:
    start, target = head_position("W2"), on_stage(x, y)
    way = target - start
    assert beam_direction(*aim(start, target)) == pytest.approx(way / np.linalg.norm(way))


@pytest.mark.parametrize("distance", [1.5, 2.5, 8, 12])
def test_whole_persons_are_in_the_picture_everywhere(distance: float) -> None:
    camera = Camera(distance)
    for (x, y), height in itertools.product(PLACES, (0, 1.9)):
        [place] = camera.project(on_stage(x, y, height))
        assert 0 < place[0] < 1 and 0 < place[1] < 1


def test_picture_is_not_mirrored() -> None:
    left, right, back = Camera().project(
        np.array([on_stage(-3, 1), on_stage(3, 1), on_stage(3, 4)])
    )
    assert left[0] < 0.5 < right[0]
    assert back[1] < right[1]


def test_matrices_show_the_same_as_project() -> None:
    camera, point = Camera(), on_stage(4, 1)
    x, y, _, w = camera.projection @ camera.view @ (*point, 1)
    assert ((x / w + 1) / 2, (1 - y / w) / 2) == pytest.approx(tuple(camera.project(point)[0]))


@pytest.mark.parametrize(("distance", "height"), [(0, 7.5), (2.5, 1), (math.nan, 7.5)])
def test_impossible_camera_is_refused(distance: float, height: float) -> None:
    with pytest.raises(ValueError):
        Camera(distance, height)


def test_head_moves_with_limited_speed() -> None:
    wash = head()
    wash.set("pan", 90)
    wash.set("tilt", 200)  # The device ends at 110.
    wash.set("zoom", 1)
    wash.step(0.1)
    assert (wash.pan, wash.tilt, wash.zoom) == pytest.approx((18, 15, 15.5))
    wash.step(5)
    assert (wash.pan, wash.tilt, wash.zoom) == pytest.approx((90, 110, 6))


def test_messages_of_halo_move_the_right_head() -> None:
    simulation = Simulation()
    receiver = OscReceiver(0)
    profiles, _ = load_profiles(EXAMPLE.parent / "none")
    profile = profiles["Lightkey"]
    output = OscOutput(
        {"Lightkey": replace(profile, port=receiver.port)},
        [head.device for head in simulation.heads],
    )
    output.send("W2", LightValues(pan=-30, tilt=40, zoom=12, dimmer=0.5))
    messages = [m for _ in range(200) for m in receiver.receive()]
    assert [simulation.handle(m.address, m.values) for m in messages] == [True] * 4
    simulation.step(5)
    first, second = simulation.heads
    assert (second.pan, second.tilt, second.zoom, second.dimmer) == pytest.approx(
        (-30, 40, 12, 0.5)
    )
    assert (first.pan, first.dimmer) == (0, 0)
    output.release("W2")
    for message in [m for _ in range(200) for m in receiver.receive()]:
        simulation.handle(message.address, message.values)
    assert second.dimmer == 0
    output.close()
    receiver.close()


@pytest.mark.parametrize("values", [(), ("a",), (math.nan,), (math.inf,), (1.0, 2.0), (b"x",)])
def test_wrong_values_are_ignored(values: tuple[object, ...]) -> None:
    simulation = Simulation()
    assert not simulation.handle("/fixture/W1/overrides/panAngle", values)
    assert not simulation.handle("/fixture/W9/overrides/panAngle", (10.0,))
    simulation.step(1)
    assert simulation.heads[0].pan == 0


def test_distance_of_the_beam_to_a_person() -> None:
    wash = head()
    target = on_stage(1, 2)
    pan, tilt = aim(wash.position, target)
    wash.set("pan", pan)
    wash.set("tilt", tilt)
    wash.step(5)
    assert wash.distance_to(target) == pytest.approx(0, abs=1e-9)
    assert wash.distance_to(target + (0, 0, 0.5)) > 0.2


def test_persons_walk_meet_and_stay_on_the_stage() -> None:
    simulation = Simulation()
    simulation.person_count = 3
    for person in simulation.persons:
        person.mode = Mode.PATH
    closest = math.inf
    for _ in range(60 * 25):
        before = [(p.x, p.y) for p in simulation.persons]
        simulation.step(0.04)
        for person, old in zip(simulation.persons, before, strict=True):
            assert -6 < person.x < 6 and 0 < person.y < 5
            assert math.dist(old, (person.x, person.y)) <= 1.2 * 0.04 + 1e-9
        a, b, c = [(p.x, p.y) for p in simulation.persons]
        closest = min(closest, math.dist(a, b), math.dist(b, c), math.dist(a, c))
    assert closest < 0.5
    assert all(person.walked > 60 for person in simulation.persons)


def test_person_controlled_by_hand() -> None:
    [person] = Simulation().persons
    start = person.x
    person.mode = Mode.MANUAL
    person.step(1)
    assert not person.is_walking
    person.steering = (1, 0)
    person.step(1)
    assert (person.x, person.heading) == pytest.approx((start + 1.2, 90))
    person.step(100)
    assert person.x == pytest.approx(5.7)


@pytest.mark.parametrize("distance", [2.5, 8.0])
def test_calibration_lights_persons_between_the_points(distance: float) -> None:
    camera = Camera(distance)
    simulation = Simulation()
    config = halo_configuration(camera, 8554)
    for wash, device in zip(simulation.heads, config.heads, strict=True):
        interpolate = Interpolator(device.points, device)
        for x, y in PLACES:
            target = on_stage(x, y)
            [place] = camera.project(target).tolist()
            assert contains(device.area, *place)
            pan, tilt, zoom = interpolate(*place)
            wash.set("pan", pan)
            wash.set("tilt", tilt)
            wash.step(10)
            assert wash.distance_to(target) < 0.02
            width = 2 * math.dist(wash.position, target) * math.tan(math.radians(zoom / 2))
            assert 1.5 < width < 2.3


def test_light_comes_on_when_the_wash_has_arrived() -> None:
    camera, simulation = Camera(), Simulation()
    config = halo_configuration(camera, 8554)

    class Wire(FakeLightOutput):
        def send(self, device: str, values: LightValues) -> None:
            wash = next(wash for wash in simulation.heads if wash.device.name == device)
            for name in ("pan", "tilt", "zoom", "dimmer"):
                wash.set(name, getattr(values, name))

    engine = Engine(Wire())
    engine.set_heads(config.heads)
    engine.engage("W1")
    wash, now = simulation.heads[0], 0.0
    waits: list[float] = []
    for x, y in ((5, 1), (4.5, 1), (-5, 4), (0, 2)):
        target = on_stage(x, y)
        [place] = camera.project(target).tolist()
        assert engine.go_to("W1", *place)
        dark_since = None
        while dark_since is None or not wash.dimmer:
            engine.update(now)
            if dark_since is None and not wash.dimmer:
                dark_since = now
            simulation.step(0.025)
            now += 0.025
            assert now < 100
        waits.append(now - dark_since)
        assert wash.distance_to(target) < 0.25
        for _ in range(60):
            engine.update(now)
            simulation.step(0.025)
            now += 0.025
    assert waits[1] < 0.8 < waits[2] < 2.5


@pytest.mark.parametrize(("columns", "rows"), [(2, 2), (3, 2), (3, 3)])
@pytest.mark.parametrize(("error", "allowed"), [(0.0, 0.01), (1.0, 0.75)])
@pytest.mark.parametrize("name", ["W1", "W2"])
def test_few_points_light_persons_everywhere(
    columns: int, rows: int, error: float, allowed: float, name: str
) -> None:
    """`error`: how badly the operator aims, in degrees. The light has a radius of 0.95 m."""
    camera, wash, random = Camera(), head(name), np.random.default_rng(66)
    for _ in range(5 if error else 1):
        points: list[CalibrationPoint] = []
        for x, y in itertools.product(np.linspace(-6, 6, columns), np.linspace(0, 5, rows)):
            pan, tilt = aim(wash.position, on_stage(x, y))
            # Pan moves the beam less when it points down.
            pan += random.normal(0, error) / math.sin(math.radians(tilt))
            tilt += random.normal(0, error)
            [[u, v]] = camera.project(on_stage(x, y)).tolist()
            points.append(CalibrationPoint(u, v, pan, tilt, 15))
        interpolate = Interpolator(points, wash.device)
        for x, y in PLACES:
            target = on_stage(x, y)
            pan, tilt, _ = interpolate(*camera.project(target)[0].tolist())
            wash.set("pan", pan)
            wash.set("tilt", tilt)
            wash.step(10)
            assert wash.distance_to(target) < allowed


def test_example_configuration_is_up_to_date(tmp_path: Path) -> None:
    config = halo_configuration(Camera(), 8554)
    assert from_data(Config, read_yaml(EXAMPLE)) == config
    write_configuration(config, tmp_path / "copy.yaml")
    assert (tmp_path / "copy.yaml").read_text("utf-8") == EXAMPLE.read_text("utf-8")


def test_stage_floor_is_below_the_persons() -> None:
    assert on_stage(0, 0, 0)[2] == STAGE_HEIGHT == 0.8
