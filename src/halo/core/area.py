"""The allowed area of a moving head: a polygon in relative positions of the picture."""

import math

type Area = tuple[tuple[float, float], ...]
"""The corners in order. With fewer than 3 corners, the whole picture is allowed."""

MIN_CORNERS = 3


def contains(area: Area, x: float, y: float) -> bool:
    if len(area) < MIN_CORNERS:
        return True
    inside = False
    for (x1, y1), (x2, y2) in zip(area, (*area[1:], area[0]), strict=True):
        # Count the edges that a line from the point to the right crosses.
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) / (y2 - y1) * (x2 - x1):
            inside = not inside
    return inside


def add_corner(area: Area, x: float, y: float) -> Area:
    """Insert the corner into the closest edge, so that it bends towards the new corner."""
    if len(area) < MIN_CORNERS:
        return (*area, (x, y))
    distances = [
        _distance_to_edge((x, y), start, end)
        for start, end in zip(area, (*area[1:], area[0]), strict=True)
    ]
    index = distances.index(min(distances)) + 1
    return (*area[:index], (x, y), *area[index:])


def _distance_to_edge(
    point: tuple[float, float], start: tuple[float, float], end: tuple[float, float]
) -> float:
    edge = (end[0] - start[0], end[1] - start[1])
    length = edge[0] ** 2 + edge[1] ** 2
    along = 0.0
    if length > 0:
        along = ((point[0] - start[0]) * edge[0] + (point[1] - start[1]) * edge[1]) / length
        along = min(max(along, 0.0), 1.0)
    return math.dist(point, (start[0] + along * edge[0], start[1] + along * edge[1]))
