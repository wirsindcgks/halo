"""The camera picture with points that can be set, selected and moved with the mouse or by touch."""

from collections.abc import Sequence

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPen, QPolygonF

from halo.ui.theme import ACCENT, DARK_TEXT, GOOD, TEXT, WINDOW
from halo.ui.video_view import VideoView

GRAB_DISTANCE = 18
"""How close a click must be to a point to take it, in pixels. Large enough for a finger."""
RADIUS = 13
CORNER = 7
"""Half the width of a corner, which has no number."""


class HandleView(VideoView):
    """`clicked` is only sent for clicks that hit no point."""

    pressed = Signal(int)
    """A point was pressed."""
    moved = Signal(int, float, float)
    """A point was dragged to a new place and let go."""

    def __init__(self) -> None:
        super().__init__()
        self._places: list[tuple[float, float]] = []
        self._label = ""
        self._numbered = True
        self._open_line = False
        self._selected: int | None = None
        self._dragged: int | None = None
        self._was_moved = False

    def show_points(
        self, places: Sequence[tuple[float, float]], selected: int | None, label: str
    ) -> None:
        """Show numbered points. `label` is shown beside the selected one."""
        self._show(places, selected, label, numbered=True, open_line=False)

    def show_corners(
        self, places: Sequence[tuple[float, float]], selected: int | None, open_line: bool
    ) -> None:
        """Show the corners of an area. `open_line`: it is still being drawn."""
        self._show(places, selected, "", numbered=False, open_line=open_line)

    def _show(
        self,
        places: Sequence[tuple[float, float]],
        selected: int | None,
        label: str,
        *,
        numbered: bool,
        open_line: bool,
    ) -> None:
        self._places = list(places)
        self._selected = selected
        self._label = label
        self._numbered = numbered
        self._open_line = open_line
        self._dragged = None
        self.update()

    def paint_overlay(self, painter: QPainter) -> None:
        points = [self.to_widget(*place) for place in self._places]
        colour = ACCENT if self._numbered else GOOD
        if self._open_line:
            painter.setPen(QPen(QColor(colour), 2))
            painter.drawPolyline(QPolygonF(points))
        for i, at in enumerate(points):
            is_selected = i == self._selected
            painter.setPen(QPen(QColor(colour), 2))
            painter.setBrush(QColor(colour if is_selected else WINDOW))
            if self._numbered:
                painter.drawEllipse(at, RADIUS, RADIUS)
                painter.setPen(QColor(DARK_TEXT if is_selected else TEXT))
                box = QRectF(at.x() - RADIUS, at.y() - RADIUS, 2 * RADIUS, 2 * RADIUS)
                painter.drawText(box, Qt.AlignmentFlag.AlignCenter, str(i + 1))
            else:
                size = CORNER + 3 if self._open_line and i == 0 else CORNER
                painter.drawRect(QRectF(at.x() - size, at.y() - size, 2 * size, 2 * size))
        if self._label and self._selected is not None:
            self.paint_label(painter, points[self._selected], RADIUS + 4, self._label)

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
