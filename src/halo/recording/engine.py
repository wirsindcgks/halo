"""The engine, which also writes down what it is told and what it does."""

from collections.abc import Iterable

from halo.config.schema import to_data
from halo.core.devices import MovingHead
from halo.core.engine import Engine, HeadStatus
from halo.core.interfaces import LightOutput, LightValues, Person
from halo.core.settings import WashSettings
from halo.core.smoothing import MotionFilter
from halo.recording.recorder import Recorder, rounded


class _Sent(LightOutput):
    """Keeps the values of the current update. Only used under the lock of the engine."""

    def __init__(self, output: LightOutput) -> None:
        self._output = output
        self.values: dict[str, LightValues] = {}

    def set_heads(self, heads: Iterable[MovingHead]) -> None:
        self._output.set_heads(heads)

    def send(self, device: str, values: LightValues) -> None:
        self._output.send(device, values)
        self.values[device] = values

    def release(self, device: str) -> None:
        self._output.release(device)

    def close(self) -> None:
        self._output.close()


class RecordedEngine(Engine):
    """Records only after the values are sent, so that the light never waits for it."""

    def __init__(self, output: LightOutput, recorder: Recorder) -> None:
        self._sent = _Sent(output)
        super().__init__(self._sent)
        self._recorder = recorder

    def update(self, now: float) -> None:
        if not self._recorder.is_recording:
            super().update(now)
            return
        # One lock for all: target, state and values must belong together.
        with self._lock:
            before = self._followed()
            self._sent.values.clear()
            super().update(now)
            heads = {name: self._describe(name) for name in self._heads}
            self._add_lost(before, now, "not_seen")
        self._recorder.add("light", now, heads=heads)

    def see(self, persons: Iterable[Person], timestamp: float) -> None:
        if not self._recorder.is_recording:
            super().see(persons, timestamp)
            return
        with self._lock:
            before = self._followed()
            super().see(persons, timestamp)
            self._add_lost(before, timestamp, "outside_area")

    def _followed(self) -> dict[str, tuple[int, MotionFilter]]:
        return {
            name: (entry.person, entry.motion)
            for name, entry in self._heads.items()
            if entry.person is not None and entry.motion is not None
        }

    def _add_lost(
        self, before: dict[str, tuple[int, MotionFilter]], now: float, reason: str
    ) -> None:
        for name, (person, motion) in before.items():
            entry = self._heads[name]
            if entry.motion is None and entry.position is not None:
                self._recorder.add(
                    "person_lost",
                    now,
                    head=name,
                    person=person,
                    reason=reason,
                    target=rounded(*entry.position),
                    last_seen=self._recorder.relative(motion.last_seen),
                )

    def _describe(self, name: str) -> dict[str, object]:
        status = self.status(name)
        sent = self._sent.values.get(name)
        return {
            "state": state_of(status),
            "person": status.person,
            "target": None if status.position is None else rounded(*status.position),
            "pan": None if sent is None else round(sent.pan, 4),
            "tilt": None if sent is None else round(sent.tilt, 4),
            "zoom": None if sent is None else round(sent.zoom, 4),
            "dimmer": None if sent is None or sent.dimmer is None else round(sent.dimmer, 4),
        }

    def engage(self, name: str) -> None:
        super().engage(name)
        self._recorder.add("engage", head=name)

    def disengage(self, name: str) -> None:
        super().disengage(name)
        self._recorder.add("release", head=name)

    def disengage_all(self) -> None:
        super().disengage_all()
        self._recorder.add("release_all")

    def go_to(self, name: str, x: float, y: float) -> bool:
        accepted = super().go_to(name, x, y)
        self._recorder.add("go_to", head=name, x=x, y=y, accepted=accepted)
        return accepted

    def follow(self, name: str, person_id: int) -> bool:
        accepted = super().follow(name, person_id)
        self._recorder.add("follow", head=name, person=person_id, accepted=accepted)
        return accepted

    def set_light(self, name: str, on: bool) -> None:
        super().set_light(name, on)
        self._recorder.add("set_light", head=name, on=on)

    def change_settings(self, name: str, settings: WashSettings) -> None:
        super().change_settings(name, settings)
        self._recorder.add("change_settings", head=name, settings=to_data(settings))


def state_of(status: HeadStatus) -> str:
    if status.released:
        return "released"
    if not status.engaged:
        return "releasing"
    if status.lost:
        return "lost"
    if not status.active:
        return "ready"
    if status.moving:
        return "moving"
    return "lit" if status.light else "dark"
