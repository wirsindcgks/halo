"""The settings of one moving head."""

from collections.abc import Collection, Mapping
from dataclasses import fields, replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from halo.core.devices import Addresses, InvalidDevice, MovingHead, Range
from halo.outputs.profile import OscProfile
from halo.ui.i18n import Translator
from halo.ui.icons import icon
from halo.ui.theme import MARGIN
from halo.ui.widgets import Switch, WheelBlocker, heading, note, setting, side_by_side

ADDRESSES = tuple(f.name for f in fields(Addresses))
MAX_TIME = 60.0


class HeadForm(QWidget):
    """The OSC addresses are on a page of their own, because only few people change them."""

    addresses_wanted = Signal()
    changed = Signal()
    changing = Signal()
    """A number, which may still change further."""

    def __init__(
        self,
        translator: Translator,
        profiles: Mapping[str, OscProfile],
        head: MovingHead | None,
        taken: Collection[str],
    ) -> None:
        """`head` is `None` for a new one. `taken`: the names of the others."""
        super().__init__()
        self._text = translator.text
        self._profiles = profiles
        self._taken = taken
        self._old = head
        start = head or MovingHead("?", profile=next(iter(profiles), ""))
        self._rows = _rows(self)
        self._rows.addWidget(heading(self._text("head.device")))
        self.name = QLineEdit("" if head is None else head.name)
        self._add("name", self.name, 260)
        self.ranges: dict[str, tuple[QDoubleSpinBox, QDoubleSpinBox]] = {}
        for key, limits in (
            ("pan", start.pan_range),
            ("tilt", start.tilt_range),
            ("zoom", start.zoom_range),
        ):
            low, high = (_box(-1000, 1000, value, "°", 1) for value in limits)
            self.ranges[key] = low, high
            row = side_by_side(low, QLabel(self._text("head.to")), high)
            detail = self._text("head.zoom_detail") if key == "zoom" else ""
            self._add(f"{key}_range", row, 0, detail)

        self._rows.addSpacing(14)
        self._rows.addWidget(heading(self._text("head.output")))
        self.times: dict[str, QDoubleSpinBox] = {}
        parts: list[QWidget] = []
        for key, seconds in (("pan", start.pan_time), ("tilt", start.tilt_time)):
            box = _box(0, max(MAX_TIME, seconds), seconds, " s", 2)
            box.setSingleStep(0.1)
            box.setSpecialValueText(self._text("head.time_unknown"))
            box.setToolTip(self._text("head.time_tip"))
            name = self._text(f"calibration.{key}")
            box.setAccessibleName(f"{self._text('head.times')}: {name}")
            self.times[key] = box
            parts += [QLabel(name), box]
        self._add("times", side_by_side(*parts), 0, self._text("head.times_detail"))
        self.invert_pan = Switch(self._text("head.invert_pan"))
        self.invert_pan.setChecked(start.invert_pan)
        self._add("invert_pan", self.invert_pan)
        self.invert_tilt = Switch(self._text("head.invert_tilt"))
        self.invert_tilt.setChecked(start.invert_tilt)
        self._add("invert_tilt", self.invert_tilt)
        self.profile = QComboBox()
        self.profile.setMinimumWidth(170)
        self.profile.addItems(list(profiles))
        if start.profile not in profiles:
            self.profile.addItem(start.profile)
        self.profile.setCurrentText(start.profile)
        self.address_button = QPushButton(icon("next"), self._text("head.addresses"))
        self.address_button.clicked.connect(self.addresses_wanted)
        row = side_by_side(self.profile, self.address_button)
        self._add("profile", row, 0, self._text("head.profile_detail"))
        self.dimmer = QComboBox()
        self.dimmer.setMinimumWidth(170)
        self.dimmer.addItems([self._text("head.dimmer_halo"), self._text("head.dimmer_external")])
        self.dimmer.setCurrentIndex(int(start.external_dimmer))
        self._add("dimmer", self.dimmer, 0, self._text("head.dimmer_detail"))
        self._rows.addStretch()

        self.address_page = QWidget()
        address_rows = _rows(self.address_page)
        address_rows.addWidget(note(self._text("head.addresses_note")))
        address_rows.addSpacing(8)
        self.addresses: dict[str, QLineEdit] = {}
        for key in ADDRESSES:
            edit = QLineEdit(getattr(start.addresses, key))
            self.addresses[key] = edit
            address_rows.addWidget(setting(self._text(f"head.address_{key}"), edit, 380))
        address_rows.addStretch()
        self._show_dimmer()
        self.dimmer.currentIndexChanged.connect(self._show_dimmer)
        self._filled_in = self._template()
        self.name.textChanged.connect(self._fill_in)
        self.profile.currentTextChanged.connect(self._fill_in)
        self.mark_saved()
        for edit in (self.name, *self.addresses.values()):
            edit.editingFinished.connect(self.changed)
        for box in (*sum(self.ranges.values(), ()), *self.times.values()):
            box.valueChanged.connect(self.changing)
        for switch in (self.invert_pan, self.invert_tilt):
            switch.toggled.connect(self.changed)
        for choice in (self.profile, self.dimmer):
            choice.currentIndexChanged.connect(self.changed)
        WheelBlocker(self)

    def mark_saved(self) -> None:
        self._start = self._values()

    @property
    def is_changed(self) -> bool:
        return self._values() != self._start

    def head(self) -> MovingHead:
        """Raises `InvalidDevice` when the values cannot be used."""
        name = self.name.text().strip()
        if name in self._taken:
            raise InvalidDevice("name_used", name)
        # Replacing keeps what this page does not show, such as the calibration.
        return replace(
            self._old or MovingHead("?"),
            name=name,
            pan_range=self._range("pan"),
            tilt_range=self._range("tilt"),
            zoom_range=self._range("zoom"),
            pan_time=self.times["pan"].value(),
            tilt_time=self.times["tilt"].value(),
            invert_pan=self.invert_pan.isChecked(),
            invert_tilt=self.invert_tilt.isChecked(),
            external_dimmer=self._external_dimmer,
            profile=self.profile.currentText(),
            addresses=Addresses(
                **{key: edit.text().strip() for key, edit in self.addresses.items()}
            ),
        )

    def _add(self, key: str, control: QWidget, width: int = 0, detail: str = "") -> None:
        self._rows.addWidget(setting(self._text(f"head.{key}"), control, width, detail))

    def _values(self) -> tuple[object, ...]:
        """All inputs, also when they cannot be used."""
        return (
            self.name.text(),
            *(self._range(key) for key in self.ranges),
            *(box.value() for box in self.times.values()),
            self.invert_pan.isChecked(),
            self.invert_tilt.isChecked(),
            self._external_dimmer,
            self.profile.currentText(),
            *(edit.text() for edit in self.addresses.values()),
        )

    @property
    def _external_dimmer(self) -> bool:
        return self.dimmer.currentIndex() == 1

    def _show_dimmer(self) -> None:
        """Without the dimmer, its address has no effect."""
        self.addresses["dimmer"].setEnabled(not self._external_dimmer)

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


def _rows(page: QWidget) -> QVBoxLayout:
    rows = QVBoxLayout(page)
    rows.setContentsMargins(0, 0, 0, MARGIN)
    rows.setSpacing(6)
    return rows


def _box(low: float, high: float, value: float, suffix: str, decimals: int) -> QDoubleSpinBox:
    box = QDoubleSpinBox()
    box.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
    box.setAlignment(Qt.AlignmentFlag.AlignRight)
    box.setDecimals(decimals)
    box.setRange(low, high)
    box.setSuffix(suffix)
    box.setValue(value)
    box.setFixedWidth(108)
    return box
