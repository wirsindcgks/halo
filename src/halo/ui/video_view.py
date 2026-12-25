"""Shows the camera picture and reports clicks as relative positions."""

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QImage, QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import QWidget

from halo.core.interfaces import Frame


class VideoView(QWidget):
    clicked = Signal(float, float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._frame: Frame | None = None
        self._image: QImage | None = None
        self.message = ""
        """Shown over the picture, for example when the camera is missing."""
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
        if self.message:
            painter.setPen(Qt.GlobalColor.white)
            flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
            painter.drawText(self.rect(), flags, self.message)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self._image is None:
            return
        x, y = self.to_picture(event.position())
        if 0 <= x <= 1 and 0 <= y <= 1:
            self.clicked.emit(x, y)
