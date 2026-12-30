from dataclasses import dataclass, field
from pathlib import Path

import pytest

from halo.config.model import Config
from halo.config.schema import ConfigError, from_data, to_data
from halo.config.store import BrokenFileError, ConfigStore
from halo.core.devices import MovingHead
from halo.core.settings import SourceKind, VideoSource

CAMERA = Config(video=VideoSource(SourceKind.RTSP, "rtsp://camera/1"))


@dataclass(frozen=True)
class Item:
    size: float
    name: str = "x"


@dataclass(frozen=True)
class Box:
    items: tuple[Item, ...] = ()
    limits: tuple[float, float] = (0.0, 1.0)
    label: str | None = None
    kind: SourceKind = SourceKind.NONE
    count: int = 1
    on: bool = False
    item: Item = field(default_factory=lambda: Item(1.0))

    def __post_init__(self) -> None:
        if self.count < 0:
            raise ValueError("count must not be negative")


def test_data_survives_the_round_trip() -> None:
    box = Box((Item(1.5, "ä"), Item(2)), (-3.0, 4.0), "l", SourceKind.FILE, 7, True, Item(9.0))
    assert from_data(Box, to_data(box)) == box


def test_missing_fields_get_their_default_values() -> None:
    assert from_data(Box, {"count": 3}) == Box(count=3)


WRONG_DATA: list[tuple[object, str]] = [
    ({"count": "many"}, "count"),
    ({"count": True}, "count"),
    ({"count": 1.5}, "count"),
    ({"count": -1}, "must not be negative"),
    ({"on": 1}, "on"),
    ({"label": 4}, "label"),
    ({"kind": "tape"}, "kind"),
    ({"limits": [1]}, "limits"),
    ({"limits": [1, float("nan")]}, r"limits\[1\]"),
    ({"items": [{"size": 1}, {"size": "big"}]}, r"items\[1\]\.size"),
    ({"items": [{}]}, r"items\[0\]\.size"),
    ({"items": {"size": 1}}, "items"),
    ({"cuont": 1}, "cuont"),
    ([], "Box"),
]


@pytest.mark.parametrize(("data", "message"), WRONG_DATA)
def test_wrong_data_names_the_place(data: object, message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        from_data(Box, data)


def test_first_start_creates_a_default_file(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path / "new")
    assert store.open_last() is None
    assert store.config == Config()
    assert store.path == tmp_path / "new" / "halo.yaml"
    assert store.path.exists()


def test_last_used_file_is_loaded_at_the_next_start(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path)
    store.open_last()
    store.config = CAMERA
    store.save_as(tmp_path / "Bühne.yaml")

    again = ConfigStore(tmp_path)
    assert again.open_last() is None
    assert again.path == tmp_path / "Bühne.yaml"
    assert again.config == CAMERA


def test_opened_file_becomes_the_last_used_one(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path)
    store.open_last()
    store.save_as(tmp_path / "a.yaml")
    store.config = CAMERA
    store.save_as(tmp_path / "b.yaml")
    store.open(tmp_path / "a.yaml")
    assert store.config == Config()
    again = ConfigStore(tmp_path)
    again.open_last()
    assert again.path == tmp_path / "a.yaml"


def test_missing_last_file_is_reported_and_replaced_by_the_default_file(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path)
    store.open_last()
    store.save_as(tmp_path / "gone.yaml")
    (tmp_path / "gone.yaml").unlink()
    again = ConfigStore(tmp_path)
    error = again.open_last()
    assert error is not None and "gone.yaml" in error
    assert again.path == tmp_path / "halo.yaml"


@pytest.mark.parametrize("text", ["video: [", "video: 3", "- 1", "\x00", "vidoe: {}"])
def test_broken_file_gives_default_values_and_stays_untouched(tmp_path: Path, text: str) -> None:
    path = tmp_path / "halo.yaml"
    path.write_text(text, encoding="utf-8")
    store = ConfigStore(tmp_path)
    assert store.open_last() is not None
    assert store.config == Config()
    assert store.path == path
    with pytest.raises(BrokenFileError):
        store.save()
    assert path.read_text(encoding="utf-8") == text
    store.save(overwrite_broken=True)
    assert ConfigStore(tmp_path).open_last() is None


def test_file_that_breaks_while_halo_runs_is_not_overwritten(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path)
    store.open_last()
    store.path.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(BrokenFileError):
        store.save()


def test_opening_a_broken_file_keeps_the_current_configuration(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path)
    store.open_last()
    before = store.path
    (tmp_path / "bad.yaml").write_text("a: b: c", encoding="utf-8")
    with pytest.raises(ConfigError):
        store.open(tmp_path / "bad.yaml")
    assert store.path == before


def test_directory_that_cannot_be_written_is_reported(tmp_path: Path) -> None:
    (tmp_path / "file").write_text("")
    store = ConfigStore(tmp_path / "file")
    assert store.open_last() is not None
    assert store.config == Config()


def test_failed_save_keeps_the_old_file(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path)
    store.open_last()
    old = store.path.read_text(encoding="utf-8")
    store.config = Config(video=object())  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        store.save()
    assert store.path.read_text(encoding="utf-8") == old


def test_choice_of_the_dimmer_is_stored_and_optional() -> None:
    config = Config(heads=(MovingHead("A", external_dimmer=True),))
    assert from_data(Config, to_data(config)) == config
    assert not from_data(Config, {"heads": [{"name": "A"}]}).heads[0].external_dimmer
