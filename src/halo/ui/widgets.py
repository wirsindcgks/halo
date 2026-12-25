"""Small parts that several dialogs use."""

from PySide6.QtWidgets import QDialog, QDialogButtonBox

from halo.ui.i18n import Translator


def ok_cancel(dialog: QDialog, translator: Translator) -> QDialogButtonBox:
    """The buttons OK and Cancel, in the language of Halo instead of the one of the system."""
    box = QDialogButtonBox()
    ok = box.addButton(translator.text("dialog.ok"), QDialogButtonBox.ButtonRole.AcceptRole)
    ok.setDefault(True)
    box.addButton(translator.text("dialog.cancel"), QDialogButtonBox.ButtonRole.RejectRole)
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    return box
