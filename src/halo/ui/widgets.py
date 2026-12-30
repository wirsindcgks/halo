"""Small parts that several dialogs use."""

from collections.abc import Iterable

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent, QPen, QResizeEvent
from PySide6.QtWidgets import (
    QAbstractSlider,
    QAbstractSpinBox,
    QApplication,
    QBoxLayout,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from halo.ui.theme import ACCENT, DARK_TEXT, DISABLED, MUTED, TEXT

ROW_HEIGHT = 58
LABEL_WIDTH = 190
"""What the text of a setting needs beside its control, with the margins."""
MAX_WIDTH = 16777215
"""Qt: no limit."""


class Switch(QCheckBox):
    """A check box that looks like a switch. The text beside it is part of the row."""

    def __init__(self, name: str) -> None:
        super().__init__()
        self.setAccessibleName(name)

    def sizeHint(self) -> QSize:
        return QSize(44, 28)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def hitButton(self, pos: object) -> bool:
        return True

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = self.isChecked()
        colour = DISABLED if not self.isEnabled() else ACCENT if on else MUTED
        track = QRectF(1, (self.height() - 22) / 2, 42, 22)
        edge = QColor(TEXT if self.hasFocus() else colour)
        painter.setPen(QPen(edge, 1.5))
        painter.setBrush(QColor(colour) if on else Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(track, 11, 11)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(DARK_TEXT if on else colour))
        painter.drawEllipse(
            QPointF(track.right() - 11 if on else track.left() + 11, track.center().y()), 7, 7
        )


def panel() -> QFrame:
    """A raised area with round corners."""
    frame = QFrame()
    frame.setProperty("panel", True)
    return frame


def heading(text: str) -> QLabel:
    label = QLabel(text)
    label.setProperty("heading", True)
    return label


def segment(buttons: Iterable[QPushButton]) -> QFrame:
    """Buttons of which exactly one is chosen, in one common frame."""
    frame = QFrame()
    frame.setProperty("segment", True)
    layout = QHBoxLayout(frame)
    layout.setContentsMargins(3, 3, 3, 3)
    layout.setSpacing(3)
    for button in buttons:
        layout.addWidget(button, 1)
    return frame


def note(text: str) -> QLabel:
    """A smaller text that explains something."""
    label = QLabel(text)
    label.setWordWrap(True)
    label.setProperty("note", True)
    return label


def set_property(widget: QWidget, name: str, value: bool) -> None:
    """The style sheet in `theme.py` depends on it."""
    if widget.property(name) != value:
        widget.setProperty(name, value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


def scrolling(content: QWidget) -> QScrollArea:
    """A low window scrolls the content instead of becoming higher."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    content.setObjectName("content")
    area.setStyleSheet("QScrollArea, #content { background: transparent; }")
    area.setWidget(content)
    return area


class WheelBlocker(QObject):
    """The mouse wheel scrolls the page, also with the pointer on a control, and changes no value
    by accident."""

    def __init__(self, form: QWidget) -> None:
        super().__init__(form)
        for kind in (QAbstractSlider, QAbstractSpinBox, QComboBox):
            for control in form.findChildren(kind):
                control.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() != QEvent.Type.Wheel:
            return False
        event.ignore()  # So the page gets it.
        return True


class SettingRow(QFrame):
    """What it is on the left, the control on the right. In a narrow window, a wide control moves
    below the text."""

    def __init__(self, text: str, control: QWidget, width: int, detail: str) -> None:
        super().__init__()
        set_property(self, "panel", True)
        self.setMinimumSize(200, ROW_HEIGHT)
        self._control = control
        self._width = width
        self._label = label = QLabel(text)
        label.setBuddy(control)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addWidget(label)
        if detail:
            texts.addWidget(note(detail))
        self._layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self._layout.setContentsMargins(16, 8, 16, 8)
        self._layout.setSpacing(24)
        self._layout.addLayout(texts, 1)
        if width:
            control.setFixedWidth(width)
        self._layout.addWidget(control)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        beside = max(LABEL_WIDTH, self._label.sizeHint().width() + 56)
        needed = (self._width or self._control.sizeHint().width()) + beside
        stacked = self.width() < needed
        across, down = QBoxLayout.Direction.LeftToRight, QBoxLayout.Direction.TopToBottom
        direction = down if stacked else across
        if direction == self._layout.direction():
            return
        self._layout.setDirection(direction)
        self._layout.setSpacing(8 if stacked else 24)
        if self._width and stacked:
            self._control.setMinimumWidth(1)
            self._control.setMaximumWidth(MAX_WIDTH)
        elif self._width:
            self._control.setFixedWidth(self._width)


def setting(text: str, control: QWidget, width: int = 0, detail: str = "") -> QFrame:
    """One row of the settings."""
    return SettingRow(text, control, width, detail)


def side_by_side(*widgets: QWidget, stretch: int = -1) -> QWidget:
    """Several controls in one row. The one with the index `stretch` takes the free space."""
    holder = QWidget()
    layout = QHBoxLayout(holder)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(8)
    for index, widget in enumerate(widgets):
        layout.addWidget(widget, int(index == stretch))
    return holder


DRAG_DISTANCE = 3
"""So many pixels change a number by its smallest step when it is dragged."""


class NumberDrag(QObject):
    """Dragging to the left or right in the number box changes the number, finer than a slider.
    A click is still for typing."""

    def __init__(self, box: QDoubleSpinBox) -> None:
        super().__init__(box)
        self._box = box
        self._start: float | None = None
        self._value: float | None = None
        """The value at the start of the drag, `None` as long as it can still be a click."""
        box.lineEdit().setCursor(Qt.CursorShape.SizeHorCursor)
        box.lineEdit().installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if not isinstance(event, QMouseEvent):
            return False
        x = event.position().x()
        if event.type() == QEvent.Type.MouseButtonPress:
            self._start = x if event.button() == Qt.MouseButton.LeftButton else None
            self._value = None
        elif event.type() == QEvent.Type.MouseMove and self._start is not None:
            threshold = QApplication.startDragDistance()
            if self._value is None and abs(x - self._start) >= threshold:
                self._value = self._box.value()
                # From here on, so that the number does not jump.
                self._start += threshold if x > self._start else -threshold
            if self._value is not None:
                steps = int((x - self._start) / DRAG_DISTANCE)
                self._box.setValue(self._value + steps * 10 ** -self._box.decimals())
            return True
        elif event.type() == QEvent.Type.MouseButtonRelease and self._start is not None:
            self._start = None
            if self._value is not None:
                self._value = None
                self._box.lineEdit().deselect()
                self._box.clearFocus()  # The arrow keys belong to the wash again.
        return False


def slider_box(
    low: float, high: float, value: float, suffix: str, decimals: int = 1
) -> tuple[QSlider, QDoubleSpinBox]:
    """A slider and a number box that always show the same value. The box has the exact one."""
    steps = 10**decimals
    slider = QSlider(Qt.Orientation.Horizontal)
    slider.setMinimumHeight(26)  # The round handle needs it.
    slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    slider.setRange(round(low * steps), round(high * steps))
    box = QDoubleSpinBox()
    box.setDecimals(decimals)
    box.setSuffix(suffix)
    box.setRange(low, high)
    box.setAlignment(Qt.AlignmentFlag.AlignRight)
    box.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
    box.setFixedWidth(86)

    def show_in_slider(value: float) -> None:
        slider.blockSignals(True)
        slider.setValue(round(value * steps))
        slider.blockSignals(False)

    def take_from_slider(position: int) -> None:
        box.setValue(position / steps)

    slider.valueChanged.connect(take_from_slider)
    box.valueChanged.connect(show_in_slider)
    box.setValue(value)
    show_in_slider(box.value())
    return slider, box
