"""The calibration mode: maps points in the picture to pan, tilt and zoom of one moving head.
It takes the place of the operation in the main window. The wash is on all the time, unless the
lighting software controls its dimmer."""

from dataclasses import replace

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QResizeEvent, QShortcut
from PySide6.QtWidgets import (
    QBoxLayout,
    QButtonGroup,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from halo.core.area import MIN_CORNERS, Area, closest_edge, crosses_itself
from halo.core.calibration import CalibrationError, Interpolator
from halo.core.devices import CalibrationPoint, MovingHead, Range
from halo.core.interfaces import LightOutput, LightValues
from halo.ui.handle_view import GRAB_DISTANCE, HandleView
from halo.ui.head_card import ShortLabel, colour_bar
from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.theme import ACCENT, CAUTION, GOOD
from halo.ui.widgets import (
    MAX_WIDTH,
    NumberDrag,
    heading,
    note,
    panel,
    scrolling,
    segment,
    set_property,
    slider_box,
)

REPEAT_MS = 100
"""The values are repeated, because a single message can get lost."""
SAVE_MS = 300
"""The values of the selected point are saved when they have not changed for this time."""
SAVED_MS = 1500
"""How long the calibration confirms that they are saved."""
STEP = 1.0
FINE_STEP = 0.1
BUTTON_HEIGHT = 44
SIDE_WIDTH = 336
NARROW = 760
LOW_CONTROLS = 360
"""The height that the controls get at least, if possible."""


class CalibrationView(QWidget):
    """`changed` reports the moving head after every change."""

    changed = Signal(object)
    closed = Signal()

    def __init__(
        self,
        translator: Translator,
        head: MovingHead,
        output: LightOutput,
        colour: str = ACCENT,
    ) -> None:
        super().__init__()
        self._text = translator.text
        self._head = head
        self._output = output
        self._selected: int | None = None
        self._draft: Area | None = None
        """The corners of an area being drawn. The old one stays valid until it is closed."""
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self._save_values)
        self._confirming = False
        self._saved_timer = QTimer(self)
        self._saved_timer.setSingleShot(True)
        self._saved_timer.timeout.connect(self._end_saved)

        self.view = HandleView()
        self.view.clicked.connect(self._add)
        self.view.pressed.connect(self._press)
        self.view.moved.connect(self._move)

        self.edit_points = self._button("calibrate", "calibration.points")
        self.edit_area = self._button("area", "calibration.area")
        group = QButtonGroup(self)
        for button in (self.edit_points, self.edit_area):
            button.setCheckable(True)
            button.setMinimumHeight(0)
            group.addButton(button)
        self.edit_points.setChecked(True)
        self.edit_area.toggled.connect(self._change_mode)

        self._title = heading("")
        self.saved = QLabel()
        self.saved.setStyleSheet(f"color: {GOOD}")
        title_row = QHBoxLayout()
        title_row.addWidget(self._title, 1)
        title_row.addWidget(self.saved)
        values = QGridLayout()
        values.setHorizontalSpacing(12)
        values.setVerticalSpacing(8)
        self.pan = self._value_row(values, 0, "pan", head.pan_range, 0.0)
        self.tilt = self._value_row(values, 1, "tilt", head.tilt_range, 0.0)
        self.zoom = self._value_row(values, 2, "zoom", head.zoom_range, sum(head.zoom_range) / 2)
        for box in (self.pan, self.tilt, self.zoom):
            box.valueChanged.connect(self._take_values)
        self.delete_button = self._button("delete", "calibration.delete")
        set_property(self.delete_button, "quiet", True)
        self.delete_button.clicked.connect(self._delete_point)
        self._point_tip = note("")
        self.dimmer_note = note(self._text("calibration.external_dimmer"))
        self.dimmer_note.setVisible(head.external_dimmer)
        points_page, points = self._page()
        points.addWidget(self.dimmer_note)
        points.addLayout(title_row)
        points.addLayout(values)
        points.addWidget(self.delete_button)
        points.addWidget(self._point_tip)
        points.addWidget(note(self._text("calibration.keys")))
        points.addStretch()

        self.delete_corner_button = self._button("delete", "calibration.delete_corner")
        self.delete_corner_button.clicked.connect(self._delete_corner)
        self.redraw_button = self._button("reset", "calibration.redraw")
        set_property(self.redraw_button, "quiet", True)
        self.redraw_button.clicked.connect(self._redraw)
        self._area_tip = note("")
        area_page, area = self._page()
        area.addWidget(self._area_tip)
        area.addWidget(self.delete_corner_button)
        area.addWidget(self.redraw_button)
        area.addStretch()

        self._pages = QStackedWidget()
        self._pages.addWidget(scrolling(points_page))
        self._pages.addWidget(scrolling(area_page))
        self.warning = QLabel()
        self.warning.setStyleSheet(f"color: {CAUTION}")
        self.warning.setWordWrap(True)
        self._good = QLabel()
        self._good.setStyleSheet(f"color: {GOOD}")
        self._state_icon = QLabel()
        state = QHBoxLayout()
        state.setSpacing(10)
        state.addWidget(self._state_icon, 0, Qt.AlignmentFlag.AlignTop)
        state.addWidget(self.warning, 1)
        state.addWidget(self._good, 1)
        self.done_button = self._button("", "calibration.done")
        self.done_button.clicked.connect(self.finish)

        self.title = ShortLabel(self._text("calibration.title", name=head.name))
        self.title.setStyleSheet("font-size: 18px; font-weight: 600")
        self._top = top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(colour_bar(colour, 28))
        top.addWidget(self.title, 1)
        self._controls = controls = panel()
        controls.setFixedWidth(SIDE_WIDTH)
        self._side = side = QVBoxLayout(controls)
        side.setSpacing(14)
        side.setContentsMargins(20, 16, 20, 20)
        side.addLayout(top)
        side.addWidget(segment((self.edit_points, self.edit_area)))
        side.addLayout(state)
        side.addWidget(self._pages, 1)
        side.addWidget(self.done_button)
        self._layout = layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        layout.addWidget(self.view, 1)
        layout.addWidget(controls)
        self._is_narrow = False
        self.setMinimumSize(400, 480)
        # Otherwise the first button starts with a frame. Also ends typing with a click there.
        self.view.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setFocusProxy(self.view)
        self.view.setFocus()

        for key, box, direction in (
            (Qt.Key.Key_Left, self.pan, -1),
            (Qt.Key.Key_Right, self.pan, 1),
            (Qt.Key.Key_Down, self.tilt, -1),
            (Qt.Key.Key_Up, self.tilt, 1),
        ):
            self._shortcut(QKeySequence(key), box, direction * STEP)
            fine = QKeySequence(Qt.KeyboardModifier.ShiftModifier | key)
            self._shortcut(fine, box, direction * FINE_STEP)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self).activated.connect(self._escape)
        self._repeat = QTimer(self)
        self._repeat.setInterval(REPEAT_MS)
        self._repeat.timeout.connect(self._send)
        self._show()
        self._repeat.start()
        self._send()

    def resizeEvent(self, event: QResizeEvent) -> None:
        """In a narrow window, the controls are below the picture."""
        super().resizeEvent(event)
        narrow = self.width() < NARROW
        across, down = QBoxLayout.Direction.LeftToRight, QBoxLayout.Direction.TopToBottom
        self._layout.setDirection(down if narrow else across)
        self._layout.setStretch(0, 0 if narrow else 1)
        self._layout.setStretch(1, 1 if narrow else 0)
        self._controls.setMinimumWidth(0 if narrow else SIDE_WIDTH)
        self._controls.setMaximumWidth(MAX_WIDTH if narrow else SIDE_WIDTH)
        if narrow != self._is_narrow:
            self._is_narrow = narrow
            # Beside the title, "Done" leaves its row to the values.
            old, new = (self._side, self._top) if narrow else (self._top, self._side)
            old.removeWidget(self.done_button)
            new.addWidget(self.done_button)
            self._side.setSpacing(8 if narrow else 14)
            self._side.setContentsMargins(*((16, 10, 16, 10) if narrow else (20, 16, 20, 20)))
        self.view.setMinimumHeight(180)
        if narrow:
            wanted = min(round(self.width() * 9 / 16), self.height() - LOW_CONTROLS)
            self.view.setFixedHeight(max(wanted, 180))
        else:
            self.view.setMaximumHeight(MAX_WIDTH)

    def finish(self) -> None:
        """The lighting software controls the moving head again. Before that, the wash goes dark, if
        Halo controls its dimmer."""
        if self._repeat.isActive():
            self._repeat.stop()
            self._send_values(0.0)
            self._output.release(self._head.name)
        if self._save_timer.isActive():
            self._save_values()
        self.closed.emit()

    def _button(self, shape: str, key: str) -> QPushButton:
        button = QPushButton(self._text(key))
        if shape:
            button.setIcon(icon(shape))
        button.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # No frame after a click.
        button.setMinimumHeight(BUTTON_HEIGHT)
        return button

    def _page(self) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        return page, layout

    def _value_row(
        self, grid: QGridLayout, row: int, key: str, limits: Range, start: float
    ) -> QDoubleSpinBox:
        slider, box = slider_box(*limits, start, "°")
        NumberDrag(box)
        box.valueChanged.connect(self._send)
        grid.addWidget(QLabel(self._text(f"calibration.{key}")), row, 0)
        grid.addWidget(slider, row, 1)
        grid.addWidget(box, row, 2)
        return box

    def _shortcut(self, keys: QKeySequence, box: QDoubleSpinBox, step: float) -> None:
        shortcut = QShortcut(keys, self)
        shortcut.activated.connect(lambda: box.setValue(box.value() + step))

    def _send(self) -> None:
        if self._repeat.isActive():
            self._send_values(1.0)

    def _send_values(self, dimmer: float) -> None:
        shown = None if self._head.external_dimmer else dimmer
        values = LightValues(self.pan.value(), self.tilt.value(), self.zoom.value(), shown)
        self._output.send(self._head.name, values)

    def _change_mode(self) -> None:
        self._selected = None
        self._pages.setCurrentIndex(int(self.edit_area.isChecked()))
        self._show()

    @property
    def _corners(self) -> Area:
        return self._head.area if self._draft is None else self._draft

    def _add(self, x: float, y: float) -> None:
        if not self.edit_area.isChecked():
            try:
                self._aim(*Interpolator(self._head.points, self._head)(x, y))
            except CalibrationError:
                pass  # The points are not enough yet, so the wash stays where it is.
            self._selected = len(self._head.points)
            self._change(points=(*self._head.points, self._point(x, y)))
        elif self._draft is not None:
            self._selected = len(self._draft)
            self._draft = (*self._draft, (x, y))
            self._show()
        else:
            self._add_to_edge(x, y)

    def _add_to_edge(self, x: float, y: float) -> None:
        """Insert a corner into the edge that was clicked. Clicks elsewhere do nothing."""
        area = self._head.area
        places = [self.view.to_widget(*corner) for corner in area]
        at = self.view.to_widget(x, y)
        index, distance = closest_edge(tuple((p.x(), p.y()) for p in places), at.x(), at.y())
        if distance <= GRAB_DISTANCE:
            self._selected = index + 1
            self._change(area=(*area[: index + 1], (x, y), *area[index + 1 :]))

    def _press(self, index: int) -> None:
        if not self.edit_area.isChecked():
            point = self._head.points[index]
            self._aim(point.pan, point.tilt, point.zoom)
        elif self._draft is not None and index == 0 and len(self._draft) >= MIN_CORNERS:
            self._selected = index
            area, self._draft = self._draft, None
            self._change(area=area)
            return
        self._selected = index
        self._show()

    def _aim(self, pan: float, tilt: float, zoom: float) -> None:
        """Move the wash to another point, without changing the one selected until now."""
        self._selected = None
        self.pan.setValue(pan)
        self.tilt.setValue(tilt)
        self.zoom.setValue(zoom)

    def _move(self, index: int, x: float, y: float) -> None:
        if not self.edit_area.isChecked():
            self._replace_point(index, replace(self._head.points[index], x=x, y=y))
            return
        corners = self._corners
        corners = (*corners[:index], (x, y), *corners[index + 1 :])
        if self._draft is None:
            self._change(area=corners)
        else:
            self._draft = corners
            self._show()

    def _redraw(self) -> None:
        """Draw a new area, or go back to the old one."""
        self._selected = None
        self._draft = () if self._draft is None else None
        self._show()

    def _escape(self) -> None:
        if self.edit_area.isChecked() and self._draft:
            self._draft = None
            self._selected = None
            self._show()
        else:
            self.finish()

    def _take_values(self) -> None:
        """The selected point always has the values of the wash."""
        if self._selected is None or self.edit_area.isChecked():
            return
        points = list(self._head.points)
        old = points[self._selected]
        points[self._selected] = self._point(old.x, old.y)
        self._head = replace(self._head, points=tuple(points))
        self._show()
        self._save_timer.start(SAVE_MS)

    def _save_values(self) -> None:
        self._save_timer.stop()
        self._confirming = True
        self.changed.emit(self._head)
        self._confirming = False

    def show_saved(self) -> None:
        """To be called when a change is saved. Only new values need a confirmation: the other
        changes are visible in the picture."""
        if self._confirming:
            self.saved.setText(self._text("calibration.saved"))
            self._saved_timer.start(SAVED_MS)

    def _end_saved(self) -> None:
        self._saved_timer.stop()
        self.saved.clear()

    def _delete_point(self) -> None:
        index, self._selected = self._selected, None
        if index is not None:
            points = self._head.points
            self._change(points=(*points[:index], *points[index + 1 :]))

    def _delete_corner(self) -> None:
        index, self._selected = self._selected, None
        if index is None:
            return
        corners = (*self._corners[:index], *self._corners[index + 1 :])
        if self._draft is not None:
            self._draft = corners
            self._show()
        else:
            # Two corners are no area any more.
            self._change(area=corners if len(corners) >= MIN_CORNERS else ())

    def _point(self, x: float, y: float) -> CalibrationPoint:
        return CalibrationPoint(x, y, self.pan.value(), self.tilt.value(), self.zoom.value())

    def _replace_point(self, index: int, point: CalibrationPoint) -> None:
        points = self._head.points
        self._change(points=(*points[:index], point, *points[index + 1 :]))

    def _change(
        self, points: tuple[CalibrationPoint, ...] | None = None, area: Area | None = None
    ) -> None:
        self._save_timer.stop()  # This also saves the values.
        self._head = replace(
            self._head,
            points=self._head.points if points is None else points,
            area=self._head.area if area is None else area,
        )
        self._show()
        self.changed.emit(self._head)

    def _show(self) -> None:
        self._end_saved()
        points = self._head.points
        selected = self._selected
        has_area = len(self._head.area) >= MIN_CORNERS
        self.view.area_edge = QColor(GOOD)
        self.view.area_dashed = not self.edit_area.isChecked()
        self.view.area_fill = None if self.view.area_dashed else QColor(127, 224, 163, 30)
        if self.edit_area.isChecked():
            if not has_area and self._draft is None:
                self._draft = ()
            is_open = self._draft is not None
            self.view.show_area(() if is_open else self._head.area)
            self.view.show_corners(self._corners, selected, is_open)
            self._area_tip.setText(self._area_help(is_open, has_area))
            self.redraw_button.setText(
                self._text("dialog.cancel" if is_open else "calibration.redraw")
            )
            self.redraw_button.setIcon(icon("cancel" if is_open else "reset"))
            self.redraw_button.setVisible(has_area)
            count = "" if is_open else self._text("calibration.corners", count=len(self._corners))
        else:
            label = ""
            if selected is not None:
                p = points[selected]
                label = f"P {p.pan:.1f}°  T {p.tilt:.1f}°  Z {p.zoom:.1f}°"
            self.view.show_area(self._head.area)
            self.view.show_points([(p.x, p.y) for p in points], selected, label)
            self._title.setText(
                self._text("calibration.no_point")
                if selected is None
                else self._text("calibration.point", number=selected + 1)
            )
            tip = "tip_points" if selected is None else "tip_aim"
            self._point_tip.setText(self._text(f"calibration.{tip}"))
            count = self._text("calibration.enough", count=len(points))
        self.delete_button.setEnabled(selected is not None)
        self.delete_corner_button.setEnabled(selected is not None)
        problem = self._problem()
        self.warning.setText(problem)
        self.warning.setVisible(bool(problem))
        self._good.setText(count)
        self._good.setVisible(bool(count) and not problem)
        shape, colour = ("warning", CAUTION) if problem else ("check", GOOD)
        self._state_icon.setPixmap(icon(shape, colour).pixmap(18, 18))
        self._state_icon.setVisible(bool(problem or count))

    def _area_help(self, is_open: bool, has_area: bool) -> str:
        if not is_open:
            return self._text("calibration.tip_area")
        still = "calibration.tip_old_area" if has_area else "calibration.tip_no_area"
        return self._text("calibration.tip_draw") + "\n\n" + self._text(still)

    def _problem(self) -> str:
        if self.edit_area.isChecked():
            is_wrong = self._draft is None and crosses_itself(self._head.area)
            return self._text("calibration.area_crosses") if is_wrong else ""
        points = self._head.points
        pans = [p.pan for p in points]
        if pans and max(pans) - min(pans) > 360:
            return self._text("calibration.pan_apart")
        try:
            Interpolator(points, self._head)
        except CalibrationError as error:
            return self._text(f"calibration.error.{error.key}")
        return ""
