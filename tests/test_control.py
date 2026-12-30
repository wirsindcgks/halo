from dataclasses import replace

import pytest
from fakes import FakeLightOutput, brightness

from halo.core.control import Aim, HeadControl
from halo.core.settings import WashSettings
from halo.core.travel import Travel

STEP = 0.1
LEFT: Aim = (-30.0, 10.0, 15.0)
RIGHT: Aim = (30.0, 12.0, 16.0)
SETTINGS = WashSettings(wait_time=0.5, max_brightness=0.8, fade_in=0.4, fade_out=0.2)


class Rig:
    """Runs one moving head with a simulated clock."""

    def __init__(self, settings: WashSettings = SETTINGS, travel: Travel | None = None) -> None:
        self.output = FakeLightOutput()
        self.head = HeadControl("A", self.output, settings, travel)
        self.now = 100.0

    def run(self, seconds: float) -> list[tuple[Aim, float]]:
        """Let the time pass and return what was sent meanwhile: aim and dimmer."""
        before = len(self.output.sent)
        self.advance(seconds)
        sent = [values for _, values in self.output.sent[before:]]
        return [((v.pan, v.tilt, v.zoom), round(brightness(v), 6)) for v in sent]

    def advance(self, seconds: float) -> None:
        for _ in range(round(seconds / STEP)):
            self.head.update(self.now)
            self.now += STEP

    def lit(self, aim: Aim = LEFT) -> "Rig":
        self.head.engage()
        self.head.go_to(aim)
        self.run(2)
        return self


def dimmers(sent: list[tuple[Aim, float]]) -> list[float]:
    return [dimmer for _, dimmer in sent]


def test_nothing_is_sent_for_a_disengaged_moving_head() -> None:
    rig = Rig()
    rig.head.go_to(LEFT)
    assert rig.run(1) == []


def test_nothing_is_sent_before_the_first_use() -> None:
    rig = Rig()
    rig.head.engage()
    assert rig.run(1) == []
    rig.head.switch_off()
    rig.head.disengage()
    assert rig.run(1) == []
    assert rig.output.released == []
    assert rig.head.is_released


def test_wash_moves_dark_waits_and_fades_in() -> None:
    rig = Rig()
    rig.head.engage()
    rig.head.go_to(LEFT)
    sent = rig.run(1.3)
    assert {aim for aim, _ in sent} == {LEFT}
    assert dimmers(sent)[:6] == [0] * 6  # 0.5 s waiting time
    assert dimmers(sent)[6:] == pytest.approx([0.2, 0.4, 0.6, 0.8, 0.8, 0.8, 0.8])


def test_switching_off_fades_out_sends_zero_once_and_stays_engaged() -> None:
    rig = Rig().lit()
    rig.head.switch_off()
    sent = rig.run(1)
    assert dimmers(sent) == pytest.approx([0.4, 0])
    assert {aim for aim, _ in sent} == {LEFT}
    assert rig.output.released == []
    assert rig.head.is_engaged
    assert not rig.head.is_active


def test_disengaging_fades_out_and_releases() -> None:
    rig = Rig().lit()
    rig.head.disengage()
    assert not rig.head.is_engaged
    assert not rig.head.is_released
    assert dimmers(rig.run(1)) == pytest.approx([0.4, 0])
    assert rig.output.released == ["A"]
    assert rig.head.is_released


def test_disengaging_a_dark_moving_head_releases_it() -> None:
    rig = Rig().lit()
    rig.head.switch_off()
    rig.run(1)
    rig.head.disengage()
    assert dimmers(rig.run(1)) == [0]
    assert rig.output.released == ["A"]


@pytest.mark.parametrize("seconds", [0, 0.3, 0.7])
@pytest.mark.parametrize("release", [True, False])
def test_switching_off_works_while_waiting_and_fading_in(seconds: float, release: bool) -> None:
    rig = Rig()
    rig.head.engage()
    rig.head.go_to(LEFT)
    rig.run(seconds)
    if release:
        rig.head.disengage()
    else:
        rig.head.switch_off()
    sent = dimmers(rig.run(2))
    assert sent == sorted(sent, reverse=True)
    assert sent[-1] == 0
    assert sent.count(0) == 1
    assert rig.output.released == (["A"] if release else [])


