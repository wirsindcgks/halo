"""Leads through the first steps, as long as Halo cannot be used yet."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.theme import ACCENT, DARK_TEXT, GOOD, GROOVE, MUTED, TEXT
from halo.ui.widgets import heading, note, set_property

WIDTH = 520
MARGIN = 12
"""The least distance to the edges of the picture."""
NUMBER_SIZE = 32


class GuideStep(QWidget):
    """One step: done, the next one with its button, or a later one."""

    def __init__(self, translator: Translator, number: int, key: str) -> None:
        super().__init__()
        self._number = QLabel(str(number))
        self._number.setFixedSize(NUMBER_SIZE, NUMBER_SIZE)
        self._number.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title = heading(translator.text(f"guide.{key}"))
        self._detail = note(translator.text(f"guide.{key}_detail"))
        self.result = note("")
        self.result.setWordWrap(False)
        self.button = QPushButton(translator.text(f"guide.{key}_button"))
        self.button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.button.setMinimumHeight(44)
        set_property(self.button, "primary", True)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addStretch()
        texts.addWidget(self.title)
        texts.addWidget(self._detail)
        texts.addStretch()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(self._number)
        layout.addLayout(texts, 1)
        layout.addWidget(self.result)
        layout.addWidget(self.button)
        self.setMinimumHeight(52)

    def show_state(self, done: bool, following: bool, result: str) -> None:
        if done:
            self._number.setPixmap(icon("check", GOOD).pixmap(20, 20))
        look = (
            "border: none"
            if done
            else f"background: {ACCENT}; color: {DARK_TEXT}; border: none"
            if following
            else f"color: {MUTED}; border: 1px solid {GROOVE}"
        )
        self._number.setStyleSheet(f"{look}; border-radius: {NUMBER_SIZE // 2}px; font-weight: 600")
        self.title.setStyleSheet(
            f"color: {TEXT if done or following else MUTED};"
            f" font-weight: {600 if following else 400}"
        )
        self._detail.setHidden(done)
        self.result.setText(result)
        self.result.setVisible(done)
        self.button.setVisible(following)


class Guide(QFrame):
    camera_clicked = Signal()
    heads_clicked = Signal()
    calibrate_clicked = Signal()

    def __init__(self, translator: Translator, parent: QWidget) -> None:
        super().__init__(parent)
        self._text = translator.text
        self._view = parent
        set_property(self, "panel", True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)
        title = QLabel(self._text("guide.title"))
        set_property(title, "title", True)
        self._left = QLabel()
        self._left.setStyleSheet(f"color: {MUTED}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 22, 28, 22)
        layout.setSpacing(4)
        layout.addWidget(title)
        layout.addWidget(self._left)
        layout.addSpacing(12)
        self.steps: list[GuideStep] = []
        for number, (key, clicked) in enumerate(
            (
                ("camera", self.camera_clicked),
                ("head", self.heads_clicked),
                ("calibrate", self.calibrate_clicked),
            ),
            start=1,
        ):
            step = GuideStep(translator, number, key)
            step.button.clicked.connect(clicked)
            layout.addWidget(step)
            self.steps.append(step)
        self._shown: object = None

    def show_progress(self, done: tuple[bool, ...], results: tuple[str, ...]) -> None:
        """Offer the first step that is not done. Hidden when there is none.

        `results` says what was chosen in each step.
        """
        width = min(WIDTH, self._view.width() - 2 * MARGIN)
        if (done, results, width) != self._shown:
            self._shown = (done, results, width)
            following = done.index(False) if False in done else None
            for i, step in enumerate(self.steps):
                step.show_state(done[i], i == following, results[i])
            if following is not None:
                self._left.setText(self._text(f"guide.left_{done.count(False)}"))
            self.setHidden(following is None)
            self.setFixedWidth(width)
            self.adjustSize()
        self.move(
            (self._view.width() - self.width()) // 2, (self._view.height() - self.height()) // 2
        )

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """A click beside the buttons does nothing, also not in the picture."""
