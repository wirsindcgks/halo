"""Dialogs to create, edit and delete moving heads."""

from collections.abc import Collection, Mapping
from dataclasses import fields, replace

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from halo.core.devices import Addresses, InvalidDevice, MovingHead, Range
from halo.outputs.profile import OscProfile
from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.widgets import ok_cancel

ADDRESSES = tuple(f.name for f in fields(Addresses))
MAX_TIME = 60.0


class HeadDialog(QDialog):
    """Edits one moving head. `head` is the result, or `None` when the dialog was cancelled."""

    def __init__(
        self,
        translator: Translator,
        profiles: Mapping[str, OscProfile],
        head: MovingHead | None,
        taken: Collection[str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._text = translator.text
        self._profiles = profiles
        self._taken = taken
        self._old = head
        self.head: MovingHead | None = None
        self.setWindowTitle(self._text("head.title"))
        self.setMinimumWidth(560)
        start = head or MovingHead("?", profile=next(iter(profiles), ""))

        form = QFormLayout(self)
        self.name = QLineEdit("" if head is None else head.name)
        form.addRow(self._text("head.name"), self.name)

        self.ranges: dict[str, tuple[QDoubleSpinBox, QDoubleSpinBox]] = {}
        for key, limits in (
            ("pan", start.pan_range),
            ("tilt", start.tilt_range),
            ("zoom", start.zoom_range),
        ):
            row = QHBoxLayout()
            boxes = (_angle_box(limits[0]), _angle_box(limits[1]))
            row.addWidget(boxes[0])
            row.addWidget(QLabel(self._text("head.to")))
            row.addWidget(boxes[1])
            row.addStretch()
            self.ranges[key] = boxes
            form.addRow(self._text(f"head.{key}_range"), row)
        self.times: dict[str, QDoubleSpinBox] = {}
        for key, seconds in (("pan", start.pan_time), ("tilt", start.tilt_time)):
            box = QDoubleSpinBox()
            box.setRange(0, max(MAX_TIME, seconds))
            box.setSingleStep(0.1)
            box.setSuffix(" s")
            box.setSpecialValueText(self._text("head.time_unknown"))
            box.setValue(seconds)
            box.setToolTip(self._text("head.time_tip"))
            self.times[key] = box
            form.addRow(self._text(f"head.{key}_time"), box)
        self.invert_pan = QCheckBox(self._text("head.invert_pan"))
        self.invert_pan.setChecked(start.invert_pan)
        form.addRow("", self.invert_pan)
        self.invert_tilt = QCheckBox(self._text("head.invert_tilt"))
        self.invert_tilt.setChecked(start.invert_tilt)
        form.addRow("", self.invert_tilt)

        self.profile = QComboBox()
        self.profile.addItems(list(profiles))
        if start.profile not in profiles:
            self.profile.addItem(start.profile)
        self.profile.setCurrentText(start.profile)
        form.addRow(self._text("head.profile"), self.profile)
        self.addresses: dict[str, QLineEdit] = {}
        for key in ADDRESSES:
            self.addresses[key] = QLineEdit(getattr(start.addresses, key))
            form.addRow(self._text(f"head.address_{key}"), self.addresses[key])
        self._filled_in = self._template()
        self.name.textChanged.connect(self._fill_in)
        self.profile.currentTextChanged.connect(self._fill_in)

        self.error = QLabel()
        self.error.setStyleSheet("color: #e05050; font-weight: bold")
        self.error.setWordWrap(True)
        form.addRow(self.error)
        form.addRow(ok_cancel(self, translator))

    def accept(self) -> None:
        try:
            name = self.name.text().strip()
            if name in self._taken:
                raise InvalidDevice("name_used", name)
            # Replacing keeps what this dialog does not show, such as the calibration.
            self.head = replace(
                self._old or MovingHead("?"),
                name=name,
                pan_range=self._range("pan"),
                tilt_range=self._range("tilt"),
                zoom_range=self._range("zoom"),
                pan_time=self.times["pan"].value(),
                tilt_time=self.times["tilt"].value(),
                invert_pan=self.invert_pan.isChecked(),
                invert_tilt=self.invert_tilt.isChecked(),
                profile=self.profile.currentText(),
                addresses=Addresses(
                    **{key: edit.text().strip() for key, edit in self.addresses.items()}
                ),
            )
        except InvalidDevice as error:
            self.error.setText(self._text(f"head.error.{error.key}"))
            return
        super().accept()

    def _range(self, key: str) -> Range:
        low, high = self.ranges[key]
        return low.value(), high.value()

    def _template(self) -> Addresses:
        """The addresses the profile suggests for the current name."""
        profile = self._profiles.get(self.profile.currentText())
        name = self.name.text().strip()
        return profile.addresses(name) if profile is not None and name else Addresses()

    def _fill_in(self) -> None:
        """Update the addresses, except those the operator has edited."""
        template = self._template()
        for key, edit in self.addresses.items():
            if edit.text() in ("", getattr(self._filled_in, key)):
                edit.setText(getattr(template, key))
        self._filled_in = template


def _angle_box(value: float) -> QDoubleSpinBox:
    box = QDoubleSpinBox()
    box.setRange(-1000, 1000)
    box.setDecimals(1)
    box.setSuffix("°")
    box.setValue(value)
    return box


class HeadsDialog(QDialog):
    """The list of the moving heads. Every change is reported at once with `changed`."""

    changed = Signal(object)

    def __init__(
        self,
        translator: Translator,
        profiles: Mapping[str, OscProfile],
        heads: tuple[MovingHead, ...],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._translator = translator
        self._text = translator.text
        self._profiles = profiles
        self._heads = heads
        self.setWindowTitle(self._text("heads.title"))
        self.resize(480, 360)

        self.list = QListWidget()
        self.add_button = QPushButton(icon("add"), self._text("heads.add"))
        self.edit_button = QPushButton(icon("edit"), self._text("heads.edit"))
        self.delete_button = QPushButton(icon("delete"), self._text("heads.delete"))
        close = QPushButton(icon("check"), self._text("dialog.close"))
        self.add_button.clicked.connect(self._add)
        self.edit_button.clicked.connect(self._edit)
        self.list.itemDoubleClicked.connect(self._edit)
        self.delete_button.clicked.connect(self._delete)
        close.clicked.connect(self.accept)

        buttons = QVBoxLayout()
        for button in (self.add_button, self.edit_button, self.delete_button):
            buttons.addWidget(button)
        buttons.addStretch()
        buttons.addWidget(close)
        layout = QHBoxLayout(self)
        layout.addWidget(self.list, 1)
        layout.addLayout(buttons)
        self.list.currentRowChanged.connect(self._update_buttons)
        self._show(0)

    def ask_for_head(self, head: MovingHead | None) -> MovingHead | None:
        taken = [other.name for other in self._heads if other is not head]
        dialog = HeadDialog(self._translator, self._profiles, head, taken, self)
        dialog.exec()
        return dialog.head

    def _add(self) -> None:
        head = self.ask_for_head(None)
        if head is not None:
            self._change((*self._heads, head), len(self._heads))

    def _edit(self) -> None:
        row = self.list.currentRow()
        head = self.ask_for_head(self._heads[row])
        if head is not None:
            self._change((*self._heads[:row], head, *self._heads[row + 1 :]), row)

    def _delete(self) -> None:
        row = self.list.currentRow()
        question = self._text("heads.confirm_delete", name=self._heads[row].name)
        answer = QMessageBox.question(self, self._text("heads.title"), question)
        if answer == QMessageBox.StandardButton.Yes:
            self._change((*self._heads[:row], *self._heads[row + 1 :]), row)

    def _change(self, heads: tuple[MovingHead, ...], row: int) -> None:
        self._heads = heads
        self._show(row)
        self.changed.emit(heads)

    def _show(self, row: int) -> None:
        self.list.clear()
        self.list.addItems([head.name for head in self._heads])
        self.list.setCurrentRow(min(row, len(self._heads) - 1))
        self._update_buttons()

    def _update_buttons(self) -> None:
        selected = self.list.currentRow() >= 0
        self.edit_button.setEnabled(selected)
        self.delete_button.setEnabled(selected)
