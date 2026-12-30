"""The setting of the recording.

In a file of its own: the released Halo uses the same `halo.yaml` and refuses unknown entries.
"""

from dataclasses import dataclass
from pathlib import Path

import yaml

from halo.config.schema import ConfigError, from_data, read_yaml, to_data

MIN_FREE_RANGE = (1.0, 200.0)


@dataclass(frozen=True)
class RecordingSettings:
    min_free_gb: float = 10.0
    """The recording stops when the disk has less free space, in GB as Windows counts them."""

    def __post_init__(self) -> None:
        low, high = MIN_FREE_RANGE
        if not low <= self.min_free_gb <= high:
            raise ValueError(f"min_free_gb must be from {low:g} to {high:g}")


def load_settings(path: Path) -> RecordingSettings:
    """Start values when the file is missing or broken: they are good enough for debugging."""
    try:
        return from_data(RecordingSettings, read_yaml(path))
    except ConfigError:
        return RecordingSettings()


def save_settings(path: Path, settings: RecordingSettings) -> None:
    """Raises `OSError` when the file cannot be written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(to_data(settings)), encoding="utf-8")
