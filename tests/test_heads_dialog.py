from pathlib import Path

import pytest
from fakes import returning
from PySide6.QtWidgets import QApplication, QMessageBox

from halo.core.devices import Addresses, MovingHead
from halo.outputs.profile import OscProfile, ValueFormat, load_profiles
from halo.ui.heads_dialog import HeadDialog, HeadsDialog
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


def make_dialog(head: MovingHead | None, taken: tuple[str, ...] = ()) -> HeadDialog:
    return HeadDialog(TEXTS, PROFILES, head, taken)


def test_dialog_shows_and_returns_the_device(qapp: QApplication) -> None:
    dialog = make_dialog(LEFT)
    dialog.accept()
    assert dialog.head == LEFT


def test_only_one_time_is_refused(qapp: QApplication) -> None:
    dialog = make_dialog(LEFT)
    dialog.times["tilt"].setValue(0)
    dialog.accept()
    assert dialog.head is None
    assert "time" in dialog.error.text()


def test_new_device_gets_the_addresses_of_the_profile(qapp: QApplication) -> None:
    dialog = make_dialog(None)
    dialog.profile.setCurrentText("Lightkey")
    dialog.name.setText("Wash 1")
    dialog.accept()
    assert dialog.head is not None
    assert dialog.head.addresses == PROFILES["Lightkey"].addresses("Wash 1")


def test_edited_address_survives_a_new_name(qapp: QApplication) -> None:
    dialog = make_dialog(LEFT)
    dialog.addresses["pan"].setText("/mine")
    dialog.name.setText("Right")
    dialog.accept()
    expected = PROFILES["Lightkey"].addresses("Right")
    assert dialog.head is not None
    assert dialog.head.addresses == Addresses(
        "/mine", expected.tilt, expected.zoom, expected.dimmer, expected.release
    )


def test_other_profile_replaces_its_addresses(qapp: QApplication) -> None:
    dialog = make_dialog(LEFT)
    dialog.profile.setCurrentText("Other")
    dialog.accept()
    assert dialog.head is not None
    assert dialog.head.addresses == Addresses(pan="/other/Left")


def test_missing_profile_is_kept(qapp: QApplication) -> None:
    head = MovingHead("A", profile="gone", addresses=Addresses(pan="/a"))
    dialog = make_dialog(head)
    dialog.accept()
    assert dialog.head == head


@pytest.mark.parametrize(("name", "words"), [("", "name"), (" Right ", "already")])
def test_wrong_input_shows_a_message_and_keeps_the_dialog_open(
    qapp: QApplication, name: str, words: str
) -> None:
    dialog = make_dialog(LEFT, taken=("Right",))
    dialog.name.setText(name)
    dialog.accept()
    assert dialog.head is None
    assert words in dialog.error.text()
    dialog.name.setText("Fine")
    dialog.accept()
    assert dialog.head is not None


def test_swapped_range_shows_a_message(qapp: QApplication) -> None:
    dialog = make_dialog(LEFT)
    dialog.ranges["pan"][0].setValue(250)
    dialog.accept()
    assert dialog.head is None
    assert "Pan" in dialog.error.text()


def test_devices_can_be_created_edited_and_deleted(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    dialog = HeadsDialog(TEXTS, PROFILES, (LEFT,))
    changes: list[tuple[MovingHead, ...]] = []
    dialog.changed.connect(changes.append)
    right, renamed = MovingHead("Right"), MovingHead("Renamed")
    monkeypatch.setattr(dialog, "ask_for_head", returning(right))
    dialog.add_button.click()
    monkeypatch.setattr(dialog, "ask_for_head", returning(renamed))
    dialog.list.setCurrentRow(0)
    dialog.edit_button.click()
    monkeypatch.setattr(QMessageBox, "question", returning(QMessageBox.StandardButton.No))
    dialog.delete_button.click()
    monkeypatch.setattr(QMessageBox, "question", returning(QMessageBox.StandardButton.Yes))
    dialog.delete_button.click()
    assert changes == [(LEFT, right), (renamed, right), (right,)]
    assert [dialog.list.item(i).text() for i in range(dialog.list.count())] == ["Right"]


def test_edit_and_delete_need_a_selection(qapp: QApplication) -> None:
    dialog = HeadsDialog(TEXTS, PROFILES, ())
    assert not dialog.edit_button.isEnabled()
    assert not dialog.delete_button.isEnabled()
