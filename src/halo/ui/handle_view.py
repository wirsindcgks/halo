"""The camera picture with points that can be set, selected and moved with the mouse or by touch."""

from collections.abc import Sequence

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPen

from halo.ui.video_view import VideoView

GRAB_DISTANCE = 18
"""How close a click must be to a point to take it, in pixels. Large enough for a finger."""
RADIUS = 7
COLOUR = QColor(80, 200, 255)
SELECTED = QColor(255, 180, 0)


class HandleView(VideoView):
    """`clicked` is only sent for clicks that hit no point."""

    pressed = Signal(int)
    """A point was pressed."""
    moved = Signal(int, float, float)
    """A point was dragged to a new place and let go."""

    def __init__(self) -> None:
        super().__init__()
        self._places: list[tuple[float, float]] = []
        self._labels: Sequence[str] = ()
        self._selected: int | None = None
        self._dragged: int | None = None
        self._was_moved = False

    def show_handles(
        self, places: Sequence[tuple[float, float]], labels: Sequence[str], selected: int | None
    ) -> None:
        """Show these points. `labels` has one text for each point or is empty."""
        self._places = list(places)
        self._labels = labels
        self._selected = selected
        self._dragged = None
        self.update()

    def paint_overlay(self, painter: QPainter) -> None:
        for i, place in enumerate(self._places):
            at = self.to_widget(*place)
            painter.setPen(QPen(Qt.GlobalColor.black, 2))
            painter.setBrush(SELECTED if i == self._selected else COLOUR)
            painter.drawEllipse(at, RADIUS, RADIUS)
            if self._labels:
                self.paint_label(painter, at, RADIUS + 4, self._labels[i])

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        hit = self._find(event.position())
        if hit is None:
            super().mousePressEvent(event)
            return
        self.pressed.emit(hit)
        self._dragged = hit
        self._was_moved = False

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragged is None:
            return
        x, y = self.to_picture(event.position())
        self._places[self._dragged] = (min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0))
        self._was_moved = True
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        dragged, self._dragged = self._dragged, None
        if dragged is not None and self._was_moved:
            self.moved.emit(dragged, *self._places[dragged])

    def _find(self, position: QPointF) -> int | None:
        """The closest point within reach."""
        distances = [
            ((self.to_widget(*place) - position).manhattanLength(), i)
            for i, place in enumerate(self._places)
        ]
        distance, index = min(distances, default=(GRAB_DISTANCE + 1, 0))
        return index if distance <= GRAB_DISTANCE else None
