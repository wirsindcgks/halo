"""The calibration mode: maps points in the picture to pan, tilt and zoom of one moving head."""

from dataclasses import replace

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from halo.core.area import MIN_CORNERS, Area, add_corner
from halo.core.calibration import CalibrationError, Interpolator
from halo.core.devices import CalibrationPoint, MovingHead, Range
from halo.core.interfaces import LightOutput, LightValues
from halo.ui.handle_view import HandleView
from halo.ui.i18n import Translator

REPEAT_MS = 100
"""The values are repeated, because a single message can get lost."""
STEP = 1.0
FINE_STEP = 0.1
SLIDER_STEPS = 10
"""Steps of a slider per degree."""


class CalibrationWindow(QDialog):
    """`changed` reports the moving head after every change."""

    changed = Signal(object)

    def __init__(
        self,
        translator: Translator,
        head: MovingHead,
        output: LightOutput,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._text = translator.text
        self._head = head
        self._output = output
        self._selected: int | None = None
        self.setWindowTitle(self._text("calibration.title", name=head.name))
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint)
        self.resize(1200, 720)

        self.view = HandleView()
        self.view.clicked.connect(self._add)
        self.view.pressed.connect(self._select)
        self.view.moved.connect(self._move)

        self.edit_points = QRadioButton(self._text("calibration.edit_points"))
        self.edit_area = QRadioButton(self._text("calibration.edit_area"))
        self.edit_points.setChecked(True)
        self.edit_area.toggled.connect(self._change_mode)

        self.drive = QCheckBox(self._text("calibration.drive"))
        self.drive.toggled.connect(self._switch)
        values = QGridLayout()
        self.pan = self._value_row(values, 0, "pan", head.pan_range, 0.0)
        self.tilt = self._value_row(values, 1, "tilt", head.tilt_range, 0.0)
        self.zoom = self._value_row(values, 2, "zoom", head.zoom_range, sum(head.zoom_range) / 2)
        self.take_button = QPushButton(self._text("calibration.take"))
        self.take_button.clicked.connect(self._take_over)
        self.delete_button = QPushButton(self._text("calibration.delete"))
        self.delete_button.clicked.connect(self._delete)
        self.warning = QLabel()
        self.warning.setStyleSheet("color: #e08000; font-weight: bold")
        close = QPushButton(self._text("dialog.close"))
        close.clicked.connect(self.close)
        for button in (self.take_button, self.delete_button, close):
            button.setAutoDefault(False)

        side = QVBoxLayout()
        side.addWidget(self.edit_points)
        side.addWidget(self.edit_area)
        side.addWidget(self.drive)
        side.addLayout(values)
        side.addWidget(QLabel(self._text("calibration.keys")))
        side.addWidget(self.take_button)
        side.addWidget(self.delete_button)
        side.addWidget(self.warning)
        side.addStretch()
        side.addWidget(QLabel(self._text("calibration.tip_points")))
        side.addWidget(QLabel(self._text("calibration.tip_aim")))
        side.addWidget(QLabel(self._text("calibration.tip_area")))
        side.addWidget(close)
        panel = QWidget()
        panel.setFixedWidth(360)
        panel.setLayout(side)
        for label in panel.findChildren(QLabel):
            label.setWordWrap(True)
        layout = QHBoxLayout(self)
        layout.addWidget(self.view, 1)
        layout.addWidget(panel)

        for key, box, direction in (
            (Qt.Key.Key_Left, self.pan, -1),
            (Qt.Key.Key_Right, self.pan, 1),
            (Qt.Key.Key_Down, self.tilt, -1),
            (Qt.Key.Key_Up, self.tilt, 1),
        ):
            self._shortcut(QKeySequence(key), box, direction * STEP)
            fine = QKeySequence(Qt.KeyboardModifier.ShiftModifier | key)
            self._shortcut(fine, box, direction * FINE_STEP)
        self._repeat = QTimer(self)
        self._repeat.setInterval(REPEAT_MS)
        self._repeat.timeout.connect(self._send)
        self._show()

    def done(self, result: int) -> None:
        self.drive.setChecked(False)
        super().done(result)

    def _value_row(
        self, grid: QGridLayout, row: int, key: str, limits: Range, start: float
    ) -> QDoubleSpinBox:
        slider = QSlider(Qt.Orientation.Horizontal)
        # The arrow keys belong to the wash, not to the slider that was used last.
        slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        box = QDoubleSpinBox()
        box.setDecimals(1)
        box.setSuffix("°")
        box.setRange(*limits)
        slider.setRange(round(limits[0] * SLIDER_STEPS), round(limits[1] * SLIDER_STEPS))

        def show_in_slider(value: float) -> None:
            slider.blockSignals(True)
            slider.setValue(round(value * SLIDER_STEPS))
            slider.blockSignals(False)

        slider.valueChanged.connect(lambda value: box.setValue(value / SLIDER_STEPS))  # pyright: ignore
        box.valueChanged.connect(show_in_slider)
        box.valueChanged.connect(self._send)
        box.setValue(start)
        show_in_slider(box.value())
        grid.addWidget(QLabel(self._text(f"calibration.{key}")), row, 0)
        grid.addWidget(slider, row, 1)
        grid.addWidget(box, row, 2)
        return box

    def _shortcut(self, keys: QKeySequence, box: QDoubleSpinBox, step: float) -> None:
        shortcut = QShortcut(keys, self)
        shortcut.activated.connect(lambda: box.setValue(box.value() + step))

    def _switch(self, on: bool) -> None:
        if on:
            self._send()
            self._repeat.start()
        else:
            self._repeat.stop()
            self._send_values(0.0)
            self._output.release(self._head.name)

    def _send(self) -> None:
        if self.drive.isChecked():
            self._send_values(1.0)

    def _send_values(self, dimmer: float) -> None:
        values = LightValues(self.pan.value(), self.tilt.value(), self.zoom.value(), dimmer)
        self._output.send(self._head.name, values)

    def _change_mode(self) -> None:
        self._selected = None
        self._show()

    def _add(self, x: float, y: float) -> None:
        if self.edit_area.isChecked():
            area = add_corner(self._head.area, x, y)
            self._selected = area.index((x, y))
            self._change(area=area)
        else:
            self._selected = len(self._head.points)
            self._change(points=(*self._head.points, self._point(x, y)))

    def _select(self, index: int) -> None:
        self._selected = index
        if not self.edit_area.isChecked():
            point = self._head.points[index]
            self.pan.setValue(point.pan)
            self.tilt.setValue(point.tilt)
            self.zoom.setValue(point.zoom)
        self._show()

    def _move(self, index: int, x: float, y: float) -> None:
        if self.edit_area.isChecked():
            area = self._head.area
            self._change(area=(*area[:index], (x, y), *area[index + 1 :]))
        else:
            self._replace_point(index, replace(self._head.points[index], x=x, y=y))

    def _take_over(self) -> None:
        if self._selected is not None:
            old = self._head.points[self._selected]
            self._replace_point(self._selected, self._point(old.x, old.y))

    def _delete(self) -> None:
        index, self._selected = self._selected, None
        if index is None:
            return
        points, area = self._head.points, self._head.area
        if self.edit_area.isChecked():
            self._change(area=(*area[:index], *area[index + 1 :]))
        else:
            self._change(points=(*points[:index], *points[index + 1 :]))

    def _point(self, x: float, y: float) -> CalibrationPoint:
        return CalibrationPoint(x, y, self.pan.value(), self.tilt.value(), self.zoom.value())

    def _replace_point(self, index: int, point: CalibrationPoint) -> None:
        points = self._head.points
        self._change(points=(*points[:index], point, *points[index + 1 :]))

    def _change(
        self, points: tuple[CalibrationPoint, ...] | None = None, area: Area | None = None
    ) -> None:
        self._head = replace(
            self._head,
            points=self._head.points if points is None else points,
            area=self._head.area if area is None else area,
        )
        self._show()
        self.changed.emit(self._head)

    def _show(self) -> None:
        points = self._head.points
        in_area_mode = self.edit_area.isChecked()
        if in_area_mode:
            self.view.show_handles(self._head.area, (), self._selected)
        else:
            labels = [f"P {p.pan:.1f}°  T {p.tilt:.1f}°  Z {p.zoom:.1f}°" for p in points]
            self.view.show_handles([(p.x, p.y) for p in points], labels, self._selected)
        self.view.show_area(self._head.area)
        self.take_button.setEnabled(self._selected is not None and not in_area_mode)
        self.delete_button.setEnabled(self._selected is not None)
        self.warning.setText(self._problem())

    def _problem(self) -> str:
        if self.edit_area.isChecked():
            unfinished = 0 < len(self._head.area) < MIN_CORNERS
            return self._text("calibration.area_unfinished") if unfinished else ""
        points = self._head.points
        pans = [p.pan for p in points]
        if pans and max(pans) - min(pans) > 360:
            return self._text("calibration.pan_apart")
        try:
            Interpolator(points, self._head)
        except CalibrationError as error:
            return self._text(f"calibration.error.{error.key}")
        return ""
