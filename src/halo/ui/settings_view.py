"""The settings: the camera, the detection and the moving heads, in the place of the picture."""

from collections.abc import Callable, Mapping
from enum import Enum, auto
from functools import partial

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import (
    QColor,
    QIcon,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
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
from halo.ui.theme import ACCENT, CAUTION, DARK_TEXT, GOOD, HEAD_COLOURS, WARNING
from halo.ui.widgets import MAX_WIDTH, heading, note, scrolling, set_property

BUTTON_HEIGHT = 44


class Page(Enum):
    CAMERA = auto()
    HEADS = auto()
    HEAD = auto()
    """One moving head."""
    ADDRESSES = auto()


SIDE_WIDTH = 232
NARROW = 760
CONTENT_WIDTH = 960
"""In a wide window, longer rows would be hard to read."""
SHORT_NAME = 22


class NavigationButton(QPushButton):
    """The current one has a straight mark on its left."""

    def __init__(self, shape: str, text: str) -> None:
        super().__init__(icon(shape), text)
        set_property(self, "navigation", True)
        self.setMinimumHeight(BUTTON_HEIGHT)

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        if self.property("current"):
            QPainter(self).fillRect(3, (self.height() - 18) // 2, 3, 18, QColor(ACCENT))


class HeadRow(QFrame):
    """One moving head in the list. A click beside the buttons also opens it."""

    opened = Signal()

    def __init__(self, translator: Translator, head: MovingHead, colour: str) -> None:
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
            self.state = QLabel(text("card.not_calibrated"))
            self.state.setStyleSheet(f"color: {CAUTION}")
        else:
            self.state = QLabel(text("heads.points", count=len(head.points)))
            self.state.setStyleSheet(f"color: {GOOD}")
        self._calibrate_text = text("menu.calibration")
        self.calibrate_button = QPushButton(self._calibrate_text)
        self.calibrate_button.setToolTip(self._calibrate_text)
        self.calibrate_button.setAccessibleName(f"{self._calibrate_text}: {head.name}")
        self.edit_button = QPushButton(icon("next"), "")
        self.edit_button.setToolTip(text("heads.edit", name=head.name))
        self.edit_button.setAccessibleName(text("heads.edit", name=head.name))
        self.edit_button.clicked.connect(self.opened)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 8, 8, 8)
        layout.setSpacing(12)
        layout.addWidget(colour_bar(colour, 36))
        layout.addLayout(texts, 1)
        layout.addWidget(self.state)
        for button in (self.calibrate_button, self.edit_button):
            set_property(button, "quiet", True)
            layout.addWidget(button)

    def set_narrow(self, narrow: bool) -> None:
        """Leaves more room for the name."""
        self.calibrate_button.setText("" if narrow else self._calibrate_text)
        self.calibrate_button.setIcon(icon("calibrate") if narrow else QIcon())

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        inside = self.rect().contains(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton and inside:
            self.opened.emit()


class SettingsView(QWidget):
    """Nothing changes before "Save". The list of the moving heads reports every change at once."""

    closed = Signal()
    """Back to the picture."""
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
        self.setMinimumSize(400, 460)

        leave = self._text("settings.leave")
        self.back_button = QPushButton(icon("previous"), leave)
        self.back_button.setToolTip(leave)
        self.back_button.setAccessibleName(leave)
        set_property(self.back_button, "navigation", True)
        self.back_button.clicked.connect(self.leave)

        self.camera_button = NavigationButton("camera", self._text("settings.camera"))
        self.heads_button = NavigationButton("head", self._text("menu.heads"))
        self.camera_button.clicked.connect(partial(self.go, Page.CAMERA))
        self.heads_button.clicked.connect(partial(self.go, Page.HEADS))
        navigation = QVBoxLayout()
        navigation.setContentsMargins(12, 20, 12, 12)
        navigation.setSpacing(4)
        title = heading(self._text("settings.title"))
        title.setContentsMargins(12, 12, 0, 12)
        title.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self._top = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        self._top.setSpacing(4)
        self._top.addWidget(self.back_button)
        self._top.addWidget(title)
        self._buttons = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        self._buttons.setSpacing(4)
        self._buttons.addWidget(self.camera_button)
        self._buttons.addWidget(self.heads_button)
        self._top.addLayout(self._buttons, 1)
        navigation.addLayout(self._top)
        self._locked_note = note(self._text("menu.locked"))
        self._locked_note.setContentsMargins(12, 4, 0, 0)
        navigation.addWidget(self._locked_note)
        self.set_locked(locked)
        navigation.addStretch(1)
        self._navigation = navigation
        self._navigation_title = title
        self._side = QWidget()
        self._side.setFixedWidth(SIDE_WIDTH)
        self._side.setLayout(navigation)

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
        head.setContentsMargins(0, 0, 8, 0)

        self.source = SourceForm(translator, config.video)
        self.advanced = AdvancedForm(translator, config.advanced)
        self._saved = config.video, config.advanced
        camera = QWidget()
        rows = QVBoxLayout(camera)
        rows.setContentsMargins(0, 0, 8, 16)
        rows.setSpacing(6)
        rows.addWidget(heading(self._text("source.title")))
        rows.addWidget(self.source)
        rows.addSpacing(14)
        rows.addWidget(heading(self._text("advanced.title")))
        rows.addWidget(self.advanced)
        rows.addStretch()
        self._list = QWidget()
        self.rows: list[HeadRow] = []
        self._is_narrow = False
        self._list_rows = QVBoxLayout(self._list)
        self._list_rows.setContentsMargins(0, 0, 8, 16)
        self._list_rows.setSpacing(8)
        self._pages = QStackedWidget()
        self._pages.addWidget(scrolling(camera))
        self._pages.addWidget(scrolling(self._list))
        self._body = body = QVBoxLayout()
        body.setContentsMargins(20, 16, 24, 0)
        body.setSpacing(12)
        body.addWidget(holder)
        body.addWidget(self._pages, 1)

        self.error = QLabel()
        self.error.setStyleSheet(f"color: {WARNING}; font-weight: bold")
        self.error.setWordWrap(True)
        self.cancel_button = QPushButton()
        self.cancel_button.clicked.connect(self.step_back)
        self.save_button = QPushButton(icon("check", DARK_TEXT), self._text("settings.save"))
        set_property(self.save_button, "primary", True)
        self.save_button.clicked.connect(self.save)
        foot = QFrame()
        foot.setObjectName("foot")
        foot_row = QHBoxLayout(foot)
        foot_row.setContentsMargins(32, 12, 32, 12)
        foot_row.addWidget(self.error, 1)
        foot_row.addWidget(self.cancel_button)
        foot_row.addWidget(self.save_button)
        for button in (self.cancel_button, self.save_button):
            button.setMinimumHeight(BUTTON_HEIGHT)

        self._foot_row = foot_row
        self._middle = middle = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        middle.setSpacing(0)
        middle.addWidget(self._side)
        column = QWidget()
        column.setMaximumWidth(CONTENT_WIDTH)
        rows = QVBoxLayout(column)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(0)
        rows.addLayout(body, 1)
        middle.addWidget(column, 1)
        middle.addStretch()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(middle, 1)
        layout.addWidget(foot)
        for button, key in ((self.add_button, "heads.add"), (self.delete_button, "heads.delete")):
            button.setToolTip(self._text(key))
            button.setAccessibleName(self._text(key))
        self._page = Page.CAMERA
        self._show(page if page is Page.CAMERA or not locked else Page.CAMERA)

    def resizeEvent(self, event: QResizeEvent) -> None:
        """In a narrow window, the pages are chosen above and not beside the settings."""
        super().resizeEvent(event)
        narrow = self.width() < NARROW
        side = 12 if narrow else 32
        beside = 0 if narrow else max(0, self.width() - SIDE_WIDTH - CONTENT_WIDTH)
        self._foot_row.setContentsMargins(side, 12, beside + side, 12)
        if narrow == self._is_narrow:
            return
        self._is_narrow = narrow
        across, down = QBoxLayout.Direction.LeftToRight, QBoxLayout.Direction.TopToBottom
        self._middle.setDirection(down if narrow else across)
        self._top.setDirection(across if narrow else down)
        self._buttons.setDirection(across if narrow else down)
        self.back_button.setText("" if narrow else self._text("settings.leave"))
        self.back_button.setMaximumWidth(BUTTON_HEIGHT if narrow else MAX_WIDTH)
        self._navigation_title.setHidden(narrow)
        self._navigation.setContentsMargins(12, 12 if narrow else 20, 12, 0 if narrow else 12)
        self._side.setMinimumWidth(0 if narrow else SIDE_WIDTH)
        self._side.setMaximumWidth(MAX_WIDTH if narrow else SIDE_WIDTH)
        self._body.setContentsMargins(*((12, 8, 4, 0) if narrow else (20, 16, 24, 0)))
        self._show_path(self._page)
        for row in self.rows:
            row.set_narrow(narrow)
        self.add_button.setText("" if narrow else self._text("heads.add"))
        self.delete_button.setText("" if narrow else self._text("heads.delete"))

    @property
    def page(self) -> Page:
        return self._page

    @property
    def form(self) -> HeadForm | None:
        """The opened moving head."""
        return self._form

    def set_locked(self, locked: bool) -> None:
        """Can change while the settings are open: released washes still fade out for a while."""
        self.heads_button.setEnabled(not locked)
        self._locked_note.setVisible(locked)

    def open_head(self, index: int | None) -> None:
        """Edit a moving head, or create one."""
        self._close_form()
        self._edited = index
        head = None if index is None else self._heads[index]
        taken = [other.name for i, other in enumerate(self._heads) if i != index]
        self._form = HeadForm(self._translator, self._profiles, head, taken)
        self._form.addresses_wanted.connect(partial(self._show, Page.ADDRESSES))
        self._form_pages = scrolling(self._form), scrolling(self._form.address_page)
        for page in self._form_pages:
            self._pages.addWidget(page)
        self._show(Page.HEAD)
        if index is None:
            self._form.name.setFocus()

    def save(self) -> bool:
        """Returns whether the values could be used."""
        if self._page is Page.CAMERA:
            self._save_camera()
            self.closed.emit()
            return True
        if not self._save_head():
            return False
        self._show(Page.HEADS)
        return True

    def ask_to_save(self) -> bool | None:
        """`None`: stay here."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(self._text("settings.title"))
        box.setText(self._text("settings.unsaved"))
        save = box.addButton(self._text("settings.save"), QMessageBox.ButtonRole.AcceptRole)
        drop = box.addButton(self._text("settings.drop"), QMessageBox.ButtonRole.DestructiveRole)
        stay = box.addButton(self._text("dialog.cancel"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(save)
        box.setEscapeButton(stay)
        box.exec()
        clicked = box.clickedButton()
        box.deleteLater()
        return True if clicked is save else False if clicked is drop else None

    def step_back(self) -> None:
        """One page back, without saving."""
        if self._page is Page.ADDRESSES:
            self._show(Page.HEAD)
        elif self._page is Page.HEAD:
            self._show(Page.HEADS)
        else:
            self.closed.emit()

    def leave(self) -> bool:
        """Back to the picture, unless the operator wants to stay because of unsaved changes."""
        if not self._may_leave():
            return False
        self.closed.emit()
        return True

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.step_back()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self._page is not Page.HEADS:
            self.save()
        else:
            super().keyPressEvent(event)

    def go(self, page: Page) -> None:
        if page is not self._page and self._may_leave():
            self._show(page)

    def _may_leave(self) -> bool:
        """Nothing that was changed gets lost unnoticed."""
        if self._page is Page.CAMERA:
            changed = self.source.is_changed or self.advanced.is_changed
        else:
            changed = self._form is not None and self._form.is_changed
        if not changed:
            return True
        answer = self.ask_to_save()
        if answer is None:
            return False
        if self._page is not Page.CAMERA:
            return not answer or self._save_head()
        if answer:
            self._save_camera()
        else:
            self.source.show_source(self._saved[0])
            self.advanced.show_settings(self._saved[1])
        return True

    def _save_camera(self) -> None:
        # What was not changed keeps its exact value from the file.
        source, advanced = self._saved
        if self.source.is_changed:
            source = self.source.source()
        if self.advanced.is_changed:
            advanced = self.advanced.settings()
        if (source, advanced) != self._saved:
            self._saved = source, advanced
            self.camera_saved.emit(source, advanced)
        self.source.show_source(source)
        self.advanced.show_settings(advanced)

    def _save_head(self) -> bool:
        assert self._form is not None
        try:
            head = self._form.head()
        except InvalidDevice as error:
            self._show(Page.ADDRESSES if error.key == "address" else Page.HEAD)
            self.error.setText(self._text(f"head.error.{error.key}"))
            return False
        if self._edited is None:
            self._change((*self._heads, head))
        elif head != self._heads[self._edited]:
            at = self._edited
            self._change((*self._heads[:at], head, *self._heads[at + 1 :]))
        self._close_form()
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

    def _calibrate(self, name: str) -> None:
        self.calibrate_wanted.emit(name)

    def _close_form(self) -> None:
        self._form = None
        self._edited = None
        for page in self._form_pages:
            self._pages.removeWidget(page)
            page.deleteLater()
        self._form_pages = ()

    def _show(self, page: Page) -> None:
        if page in (Page.CAMERA, Page.HEADS):
            self._close_form()
        if page is Page.HEADS:
            self._fill_list()
        self._page = page
        self.error.clear()
        self._pages.setCurrentIndex(list(Page).index(page))
        for button, on in (
            (self.camera_button, page is Page.CAMERA),
            (self.heads_button, page is not Page.CAMERA),
        ):
            set_property(button, "current", on)
        self._show_path(page)
        self.add_button.setVisible(page is Page.HEADS)
        self.delete_button.setVisible(page is Page.HEAD and self._edited is not None)
        self.save_button.setVisible(page is not Page.HEADS)
        key = {Page.HEADS: "dialog.close", Page.ADDRESSES: "settings.back"}
        self.cancel_button.setText(self._text(key.get(page, "dialog.cancel")))

    def _show_path(self, page: Page) -> None:
        """Where the operator is. The steps before are buttons."""
        while (item := self._path.takeAt(0)) is not None:
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        heads = self._text("menu.heads")
        if page is Page.CAMERA:
            steps, last = [], self._text("settings.camera")
        elif page is Page.HEADS:
            steps, last = [], heads
        else:
            at = self._edited
            name = self._text("head.new") if at is None else self._heads[at].name
            steps: list[tuple[str, Callable[[], object]]] = [(heads, partial(self.go, Page.HEADS))]
            last = name
            if page is Page.ADDRESSES:
                if self._is_narrow:  # The way to the list is also in the navigation above.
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
        title = ShortLabel(last)
        title.setToolTip(last)
        set_property(title, "title", True)
        self._path.addWidget(title, 1)

    def _fill_list(self) -> None:
        while (item := self._list_rows.takeAt(0)) is not None:
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        self.rows = []
        for index, head in enumerate(self._heads):
            row = HeadRow(self._translator, head, HEAD_COLOURS[index % len(HEAD_COLOURS)])
            row.opened.connect(partial(self.open_head, index))
            row.calibrate_button.clicked.connect(partial(self._calibrate, head.name))
            row.set_narrow(self._is_narrow)
            self.rows.append(row)
            self._list_rows.addWidget(row)
        if not self._heads:
            self._list_rows.addWidget(note(self._text("heads.none")))
        self._list_rows.addStretch()
