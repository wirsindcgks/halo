"""The configuration for Halo that fits the simulated stage."""

import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import yaml

from halo.config.model import Config
from halo.config.schema import to_data
from halo.core.devices import CalibrationPoint, MovingHead
from halo.core.settings import AdvancedSettings, SourceKind, VideoSource
from halo.tools.stage.geometry import STAGE_DEPTH, STAGE_WIDTH, Camera, Vector, aim, on_stage
from halo.tools.stage.simulation import ZOOM_RANGE, Simulation

LIGHT_WIDTH = 1.9
"""Diameter of the light on a person, in meters."""
_COLUMNS = 7
_ROWS = 3
"""With 5 x 3 points the light misses by up to 0.4 m between them, because the pan of a head turns
quickly for places close to it."""
_COMMENT = """\
# Configuration of Halo for the simulated stage, see docs/simulation.md. The calibration points are
# calculated by `python -m halo.tools.stage --write-config`. Halo writes every change into the
# opened file, so work on a copy.
"""


def halo_configuration(camera: Camera, rtsp_port: int) -> Config:
    return Config(
        video=VideoSource(SourceKind.RTSP, f"rtsp://127.0.0.1:{rtsp_port}/stage"),
        heads=tuple(_calibrated(head.device, head.position, camera) for head in Simulation().heads),
        # From above, the detection finds clearly more persons with a higher resolution.
        advanced=AdvancedSettings(resolution=1280),
    )


def write_configuration(config: Config, path: Path) -> None:
    text = yaml.safe_dump(to_data(config), allow_unicode=True, sort_keys=False)
    path.write_text(_COMMENT + text, encoding="utf-8")


def _calibrated(device: MovingHead, position: Vector, camera: Camera) -> MovingHead:
    half = STAGE_WIDTH / 2
    points: list[CalibrationPoint] = []
    for y in np.linspace(0, STAGE_DEPTH, _ROWS).tolist():
        for x in np.linspace(-half, half, _COLUMNS).tolist():
            target = on_stage(x, y)
            pan, tilt = aim(position, target)
            distance = float(np.linalg.norm(target - position))
            zoom = math.degrees(2 * math.atan(LIGHT_WIDTH / 2 / distance))
            zoom = min(max(zoom, ZOOM_RANGE[0]), ZOOM_RANGE[1])
            values = (*camera.project(target)[0].tolist(), pan, tilt, zoom)
            points.append(CalibrationPoint(*(round(value, 4) for value in values)))
    corners = [(-half, STAGE_DEPTH), (half, STAGE_DEPTH), (half, 0.0), (-half, 0.0)]
    places = [camera.project(on_stage(x, y))[0].tolist() for x, y in corners]
    area = tuple((round(x, 4), round(y, 4)) for x, y in places)
    return replace(device, points=tuple(points), area=area)