def test_active_wash_moves_dark_to_a_new_position() -> None:
    rig = Rig().lit()
    rig.head.go_to(RIGHT)
    sent = rig.run(1.5)
    assert sent[0] == (LEFT, pytest.approx(0.4))
    assert sent[1] == (LEFT, 0)
    assert {aim for aim, dimmer in sent if dimmer > 0} == {LEFT, RIGHT}
    first_light = next(i for i, (aim, dimmer) in enumerate(sent) if aim == RIGHT and dimmer > 0)
    assert dimmers(sent)[1:first_light] == [0] * 7  # end of the fade and waiting time
    assert sent[-1] == (RIGHT, 0.8)


def test_new_position_during_the_dark_move_restarts_the_waiting_time() -> None:
    rig = Rig()
    rig.head.engage()
    rig.head.go_to(LEFT)
    rig.run(0.4)
    rig.head.go_to(RIGHT)
    sent = rig.run(0.6)
    assert sent == [(RIGHT, 0)] * 6


def test_active_wash_can_move_with_the_light_on() -> None:
    rig = Rig(replace(SETTINGS, move_lit=True))
    rig.head.engage()
    rig.head.go_to(LEFT)
    assert dimmers(rig.run(0.6)) == [0] * 6  # the first move is always dark
    rig.run(1)
    rig.head.go_to(RIGHT)
    assert rig.run(0.3) == [(RIGHT, 0.8)] * 3


def test_position_while_switching_off_moves_dark() -> None:
    rig = Rig(replace(SETTINGS, move_lit=True)).lit()
    rig.head.switch_off()
    rig.run(0.1)
    rig.head.go_to(RIGHT)
    sent = rig.run(2)
    assert all(aim == LEFT or dimmer == 0 for aim, dimmer in sent[:7])
    assert sent[-1] == (RIGHT, 0.8)


def test_engaging_again_while_disengaging_keeps_the_moving_head() -> None:
    rig = Rig().lit()
    rig.head.disengage()
    rig.run(0.1)
    rig.head.engage()
    rig.run(1)
    assert rig.output.released == []
    assert rig.head.is_engaged and not rig.head.is_active


def test_positions_are_ignored_while_disengaging() -> None:
    rig = Rig().lit()
    rig.head.disengage()
    rig.head.go_to(RIGHT)
    rig.run(1)
    assert rig.output.released == ["A"]


def test_target_can_move_while_the_wash_is_dark_or_lit() -> None:
    rig = Rig()
    rig.head.engage()
    rig.head.go_to(LEFT)
    rig.run(0.2)
    rig.head.track(RIGHT)
    assert rig.run(0.1) == [(RIGHT, 0)]
    rig.run(1)
    rig.head.track(LEFT)
    assert rig.run(0.1) == [(LEFT, 0.8)]


def test_moving_target_counts_for_the_next_position_during_the_fade_out() -> None:
    rig = Rig().lit()
    rig.head.go_to(RIGHT)
    rig.run(0.1)
    moved: Aim = (31.0, 12.0, 16.0)
    rig.head.track(moved)
    sent = rig.run(0.3)
    assert sent[0] == (LEFT, 0)
    assert sent[1] == (moved, 0)


def test_moving_target_does_not_light_a_dark_wash() -> None:
    rig = Rig()
    rig.head.engage()
    rig.head.track(LEFT)
    assert rig.run(0.5) == []


def test_changed_settings_apply_at_once() -> None:
    rig = Rig().lit()
    rig.head.settings = replace(SETTINGS, max_brightness=0.3)
    assert dimmers(rig.run(0.2)) == [0.3, 0.3]


def test_times_of_zero_work() -> None:
    rig = Rig(WashSettings(wait_time=0, max_brightness=1, fade_in=0, fade_out=0))
    rig.head.engage()
    rig.head.go_to(LEFT)
    assert dimmers(rig.run(0.3)) == [0, 1, 1]
    rig.head.switch_off()
    assert dimmers(rig.run(0.3)) == [0]


@pytest.mark.parametrize(
    "wrong",
    [
        {"wait_time": -1.0},
        {"reserve": -0.1},
        {"fade_in": -1.0},
        {"fade_out": -0.1},
        {"max_brightness": 1.1},
    ],
)
def test_wrong_settings_are_rejected(wrong: dict[str, float]) -> None:
    with pytest.raises(ValueError):
        WashSettings(**wrong)  # type: ignore[arg-type]


