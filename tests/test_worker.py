import threading
import time
from collections.abc import Callable

import numpy as np
from fakes import FakePersonDetector, FakeVideoInput

from halo.core.interfaces import Detection, DetectorError, Frame, PersonDetector
from halo.detection.worker import DetectionWorker, WorkerState
from halo.inputs.reader import FrameReader

PERSON = Detection(0.2, 0.1, 0.4, 0.9, 0.9)


def frames(count: int) -> list[Frame]:
    return [Frame(np.full((4, 6, 3), i, dtype=np.uint8), float(i)) for i in range(count)]


def wait_for(condition: Callable[[], bool]) -> None:
    end = time.perf_counter() + 3
    while not condition():
        assert time.perf_counter() < end, "timed out"
        time.sleep(0.005)


def test_persons_are_reported_with_their_frame() -> None:
    results: list[tuple[float, list[Detection]]] = []
    worker = DetectionWorker(
        lambda: FakePersonDetector([PERSON]),
        lambda frame, found: results.append((frame.timestamp, found)),
    )
    worker.set_reader(FrameReader(lambda: FakeVideoInput(frames(1))))
    wait_for(lambda: bool(results))
    assert results == [(0.0, [PERSON])]
    assert worker.state is WorkerState.RUNNING
    worker.close()


def test_model_is_not_loaded_before_the_first_picture() -> None:
    loaded = threading.Event()

    def load() -> PersonDetector:
        loaded.set()
        return FakePersonDetector([])

    worker = DetectionWorker(load, lambda frame, found: None)
    assert not loaded.wait(0.15)
    worker.set_reader(FrameReader(lambda: FakeVideoInput(frames(1))))
    assert loaded.wait(3)
    worker.close()


def test_detection_is_prepared_before_the_first_picture() -> None:
    prepared, go_on = threading.Event(), threading.Event()
    steps: list[str] = []

    def prepare() -> None:
        steps.append("prepare")
        prepared.set()
        go_on.wait(3)

    def load() -> PersonDetector:
        steps.append("load")
        return FakePersonDetector([])

    worker = DetectionWorker(load, lambda frame, found: None, prepare=prepare)
    assert prepared.wait(3)
    assert worker.state is WorkerState.LOADING
    go_on.set()
    wait_for(lambda: worker.state is WorkerState.WAITING)
    assert steps == ["prepare"]
    worker.set_reader(FrameReader(lambda: FakeVideoInput(frames(1))))
    wait_for(lambda: worker.state is WorkerState.RUNNING)
    assert steps == ["prepare", "load"]
    worker.close()


def test_failing_preparation_does_not_stop_the_detection() -> None:
    def prepare() -> None:
        raise ImportError("blocked")

    worker = DetectionWorker(
        lambda: FakePersonDetector([]), lambda frame, found: None, prepare=prepare
    )
    worker.set_reader(FrameReader(lambda: FakeVideoInput(frames(1))))
    wait_for(lambda: worker.state is WorkerState.RUNNING)
    worker.close()


def test_missing_model_is_reported() -> None:
    def load() -> PersonDetector:
        raise DetectorError("no model")

    worker = DetectionWorker(load, lambda frame, found: None)
    worker.set_reader(FrameReader(lambda: FakeVideoInput(frames(1))))
    wait_for(lambda: worker.state is WorkerState.FAILED)
    assert worker.problem == "no model"
    worker.close()


def test_failing_detection_is_reported_and_recovers() -> None:
    fail = True

    class Unsteady(PersonDetector):
        def detect(self, frame: Frame) -> list[Detection]:
            if fail:
                raise RuntimeError("out of memory")
            return [PERSON]

    results: list[list[Detection]] = []
    worker = DetectionWorker(Unsteady, lambda frame, found: results.append(found))
    worker.set_reader(FrameReader(lambda: FakeVideoInput(frames(1))))
    wait_for(lambda: worker.state is WorkerState.FAILED)
    assert "out of memory" in worker.problem
    fail = False
    worker.set_reader(FrameReader(lambda: FakeVideoInput(frames(1))))
    wait_for(lambda: worker.state is WorkerState.RUNNING)
    assert results == [[PERSON]]
    worker.close()


def test_new_detector_replaces_the_old_one() -> None:
    results: list[list[Detection]] = []
    worker = DetectionWorker(
        lambda: FakePersonDetector([]), lambda frame, found: results.append(found)
    )
    worker.set_reader(FrameReader(lambda: FakeVideoInput(frames(1))))
    wait_for(lambda: results == [[]])
    worker.set_detector(lambda: FakePersonDetector([PERSON]))
    worker.set_reader(FrameReader(lambda: FakeVideoInput(frames(1))))
    wait_for(lambda: results == [[], [PERSON]])
    worker.close()


def test_result_of_an_old_camera_is_dropped() -> None:
    started, go_on = threading.Event(), threading.Event()

    class Slow(PersonDetector):
        def detect(self, frame: Frame) -> list[Detection]:
            started.set()
            go_on.wait(3)
            return [PERSON]

    results: list[list[Detection]] = []
    worker = DetectionWorker(Slow, lambda frame, found: results.append(found))
    worker.set_reader(FrameReader(lambda: FakeVideoInput(frames(1))))
    assert started.wait(3)
    worker.set_reader(None)
    go_on.set()
    worker.close()
    assert results == []


def test_rate_counts_the_finished_detections() -> None:
    class Paced(PersonDetector):
        def detect(self, frame: Frame) -> list[Detection]:
            time.sleep(0.05)
            return []

    class Endless(FakeVideoInput):
        def read(self) -> Frame:
            time.sleep(0.005)
            return Frame(np.zeros((4, 6, 3), dtype=np.uint8), time.perf_counter())

    worker = DetectionWorker(Paced, lambda frame, found: None)
    assert worker.rate == 0
    reader = FrameReader(lambda: Endless([]))
    worker.set_reader(reader)
    time.sleep(1.2)
    assert 8 <= worker.rate <= 20
    reader.close()
    wait_for(lambda: worker.rate == 0)
    worker.close()


def test_detector_looks_closer_where_a_person_is_missing() -> None:
    place = Detection(0.5, 0.1, 0.7, 0.9, 0.9)
    found_there = Detection(0.52, 0.1, 0.72, 0.9, 0.6)

    class Closer(FakePersonDetector):
        def look_closer(self, frame: Frame, place: Detection) -> Detection:
            self.place = place
            return found_there

    detector = Closer([PERSON])
    asked: list[tuple[list[Detection], float]] = []

    def missing(found: list[Detection], now: float) -> list[Detection]:
        asked.append((found, now))
        return [place]

    results: list[list[Detection]] = []
    worker = DetectionWorker(lambda: detector, lambda frame, found: results.append(found), missing)
    worker.set_reader(FrameReader(lambda: FakeVideoInput(frames(1))))
    wait_for(lambda: bool(results))
    worker.close()
    assert asked == [([PERSON], 0.0)]
    assert detector.place == place
    assert results == [[PERSON, found_there]]
