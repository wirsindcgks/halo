"""Person detection with Ultralytics YOLO.

Ultralytics is under AGPL-3.0. No other module of Halo may depend on it.
"""

import math
import os
import shutil
import sys
import tempfile
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path
from typing import Any
from urllib.request import urlopen

import numpy as np
from numpy.typing import NDArray

from halo.core.interfaces import Detection, DetectorError, Frame, PersonDetector
from halo.core.settings import Acceleration, AdvancedSettings, ModelSize

MODEL_URL = "https://github.com/ultralytics/assets/releases/download/v8.4.0/"
DOWNLOAD_TIMEOUT = 20
MIN_CONFIDENCE = 0.1
"""Low, because the tracker also uses unsure detections to keep a person."""
PERSON_CLASS = 0
CLOSE_HEIGHT = 2.3
"""Height of the part that is searched again, in heights of the person."""
CLOSE_RESOLUTION = 640
CLOSE_DISTANCE = 2.0
"""How far from the expected place the person can be, in sizes of the person."""
CLOSE_MIN_HEIGHT = 160
"""In pixels. A smaller part would be enlarged too much."""
EDGE = 0.01
"""A box this close to the edge of the part is cut off, in sizes of the part."""
WARM_UP_PICTURE = np.zeros((36, 64, 3), dtype=np.uint8)
"""16:9, as most cameras have it."""
AMD = 0x1002
"""PCI number of the maker."""
DIRECTML_PROVIDER = "DmlExecutionProvider"
NAMES = {
    Acceleration.CPU: "CPU",
    Acceleration.CUDA: "CUDA",
    Acceleration.MPS: "MPS",
    Acceleration.DIRECTML: "DirectML",
    Acceleration.OPENVINO: "OpenVINO",
}

# Read when Ultralytics is imported: no usage statistics, no installing of packages, no access to
# the network, and no settings file in the folders of the user. Set here and not when the model is
# loaded, because changing the environment while other threads run is not safe.
os.environ["YOLO_OFFLINE"] = "true"
os.environ["YOLO_AUTOINSTALL"] = "false"
os.environ["YOLO_VERBOSE"] = "false"
os.environ["OPENVINO_TELEMETRY_OPTOUT"] = "1"
os.environ["YOLO_CONFIG_DIR"] = str(Path(tempfile.gettempdir()) / "halo")


class YoloDetector(PersonDetector):
    """Creating it loads the model, which takes several seconds, and downloads it on first use.
    Raises `DetectorError` when that fails.

    When the wanted hardware does not work, also later, the detection goes on with the CPU."""

    def __init__(self, settings: AdvancedSettings, directory: Path) -> None:
        """`directory` holds the models."""
        self._path = find_model(settings.model, directory)
        self._resolution = settings.resolution
        wanted = settings.acceleration
        self._acceleration = find_acceleration() if wanted is Acceleration.AUTO else wanted
        try:
            self._load()
        except Exception as error:  # Ultralytics and PyTorch raise errors of many kinds.
            self._fall_back(error)

    def detect(self, frame: Frame) -> list[Detection]:
        try:
            if self._acceleration is Acceleration.DIRECTML and self._shape != shape(frame.image):
                self._load(np.zeros_like(frame.image))
        except Exception as error:
            self._fall_back(error)
        return self._find(frame.image, self._resolution)

    def look_closer(self, frame: Frame, place: Detection) -> Detection | None:
        height, width = frame.image.shape[:2]
        ratio, resolution = 1.0, min(self._resolution, CLOSE_RESOLUTION)
        if self._acceleration is Acceleration.DIRECTML:  # Fast only with the prepared size.
            ratio, resolution = self._shape, self._resolution
        part_height = max(CLOSE_HEIGHT * (place.bottom - place.top) * height, CLOSE_MIN_HEIGHT)
        part_height = min(part_height, height, width / ratio)
        rows, columns = round(part_height), round(part_height * ratio)
        top = _start((place.top + place.bottom) / 2 * height, rows, height)
        left = _start((place.left + place.right) / 2 * width, columns, width)
        found = self._find(frame.image[top : top + rows, left : left + columns], resolution)
        persons = [
            Detection(
                (left + box.left * columns) / width,
                (top + box.top * rows) / height,
                (left + box.right * columns) / width,
                (top + box.bottom * rows) / height,
                box.confidence,
            )
            for box in found
            # Of a person at the edge, only a part is visible here.
            if (box.left > EDGE or left == 0)
            and (box.top > EDGE or top == 0)
            and (box.right < 1 - EDGE or left + columns == width)
            and (box.bottom < 1 - EDGE or top + rows == height)
        ]
        # The part also shows others and things that look like a person.
        nearest = min(persons, key=lambda box: _distance(box, place), default=None)
        return nearest if nearest and _distance(nearest, place) <= CLOSE_DISTANCE else None

    def _find(self, image: NDArray[np.uint8], resolution: int) -> list[Detection]:
        try:
            result = self._predict(image, resolution)
        except Exception as error:
            self._fall_back(error)
            result = self._predict(image, resolution)
        return to_detections(result.boxes.xyxyn.cpu().numpy(), result.boxes.conf.cpu().numpy())

    def _fall_back(self, error: Exception) -> None:
        if self._acceleration is Acceleration.CPU:
            raise DetectorError(f"{self._path}: {error}") from error
        self.fallback = f"{NAMES[self._acceleration]}: {error}"
        self._acceleration = Acceleration.CPU
        try:
            self._load()
        except Exception as cpu_error:
            raise DetectorError(f"{self._path}: {cpu_error}") from cpu_error

    def _load(self, picture: NDArray[np.uint8] = WARM_UP_PICTURE) -> None:
        self._model, self._device = open_model(self._path, self._acceleration)
        self.hardware = NAMES[self._acceleration]
        # The first detection is slow, because it still prepares the model. DirectML prepares it for
        # the shape of this picture and needs several times as long for all others.
        self._shape = shape(picture)
        self._predict(picture, self._resolution)
        if self._acceleration is Acceleration.DIRECTML:
            # ONNX Runtime uses the CPU without an error when the graphics card does not work.
            if DIRECTML_PROVIDER not in self._model.predictor.model.session.get_providers():
                raise DetectorError("the graphics card is not used")

    def _predict(self, image: NDArray[np.uint8], resolution: int) -> Any:
        [result] = self._model.predict(
            image,
            classes=[PERSON_CLASS],
            conf=MIN_CONFIDENCE,
            imgsz=resolution,
            device=self._device,
            verbose=False,
        )
        return result


