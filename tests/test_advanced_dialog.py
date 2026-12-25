import pytest
from PySide6.QtWidgets import QApplication

from halo.core.settings import Acceleration, AdvancedSettings, ModelSize
from halo.ui.advanced_dialog import AdvancedDialog
from halo.ui.i18n import Translator

CHANGED = AdvancedSettings(
    model=ModelSize.SMALL,
    resolution=960,
    acceleration=Acceleration.CUDA,
    smoothing=0.7,
    loss_time=2.5,
    min_rate=15,
)


@pytest.mark.parametrize("settings", [AdvancedSettings(), CHANGED])
def test_dialog_shows_and_returns_the_settings(
    qapp: QApplication, settings: AdvancedSettings
) -> None:
    assert AdvancedDialog(Translator("en"), settings).settings() == settings


def test_unusual_resolution_from_the_file_is_kept(qapp: QApplication) -> None:
    settings = AdvancedSettings(resolution=704)
    assert AdvancedDialog(Translator("en"), settings).settings() == settings


def test_start_values_can_be_restored(qapp: QApplication) -> None:
    dialog = AdvancedDialog(Translator("en"), CHANGED)
    dialog.reset_button.click()
    assert dialog.settings() == AdvancedSettings()
