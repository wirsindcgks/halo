"""Keeps the cards of the moving heads at their places on top of the camera picture."""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import partial

from PySide6.QtCore import QObject, QPoint, QPointF, QRectF, Signal
from PySide6.QtWidgets import QVBoxLayout

from halo.core.devices import MovingHead
from halo.ui.head_card import HEIGHT, WIDTH, HeadCard
from halo.ui.i18n import Translator
from halo.ui.theme import HEAD_COLOURS
from halo.ui.video_view import VideoView

GAP = 8
GRID_COLUMNS = 24
"""An even number, so that a line is in the middle of the picture."""
MAGNET = 10
"""From this distance on, in pixels, a dragged card snaps to a line."""
HALF_CARD = QPointF(0.11, 0.045)
"""Half a card relative to a picture of the usual size. The stored place is the top left corner, but
the middle of the card must stay where it is in the picture. Otherwise cards that are symmetric in
one window would not be so in another."""


@dataclass(frozen=True)
class Grid:
    """What helps to arrange the cards, in the widget of the picture."""

    columns: tuple[float, ...]
    rows: tuple[float, ...]
    middle: float
    pair: tuple[QPointF, QPointF] | None
    """The middle of the dragged card and of the one it is symmetric to."""


class CardLayer(QObject):
    moved = Signal(str, object)
    """The operator has put a card to a new place, relative to the picture."""

    def __init__(self, translator: Translator, view: VideoView) -> None:
        super().__init__(view)
        self._translator = translator
        self._view = view
        self._places: list[tuple[float, float] | None] = []
        self._known: list[str] = []
        self._arranging = False
        self._list: QVBoxLayout | None = None
        self.cards: dict[str, HeadCard] = {}
        self.colours: dict[str, str] = {}

    @property
    def is_arranging(self) -> bool:
        return self._arranging

    @property
    def is_list(self) -> bool:
        return self._list is not None

    def show_list(self, layout: QVBoxLayout | None) -> None:
        """Put the cards into this list, because the picture is too small for them, or back to the
        picture."""
        if layout is not self._list:
            self._list = layout
            for card in self.cards.values():
                self._add(card)

    def _add(self, card: HeadCard) -> None:
        card.set_wide(self._list is not None)
        if self._list is None:
            card.setParent(self._view)
        else:
            self._list.addWidget(card)
        card.show()

    def set_arranging(self, on: bool) -> None:
        self._arranging = on
        for card in self.cards.values():
            card.set_arranging(on)

    def set_heads(self, heads: Iterable[MovingHead]) -> bool:
        """Show these moving heads. Returns whether the cards are new."""
        heads = list(heads)
        self._places = [head.card for head in heads]
        known = [head.name for head in heads]
        if known == self._known:
            return False
        self._known = known
        for card in self.cards.values():
            card.hide()
            card.deleteLater()
        self.cards = {}
        for index, name in enumerate(known):
            self.colours[name] = HEAD_COLOURS[index % len(HEAD_COLOURS)]
            card = HeadCard(self._translator, name, self.colours[name])
            card.set_arranging(self._arranging)
            card.dragged.connect(partial(self._drag, card))
            card.dropped.connect(lambda name=name: self._report(name))
            self.cards[name] = card
            self._add(card)
        return True

    def arrange(self) -> None:
        """Put all cards to their places. The picture may have changed."""
        if self.is_list:
            return
        rect = self._picture()
        columns = max((self._view.width() - GAP) // (WIDTH + GAP), 1)
        for index, card in enumerate(self.cards.values()):
            if card.is_dragged:
                continue
            place = self._places[index]
            if place is None:
                row, column = divmod(index, columns)
                at = QPoint(GAP + column * (WIDTH + GAP), GAP + row * (HEIGHT + GAP))
            else:
                x, y = place[0] + HALF_CARD.x(), place[1] + HALF_CARD.y()
                at = _corner(
                    QPointF(rect.left() + x * rect.width(), rect.top() + y * rect.height())
                )
            self._put(card, at)

    @property
    def grid(self) -> Grid | None:
        """Only while the cards are arranged."""
        if not self._arranging:
            return None
        columns, rows = self._lines()
        centre = self._picture().center().x()
        dragged = next((card for card in self.cards.values() if card.is_dragged), None)
        pair = None
        if dragged is not None:
            at = _middle(dragged)
            for card in self.cards.values():
                way = _middle(card) - QPointF(2 * centre - at.x(), at.y())
                if card is not dragged and way.manhattanLength() <= 2:
                    pair = at, _middle(card)
        return Grid(columns, rows, centre, pair)

    def _lines(self) -> tuple[tuple[float, ...], tuple[float, ...]]:
        """The columns and rows of the grid, also beside the picture."""
        rect = self._picture()
        rows = max(round(GRID_COLUMNS * rect.height() / rect.width()), 1)
        return (
            _spread(rect.left(), rect.width() / GRID_COLUMNS, self._view.width()),
            _spread(rect.top(), rect.height() / rows, self._view.height()),
        )

    def _drag(self, card: HeadCard, at: QPoint) -> None:
        """The card follows the mouse and snaps to what is near: first to the place opposite another
        card or at its height, then to the grid."""
        others = [_middle(other) for other in self.cards.values() if other is not card]
        centre = self._picture().center().x()
        columns, rows = self._lines()
        middle = QPointF(at) + QPointF(WIDTH / 2, HEIGHT / 2)
        x = _snap(middle.x(), [2 * centre - other.x() for other in others], columns)
        y = _snap(middle.y(), [other.y() for other in others], rows)
        self._put(card, _corner(QPointF(x, y)))

    def _put(self, card: HeadCard, at: QPoint) -> None:
        """Every card stays completely visible, also in a smaller window."""
        x = max(min(at.x(), self._view.width() - card.width() - GAP), GAP)
        y = max(min(at.y(), self._view.height() - card.height() - GAP), GAP)
        if card.pos() != QPoint(x, y):
            card.move(x, y)

    def _report(self, name: str) -> None:
        rect = self._picture()
        at = _middle(self.cards[name])
        x = (at.x() - rect.left()) / rect.width() - HALF_CARD.x()
        y = (at.y() - rect.top()) / rect.height() - HALF_CARD.y()
        self.moved.emit(name, (round(x, 4), round(y, 4)))

    def _picture(self) -> QRectF:
        rect = self._view.picture_rect()
        return QRectF(self._view.rect()) if rect.isEmpty() else rect


def _middle(card: HeadCard) -> QPointF:
    return QPointF(card.pos()) + QPointF(WIDTH / 2, HEIGHT / 2)


def _corner(middle: QPointF) -> QPoint:
    return (middle - QPointF(WIDTH / 2, HEIGHT / 2)).toPoint()


def _spread(origin: float, step: float, end: float) -> tuple[float, ...]:
    """Lines from 0 to `end`, one of them at `origin`."""
    first, last = math.ceil(-origin / step), math.floor((end - origin) / step)
    return tuple(origin + i * step for i in range(first, last + 1))


def _snap(at: float, *places: Sequence[float]) -> float:
    """The nearest place of the first group that has one within reach."""
    for group in places:
        nearest = min(group, key=lambda place: abs(place - at), default=at)
        if group and abs(nearest - at) <= MAGNET:
            return nearest
    return at