def _start(centre: float, size: int, limit: int) -> int:
    """Return where a part around the centre starts, so that it stays inside the picture."""
    return min(max(round(centre - size / 2), 0), limit - size)


def _distance(box: Detection, place: Detection) -> float:
    """Between the centres, in sizes of the box at the place."""
    x = (box.left + box.right - place.left - place.right) / 2 / (place.right - place.left)
    y = (box.top + box.bottom - place.top - place.bottom) / 2 / (place.bottom - place.top)
    return math.hypot(x, y)


def shape(image: NDArray[np.uint8]) -> float:
    """Pictures with the same ratio of the sides have the same size in the model."""
    height, width = image.shape[:2]
    return width / height


def find_acceleration() -> Acceleration:
    """Return the best option this computer has."""
    best = (
        Acceleration.CUDA,
        Acceleration.MPS,
        Acceleration.DIRECTML,
        Acceleration.OPENVINO,
    )
    return next((option for option in best if is_available(option)), Acceleration.CPU)


def is_available(acceleration: Acceleration) -> bool:
    import_ultralytics()
    torch: Any = import_module("torch")
    match acceleration:
        case Acceleration.CUDA:
            return torch.cuda.is_available()
        case Acceleration.MPS:
            return torch.backends.mps.is_available()
        case Acceleration.DIRECTML:
            return has_windows_ml() and has_amd_graphics_card()
        case Acceleration.OPENVINO:
            return find_spec("openvino") is not None
        case Acceleration.CPU | Acceleration.AUTO:
            return True


def has_windows_ml() -> bool:
    """Ultralytics uses Windows ML only from Windows 11 24H2 on."""
    if sys.platform != "win32" or sys.getwindowsversion().build < 26100:
        return False
    return all(find_spec(name) is not None for name in ("onnx", "onnxruntime"))


def has_amd_graphics_card() -> bool:
    try:
        runtime: Any = import_module("onnxruntime")
    except ImportError:  # For example when Windows blocks it.
        return False
    runtime.disable_telemetry_events()
    return any(
        device.ep_name == DIRECTML_PROVIDER and device.device.vendor_id == AMD
        for device in runtime.get_ep_devices()
    )


def open_model(path: Path, acceleration: Acceleration) -> tuple[Any, str]:
    """Return the model and the device Ultralytics has to run it on."""
    if not is_available(acceleration):
        raise DetectorError("not available on this computer")
    library = import_ultralytics()
    if acceleration is Acceleration.DIRECTML:
        # Ultralytics has no name for this device: with Windows ML, it leaves the choice to it.
        return library.YOLO(str(convert_to_onnx(path)), task="detect"), "cpu"
    if acceleration is not Acceleration.OPENVINO:
        return library.YOLO(str(path)), str(acceleration)
    converted = path.with_name(f"{path.stem}_openvino_model")
    if not (converted / "metadata.yaml").exists():  # It is written last.
        library.YOLO(str(path)).export(format="openvino", dynamic=True, verbose=False)
    core = import_module("openvino").Core()
    names = [core.get_property(name, "FULL_DEVICE_NAME") for name in core.available_devices]
    # Ultralytics calls the Intel graphics chip "xpu". OpenVINO also finds those of other makers,
    # but is slower on them than on the CPU.
    has_gpu = any("intel" in name.lower() and "gpu" in name.lower() for name in names)
    return library.YOLO(str(converted), task="detect"), "xpu" if has_gpu else "cpu"


def convert_to_onnx(path: Path) -> Path:
    """Return the converted model and create it if it is missing."""
    converted = path.with_suffix(".onnx")
    if not converted.exists():
        # Convert in another folder, so that a crash cannot leave half a file.
        with tempfile.TemporaryDirectory(dir=path.parent) as directory:
            source = Path(shutil.copy(path, directory))
            library = import_ultralytics()
            library.YOLO(str(source)).export(
                format="onnx", dynamic=True, simplify=False, verbose=False
            )
            source.with_suffix(".onnx").replace(converted)
    return converted


def import_ultralytics() -> Any:
    """Import it only when it is needed: this takes seconds."""
    import ultralytics
    from ultralytics.utils.events import events

    events.enabled = False
    return ultralytics


def load_libraries() -> None:
    """Import all that every model needs. This is the longest part of the start: more than a
    thousand small files, which a busy virus scanner can hold up for a minute."""
    _ = import_ultralytics().YOLO  # Ultralytics imports most of it only when it is used.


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
