"""Starts the program."""

import sys

from PySide6.QtCore import QLocale
from PySide6.QtWidgets import QApplication

from halo.ui.i18n import Translator, choose_language
from halo.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    window = MainWindow(Translator(choose_language(QLocale.system().uiLanguages())))
    window.show()
    return app.exec()