def test_light_off_fades_out_and_keeps_following() -> None:
    rig = Rig().lit()
    rig.head.set_light(False)
    assert rig.run(0.3) == [(LEFT, 0.4), (LEFT, 0), (LEFT, 0)]
    assert rig.head.is_active and not rig.head.is_light_on
    rig.head.track(RIGHT)
    assert rig.run(0.2) == [(RIGHT, 0)] * 2


def test_light_on_fades_in_without_waiting() -> None:
    rig = Rig().lit()
    rig.head.set_light(False)
    rig.run(1)
    rig.head.set_light(True)
    assert dimmers(rig.run(0.5)) == pytest.approx([0.2, 0.4, 0.6, 0.8, 0.8])


def test_light_off_on_the_way_arrives_dark() -> None:
    rig = Rig()
    rig.head.engage()
    rig.head.go_to(LEFT)
    rig.run(0.2)
    assert rig.head.is_moving
    rig.head.set_light(False)
    assert set(dimmers(rig.run(2))) == {0}
    assert rig.head.is_active and not rig.head.is_moving


def test_light_off_while_moving_to_the_next_target_arrives_there_dark() -> None:
    rig = Rig().lit()
    rig.head.go_to(RIGHT)
    rig.head.set_light(False)
    assert rig.run(2)[-1] == (RIGHT, 0)
    rig.head.set_light(True)
    assert rig.run(1)[-1] == (RIGHT, 0.8)


@pytest.mark.parametrize("move_lit", [True, False])
def test_new_target_switches_the_light_on_but_moves_dark(move_lit: bool) -> None:
    rig = Rig(replace(SETTINGS, move_lit=move_lit)).lit()
    rig.head.set_light(False)
    rig.run(1)
    rig.head.go_to(RIGHT)
    assert rig.head.is_light_on
    sent = rig.run(2)
    assert dimmers(sent)[:5] == [0] * 5
    assert sent[-1] == (RIGHT, 0.8)


def test_dark_moving_head_can_be_released() -> None:
    rig = Rig().lit()
    rig.head.set_light(False)
    rig.run(1)
    rig.head.disengage()
    assert dimmers(rig.run(1)) == [0]
    assert rig.output.released == ["A"]


def test_light_needs_a_target() -> None:
    rig = Rig()
    rig.head.engage()
    rig.head.set_light(True)
    assert rig.run(1) == []
    rig.head.go_to(LEFT)
    rig.run(2)
    rig.head.switch_off()
    rig.run(1)
    rig.head.set_light(True)
    assert rig.run(1) == []


TIMED = replace(SETTINGS, wait_time=9, reserve=0.2, fade_in=0, fade_out=0)


def timed() -> Rig:
    """Pan and tilt move at 100° per second."""
    return Rig(TIMED, Travel((((-200, 200), 4), ((-100, 100), 2))))


def dark_time(sent: list[tuple[Aim, float]], aim: Aim) -> float:
    """How long the wash is dark with this aim before the light comes on."""
    levels = [dimmer for sent_aim, dimmer in sent if sent_aim == aim]
    return next(i for i, level in enumerate(levels) if level > 0) * STEP


def test_calculated_time_replaces_the_fixed_one() -> None:
    rig = timed()
    rig.head.engage()
    rig.head.go_to(LEFT)
    # Unknown position: up to 230° of pan, then the reserve. The light follows one step later.
    assert dark_time(rig.run(5), LEFT) == pytest.approx(2.3 + 0.2 + STEP)
    rig.head.go_to(RIGHT)
    assert dark_time(rig.run(5), RIGHT) == pytest.approx(0.6 + 0.2 + STEP)
    rig.head.go_to(RIGHT)
    assert dark_time(rig.run(5)[1:], RIGHT) == pytest.approx(0.2 + STEP, abs=STEP + 0.01)


def test_new_target_on_the_way_counts_from_there() -> None:
    rig = timed().lit()
    rig.run(3)
    rig.head.go_to((170.0, 10.0, 15.0))
    rig.run(1.1)  # One step to go dark, then 1 s: about at 70°.
    back: Aim = (50.0, 10.0, 15.0)
    rig.head.go_to(back)
    assert dark_time(rig.run(5), back) == pytest.approx(0.2 + 0.2 + STEP, abs=STEP + 0.01)


