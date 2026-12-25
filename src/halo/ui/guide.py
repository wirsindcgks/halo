"""Leads through the first steps, as long as Halo cannot be used yet."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout, QWidget

from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.theme import ACCENT, BORDER, DARK_TEXT, TEXT, WINDOW

STYLE = f"""
#guide {{ background: {WINDOW}; border: 1px solid {BORDER}; border-radius: 10px; }}
#guide QLabel {{ font-size: 17px; font-weight: bold; }}
#guide QPushButton {{ font-size: 15px; text-align: left; padding: 8px 14px; }}
#guide QPushButton:enabled {{ background: {ACCENT}; color: {DARK_TEXT}; }}
"""


class Guide(QFrame):
    camera_clicked = Signal()
    heads_clicked = Signal()
    calibrate_clicked = Signal()

    def __init__(self, translator: Translator, parent: QWidget) -> None:
        super().__init__(parent)
        self._view = parent
        self.setObjectName("guide")
        self.setStyleSheet(STYLE)
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 20)
        layout.setSpacing(10)
        layout.addWidget(QLabel(translator.text("guide.title")))
        self.steps: list[QPushButton] = []
        self._shapes = ("camera", "head", "calibrate")
        for shape, clicked in zip(
            self._shapes,
            (self.camera_clicked, self.heads_clicked, self.calibrate_clicked),
            strict=True,
        ):
            button = QPushButton(translator.text(f"guide.{shape}"))
            button.setMinimumSize(320, 48)
            button.setIconSize(QSize(20, 20))
            button.clicked.connect(clicked)
            layout.addWidget(button)
            self.steps.append(button)
        self._shown: tuple[bool, ...] | None = None

    def show_progress(self, *done: bool) -> None:
        """Offer the first step that is not done. Hidden when there is none."""
        if done != self._shown:
            self._shown = done
            following = done.index(False) if False in done else None
            for i, (button, shape) in enumerate(zip(self.steps, self._shapes, strict=True)):
                button.setEnabled(i == following)
                shown = "check" if done[i] else shape
                button.setIcon(icon(shown, DARK_TEXT if i == following else TEXT))
            self.setHidden(following is None)
            self.adjustSize()
        self.move(
            (self._view.width() - self.width()) // 2, (self._view.height() - self.height()) // 2
        )

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """A click beside the buttons does nothing, also not in the picture."""
