"""Keeps the cards of the moving heads at their places on top of the camera picture."""

from collections.abc import Iterable
from functools import partial

from PySide6.QtCore import QObject, QPoint, QPointF, QRectF, Signal

from halo.core.devices import MovingHead
from halo.ui.head_card import BUTTON_HEIGHT, WIDTH, HeadCard
from halo.ui.i18n import Translator
from halo.ui.theme import HEAD_COLOURS
from halo.ui.video_view import VideoView

GAP = 8


class CardLayer(QObject):
    moved = Signal(str, object)
    """The operator has put a card to a new place, relative to the picture."""

    def __init__(self, translator: Translator, view: VideoView) -> None:
        super().__init__(view)
        self._translator = translator
        self._view = view
        self._places: list[tuple[float, float] | None] = []
        self._known: list[tuple[str, str]] = []
        self._arranging = False
        self.cards: dict[str, HeadCard] = {}
        self.colours: dict[str, str] = {}

    @property
    def is_arranging(self) -> bool:
        return self._arranging

    def set_arranging(self, on: bool) -> None:
        self._arranging = on
        for card in self.cards.values():
            card.set_arranging(on)

    def set_heads(self, heads: Iterable[MovingHead]) -> bool:
        """Show these moving heads. Returns whether the cards are new."""
        heads = list(heads)
        self._places = [head.card for head in heads]
        known = [(head.name, head.profile) for head in heads]
        if known == self._known:
            return False
        self._known = known
        for card in self.cards.values():
            card.hide()
            card.deleteLater()
        self.cards = {}
        for index, (name, program) in enumerate(known):
            self.colours[name] = HEAD_COLOURS[index % len(HEAD_COLOURS)]
            card = HeadCard(self._translator, name, program, index + 1, self.colours[name])
            card.setParent(self._view)
            card.set_arranging(self._arranging)
            card.dragged.connect(partial(self._put, card))
            card.dropped.connect(lambda name=name: self._report(name))
            self.cards[name] = card
            card.show()
        return True

    def arrange(self) -> None:
        """Put all cards to their places. The picture or the size of a card may have changed."""
        rect = self._picture()
        columns = max((self._view.width() - GAP) // (WIDTH + GAP), 1)
        for index, card in enumerate(self.cards.values()):
            size = card.sizeHint()
            if card.size() != size:
                card.resize(size)
            if card.is_dragged:
                continue
            place = self._places[index]
            if place is None:
                row, column = divmod(index, columns)
                height = BUTTON_HEIGHT + 14
                at = QPoint(GAP + column * (WIDTH + GAP), GAP + row * (height + GAP))
            else:
                x, y = place
                at = QPointF(
                    rect.left() + x * rect.width(), rect.top() + y * rect.height()
                ).toPoint()
            self._put(card, at)

    def _put(self, card: HeadCard, at: QPoint) -> None:
        """Every card stays completely visible, also in a smaller window."""
        x = max(min(at.x(), self._view.width() - card.width()), 0)
        y = max(min(at.y(), self._view.height() - card.height()), 0)
        if card.pos() != QPoint(x, y):
            card.move(x, y)

    def _report(self, name: str) -> None:
        rect = self._picture()
        at = self.cards[name].pos()
        x = (at.x() - rect.left()) / rect.width()
        y = (at.y() - rect.top()) / rect.height()
        self.moved.emit(name, (round(x, 4), round(y, 4)))

    def _picture(self) -> QRectF:
        rect = self._view.picture_rect()
        return QRectF(self._view.rect()) if rect.isEmpty() else rect
