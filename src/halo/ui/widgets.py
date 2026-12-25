"""Small parts that several dialogs use."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QSlider

from halo.ui.i18n import Translator
from halo.ui.icons import icon


def ok_cancel(dialog: QDialog, translator: Translator) -> QDialogButtonBox:
    """The buttons OK and Cancel, in the language of Halo instead of the one of the system."""
    box = QDialogButtonBox()
    ok = box.addButton(translator.text("dialog.ok"), QDialogButtonBox.ButtonRole.AcceptRole)
    ok.setDefault(True)
    ok.setIcon(icon("check"))
    cancel = box.addButton(translator.text("dialog.cancel"), QDialogButtonBox.ButtonRole.RejectRole)
    cancel.setIcon(icon("cancel"))
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    return box


def slider_box(
    low: float, high: float, value: float, suffix: str, decimals: int = 1
) -> tuple[QSlider, QDoubleSpinBox]:
    """A slider and a number box that always show the same value. The box has the exact one."""
    steps = 10**decimals
    slider = QSlider(Qt.Orientation.Horizontal)
    slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    slider.setRange(round(low * steps), round(high * steps))
    box = QDoubleSpinBox()
    box.setDecimals(decimals)
    box.setSuffix(suffix)
    box.setRange(low, high)

    def show_in_slider(value: float) -> None:
        slider.blockSignals(True)
        slider.setValue(round(value * steps))
        slider.blockSignals(False)

    def take_from_slider(position: int) -> None:
        box.setValue(position / steps)

    slider.valueChanged.connect(take_from_slider)
    box.valueChanged.connect(show_in_slider)
    box.setValue(value)
    show_in_slider(box.value())
    return slider, box
