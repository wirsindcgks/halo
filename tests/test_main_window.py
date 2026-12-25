import pytest
from PySide6.QtWidgets import QApplication, QLabel

from halo.ui.i18n import Translator
from halo.ui.main_window import MainWindow


@pytest.mark.parametrize(
    ("language", "text"), [("en", "No camera selected"), ("de", "Keine Kamera ausgewählt")]
)
def test_window_shows_texts_in_its_language(qapp: QApplication, language: str, text: str) -> None:
    window = MainWindow(Translator(language))
    assert window.windowTitle() == "Halo Light"
    label = window.centralWidget()
    assert isinstance(label, QLabel)
    assert label.text() == text
