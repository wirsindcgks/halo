import importlib.util
import os
import subprocess
import sys
from dataclasses import astuple, replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.request import urlopen

import numpy as np
import pytest

from halo.core.interfaces import Detection, DetectorError, Frame
from halo.core.settings import Acceleration, AdvancedSettings, ModelSize
from halo.detection import yolo
from halo.detection.yolo import YoloDetector, to_detections

SMALL = AdvancedSettings(model=ModelSize.NANO, resolution=320, acceleration=Acceleration.CPU)
PICTURE = Frame(np.zeros((180, 320, 3), dtype=np.uint8), 1.0)


def refuse(*args: object, **options: object) -> None:
    raise OSError("no network")


def save_untrained_model(directory: Path) -> None:
    """It needs no download. It finds nothing, but runs all of the code."""
    yolo.import_ultralytics().YOLO("yolo26n.yaml").save(str(directory / "yolo26n.pt"))


def test_boxes_become_relative_detections() -> None:
    boxes = np.array([[0.1, 0.2, 0.3, 0.9], [-0.01, 0.5, 0.2, 1.02]], dtype=np.float32)
    confidences = np.array([0.9, 0.4], dtype=np.float32)
    first, second = to_detections(boxes, confidences)
    assert astuple(first) == pytest.approx((0.1, 0.2, 0.3, 0.9, 0.9))
    assert (second.left, second.bottom) == (0, 1)


def test_missing_model_without_network_is_a_clear_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(yolo, "urlopen", refuse)
    with pytest.raises(DetectorError, match="yolo26n.pt"):
        YoloDetector(SMALL, tmp_path)
    assert list(tmp_path.glob("*.pt*")) == []


def test_model_is_downloaded_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source"
    source.write_bytes(b"weights")
    monkeypatch.setattr(yolo, "urlopen", lambda url, timeout: urlopen(source.as_uri()))  # pyright: ignore
    path = yolo.find_model(ModelSize.NANO, tmp_path / "models")
    assert path.read_bytes() == b"weights"
    monkeypatch.setattr(yolo, "urlopen", refuse)
    assert yolo.find_model(ModelSize.NANO, tmp_path / "models") == path


def test_libraries_are_loaded_without_a_model_and_without_network() -> None:
    # In a new process, because the other tests have already loaded them in this one.
    code = """
import socket, sys
from halo.detection.yolo import load_libraries

def refuse(*args):
    raise OSError("no network")

socket.socket.connect = refuse
assert "torch" not in sys.modules
load_libraries()
assert {"torch", "ultralytics.models.yolo.model"} <= sys.modules.keys()
"""
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=180)
    assert done.returncode == 0, done.stderr


def test_broken_model_is_a_clear_error(tmp_path: Path) -> None:
    (tmp_path / "yolo26n.pt").write_bytes(b"nonsense")
    with pytest.raises(DetectorError):
        YoloDetector(SMALL, tmp_path)


def test_real_model_runs_without_network_and_without_usage_statistics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(yolo, "urlopen", refuse)
    save_untrained_model(tmp_path)
    detector = YoloDetector(SMALL, tmp_path)
    assert detector.detect(PICTURE) == []
    assert (detector.hardware, detector.fallback) == ("CPU", "")
    library = yolo.import_ultralytics()
    assert not library.utils.events.events.enabled
    assert os.environ["YOLO_AUTOINSTALL"] == "false"


@pytest.mark.parametrize(
    ("available", "best"),
    [
        ({"cuda", "openvino"}, Acceleration.CUDA),
        ({"mps", "openvino"}, Acceleration.MPS),
        ({"cuda", "directml"}, Acceleration.CUDA),
        ({"directml", "openvino"}, Acceleration.DIRECTML),
        ({"openvino"}, Acceleration.OPENVINO),
        (set[str](), Acceleration.CPU),
    ],
)
def test_best_available_hardware_is_found(
    monkeypatch: pytest.MonkeyPatch, available: set[str], best: Acceleration
) -> None:
    monkeypatch.setattr(yolo, "is_available", lambda wanted: str(wanted) in available)  # pyright: ignore
    assert yolo.find_acceleration() is best


def test_missing_hardware_falls_back_to_the_cpu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(yolo, "is_available", lambda wanted: wanted is Acceleration.CPU)  # pyright: ignore
    save_untrained_model(tmp_path)
    detector = YoloDetector(replace(SMALL, acceleration=Acceleration.CUDA), tmp_path)
    assert detector.detect(PICTURE) == []
    assert detector.hardware == "CPU"
    assert detector.fallback.startswith("CUDA")