def test_position_is_unknown_again_after_the_release() -> None:
    rig = timed().lit()
    rig.run(3)
    rig.head.switch_off()
    rig.run(1)
    rig.head.go_to(LEFT)
    assert dark_time(rig.run(5), LEFT) < 0.5  # Halo has kept it there.
    rig.head.disengage()
    rig.run(1)
    rig.head.engage()
    rig.head.go_to(LEFT)
    assert dark_time(rig.run(5), LEFT) == pytest.approx(2.3 + 0.2 + STEP)


def test_moving_target_is_lit_when_the_wash_has_caught_up() -> None:
    rig = timed().lit()
    rig.run(3)
    rig.head.go_to((60.0, 10.0, 15.0))
    first = None
    for step in range(30):
        pan = 60.0 + 2 * step  # 20° per second
        rig.head.track((pan, 10.0, 15.0))
        [(aim, dimmer)] = rig.run(STEP)
        if step and dimmer and first is None:
            first = step * STEP
            assert aim[0] == pan
    # 90° at 80° per second more than the target, and the reserve.
    assert first == pytest.approx(90 / 80 + 0.2 + 2 * STEP, abs=STEP + 0.01)


def external(settings: WashSettings = SETTINGS, travel: Travel | None = None) -> Rig:
    """The lighting software controls the dimmer."""
    rig = Rig(settings, travel)
    rig.head.external_dimmer = True
    rig.head.engage()
    return rig


def sent_dimmers(rig: Rig) -> set[float | None]:
    return {values.dimmer for _, values in rig.output.sent}


@pytest.mark.parametrize("travel", [None, Travel((((-270, 270), 3.0), ((-135, 135), 2.0)))])
def test_without_the_dimmer_every_target_is_sent_at_once(travel: Travel | None) -> None:
    rig = external(travel=travel)
    for aim in (LEFT, RIGHT):
        rig.head.go_to(aim)
        rig.head.update(rig.now)
        values = rig.output.sent[-1][1]
        assert (values.pan, values.tilt, values.zoom) == aim
        assert rig.head.is_active and not rig.head.is_moving
    assert sent_dimmers(rig) == {None}


def test_without_the_dimmer_the_release_does_not_wait_for_a_fade() -> None:
    rig = external(replace(SETTINGS, fade_out=5))
    rig.head.go_to(LEFT)
    rig.advance(1)
    rig.head.disengage()
    rig.head.update(rig.now)
    assert rig.output.released == ["A"]
    assert rig.head.is_released
    assert sent_dimmers(rig) == {None}


def test_without_the_dimmer_a_lost_target_leaves_the_wash_where_it_is() -> None:
    rig = external()
    rig.head.go_to(LEFT)
    rig.advance(1)
    rig.head.switch_off()
    rig.head.update(rig.now)
    assert not rig.head.is_active and rig.head.is_engaged
    sent = len(rig.output.sent)
    rig.advance(1)
    assert len(rig.output.sent) == sent
    assert rig.output.released == []
    rig.head.go_to(RIGHT)
    rig.head.update(rig.now)
    assert rig.output.sent[-1][1].pan == RIGHT[0]
    assert sent_dimmers(rig) == {None}


def test_without_the_dimmer_the_light_cannot_be_switched() -> None:
    rig = external()
    rig.head.go_to(LEFT)
    rig.head.set_light(False)
    assert rig.head.is_light_on


def test_dimmer_can_be_handed_over_while_the_wash_is_lit() -> None:
    rig = Rig().lit()
    rig.head.set_light(False)
    before = len(rig.output.sent)
    rig.head.external_dimmer = True
    rig.head.update(rig.now)
    rig.head.go_to(RIGHT)
    rig.head.update(rig.now)
    assert {values.dimmer for _, values in rig.output.sent[before:]} == {None}
    assert rig.head.is_light_on
    rig.head.external_dimmer = False
    rig.now += STEP
    assert dimmers(rig.run(0.5)) == pytest.approx([0.2, 0.4, 0.6, 0.8, 0.8])


def test_dimmer_can_be_handed_over_on_the_way() -> None:
    rig = Rig()
    rig.head.engage()
    rig.head.go_to(LEFT)
    rig.run(0.2)
    rig.head.external_dimmer = True
    assert not rig.head.is_moving
    rig = Rig().lit()
    rig.head.go_to(RIGHT)
    rig.head.external_dimmer = True
    rig.head.update(rig.now)
    assert rig.output.sent[-1][1].pan == RIGHT[0]
