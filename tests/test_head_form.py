from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from halo.core.devices import Addresses, InvalidDevice, MovingHead
from halo.outputs.profile import OscProfile, ValueFormat, load_profiles
from halo.ui.head_form import HeadForm
from halo.ui.i18n import Translator

TEXTS = Translator("en")
PROFILES = load_profiles(Path("none"))[0] | {
    "Other": OscProfile("Other", 9000, pan=ValueFormat("/other/{name}"))
}
LEFT = MovingHead(
    "Left",
    pan_range=(-180, 200),
    tilt_range=(-90, 95),
    zoom_range=(8, 50),
    pan_time=2.8,
    tilt_time=1.75,
    invert_tilt=True,
    profile="Lightkey",
    addresses=PROFILES["Lightkey"].addresses("Left"),
)


def make_form(head: MovingHead | None, taken: tuple[str, ...] = ()) -> HeadForm:
    return HeadForm(TEXTS, PROFILES, head, taken)


def refused(form: HeadForm) -> str:
    with pytest.raises(InvalidDevice) as error:
        form.head()
    return error.value.key


def test_form_shows_and_returns_the_device(qapp: QApplication) -> None:
    form = make_form(LEFT)
    assert form.head() == LEFT


def test_only_one_time_is_refused(qapp: QApplication) -> None:
    form = make_form(LEFT)
    form.times["tilt"].setValue(0)
    assert refused(form) == "move_time"


def test_new_device_gets_the_addresses_of_the_profile(qapp: QApplication) -> None:
    form = make_form(None)
    form.profile.setCurrentText("Lightkey")
    form.name.setText("Wash 1")
    assert form.head().addresses == PROFILES["Lightkey"].addresses("Wash 1")


def test_edited_address_survives_a_new_name(qapp: QApplication) -> None:
    form = make_form(LEFT)
    form.addresses["pan"].setText("/mine")
    form.name.setText("Right")
    expected = PROFILES["Lightkey"].addresses("Right")
    assert form.head().addresses == Addresses(
        "/mine", expected.tilt, expected.zoom, expected.dimmer, expected.release
    )


def test_other_profile_replaces_its_addresses(qapp: QApplication) -> None:
    form = make_form(LEFT)
    form.profile.setCurrentText("Other")
    assert form.head().addresses == Addresses(pan="/other/Left")


def test_missing_profile_is_kept(qapp: QApplication) -> None:
    head = MovingHead("A", profile="gone", addresses=Addresses(pan="/a"))
    form = make_form(head)
    assert form.head() == head


@pytest.mark.parametrize(("name", "key"), [("", "name_empty"), (" Right ", "name_used")])
def test_wrong_name_is_refused(qapp: QApplication, name: str, key: str) -> None:
    form = make_form(LEFT, taken=("Right",))
    form.name.setText(name)
    assert refused(form) == key
    form.name.setText("Fine")
    assert form.head().name == "Fine"


def test_swapped_range_is_refused(qapp: QApplication) -> None:
    form = make_form(LEFT)
    form.ranges["pan"][0].setValue(250)
    assert refused(form) == "pan_range"


def test_choice_who_controls_the_dimmer(qapp: QApplication) -> None:
    form = make_form(LEFT)
    assert form.dimmer.currentText() == "Halo"
    assert form.addresses["dimmer"].isEnabled()
    form.dimmer.setCurrentIndex(1)
    assert form.is_changed
    assert not form.addresses["dimmer"].isEnabled()  # It has no effect.
    changed = form.head()
    assert changed == replace(LEFT, external_dimmer=True)
    form = make_form(changed)
    assert not form.addresses["dimmer"].isEnabled()
    assert form.head() == changed
