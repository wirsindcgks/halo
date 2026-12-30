"""Keeps the identity of persons across frames by the position of their boxes.

Follows the idea of ByteTrack: sure detections are assigned first, then the unsure ones continue the
tracks that are left. A person who is half hidden is therefore not lost.
"""

import itertools
import math

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import linear_sum_assignment

from halo.core.interfaces import Detection, Person

SURE = 0.4
"""Only a detection with this confidence can start a track."""
MIN_OVERLAP = 0.2
"""Share of the common area that a track and a sure detection need."""
MIN_OVERLAP_UNSURE = 0.5
MARGIN = 1.0
MIN_OVERLAP_MARGIN = 0.1
"""For somebody who starts to run: a sure detection can also continue a track that is left when
both boxes overlap after they were extended to each side by this share of their width."""
SAME_PERSON = 0.7
"""Share of a box inside the one of a known person from which on it is no other person. The model
sometimes returns two boxes for one person."""
SAME_BOX = 0.7
"""Common area from which on two detections are the same one, for example after a closer look."""
COAST_TIME = 0.5
"""A person who is not seen is expected to come to rest with this time constant, in seconds."""
ESTABLISHED = 5
"""After so many detections, a person is worth a closer look. Things on the stage are sometimes
taken for a person, but rarely that often."""
MAX_MISSING = 2
"""For so many persons the detection may look closer, because each time takes a while."""
POSITION_GAIN = 0.7
SPEED_GAIN = 0.3
"""How much one detection changes the estimated position and speed."""
HEIGHT_SHRINK_TIME = 2.0
"""Time constant for a box that becomes shorter: mostly, only the legs were not detected."""
HEIGHT_GROW_AFTER = 0.2
"""So long a box has to stay taller until the height follows, in seconds: it can be a shadow."""
HEIGHT_GROW_TIME = 0.3
"""Time constant for it afterwards."""
USUAL_HEIGHT_TIME = 4.0
"""Time constant for the usual height of a person, who can walk to the front or stand up."""
PLAUSIBLE = (0.02, 0.05)
"""Between these differences to the expected lower edge, in heights, the detected one loses its
influence. Below, the trembling of both edges partly cancels out. Keep it small: with these values,
the lower edge can move the target at once by 1 % of the height at most, however far it jumps."""
MAX_HEIGHT = 1.1
"""How tall a person can become at once, in shares of the usual height."""
_numbers = itertools.count(1)
"""Shared by all trackers, so that a number never means another person after a camera change."""


class _Height:
    """The height of a person, which stays calm when the lower edge of the box jumps."""

    def __init__(self, height: float, now: float) -> None:
        self.value = height
        self._usual = height
        self._time = now
        self._taller_since: float | None = None

    def update(self, height: float, now: float) -> None:
        elapsed, self._time = now - self._time, now
        self._usual += _share(elapsed, USUAL_HEIGHT_TIME) * (height - self._usual)
        if height <= self.value:
            self._taller_since = None
            self.value += _share(elapsed, HEIGHT_SHRINK_TIME) * (height - self.value)
            return
        if self._taller_since is None:
            self._taller_since = now
        if now - self._taller_since >= HEIGHT_GROW_AFTER:
            wanted = max(min(height, MAX_HEIGHT * self._usual), self.value)
            self.value += _share(elapsed, HEIGHT_GROW_TIME) * (wanted - self.value)


class _Track:
    def __init__(self, number: int, box: Detection, now: float) -> None:
        self.number = number
        self.box = box
        self.edges = (box.top, box.bottom)
        """Of the person, see `Person.edges`."""
        self.seen = now
        self.count = 1
        """Number of detections."""
        self.height = _Height(box.bottom - box.top, now)
        self._centre = _centre(box)
        self._speed = np.zeros(2)

    def expected(self, now: float) -> NDArray[np.float64]:
        """Where the box should be now: left, top, right, bottom."""
        centre = self._centre + self._speed * _coasted(now - self.seen)
        half = np.array([self.box.right - self.box.left, self.box.bottom - self.box.top]) / 2
        return np.concatenate([centre - half, centre + half])

    def update(self, box: Detection, now: float) -> None:
        elapsed = now - self.seen
        if elapsed > 0:
            expected = self._centre + self._speed * _coasted(elapsed)
            error = _centre(box) - expected
            self._centre = expected + POSITION_GAIN * error
            self._speed = self._speed + SPEED_GAIN * error / elapsed
        self.height.update(box.bottom - box.top, now)
        height = self.height.value
        off = box.bottom - (box.top + height)
        low, high = PLAUSIBLE
        trust = min(max((high - abs(off) / max(height, 1e-9)) / (high - low), 0.0), 1.0)
        top = box.top + trust * off / 2
        self.edges = (top, top + height)
        self.box = box
        self.seen = now
        self.count += 1


