"""Shows the camera picture and reports clicks as relative positions."""

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QImage,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import QWidget

from halo.core.area import MIN_CORNERS, Area
from halo.core.interfaces import Frame
from halo.ui.theme import PANEL_RADIUS, WINDOW


class VideoView(QWidget):
    clicked = Signal(float, float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._frame: Frame | None = None
        self._image: QImage | None = None
        self.message = ""
        """Shown over the picture, for example when the camera is missing."""
        self.area: Area = ()
        self.other_areas: tuple[Area, ...] = ()
        self.area_edge: QColor | None = QColor(211, 211, 211)
        """Without a colour, the area is only shown by the darker picture around it."""
        self.area_dashed = False
        self.area_fill: QColor | None = None
        self._is_dimmed = False
        self.setMinimumSize(320, 180)

    def show_frame(self, frame: Frame | None) -> None:
        if frame is self._frame:
            return
        self._frame = frame
        if frame is None:
            self._image = None
        else:
            height, width, _ = frame.image.shape
            # The image uses the memory of the frame, which `self._frame` keeps alive.
            self._image = QImage(
                frame.image.data, width, height, frame.image.strides[0], QImage.Format.Format_BGR888
            )
        self.update()

    def show_message(self, text: str) -> None:
        if text != self.message:
            self.message = text
            self.update()

    def show_dimmed(self, dimmed: bool) -> None:
        """Something in front of the picture is more important now."""
        if dimmed != self._is_dimmed:
            self._is_dimmed = dimmed
            self.update()

    def show_area(self, area: Area, *others: Area) -> None:
        """Darken the picture outside the area, or outside all of them. An unfinished area is not
        shown and allows the whole picture."""
        if (area, others) != (self.area, self.other_areas):
            self.area, self.other_areas = area, others
            self.update()

    def picture_rect(self) -> QRectF:
        """Where the picture is in the widget: as large as possible, in the middle."""
        if self._image is None:
            return QRectF()
        size = self._image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        left = (self.width() - size.width()) / 2
        top = (self.height() - size.height()) / 2
        return QRectF(left, top, size.width(), size.height())

    def to_picture(self, point: QPointF) -> tuple[float, float]:
        rect = self.picture_rect()
        return (point.x() - rect.left()) / rect.width(), (point.y() - rect.top()) / rect.height()

    def to_widget(self, x: float, y: float) -> QPointF:
        rect = self.picture_rect()
        return QPointF(rect.left() + x * rect.width(), rect.top() + y * rect.height())

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.GlobalColor.black)
        if self._image is not None:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(self.picture_rect(), self._image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            self._paint_area(painter)
            self.paint_overlay(painter)
            if self._is_dimmed:
                painter.fillRect(self.rect(), QColor(0, 0, 0, 150))
        if self.message:
            self._paint_message(painter)
        self._round_corners(painter)

    def _round_corners(self, painter: QPainter) -> None:
        corners = QPainterPath()
        corners.addRect(QRectF(self.rect()))
        corners.addRoundedRect(QRectF(self.rect()), PANEL_RADIUS, PANEL_RADIUS)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillPath(corners, QColor(WINDOW))

    def _paint_message(self, painter: QPainter) -> None:
        painter.setPen(Qt.GlobalColor.white)
        rect = self.rect()
        flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
        if self._image is not None:
            # The old picture must not be taken for a live one, but can still be clicked.
            font = painter.font()
            font.setPointSizeF(font.pointSizeF() * 1.5)
            font.setBold(True)
            painter.setFont(font)
            rect.setHeight(painter.boundingRect(rect, flags, self.message).height() + 24)
            painter.fillRect(rect, QColor(176, 32, 32, 230))
        painter.drawText(rect, flags, self.message)

    def _paint_area(self, painter: QPainter) -> None:
        areas = (self.area, *self.other_areas)
        shown: list[QPolygonF] = []
        outside = QPainterPath()
        outside.addRect(self.picture_rect())
        for corners in areas:
            if len(corners) < MIN_CORNERS:
                continue
            area = QPolygonF([self.to_widget(*corner) for corner in corners])
            area.append(area.first())
            shown.append(area)
            inside = QPainterPath()
            inside.addPolygon(area)
            outside = outside.subtracted(inside)
            if self.area_fill is not None:
                painter.fillPath(inside, self.area_fill)
        if len(shown) == len(areas):
            painter.fillPath(outside, QColor(0, 0, 0, 80))
        if self.area_edge is not None:
            line = Qt.PenStyle.DashLine if self.area_dashed else Qt.PenStyle.SolidLine
            painter.setPen(QPen(self.area_edge, 2, line))
            for area in shown:
                painter.drawPolyline(area)

    def paint_overlay(self, painter: QPainter) -> None:
        """Draw on top of the picture. For subclasses."""

    def paint_label(self, painter: QPainter, at: QPointF, gap: float, text: str) -> QRectF:
        """Draw a text that can be read on every picture, beside the point: on its right, or on its
        left when there is no space. Returns where it is."""
        wrap = Qt.TextFlag.TextWordWrap
        room = QRectF(0, 0, self.width() - 15, self.height())
        box = painter.boundingRect(room, wrap, text)
        rect = QRectF(at.x() + gap, at.y() - gap, math.ceil(box.width()) + 15, box.height() + 6)
        if rect.right() > self.width():
            rect.moveRight(at.x() - gap)
            rect.moveLeft(max(rect.left(), 0.0))
        rect.moveBottom(min(rect.bottom(), self.height()))
        shape = QPainterPath()
        shape.addRoundedRect(rect, 4, 4)
        painter.fillPath(shape, QColor(0, 0, 0, 170))
        painter.setPen(Qt.GlobalColor.white)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter | wrap, text)
        return rect

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self._image is None:
            return
        x, y = self.to_picture(event.position())
        if 0 <= x <= 1 and 0 <= y <= 1:
            self.clicked.emit(x, y)