def test_hardware_that_fails_later_falls_back_to_the_cpu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Broken:
        def predict(self, *args: Any, **options: Any) -> Any:
            if working:
                return [None]
            raise RuntimeError("out of memory")

    def open_model(path: Path, acceleration: Acceleration) -> tuple[Any, str]:
        return (
            (Broken(), "cuda")
            if acceleration is Acceleration.CUDA
            else original(path, acceleration)
        )

    original = yolo.open_model
    working = True
    monkeypatch.setattr(yolo, "open_model", open_model)
    save_untrained_model(tmp_path)
    detector = YoloDetector(replace(SMALL, acceleration=Acceleration.CUDA), tmp_path)
    assert (detector.hardware, detector.fallback) == ("CUDA", "")
    working = False
    assert detector.detect(PICTURE) == []
    assert (detector.hardware, detector.fallback) == ("CPU", "CUDA: out of memory")


@pytest.mark.skipif(importlib.util.find_spec("openvino") is None, reason="needs OpenVINO")
def test_openvino_converts_the_model_once_and_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    save_untrained_model(tmp_path)
    settings = replace(SMALL, acceleration=Acceleration.OPENVINO)
    detector = YoloDetector(settings, tmp_path)
    assert detector.fallback == ""
    assert detector.hardware.startswith("OpenVINO")
    assert detector.detect(PICTURE) == []
    assert os.environ["OPENVINO_TELEMETRY_OPTOUT"] == "1"
    (tmp_path / "yolo26n.pt").write_bytes(b"not read again")
    assert YoloDetector(settings, tmp_path).fallback == ""


def pretend_graphics_card(
    monkeypatch: pytest.MonkeyPatch, vendor: int, provider: str = "DmlExecutionProvider"
) -> None:
    device = SimpleNamespace(ep_name=provider, device=SimpleNamespace(vendor_id=vendor))
    runtime = SimpleNamespace(
        get_ep_devices=lambda: [device], disable_telemetry_events=lambda: None
    )
    monkeypatch.setitem(sys.modules, "onnxruntime", runtime)
    monkeypatch.setattr(yolo, "has_windows_ml", lambda: True)


@pytest.mark.parametrize(
    ("vendor", "provider", "available"),
    [
        (0x1002, "DmlExecutionProvider", True),
        (0x8086, "DmlExecutionProvider", False),
        (0x1002, "CPUExecutionProvider", False),
    ],
)
def test_directml_is_only_for_amd_graphics_cards(
    monkeypatch: pytest.MonkeyPatch, vendor: int, provider: str, available: bool
) -> None:
    pretend_graphics_card(monkeypatch, vendor, provider)
    assert yolo.is_available(Acceleration.DIRECTML) is available


def test_directml_needs_windows_ml(monkeypatch: pytest.MonkeyPatch) -> None:
    pretend_graphics_card(monkeypatch, 0x1002)
    monkeypatch.setattr(yolo, "has_windows_ml", lambda: False)
    assert not yolo.is_available(Acceleration.DIRECTML)


