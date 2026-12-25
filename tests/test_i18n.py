import pytest

from halo.ui.i18n import LANGUAGES, Translator, choose_language


@pytest.mark.parametrize(
    ("preferred", "expected"),
    [
        (["de-DE"], "de"),
        (["de"], "de"),
        (["en-GB", "de-DE"], "en"),
        (["fr-FR", "de-CH"], "de"),
        (["fr-FR"], "en"),
        ([], "en"),
    ],
)
def test_choose_language(preferred: list[str], expected: str) -> None:
    assert choose_language(preferred) == expected


def test_translator_returns_text_of_its_language() -> None:
    assert Translator("en").text("main.no_camera") == "No camera selected"
    assert Translator("de").text("main.no_camera") == "Keine Kamera ausgewählt"


def test_all_languages_have_the_same_keys() -> None:
    keys = {language: Translator(language).keys() for language in LANGUAGES}
    assert keys["de"] == keys["en"]
