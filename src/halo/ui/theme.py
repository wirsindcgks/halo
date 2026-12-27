"""The dark look of all windows. Light windows would dazzle in a dark hall."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

TEXT = "#e8eaf0"
MUTED = "#aeb4c0"
DISABLED = "#6d7380"
DARK_TEXT = "#111318"
"""On coloured buttons."""
WINDOW = "#15171c"
BUTTON = "#2a2e37"
BORDER = "#3d424e"
ACCENT = "#5ab0ff"
GOOD = "#7fe0a3"
LIGHT_ON = "#ffe28a"
WARNING = "#ff8a80"
"""For texts."""
WARNING_BACKGROUND = "#b02020"
LIGHT_OFF = "#a4a9b3"
"""For everything in the picture that belongs to a wash without light."""

HEAD_COLOURS = (
    *("#5ab0ff", "#ffae42", "#6ddc96", "#cf97ff"),
    *("#f2e35c", "#4fe0e0", "#ff94d2", "#b8e34d"),
)
"""One for each moving head, in their order. No red, which is for warnings, and no grey."""

STYLE = f"""
QPushButton, QToolButton {{
    background: {BUTTON}; border: 1px solid {BORDER}; border-radius: 0; padding: 6px 10px;
}}
QPushButton:hover, QToolButton:hover {{ background: #363b46; }}
QPushButton:pressed, QToolButton:pressed {{ background: #434957; }}
QPushButton:focus, QToolButton:focus {{ border-color: {TEXT}; }}
QPushButton:checked, QToolButton:checked {{
    background: {ACCENT}; border-color: {ACCENT}; color: {DARK_TEXT};
}}
QPushButton:disabled, QToolButton:disabled {{ color: {DISABLED}; background: #1d2026; }}
QToolButton::menu-indicator {{ image: none; }}
QToolBar {{ border: none; spacing: 4px; padding: 4px; }}
QToolBar QToolButton {{ background: transparent; border-color: transparent; }}
QToolBar QToolButton:disabled {{ background: transparent; }}
QToolBar QToolButton:hover {{ background: {BUTTON}; }}
QToolBar QToolButton:checked {{ background: {ACCENT}; }}
QCheckBox::indicator {{
    width: 18px; height: 18px; border: 2px solid {MUTED};
}}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QSlider::groove:horizontal {{ height: 4px; background: {BORDER}; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; }}
QSlider::handle:horizontal {{ width: 12px; margin: -10px 0; background: {ACCENT}; }}
QSlider::sub-page:horizontal:disabled {{ background: {BORDER}; }}
QSlider::handle:horizontal:disabled {{ background: {DISABLED}; }}
QMenu {{ border: 1px solid {BORDER}; padding: 4px; }}
QMenu::item {{ padding: 8px 20px; }}
QMenu::item:selected {{ background: #363b46; }}
QMenu::item:disabled {{ color: {DISABLED}; }}
QToolTip {{ background: {BUTTON}; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px; }}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)  # Also for the title bars.
    role = QPalette.ColorRole
    palette = QPalette()
    for colour_role, colour in (
        (role.Window, WINDOW),
        (role.WindowText, TEXT),
        (role.Base, "#1d2026"),
        (role.AlternateBase, "#23262e"),
        (role.Text, TEXT),
        (role.PlaceholderText, DISABLED),
        (role.Button, BUTTON),
        (role.ButtonText, TEXT),
        (role.BrightText, "#ffffff"),
        (role.Highlight, ACCENT),
        (role.HighlightedText, DARK_TEXT),
        (role.Accent, ACCENT),
        (role.Link, ACCENT),
        (role.ToolTipBase, BUTTON),
        (role.ToolTipText, TEXT),
    ):
        palette.setColor(colour_role, QColor(colour))
    for colour_role in (role.WindowText, role.Text, role.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, colour_role, QColor(DISABLED))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)