class Tracker:
    def __init__(self) -> None:
        self.keep_lost = 2.0
        """How long a lost person is remembered, in seconds."""
        self._tracks: list[_Track] = []

    def update(self, detections: list[Detection], now: float) -> list[Person]:
        """Return the persons in this frame. `now` is the time stamp of the frame."""
        self._tracks = [track for track in self._tracks if now - track.seen <= self.keep_lost]
        detections = _distinct(detections)
        sure = [d for d in detections if d.confidence >= SURE]
        unsure = [d for d in detections if d.confidence < SURE]
        rest = self._assign(self._tracks, sure, now, MIN_OVERLAP)
        self._assign(self._open(now), unsure, now, MIN_OVERLAP_UNSURE)
        rest = self._assign(self._open(now), rest, now, MIN_OVERLAP_MARGIN, MARGIN)
        for box in sorted(rest, key=lambda box: box.confidence, reverse=True):
            seen = [track.box for track in self._tracks if track.seen == now]
            if not any(_share_inside(box, other) >= SAME_PERSON for other in seen):
                self._tracks.append(_Track(next(_numbers), box, now))
        return [
            Person(track.number, track.box, track.edges)
            for track in self._tracks
            if track.seen == now
        ]

    def missing(self, detections: list[Detection], now: float) -> list[Detection]:
        """Return where the persons should be for whom there is no sure detection, those seen last
        first. Changes nothing."""
        tracks = [
            track
            for track in self._tracks
            if now - track.seen <= self.keep_lost and track.count >= ESTABLISHED
        ]
        sure = [d for d in detections if d.confidence >= SURE]
        if not tracks:
            return []
        expected = np.array([track.expected(now) for track in tracks])
        found = np.zeros(len(tracks), dtype=bool)
        if sure:
            overlaps = _overlaps(expected, _corners(sure))
            rows, columns = linear_sum_assignment(overlaps, maximize=True)
            found[rows] = overlaps[rows, columns] >= MIN_OVERLAP
        lost = [i for i in range(len(tracks)) if not found[i]]
        lost.sort(key=lambda i: tracks[i].seen, reverse=True)
        places: list[list[float]] = np.clip(expected[lost[:MAX_MISSING]], 0.0, 1.0).tolist()
        return [
            Detection(left, top, right, bottom, 0.0)
            for left, top, right, bottom in places
            if right > left and bottom > top  # else outside the picture
        ]

    def _open(self, now: float) -> list[_Track]:
        return [track for track in self._tracks if track.seen != now]

    def _assign(
        self,
        tracks: list[_Track],
        boxes: list[Detection],
        now: float,
        min_overlap: float,
        margin: float = 0.0,
    ) -> list[Detection]:
        """Continue the tracks with the boxes that fit best. Return the boxes that are left."""
        if not tracks or not boxes:
            return boxes
        overlaps = _overlaps(
            _extend(np.array([track.expected(now) for track in tracks]), margin),
            _extend(_corners(boxes), margin),
        )
        used: set[int] = set()
        rows, columns = linear_sum_assignment(overlaps, maximize=True)
        for row, column in zip(rows.tolist(), columns.tolist(), strict=True):
            if overlaps[row, column] >= min_overlap:
                tracks[row].update(boxes[column], now)
                used.add(column)
        return [box for i, box in enumerate(boxes) if i not in used]


def _distinct(boxes: list[Detection]) -> list[Detection]:
    """Keep only the surest one of boxes that are nearly the same."""
    kept: list[Detection] = []
    for box in sorted(boxes, key=lambda box: box.confidence, reverse=True):
        if not kept or _overlaps(_corners([box]), _corners(kept)).max() < SAME_BOX:
            kept.append(box)
    return kept


def _share(elapsed: float, time_constant: float) -> float:
    """How much of a difference is gone after this time."""
    return 1 - math.exp(-max(elapsed, 0.0) / time_constant)


def _coasted(elapsed: float) -> float:
    return COAST_TIME * (1 - math.exp(-elapsed / COAST_TIME))


def _corners(boxes: list[Detection]) -> NDArray[np.float64]:
    return np.array([(b.left, b.top, b.right, b.bottom) for b in boxes])


def _extend(corners: NDArray[np.float64], margin: float) -> NDArray[np.float64]:
    """Make the boxes wider by this share of their width on each side."""
    extra = margin * (corners[:, 2] - corners[:, 0])
    return corners + np.stack([-extra, 0 * extra, extra, 0 * extra], axis=1)


def _share_inside(box: Detection, other: Detection) -> float:
    """How much of the smaller box is inside the other one."""
    width = min(box.right, other.right) - max(box.left, other.left)
    height = min(box.bottom, other.bottom) - max(box.top, other.top)
    smaller = min((b.right - b.left) * (b.bottom - b.top) for b in (box, other))
    return max(width, 0.0) * max(height, 0.0) / max(smaller, 1e-12)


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
