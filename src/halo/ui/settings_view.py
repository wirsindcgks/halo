"""The settings: the camera, the detection and the moving heads, in the place of the picture."""

from collections.abc import Callable, Mapping
from enum import Enum, auto
from functools import partial

from PySide6.QtCore import QRect, QSize, Qt, QTimer, Signal, SignalInstance
from PySide6.QtGui import (
    QKeyEvent,
    QMouseEvent,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from halo.config.model import Config
from halo.core.calibration import CalibrationError, Interpolator
from halo.core.devices import InvalidDevice, MovingHead
from halo.outputs.profile import OscProfile
from halo.ui.advanced_form import AdvancedForm
from halo.ui.head_card import ShortLabel, colour_bar
from halo.ui.head_form import HeadForm
from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.source_form import SourceForm
from halo.ui.theme import CAUTION, DARK_TEXT, GOOD, HEAD_COLOURS, MARGIN, PADDING, WARNING
from halo.ui.widgets import MAX_WIDTH, heading, note, scrolling_page, set_property

BUTTON_HEIGHT = 44
SAVE_MS = 400
"""A number is saved when it has not changed for so long."""


class Page(Enum):
    CAMERA = auto()
    HEADS = auto()
    CALIBRATE = auto()
    """Which moving head to calibrate. The calibration itself is no page of the settings."""
    HEAD = auto()
    """One moving head."""
    ADDRESSES = auto()


NARROW = 528
SHORT_NAME = 22
ICON_ROOM = 10


DESCRIPTIONS = {
    Page.CAMERA: "settings.camera_note",
    Page.HEADS: "heads.note",
    Page.CALIBRATE: "calibration.choose",
}
"""Below the titles of the pages in the toolbar."""


class HeadRow(QFrame):
    """One moving head in a list. A click beside the buttons also opens it."""

    opened = Signal()

    def __init__(
        self,
        translator: Translator,
        head: MovingHead,
        colour: str,
        symbol: str,
        action: str,
    ) -> None:
        """The icon `symbol` and the tooltip `action` say what opening it does."""
        super().__init__()
        text = translator.text
        set_property(self, "panel", True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(68)
        name = ShortLabel(head.name)
        set_property(name, "heading", True)
        profile = ShortLabel(head.profile)
        set_property(profile, "note", True)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addStretch()
        texts.addWidget(name)
        texts.addWidget(profile)
        texts.addStretch()
        try:
            Interpolator(head.points, head)
        except CalibrationError:
            self.is_calibrated = False
            self.state = QLabel(text("card.not_calibrated"))
            self.state.setStyleSheet(f"color: {CAUTION}")
        else:
            self.is_calibrated = True
            self.state = QLabel(text("heads.points", count=len(head.points)))
            self.state.setStyleSheet(f"color: {GOOD}")
        self.edit_button = QPushButton(icon(symbol), "")
        self.edit_button.setIconSize(QSize(20, 20))
        self.edit_button.setFixedWidth(20 + 2 * ICON_ROOM)
        self.edit_button.setToolTip(action)
        self.edit_button.setAccessibleName(action)
        set_property(self.edit_button, "quiet", True)
        self.edit_button.clicked.connect(self.opened)
        layout = QHBoxLayout(self)
        # The button has some room around its icon, which is as far from the edge as the rest.
        layout.setContentsMargins(PADDING, 8, PADDING - ICON_ROOM, 8)
        layout.setSpacing(12)
        layout.addWidget(colour_bar(colour, 36))
        layout.addLayout(texts, 1)
        layout.addWidget(self.state)
        layout.addWidget(self.edit_button)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        inside = self.rect().contains(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton and inside:
            self.opened.emit()


class SettingsView(QWidget):
    """Every change is reported by itself, as soon as it is complete and can be used."""

    closed = Signal()
    """Back to the picture."""
    open_wanted = Signal()
    """Open another configuration. Nothing here is unsaved then."""
    save_as_wanted = Signal()
    calibrate_wanted = Signal(str)

    camera_saved = Signal(object, object)
    """The new `VideoSource` and the new `AdvancedSettings`."""
    heads_changed = Signal(object)

    def __init__(
        self,
        translator: Translator,
        config: Config,
        profiles: Mapping[str, OscProfile],
        page: Page = Page.CAMERA,
        *,
        locked: bool = False,
    ) -> None:
        """`locked`: Halo controls moving heads, so they must not change."""
        super().__init__()
        self._translator = translator
        self._text = translator.text
        self._profiles = profiles
        self._heads = config.heads
        self._edited: int | None = None
        """The index of the opened moving head, or `None` for a new one."""
        self._form: HeadForm | None = None
        self._form_pages: tuple[QWidget, ...] = ()
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(SAVE_MS)
        self._save_timer.timeout.connect(self.save)
        self.setMinimumSize(400, 460)

        self._path = QHBoxLayout()
        self._path.setSpacing(4)
        self.add_button = QPushButton(icon("add", DARK_TEXT), self._text("heads.add"))
        set_property(self.add_button, "primary", True)
        self.add_button.clicked.connect(partial(self.open_head, None))
        self.delete_button = QPushButton(icon("delete"), self._text("heads.delete"))
        set_property(self.delete_button, "quiet", True)
        self.delete_button.clicked.connect(self._delete)
        head = QHBoxLayout()
        head.addLayout(self._path, 1)
        head.addWidget(self.add_button)
        head.addWidget(self.delete_button)
        holder = QWidget()
        holder.setLayout(head)
        holder.setFixedHeight(BUTTON_HEIGHT)
        head.setContentsMargins(0, 0, 0, 0)

        self.source = SourceForm(translator, config.video)
        self.advanced = AdvancedForm(translator, config.advanced)
        self._saved = config.video, config.advanced
        for form in (self.source, self.advanced):
            form.changed.connect(self.save)
            form.changing.connect(self._save_timer.start)
        camera = QWidget()
        rows = QVBoxLayout(camera)
        rows.setContentsMargins(0, 0, 0, MARGIN)
        rows.setSpacing(6)
        rows.addWidget(heading(self._text("source.title")))
        rows.addWidget(self.source)
        rows.addSpacing(14)
        rows.addWidget(heading(self._text("advanced.title")))
        rows.addWidget(self.advanced)
        rows.addSpacing(14)
        rows.addWidget(heading(self._text("settings.configuration")))
        self.locked_note = note(self._text("menu.locked"))
        rows.addWidget(self.locked_note)
        self.open_button = QPushButton(icon("folder"), self._text("menu.open"))
        self.open_button.clicked.connect(partial(self._leave_to, self.open_wanted))
        self.save_as_button = QPushButton(icon("save"), self._text("menu.save_as"))
        self.save_as_button.clicked.connect(partial(self._leave_to, self.save_as_wanted))
        for button in (self.open_button, self.save_as_button):
            button.setMinimumHeight(BUTTON_HEIGHT)
            rows.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)
        self.set_locked(locked)
        self._camera_rows = rows
        rows.addStretch()
        self.rows: list[HeadRow] = []
        self.calibrate_rows: list[HeadRow] = []
        self._is_narrow = False
        heads, self._list_rows = _list_page()
        calibrate, self._calibrate_list_rows = _list_page()
        self._pages = QStackedWidget()
        self._pages.addWidget(scrolling_page(camera))
        self._pages.addWidget(scrolling_page(heads))
        self._pages.addWidget(scrolling_page(calibrate))
        body = QVBoxLayout(self)
        # At the right and at the bottom, the pages reach to the edge: they scroll.
        body.setContentsMargins(MARGIN, 0, 0, 0)
        body.setSpacing(20)
        top = QVBoxLayout()
        top.setContentsMargins(0, 0, MARGIN, 0)
        top.setSpacing(2)
        top.addWidget(holder)
        body.addLayout(top)
        self.description = note("")
        """What the page is for. A moving head has the place for its error instead."""
        self.description.setAlignment(Qt.AlignmentFlag.AlignTop)
        top.addWidget(self.description)
        self.error = QLabel()
        self.error.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.error.setStyleSheet(f"color: {WARNING}; font-weight: bold")
        self.error.setWordWrap(True)
        top.addWidget(self.error)
        body.addWidget(self._pages, 1)

        for button, key in ((self.add_button, "heads.add"), (self.delete_button, "heads.delete")):
            button.setToolTip(self._text(key))
            button.setAccessibleName(self._text(key))
        self._page = Page.CAMERA
        self._show(Page.CAMERA if locked and page is Page.HEADS else page)

    def resizeEvent(self, event: QResizeEvent) -> None:
        """In a narrow window, some buttons show only their icons."""
        super().resizeEvent(event)
        self._fit_description()
        narrow = self.width() < NARROW
        if narrow == self._is_narrow:
            return
        self._is_narrow = narrow
        self._show_path(self._page)
        self.add_button.setText("" if narrow else self._text("heads.add"))
        self.delete_button.setText("" if narrow else self._text("heads.delete"))

    def _fit_description(self) -> None:
        """As high as the longest text, so that all pages start at the same height."""
        self.description.ensurePolished()
        room = QRect(0, 0, self.width() - 2 * MARGIN, MAX_WIDTH)
        metrics, wrap = self.description.fontMetrics(), Qt.TextFlag.TextWordWrap
        texts = [self._text(key) for key in DESCRIPTIONS.values()]
        height = max(metrics.boundingRect(room, wrap, text).height() for text in texts)
        self.description.setFixedHeight(height)
        self.error.setMinimumHeight(height)

    @property
    def page(self) -> Page:
        return self._page

    @property
    def form(self) -> HeadForm | None:
        """The opened moving head."""
        return self._form

    def set_locked(self, locked: bool) -> None:
        """Can change while the settings are open: released washes still fade out for a while."""
        self.open_button.setEnabled(not locked)
        self.locked_note.setVisible(locked)

    def add_to_camera_page(self, form: QWidget) -> None:
        """At its end, before the free space."""
        self._camera_rows.insertWidget(self._camera_rows.count() - 1, form)

    def open_head(self, index: int | None) -> None:
        """Edit a moving head, or create one."""
        self._close_form()
        self._edited = index
        head = None if index is None else self._heads[index]
        taken = [other.name for i, other in enumerate(self._heads) if i != index]
        self._form = HeadForm(self._translator, self._profiles, head, taken)
        self._form.addresses_wanted.connect(partial(self._show, Page.ADDRESSES))
        self._form.changed.connect(self.save)
        self._form.changing.connect(self._save_timer.start)
        self._form_pages = scrolling_page(self._form), scrolling_page(self._form.address_page)
        for page in self._form_pages:
            self._pages.addWidget(page)
        self._show(Page.HEAD)
        if index is None:
            self._form.name.setFocus()

    def save(self) -> bool:
        """Report what has changed. Returns whether the values could be used."""
        self._save_timer.stop()
        if self._page is Page.CAMERA:
            self._save_camera()
            return True
        return self._save_head()

    def ask_to_discard(self) -> bool:
        """`False`: stay here."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(self._text("settings.title"))
        box.setText(self._text("settings.not_saved", problem=self.error.text()))
        drop = box.addButton(self._text("settings.drop"), QMessageBox.ButtonRole.DestructiveRole)
        stay = box.addButton(self._text("settings.stay"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(stay)
        box.setEscapeButton(stay)
        box.exec()
        clicked = box.clickedButton()
        box.deleteLater()
        return clicked is drop

    def step_back(self) -> None:
        """One page back."""
        if self._page is Page.ADDRESSES:
            self._show(Page.HEAD)
        elif self._page is Page.HEAD:
            self.go(Page.HEADS)
        else:
            self.leave()

    def leave(self) -> bool:
        """Back to the picture, unless the operator wants to stay because of values that cannot
        be used."""
        if not self._may_leave():
            return False
        self.closed.emit()
        return True

    def _leave_to(self, wanted: SignalInstance) -> None:
        if self._may_leave():
            wanted.emit()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.step_back()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.save()
        else:
            super().keyPressEvent(event)

    def go(self, page: Page) -> None:
        if page is not self._page and self._may_leave():
            self._show(page)

    def _may_leave(self) -> bool:
        """Nothing that was changed gets lost unnoticed."""
        if not self.save():
            return self.ask_to_discard()
        if self._page is Page.CAMERA and not self.source.is_complete:
            self.source.show_source(self._saved[0])
        return True

    def _save_camera(self) -> None:
        # What was not changed keeps its exact value from the file.
        source, advanced = self._saved
        if self.source.is_changed and self.source.is_complete:
            source = self.source.source()
            self.source.mark_saved()
        if self.advanced.is_changed:
            advanced = self.advanced.settings()
            self.advanced.mark_saved()
        if (source, advanced) != self._saved:
            self._saved = source, advanced
            self.camera_saved.emit(source, advanced)

    def _save_head(self) -> bool:
        self.error.clear()
        if self._form is None or not self._form.is_changed:
            return True
        try:
            head = self._form.head()
        except InvalidDevice as error:
            self.error.setText(self._text(f"head.error.{error.key}"))
            return False
        self._form.mark_saved()
        at = len(self._heads) if self._edited is None else self._edited
        self._edited = at
        if head != next(iter(self._heads[at : at + 1]), None):
            self._change((*self._heads[:at], head, *self._heads[at + 1 :]))
        if self._page is Page.HEAD:
            # Only the text: a click on the path that has caused this must still find its button.
            self.title.setText(head.name)
            self.title.setToolTip(head.name)
            self.delete_button.show()
        return True

    def _delete(self) -> None:
        at = self._edited
        if at is None:
            return
        question = self._text("heads.confirm_delete", name=self._heads[at].name)
        answer = QMessageBox.question(self, self._text("heads.title"), question)
        if answer == QMessageBox.StandardButton.Yes:
            self._change((*self._heads[:at], *self._heads[at + 1 :]))
            self._show(Page.HEADS)

    def _change(self, heads: tuple[MovingHead, ...]) -> None:
        self._heads = heads
        self.heads_changed.emit(heads)

    def _close_form(self) -> None:
        self._save_timer.stop()
        self._form = None
        self._edited = None
        for page in self._form_pages:
            self._pages.removeWidget(page)
            page.deleteLater()
        self._form_pages = ()

    def _show(self, page: Page) -> None:
        if page in (Page.CAMERA, Page.HEADS, Page.CALIBRATE):
            self._close_form()
        if page is Page.HEADS:
            self._fill_list()
        elif page is Page.CALIBRATE:
            self._fill_calibrate_list()
        self._page = page
        self.save()  # Also shows what is wrong.
        # Always there for a moving head: nothing may move below the mouse pointer when a text
        # appears during a click.
        self.error.setVisible(self._form is not None)
        self.description.setVisible(page in DESCRIPTIONS)
        if page in DESCRIPTIONS:
            self.description.setText(self._text(DESCRIPTIONS[page]))
        self._pages.setCurrentIndex(list(Page).index(page))
        self._show_path(page)
        self.add_button.setVisible(page is Page.HEADS)
        self.delete_button.setVisible(page is Page.HEAD and self._edited is not None)

    def _show_path(self, page: Page) -> None:
        """Where the operator is. The steps before are buttons."""
        _clear(self._path)
        heads = self._text("menu.heads")
        if page is Page.CAMERA:
            steps, last = [], self._text("settings.camera")
        elif page is Page.HEADS:
            steps, last = [], heads
        elif page is Page.CALIBRATE:
            steps, last = [], self._text("menu.calibration")
        else:
            at = self._edited
            name = self._text("head.new") if at is None else self._heads[at].name
            steps: list[tuple[str, Callable[[], object]]] = [(heads, partial(self.go, Page.HEADS))]
            last = name
            if page is Page.ADDRESSES:
                if self._is_narrow:  # The way to the list is also in the toolbar.
                    steps = []
                    name = name if len(name) <= SHORT_NAME else name[: SHORT_NAME - 1] + "…"
                steps.append((name, partial(self._show, Page.HEAD)))
                last = self._text("head.addresses")
        for text, action in steps:
            button = QPushButton(text)
            set_property(button, "step", True)
            button.clicked.connect(action)
            self._path.addWidget(button)
            arrow = QLabel("›")
            set_property(arrow, "title", True)
            self._path.addWidget(arrow)
        self.title = ShortLabel(last)
        self.title.setToolTip(last)
        set_property(self.title, "title", True)
        self._path.addWidget(self.title, 1)

    def _fill_calibrate_list(self) -> None:
        _clear(self._calibrate_list_rows)
        self.calibrate_rows = self._make_rows("calibrate", "calibration.title")
        for row, head in zip(self.calibrate_rows, self._heads, strict=True):
            row.opened.connect(partial(self.calibrate_wanted.emit, head.name))
            self._calibrate_list_rows.addWidget(row)
        self._calibrate_list_rows.addStretch()

    def _fill_list(self) -> None:
        _clear(self._list_rows)
        self.rows = self._make_rows("edit", "heads.edit")
        for index, row in enumerate(self.rows):
            row.opened.connect(partial(self.open_head, index))
            row.state.setHidden(row.is_calibrated)  # Only what is missing.
            self._list_rows.addWidget(row)
        if not self._heads:
            self._list_rows.addWidget(note(self._text("heads.none")))
        self._list_rows.addStretch()

    def _make_rows(self, symbol: str, action: str) -> list[HeadRow]:
        return [
            HeadRow(
                self._translator,
                head,
                HEAD_COLOURS[index % len(HEAD_COLOURS)],
                symbol,
                self._text(action, name=head.name),
            )
            for index, head in enumerate(self._heads)
        ]


def _list_page() -> tuple[QWidget, QVBoxLayout]:
    page = QWidget()
    rows = QVBoxLayout(page)
    rows.setContentsMargins(0, 0, 0, MARGIN)
    rows.setSpacing(8)
    return page, rows


def _clear(layout: QLayout) -> None:
    while (item := layout.takeAt(0)) is not None:
        widget = item.widget()
        if widget is not None:
            widget.hide()
            widget.deleteLater()
