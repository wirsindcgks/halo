from pathlib import Path

from halo.config.model import Config
from halo.config.schema import from_data, read_yaml
from halo.core.area import contains
from halo.core.calibration import Interpolator
from halo.outputs.profile import load_profiles

ROOT = Path(__file__).parent.parent


def test_example_configuration_can_be_used_as_it_is(tmp_path: Path) -> None:
    config = from_data(Config, read_yaml(ROOT / "examples" / "halo.yaml"))
    profiles, problems = load_profiles(tmp_path)
    assert problems == []
    assert len(config.heads) == 2
    for head in config.heads:
        assert head.addresses == profiles[head.profile].addresses(head.name)
        assert contains(head.area, 0.5, 0.6)
        pan, tilt, zoom = Interpolator(head.points, head)(0.5, 0.6)
        assert head.pan_range[0] <= pan <= head.pan_range[1]
        assert head.tilt_range[0] <= tilt <= head.tilt_range[1]
        assert head.zoom_range[0] <= zoom <= head.zoom_range[1]


def test_example_profile_is_valid(tmp_path: Path) -> None:
    text = (ROOT / "docs" / "osc-profiles.md").read_text(encoding="utf-8")
    (tmp_path / "example.yaml").write_text(
        text.split("```yaml\n")[1].split("```")[0], encoding="utf-8"
    )
    profiles, problems = load_profiles(tmp_path)
    assert problems == []
    assert profiles["My lighting program"].port == 9000
