import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from halo.core.settings import Acceleration, AdvancedSettings, ModelSize
from halo.ui.advanced_form import AdvancedForm
from halo.ui.i18n import Translator

CHANGED = AdvancedSettings(
    model=ModelSize.SMALL,
    resolution=960,
    acceleration=Acceleration.CUDA,
    smoothing=0.7,
    lead_time=0.35,
    loss_time=2.5,
    min_rate=15,
)


@pytest.mark.parametrize("settings", [AdvancedSettings(), CHANGED])
def test_form_shows_and_returns_the_settings(
    qapp: QApplication, settings: AdvancedSettings
) -> None:
    assert AdvancedForm(Translator("en"), settings).settings() == settings


def test_unusual_resolution_from_the_file_is_kept(qapp: QApplication) -> None:
    settings = AdvancedSettings(resolution=704)
    assert AdvancedForm(Translator("en"), settings).settings() == settings


def answer(form: AdvancedForm, key: str) -> None:
    """Click on this button of the question as soon as it is open."""

    def click() -> None:
        (box,) = form.findChildren(QMessageBox)
        (button,) = (b for b in box.buttons() if b.text() == Translator("en").text(key))
        button.click()

    QTimer.singleShot(0, click)


def test_start_values_are_only_restored_after_a_question(qapp: QApplication) -> None:
    form = AdvancedForm(Translator("en"), CHANGED)
    changes: list[None] = []
    form.changed.connect(lambda: changes.append(None))
    answer(form, "dialog.cancel")
    form.reset_button.click()
    assert form.settings() == CHANGED and not changes
    answer(form, "advanced.reset_now")
    form.reset_button.click()
    assert form.settings() == AdvancedSettings() and len(changes) == 1


def test_nothing_is_asked_when_there_is_nothing_to_restore(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    form = AdvancedForm(Translator("en"), AdvancedSettings())
    asked: list[None] = []
    monkeypatch.setattr(form, "ask_to_reset", lambda: asked.append(None))
    form.reset_button.click()
    assert not asked
