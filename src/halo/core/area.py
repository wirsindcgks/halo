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


def closest_edge(area: Area, x: float, y: float) -> tuple[int, float]:
    """The index of the corner where the closest edge starts, and the distance to that edge. Works
    in any unit, such as pixels."""
    distances = [_distance_to_edge((x, y), start, end) for start, end in _edges(area)]
    distance = min(distances)
    return distances.index(distance), distance


def nearest_inside(area: Area, x: float, y: float) -> tuple[float, float]:
    """The position itself or, when it is outside, the nearest one on the edge."""
    if contains(area, x, y):
        return x, y
    places = [_nearest_on_edge((x, y), start, end) for start, end in _edges(area)]
    return min(places, key=lambda place: math.dist((x, y), place))


def crosses_itself(area: Area) -> bool:
    edges = _edges(area)
    return any(
        _cross(*edges[i], *edges[j])
        for i in range(len(edges))
        for j in range(i + 2, len(edges))
        if (i, j) != (0, len(edges) - 1)  # These two are neighbours as well.
    )


def _edges(area: Area) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    return list(zip(area, (*area[1:], *area[:1]), strict=True))


def _cross(
    a: tuple[float, float], b: tuple[float, float], c: tuple[float, float], d: tuple[float, float]
) -> bool:
    """Whether the lines a-b and c-d have a point in common that is not an end of one."""

    def side(p: tuple[float, float], q: tuple[float, float], r: tuple[float, float]) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def _distance_to_edge(
    point: tuple[float, float], start: tuple[float, float], end: tuple[float, float]
) -> float:
    return math.dist(point, _nearest_on_edge(point, start, end))


def _nearest_on_edge(
    point: tuple[float, float], start: tuple[float, float], end: tuple[float, float]
) -> tuple[float, float]:
    edge = (end[0] - start[0], end[1] - start[1])
    length = edge[0] ** 2 + edge[1] ** 2
    along = 0.0
    if length > 0:
        along = ((point[0] - start[0]) * edge[0] + (point[1] - start[1]) * edge[1]) / length
        along = min(max(along, 0.0), 1.0)
    return start[0] + along * edge[0], start[1] + along * edge[1]
