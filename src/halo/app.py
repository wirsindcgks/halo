"""Starts the program."""

import ctypes
import sys
from pathlib import Path

from PySide6.QtCore import QLocale, QStandardPaths
from PySide6.QtWidgets import QApplication

from halo.config.store import ConfigStore
from halo.detection.yolo import load_libraries
from halo.ui.i18n import Translator, choose_language
from halo.ui.icons import app_icon, set_app_icon_again
from halo.ui.main_window import MainWindow
from halo.ui.theme import apply_theme


def main() -> int:
    if sys.platform == "win32":  # Otherwise the taskbar shows the icon of Python.
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("wirsindcgks.halo")
    app = QApplication(sys.argv)
    app.setApplicationName("halo")
    app.setWindowIcon(app_icon())
    apply_theme(app)
    directory = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation)
    translator = Translator(choose_language(QLocale.system().uiLanguages()))
    store = ConfigStore(Path(directory))
    window = MainWindow(translator, store, prepare_detection=load_libraries)
    window.show()
    if sys.platform == "win32":
        set_app_icon_again(window)
    return app.exec()
