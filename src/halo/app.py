"""Starts the program."""

import sys
from pathlib import Path

from PySide6.QtCore import QLocale, QStandardPaths
from PySide6.QtWidgets import QApplication

from halo.config.store import ConfigStore
from halo.ui.i18n import Translator, choose_language
from halo.ui.main_window import MainWindow
from halo.ui.theme import apply_theme


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("halo")
    apply_theme(app)
    directory = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation)
    translator = Translator(choose_language(QLocale.system().uiLanguages()))
    window = MainWindow(translator, ConfigStore(Path(directory)))
    window.show()
    return app.exec()
