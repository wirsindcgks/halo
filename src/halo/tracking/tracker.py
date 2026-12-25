"""Keeps the identity of persons across frames by the position of their boxes.

Follows the idea of ByteTrack: sure detections are assigned first, then the unsure ones continue the
tracks that are left. A person who is half hidden is therefore not lost.
"""

import itertools

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import linear_sum_assignment

from halo.core.interfaces import Detection, Person

SURE = 0.4
"""Only a detection with this confidence can start a track."""
MIN_OVERLAP = 0.2
"""Share of the common area that a track and a sure detection need."""
MIN_OVERLAP_UNSURE = 0.5
POSITION_GAIN = 0.7
SPEED_GAIN = 0.3
"""How much one detection changes the estimated position and speed."""
_numbers = itertools.count(1)
"""Shared by all trackers, so that a number never means another person after a camera change."""


class _Track:
    def __init__(self, number: int, box: Detection, now: float) -> None:
        self.number = number
        self.box = box
        self.seen = now
        self._centre = _centre(box)
        self._speed = np.zeros(2)

    def expected(self, now: float) -> NDArray[np.float64]:
        """Where the box should be now: left, top, right, bottom."""
        centre = self._centre + self._speed * (now - self.seen)
        half = np.array([self.box.right - self.box.left, self.box.bottom - self.box.top]) / 2
        return np.concatenate([centre - half, centre + half])

    def update(self, box: Detection, now: float) -> None:
        elapsed = now - self.seen
        if elapsed > 0:
            expected = self._centre + self._speed * elapsed
            error = _centre(box) - expected
            self._centre = expected + POSITION_GAIN * error
            self._speed = self._speed + SPEED_GAIN * error / elapsed
        self.box = box
        self.seen = now


class Tracker:
    def __init__(self) -> None:
        self.keep_lost = 2.0
        """How long a lost person is remembered, in seconds."""
        self._tracks: list[_Track] = []

    def update(self, detections: list[Detection], now: float) -> list[Person]:
        """Return the persons in this frame. `now` is the time stamp of the frame."""
        self._tracks = [track for track in self._tracks if now - track.seen <= self.keep_lost]
        sure = [d for d in detections if d.confidence >= SURE]
        unsure = [d for d in detections if d.confidence < SURE]
        rest = self._assign(self._tracks, sure, now, MIN_OVERLAP)
        open_tracks = [track for track in self._tracks if track.seen != now]
        self._assign(open_tracks, unsure, now, MIN_OVERLAP_UNSURE)
        self._tracks += [_Track(next(_numbers), box, now) for box in rest]
        return [Person(track.number, track.box) for track in self._tracks if track.seen == now]

    def _assign(
        self, tracks: list[_Track], boxes: list[Detection], now: float, min_overlap: float
    ) -> list[Detection]:
        """Continue the tracks with the boxes that fit best. Return the boxes that are left."""
        if not tracks or not boxes:
            return boxes
        overlaps = _overlaps(
            np.array([track.expected(now) for track in tracks]),
            np.array([(b.left, b.top, b.right, b.bottom) for b in boxes]),
        )
        used: set[int] = set()
        rows, columns = linear_sum_assignment(overlaps, maximize=True)
        for row, column in zip(rows.tolist(), columns.tolist(), strict=True):
            if overlaps[row, column] >= min_overlap:
                tracks[row].update(boxes[column], now)
                used.add(column)
        return [box for i, box in enumerate(boxes) if i not in used]


def _centre(box: Detection) -> NDArray[np.float64]:
    return np.array([(box.left + box.right) / 2, (box.top + box.bottom) / 2])


def _overlaps(a: NDArray[np.float64], b: NDArray[np.float64]) -> NDArray[np.float64]:
    """Common area divided by the united area, for each pair of boxes."""
    top_left = np.maximum(a[:, None, :2], b[None, :, :2])
    bottom_right = np.minimum(a[:, None, 2:], b[None, :, 2:])
    common = np.clip(bottom_right - top_left, 0, None).prod(axis=2)
    area_a = (a[:, 2:] - a[:, :2]).prod(axis=1)
    area_b = (b[:, 2:] - b[:, :2]).prod(axis=1)
    return common / np.maximum(area_a[:, None] + area_b[None, :] - common, 1e-12)
