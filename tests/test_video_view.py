import numpy as np
import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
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


def test_picture_outside_the_area_is_darkened_and_the_edge_is_light_grey(view: VideoView) -> None:
    view.show_frame(Frame(np.full((100, 100, 3), 200, dtype=np.uint8), 1.0))
    view.show_area(((0.25, 0.25), (0.75, 0.25), (0.75, 0.75), (0.25, 0.75)))
    shot = view.grab().toImage()
    size = shot.width()

    def level(x: float, y: float) -> int:
        return shot.pixelColor(round(x * size), round(y * size)).red()

    assert level(0.5, 0.5) == 200
    assert 100 < level(0.1, 0.5) < 180
    assert max(level(0.25 + d / size, 0.5) for d in (-1, 0, 1)) > 205
    view.show_area(((0.25, 0.25), (0.75, 0.25)))
    assert view.grab().toImage().pixelColor(5, 5).red() == 200


def test_only_the_picture_outside_all_areas_is_darkened(view: VideoView) -> None:
    view.show_frame(Frame(np.full((100, 100, 3), 200, dtype=np.uint8), 1.0))
    left = ((0.1, 0.1), (0.6, 0.1), (0.6, 0.9), (0.1, 0.9))
    right = ((0.4, 0.1), (0.8, 0.1), (0.8, 0.9), (0.4, 0.9))

    def levels() -> list[int]:
        shot = view.grab().toImage()
        size = shot.width()
        return [shot.pixelColor(round(x * size), size // 2).red() for x in (0.2, 0.5, 0.7, 0.9)]

    view.show_area(left)
    assert levels() == [200, 200, 137, 137]
    view.show_area(left, right)  # They overlap in the middle.
    assert levels() == [200, 200, 200, 137]
    view.show_area(left, ())  # The second moving head may go everywhere.
    assert levels() == [200] * 4


@pytest.mark.parametrize("x", [10, 240, 390])
@pytest.mark.parametrize("words", [3, 40])
def test_label_stays_inside_the_picture(view: VideoView, x: int, words: int) -> None:
    image = QImage(400, 400, QImage.Format.Format_RGB32)
    painter = QPainter(image)
    rect = view.paint_label(painter, QPointF(x, 200), 10, "moving head " * words)
    painter.end()
    assert rect.left() >= 0 and rect.right() <= 400
