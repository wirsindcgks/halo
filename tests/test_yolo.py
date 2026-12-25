import os
from dataclasses import astuple
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import pytest

from halo.core.interfaces import DetectorError, Frame
from halo.core.settings import AdvancedSettings, ModelSize
from halo.detection import yolo
from halo.detection.yolo import YoloDetector, to_detections

SMALL = AdvancedSettings(model=ModelSize.NANO, resolution=320)


def refuse(*args: object, **options: object) -> None:
    raise OSError("no network")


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
    library = yolo.import_ultralytics()
    # Untrained, so that the test needs no download. It finds nothing, but runs all of the code.
    library.YOLO("yolo26n.yaml").save(str(tmp_path / "yolo26n.pt"))
    detector = YoloDetector(SMALL, tmp_path)
    frame = Frame(np.zeros((180, 320, 3), dtype=np.uint8), 1.0)
    assert detector.detect(frame) == []
    assert not library.utils.events.events.enabled
    assert os.environ["YOLO_AUTOINSTALL"] == "false"
