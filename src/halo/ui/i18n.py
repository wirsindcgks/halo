"""Texts of the user interface, one JSON file per language in `translations/`."""

import json
from collections.abc import Iterable
from importlib.resources import files

LANGUAGES = ("en", "de")
FALLBACK = "en"


def choose_language(preferred: Iterable[str]) -> str:
    """Return the first supported language of a list of tags such as `de-DE`."""
    for tag in preferred:
        language = tag.split("-")[0].lower()
        if language in LANGUAGES:
            return language
    return FALLBACK


class Translator:
    def __init__(self, language: str) -> None:
        path = files("halo.ui") / "translations" / f"{language}.json"
        self._texts: dict[str, str] = json.loads(path.read_text(encoding="utf-8"))

    def text(self, key: str, **values: object) -> str:
        """Return the text and fill in its placeholders, such as `{path}`."""
        text = self._texts[key]
        return text.format(**values) if values else text

    def keys(self) -> set[str]:
        return set(self._texts)
