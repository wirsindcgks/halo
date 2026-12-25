"""The shapes to draw: people, and boxes for everything else.

A vertex has 8 numbers: position, normal and, as the last two, the place in the texture.
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from halo.tools.stage.geometry import (
    STAGE_DEPTH,
    STAGE_HEIGHT,
    STAGE_WIDTH,
    TRUSS_DISTANCE,
    TRUSS_HEIGHT,
)

type Floats = NDArray[np.float32]
type Triple = tuple[float, float, float]

FIGURES = ("f001", "m002", "m004")
STANDING = 16
"""Number of the pose for standing. The ones before are one double step."""


@dataclass(frozen=True, eq=False)
class Figure:
    poses: list[Floats]
    """The vertices for each pose. The figure stands at 0, 0 and looks along y."""
    triangles: NDArray[np.uint32]
    stride: float
    """Length of the double step in meters."""
    texture: Path


def load_figure(name: str) -> Figure:
    directory = Path(__file__).parent / "figures"
    with np.load(directory / f"{name}.npz") as data:
        triangles = data["triangles"].astype(np.uint32)
        places = data["uv"].astype(np.float32)
        poses = [
            _with_normals(pose.astype(np.float32) / 1000, triangles, places)
            for pose in data["poses"]
        ]
        return Figure(poses, triangles, float(data["stride"]), directory / f"{name}.jpg")


def _with_normals(points: Floats, triangles: NDArray[np.uint32], places: Floats) -> Floats:
    a, b, c = (points[triangles[:, i]] for i in range(3))
    faces = np.cross(b - a, c - a)
    # Corners at the same point have the same normal, also where the texture has a seam.
    _, same = np.unique(points, axis=0, return_inverse=True)
    same = same.reshape(-1)
    sums = np.zeros((len(points), 3), np.float32)
    for i in range(3):
        np.add.at(sums, same[triangles[:, i]], faces)
    normals = sums[same]
    lengths = np.linalg.norm(normals, axis=1, keepdims=True)
    # Where the faces of thin parts cancel each other out, any direction will do.
    normals = np.where(lengths > 1e-9, normals / np.maximum(lengths, 1e-9), (0, 0, 1))
    return np.hstack([points, normals, places]).astype(np.float32)


def box(low: Triple, high: Triple) -> Floats:
    """36 vertices of a box between two corners."""
    rows: list[list[float]] = []
    for axis in range(3):
        for side in (0, 1):
            normal = [0.0, 0.0, 0.0]
            normal[axis] = side * 2.0 - 1
            u, v = (axis + 1) % 3, (axis + 2) % 3
            for i, j in ((0, 0), (1, 0), (1, 1), (0, 0), (1, 1), (0, 1)):
                place = [0.0, 0.0, 0.0]
                place[axis] = (low, high)[side][axis]
                place[u] = (low, high)[i][u]
                place[v] = (low, high)[j][v]
                rows.append([*place, *normal, 0.0, 0.0])
    return np.array(rows, np.float32)


def _truss() -> Floats:
    """Four pipes and the struts between them. The moving heads hang below."""
    y, low, high, half = -TRUSS_DISTANCE, TRUSS_HEIGHT + 0.35, TRUSS_HEIGHT + 0.64, 7.0
    parts = [
        box((-half, y + dy - 0.025, z - 0.025), (half, y + dy + 0.025, z + 0.025))
        for dy in (-0.145, 0.145)
        for z in (low, high)
    ]
    for x in np.arange(-half, half + 0.01, 0.5).tolist():
        for dy in (-0.145, 0.145):
            parts.append(box((x - 0.012, y + dy - 0.012, low), (x + 0.012, y + dy + 0.012, high)))
        for z in (low, high):
            parts.append(box((x - 0.012, y - 0.145, z - 0.012), (x + 0.012, y + 0.145, z + 0.012)))
    return np.vstack(parts)


def _boards() -> Floats:
    """The floor of the stage: 12 x 5 platforms of 1 m with a small gap."""
    half = STAGE_WIDTH / 2
    return np.vstack(
        [
            box((x + 0.004, y + 0.004, STAGE_HEIGHT - 0.05), (x + 0.996, y + 0.996, STAGE_HEIGHT))
            for x in np.arange(-half, half).tolist()
            for y in np.arange(STAGE_DEPTH).tolist()
        ]
    )


@dataclass(frozen=True, eq=False)
class Part:
    vertices: Floats
    colour: Triple


def hall() -> list[Part]:
    """Everything that never moves."""
    half, top = STAGE_WIDTH / 2, STAGE_HEIGHT
    back = STAGE_DEPTH + 0.3
    curtain = box((-half - 1, back, 0), (half + 1, back + 0.1, 6.5))
    return [
        Part(box((-14, -16, -0.1), (14, 10, 0)), (0.11, 0.11, 0.12)),
        Part(_boards(), (0.20, 0.17, 0.15)),
        Part(box((-half, 0, 0), (half, STAGE_DEPTH, top - 0.05)), (0.03, 0.03, 0.03)),
        Part(curtain, (0.06, 0.06, 0.06)),
        Part(_truss(), (0.45, 0.46, 0.48)),
        # A lectern, so that not every person on the picture is free-standing.
        Part(box((4.7, 1.2, top), (5.3, 1.6, top + 1.1)), (0.30, 0.19, 0.10)),
    ]


# The moving head in its own coordinates: the middle of the axes is 0, the light shines along -z.
# Size as in the data sheet: 0.31 x 0.39 x 0.21 m.
HEAD_BASE = box((-0.13, -0.1, 0.2), (0.13, 0.1, 0.32))
HEAD_YOKE = np.vstack(
    [
        box((-0.155, -0.05, 0.16), (0.155, 0.05, 0.2)),
        box((-0.155, -0.05, -0.05), (-0.125, 0.05, 0.16)),
        box((0.125, -0.05, -0.05), (0.155, 0.05, 0.16)),
    ]
)
HEAD_LAMP = box((-0.12, -0.1, -0.1), (0.12, 0.1, 0.1))
HEAD_LENS = box((-0.095, -0.08, -0.105), (0.095, 0.08, -0.1))
CAMERA_BODY = box((-0.05, -0.05, -0.06), (0.05, 0.05, 0.12))