def test_blocked_onnx_runtime_is_not_available(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(yolo, "has_windows_ml", lambda: True)
    monkeypatch.setitem(sys.modules, "onnxruntime", None)
    assert not yolo.is_available(Acceleration.DIRECTML)


def test_directml_that_leaves_the_graphics_card_unused_falls_back_to_the_cpu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ONNX Runtime does not raise an error when it runs a model on the CPU instead."""

    def open_model(path: Path, acceleration: Acceleration) -> tuple[Any, str]:
        if acceleration is not Acceleration.DIRECTML:
            return original(path, acceleration)
        session = SimpleNamespace(get_providers=lambda: ["CPUExecutionProvider"])
        predictor = SimpleNamespace(model=SimpleNamespace(session=session))
        return SimpleNamespace(predict=lambda *_, **__: [None], predictor=predictor), "cpu"  # pyright: ignore

    original = yolo.open_model
    monkeypatch.setattr(yolo, "open_model", open_model)
    save_untrained_model(tmp_path)
    detector = YoloDetector(replace(SMALL, acceleration=Acceleration.DIRECTML), tmp_path)
    assert detector.hardware == "CPU"
    assert detector.fallback.startswith("DirectML")


def test_directml_loads_the_model_again_for_another_shape_of_the_picture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A loaded model is only fast with the shape of its first picture."""
    first_pictures: list[tuple[int, ...]] = []

    def open_model(path: Path, acceleration: Acceleration) -> tuple[Any, str]:
        shapes: list[tuple[int, ...]] = []

        def predict(image: Any, **options: Any) -> Any:
            if not shapes:
                first_pictures.append(image.shape)
            shapes.append(image.shape)
            return [SimpleNamespace(boxes=boxes)]

        session = SimpleNamespace(get_providers=lambda: ["DmlExecutionProvider"])
        predictor = SimpleNamespace(model=SimpleNamespace(session=session))
        return SimpleNamespace(predict=predict, predictor=predictor), "cpu"

    torch = pytest.importorskip("torch")
    boxes = SimpleNamespace(xyxyn=torch.zeros((0, 4)), conf=torch.zeros(0))
    monkeypatch.setattr(yolo, "open_model", open_model)
    (tmp_path / "yolo26n.pt").write_bytes(b"")
    detector = YoloDetector(replace(SMALL, acceleration=Acceleration.DIRECTML), tmp_path)
    wide = Frame(np.zeros((1080, 1920, 3), dtype=np.uint8), 1.0)
    narrow = Frame(np.zeros((480, 640, 3), dtype=np.uint8), 1.0)
    for frame in (wide, wide, narrow, narrow):
        assert detector.detect(frame) == []
    assert [width / height for height, width, _ in first_pictures] == [16 / 9, 4 / 3]
    assert (detector.hardware, detector.fallback) == ("DirectML", "")


@pytest.mark.skipif(
    not (yolo.has_windows_ml() and yolo.has_amd_graphics_card()),
    reason="needs Windows ML and an AMD graphics card",
)
def test_directml_converts_the_model_once_and_runs(tmp_path: Path) -> None:
    save_untrained_model(tmp_path)
    settings = replace(SMALL, acceleration=Acceleration.DIRECTML)
    detector = YoloDetector(settings, tmp_path)
    assert (detector.hardware, detector.fallback) == ("DirectML", "")
    assert detector.detect(PICTURE) == []
    assert sorted(file.name for file in tmp_path.iterdir()) == ["yolo26n.onnx", "yolo26n.pt"]
    (tmp_path / "yolo26n.pt").write_bytes(b"not read again")
    assert YoloDetector(settings, tmp_path).fallback == ""


class Recorder:
    """A model that finds the same boxes in every picture."""

    def __init__(self, *boxes: tuple[float, float, float, float]) -> None:
        self.boxes = np.array(boxes, dtype=np.float32).reshape(-1, 4)
        self.shapes: list[tuple[int, ...]] = []
        self.sizes: list[int] = []

    def predict(self, image: Any, **options: Any) -> Any:
        import torch

        self.shapes.append(image.shape)
        self.sizes.append(options["imgsz"])
        boxes = SimpleNamespace(
            xyxyn=torch.from_numpy(self.boxes),  # pyright: ignore
            conf=torch.full((len(self.boxes),), 0.8),
        )
        return [SimpleNamespace(boxes=boxes)]


def recording_detector(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, resolution: int, model: Recorder
) -> YoloDetector:
    (tmp_path / "yolo26n.pt").touch()
    monkeypatch.setattr(yolo, "open_model", lambda path, wanted: (model, "cpu"))  # pyright: ignore
    detector = YoloDetector(replace(SMALL, resolution=resolution), tmp_path)
    model.shapes.clear()
    model.sizes.clear()
    return detector


LARGE = Frame(np.zeros((1000, 2000, 3), dtype=np.uint8), 1.0)


def test_closer_look_enlarges_the_place_and_returns_positions_in_the_whole_picture(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    model = Recorder((0.25, 0.25, 0.75, 0.75))
    detector = recording_detector(monkeypatch, tmp_path, 1280, model)
    found = detector.look_closer(LARGE, Detection(0.48, 0.4, 0.52, 0.6, 0.9))
    assert found is not None
    [(height, width, _)] = model.shapes
    assert height == width == round(yolo.CLOSE_HEIGHT * 200)
    assert model.sizes == [yolo.CLOSE_RESOLUTION]
    half = height / 4
    assert astuple(found)[:4] == pytest.approx(
        (0.5 - half / 2000, 0.5 - half / 1000, 0.5 + half / 2000, 0.5 + half / 1000), abs=0.001
    )


def test_closer_look_stays_inside_the_picture(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    model = Recorder((0.0, 0.1, 0.3, 0.9))
    detector = recording_detector(monkeypatch, tmp_path, 320, model)
    found = detector.look_closer(LARGE, Detection(0.0, 0.4, 0.04, 0.6, 0.9))
    assert found is not None
    assert found.left == 0
    assert model.sizes == [320]
    detector.look_closer(LARGE, Detection(0.0, 0.0, 1.0, 1.0, 0.9))
    assert model.shapes[-1] == (1000, 1000, 3)


def test_closer_look_ignores_persons_cut_off_by_its_edge(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    model = Recorder((0.0, 0.2, 0.2, 0.8), (0.8, 0.2, 1.0, 0.8))
    detector = recording_detector(monkeypatch, tmp_path, 640, model)
    assert detector.look_closer(LARGE, Detection(0.48, 0.4, 0.52, 0.6, 0.9)) is None


def test_closer_look_returns_only_the_person_at_the_place(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    beside, person = (0.1, 0.3, 0.2, 0.7), (0.45, 0.3, 0.55, 0.7)
    place = Detection(0.48, 0.4, 0.52, 0.6, 0.9)
    detector = recording_detector(monkeypatch, tmp_path, 640, Recorder(beside, person))
    found = detector.look_closer(LARGE, place)
    assert found is not None
    assert (found.left + found.right) / 2 == pytest.approx(0.5, abs=0.001)
    (tmp_path / "other").mkdir()
    detector = recording_detector(monkeypatch, tmp_path / "other", 640, Recorder(beside))
    assert detector.look_closer(LARGE, place) is None
