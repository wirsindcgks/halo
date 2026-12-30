"""The button that starts and stops the recording and shows the elapsed time."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QPushButton

from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.theme import WARNING_BACKGROUND

ACTIVE_STYLE = (
    f"QPushButton:checked {{ background: {WARNING_BACKGROUND}; border-color: {WARNING_BACKGROUND};"
    " color: white; font-weight: 600; }"
)
COMPACT_STYLE = "QPushButton { padding: 7px 2px; }"
"""Without this, the smallest window would be too wide for the layout of a narrow one."""


class RecordButton(QPushButton):
    def __init__(self, translator: Translator) -> None:
        super().__init__()
        self._text = translator.text
        self._is_compact = False
        self.setCheckable(True)
        self.setIcon(icon("record", checked="#ffffff"))
        self.setIconSize(QSize(20, 20))
        self.setStyleSheet(ACTIVE_STYLE)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setMinimumHeight(44)
        self.setAccessibleName(self._text("record.start"))
        self.show_elapsed(None)

    def set_compact(self, compact: bool) -> None:
        """Without its text, but still with the elapsed time. The width never changes while Halo
        runs, because the toolbar hides what does not fit."""
        self._is_compact = compact
        self.setStyleSheet(ACTIVE_STYLE + (COMPACT_STYLE if compact else ""))
        shown, was_checked = self.text(), self.isChecked()
        self.ensurePolished()
        widths: list[int] = []
        for checked, text in ((True, _clock(36000 - 1)), (False, self._idle_text)):
            self.setChecked(checked)
            self.setText(text)
            widths.append(self.sizeHint().width())
        self.setChecked(was_checked)
        self.setText(shown if was_checked else self._idle_text)
        self.setFixedWidth(max(widths))

    def show_elapsed(self, seconds: float | None) -> None:
        """`None`: nothing is recorded."""
        self.setChecked(seconds is not None)
        self.setText(self._idle_text if seconds is None else _clock(seconds))
        self.setToolTip(self._text("record.tip" if seconds is None else "record.stop"))

    @property
    def _idle_text(self) -> str:
        return "" if self._is_compact else self._text("record.start")


def _clock(seconds: float) -> str:
    minutes, second = divmod(int(seconds), 60)
    hour, minute = divmod(minutes, 60)
    return f"{hour}:{minute:02}:{second:02}"
