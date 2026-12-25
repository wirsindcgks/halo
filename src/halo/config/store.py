"""Loads and saves the configuration file and remembers the last used one."""

import os
from pathlib import Path

import yaml

from halo.config.model import Config
from halo.config.schema import ConfigError, from_data, read_yaml, to_data


class BrokenFileError(Exception):
    """Saving would replace a file that cannot be read, for example because of a typo."""


class ConfigStore:
    """The current configuration and its file. `directory` holds the default file."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._last = directory / "last-file.txt"
        self.path = directory / "halo.yaml"
        self.config = Config()

    @property
    def profile_directory(self) -> Path:
        """The folder for the OSC profiles of the user."""
        return self._directory / "profiles"

    @property
    def model_directory(self) -> Path:
        """The folder for the models of the person detection."""
        return self._directory / "models"

    def open_last(self) -> str | None:
        """Load the last used file, or the default file, which is created if it is missing.

        Never fails: a problem is returned as a text and the default values are used.
        """
        problem = None
        default = self.path
        try:
            if self._last.exists():
                self.path = Path(self._last.read_text(encoding="utf-8"))
            if self.path != default and not self.path.exists():
                problem = f"{self.path}: not found"
                self.path = default
            if self.path.exists():
                self.config = _load(self.path)
            else:
                self.save()
        except (ConfigError, OSError, ValueError) as error:
            problem = str(error)
        return problem

    def open(self, path: Path) -> None:
        """Load another file. Raises `ConfigError` and changes nothing when it is broken."""
        self.config = _load(path)
        self._use(path)

    def save(self, overwrite_broken: bool = False) -> None:
        """Raises `BrokenFileError` when the file on the disk is broken, `OSError` when the file
        cannot be written."""
        self._write(self.path, overwrite_broken)

    def save_as(self, path: Path) -> None:
        """Save under a new name. The caller has asked whether an existing file may be replaced."""
        self._write(path, overwrite_broken=True)
        self._use(path)

    def _write(self, path: Path, overwrite_broken: bool) -> None:
        text = yaml.safe_dump(to_data(self.config), allow_unicode=True, sort_keys=False)
        if path.exists() and not overwrite_broken:
            try:
                _load(path)
            except ConfigError as error:
                raise BrokenFileError(str(error)) from error
        path.parent.mkdir(parents=True, exist_ok=True)
        # Replace the file in one step, so that a crash cannot leave half a file.
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, path)

    def _use(self, path: Path) -> None:
        self.path = path
        self._directory.mkdir(parents=True, exist_ok=True)
        self._last.write_text(str(path.absolute()), encoding="utf-8")


def _load(path: Path) -> Config:
    try:
        return from_data(Config, read_yaml(path))
    except ConfigError as error:
        raise ConfigError(f"{path}: {error}") from error
