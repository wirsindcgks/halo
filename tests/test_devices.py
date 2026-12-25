from collections.abc import Callable

import pytest

from halo.config.model import Config
from halo.config.schema import ConfigError, from_data, to_data
from halo.core.devices import Addresses, CalibrationPoint, InvalidDevice, MovingHead


@pytest.mark.parametrize(
    ("create", "key"),
    [
        (lambda: MovingHead(""), "name_empty"),
        (lambda: MovingHead("  "), "name_empty"),
        (lambda: MovingHead("A", pan_range=(10, -10)), "pan_range"),
        (lambda: MovingHead("A", pan_time=3), "move_time"),
        (lambda: MovingHead("A", tilt_time=3), "move_time"),
        (lambda: MovingHead("A", pan_time=-3, tilt_time=2), "move_time"),
        (lambda: MovingHead("A", tilt_range=(5, 5)), "tilt_range"),
        (lambda: MovingHead("A", zoom_range=(40, 10)), "zoom_range"),
        (lambda: MovingHead("A", zoom_range=(-1, 10)), "zoom_range"),
        (lambda: MovingHead("A", addresses=Addresses(pan="pan")), "address"),
        (lambda: MovingHead("A", addresses=Addresses(release="/a b")), "address"),
        (lambda: Config(heads=(MovingHead("A"), MovingHead("A"))), "name_used"),
    ],
)
def test_wrong_input_is_rejected(create: Callable[[], object], key: str) -> None:
    with pytest.raises(InvalidDevice) as caught:
        create()
    assert caught.value.key == key


def test_devices_are_stored_in_the_configuration() -> None:
    head = MovingHead(
        "Bühne links",
        pan_range=(-180, 180),
        invert_pan=True,
        profile="Lightkey",
        addresses=Addresses(pan="/p"),
    )
    config = Config(heads=(head, MovingHead("B")))
    assert from_data(Config, to_data(config)) == config


def test_wrong_device_in_the_file_is_reported_with_its_place() -> None:
    with pytest.raises(ConfigError, match=r"heads\[0\]: .*pan"):
        from_data(Config, {"heads": [{"name": "A", "pan_range": [1, 0]}]})


def test_calibration_is_stored_in_the_configuration() -> None:
    points = (CalibrationPoint(0.1, 0.2, -30.5, 10, 15), CalibrationPoint(0.5, 0.5, 1, 2, 3))
    config = Config(
        heads=(MovingHead("A", points=points, area=((0.1, 0.2), (0.3, 0.4), (0.5, 0.1))),)
    )
    assert from_data(Config, to_data(config)) == config


def test_place_of_the_card_is_stored_and_optional() -> None:
    config = Config(heads=(MovingHead("A", card=(0.25, -0.1)), MovingHead("B")))
    assert from_data(Config, to_data(config)) == config
    assert from_data(Config, {"heads": [{"name": "A"}]}).heads[0].card is None
