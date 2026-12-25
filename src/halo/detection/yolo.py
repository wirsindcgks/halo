"""Person detection with Ultralytics YOLO.

Ultralytics is under AGPL-3.0. No other module of Halo may depend on it.
"""

import os
import tempfile
from pathlib import Path
from typing import Any
from urllib.request import urlopen

import numpy as np
from numpy.typing import NDArray

from halo.core.interfaces import Detection, DetectorError, Frame, PersonDetector
from halo.core.settings import AdvancedSettings, ModelSize

MODEL_URL = "https://github.com/ultralytics/assets/releases/download/v8.4.0/"
DOWNLOAD_TIMEOUT = 20
MIN_CONFIDENCE = 0.1
"""Low, because the tracker also uses unsure detections to keep a person."""
PERSON_CLASS = 0

# Read when Ultralytics is imported: no usage statistics, no installing of packages, no access to
# the network, and no settings file in the folders of the user. Set here and not when the model is
# loaded, because changing the environment while other threads run is not safe.
os.environ["YOLO_OFFLINE"] = "true"
os.environ["YOLO_AUTOINSTALL"] = "false"
os.environ["YOLO_VERBOSE"] = "false"
os.environ["YOLO_CONFIG_DIR"] = str(Path(tempfile.gettempdir()) / "halo")


class YoloDetector(PersonDetector):
    """Creating it loads the model, which takes several seconds, and downloads it on first use.
    Raises `DetectorError` when that fails."""

    def __init__(self, settings: AdvancedSettings, directory: Path) -> None:
        """`directory` holds the models."""
        path = find_model(settings.model, directory)
        self._resolution = settings.resolution
        try:
            self._model = import_ultralytics().YOLO(str(path))
            # The first detection is slow, because it still prepares the model.
            self._predict(np.zeros((64, 64, 3), dtype=np.uint8))
        except Exception as error:  # Ultralytics and PyTorch raise errors of many kinds.
            raise DetectorError(f"{path}: {error}") from error

    def detect(self, frame: Frame) -> list[Detection]:
        boxes = self._predict(frame.image).boxes
        return to_detections(boxes.xyxyn.cpu().numpy(), boxes.conf.cpu().numpy())

    def _predict(self, image: NDArray[np.uint8]) -> Any:
        [result] = self._model.predict(
            image,
            classes=[PERSON_CLASS],
            conf=MIN_CONFIDENCE,
            imgsz=self._resolution,
            verbose=False,
        )
        return result


def import_ultralytics() -> Any:
    """Import it only when it is needed: this takes seconds."""
    import ultralytics
    from ultralytics.utils.events import events

    events.enabled = False
    return ultralytics


def find_model(size: ModelSize, directory: Path) -> Path:
    """Return the file of the model and download it if it is missing."""
    path = directory / f"yolo26{size.value[0]}.pt"
    if path.exists():
        return path
    temporary = path.with_suffix(".part")
    try:
        directory.mkdir(parents=True, exist_ok=True)
        with urlopen(MODEL_URL + path.name, timeout=DOWNLOAD_TIMEOUT) as response:
            with temporary.open("wb") as file:
                while block := response.read(1 << 20):
                    file.write(block)
        temporary.replace(path)
    except OSError as error:
        temporary.unlink(missing_ok=True)
        raise DetectorError(f"{path.name} could not be downloaded: {error}") from error
    return path


def to_detections(boxes: NDArray[np.float32], confidences: NDArray[np.float32]) -> list[Detection]:
    """`boxes` has one row with left, top, right and bottom for each person."""
    rows: list[list[float]] = np.clip(boxes, 0.0, 1.0).tolist()
    return [
        Detection(left, top, right, bottom, confidence)
        for (left, top, right, bottom), confidence in zip(rows, confidences.tolist(), strict=True)
    ]
