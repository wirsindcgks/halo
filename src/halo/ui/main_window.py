"""The main window."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QMainWindow

from halo.ui.i18n import Translator


class MainWindow(QMainWindow):
    def __init__(self, translator: Translator) -> None:
        super().__init__()
        self.setWindowTitle(translator.text("main.title"))
        self.resize(1280, 720)
        label = QLabel(translator.text("main.no_camera"))
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setCentralWidget(label)
