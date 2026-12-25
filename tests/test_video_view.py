import numpy as np
import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from halo.core.interfaces import Frame
from halo.ui.video_view import VideoView


@pytest.fixture
def view(qapp: QApplication) -> VideoView:
    view = VideoView()
    view.resize(400, 400)
    return view


def two_coloured() -> Frame:
    """Twice as wide as high, blue on the left and red on the right."""
    image = np.zeros((100, 200, 3), dtype=np.uint8)
    image[:, :100, 0] = 255
    image[:, 100:, 2] = 255
    return Frame(image, 1.0)


def test_picture_keeps_its_shape_and_colours(view: VideoView) -> None:
    view.show_frame(two_coloured())
    shot = view.grab().toImage()
    ratio = shot.width() / 400

    def colour(x: int, y: int) -> QColor:
        return shot.pixelColor(round(x * ratio), round(y * ratio))

    assert colour(50, 200) == QColor(0, 0, 255)
    assert colour(350, 200) == QColor(255, 0, 0)
    assert colour(200, 50) == QColor(0, 0, 0)


def test_positions_are_relative_to_the_picture(view: VideoView) -> None:
    view.show_frame(two_coloured())
    assert view.to_picture(QPointF(0, 100)) == (0.0, 0.0)
    assert view.to_picture(QPointF(400, 300)) == (1.0, 1.0)
    assert view.to_widget(0.5, 0.25) == QPointF(200, 150)


def test_click_in_the_picture_is_reported(view: VideoView) -> None:
    clicks: list[tuple[float, float]] = []
    view.clicked.connect(lambda x, y: clicks.append((x, y)))  # pyright: ignore
    QTest.mouseClick(view, Qt.MouseButton.LeftButton, pos=QPointF(100, 200).toPoint())
    assert clicks == []  # no picture yet
    view.show_frame(two_coloured())
    QTest.mouseClick(view, Qt.MouseButton.LeftButton, pos=QPointF(100, 200).toPoint())
    QTest.mouseClick(view, Qt.MouseButton.LeftButton, pos=QPointF(100, 50).toPoint())
    assert clicks == [(0.25, 0.5)]
