"""The main window."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QLabel, QMainWindow, QMessageBox

from halo.config.model import Config
from halo.config.schema import ConfigError
from halo.config.store import BrokenFileError, ConfigStore
from halo.ui.i18n import Translator


class MainWindow(QMainWindow):
    def __init__(self, translator: Translator, store: ConfigStore) -> None:
        super().__init__()
        self._text = translator.text
        self._store = store
        self.setWindowTitle(self._text("main.title"))
        self.resize(1280, 720)
        label = QLabel(self._text("main.no_camera"))
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setCentralWidget(label)

        menu = self.menuBar().addMenu(self._text("menu.file"))
        self.open_action = menu.addAction(self._text("menu.open"), self._open)
        self.save_as_action = menu.addAction(self._text("menu.save_as"), self._save_as)

        problem = store.open_last()
        if problem is not None:
            self.show_notice(self._text("config.broken_at_start", problem=problem))

    @property
    def config(self) -> Config:
        return self._store.config

    def change_config(self, config: Config) -> None:
        """Use the new configuration and save it. Asks before it replaces a broken file."""
        self._store.config = config
        try:
            try:
                self._store.save()
            except BrokenFileError as error:
                question = self._text("config.overwrite_broken", problem=str(error))
                answer = QMessageBox.question(self, self._text("main.title"), question)
                if answer == QMessageBox.StandardButton.Yes:
                    self._store.save(overwrite_broken=True)
        except OSError as error:
            self.show_notice(self._text("config.not_saved", problem=str(error)))

    def show_notice(self, text: str) -> None:
        """Show a message without stopping the program."""
        box = QMessageBox(self)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(self._text("main.title"))
        box.setText(text)
        box.open()

    def _open(self) -> None:
        name, _ = QFileDialog.getOpenFileName(
            self, self._text("menu.open"), str(self._store.path.parent), self._filter()
        )
        if not name:
            return
        try:
            self._store.open(Path(name))
        except (ConfigError, OSError) as error:
            self.show_notice(self._text("config.not_opened", problem=str(error)))

    def _save_as(self) -> None:
        name, _ = QFileDialog.getSaveFileName(
            self, self._text("menu.save_as"), str(self._store.path), self._filter()
        )
        if not name:
            return
        path = Path(name)
        if not path.suffix:
            path = path.with_suffix(".yaml")
        try:
            self._store.save_as(path)
        except OSError as error:
            self.show_notice(self._text("config.not_saved", problem=str(error)))

    def _filter(self) -> str:
        return f"{self._text('config.files')} (*.yaml *.yml)"
