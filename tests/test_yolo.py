import importlib.util
import os
from dataclasses import astuple, replace
from pathlib import Path
from typing import Any
from urllib.request import urlopen

import numpy as np
import pytest

from halo.core.interfaces import DetectorError, Frame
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
