"""The dark look of all windows. Light windows would dazzle in a dark hall."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

TEXT = "#f1f3f6"
MUTED = "#b3b9c4"
DISABLED = "#7d8491"
DARK_TEXT = "#111318"
"""On coloured buttons."""
WINDOW = "#17191d"
FIELD = "#121417"
"""What can be typed into, and the ground of a choice."""
PANEL = "#1f2227"
BUTTON = "#3a414d"
"""Clearly lighter than a panel and its frame, so that a button does not look like another frame."""
BUTTON_EDGE = "#566072"
HOVER = "#485160"
PRESSED = "#566072"
BORDER = "#30353e"
"""Around panels and fields."""
GROOVE = "#5b626e"
CAUTION = "#ffc27a"
PANEL_RADIUS = 8
RADIUS = 6
MARGIN = 24
"""Between the edges of the window and everything in it, on every page. The toolbar has it on all
sides, so the pages need none at the top."""
PADDING = 16
"""Between the frame of a panel and what is in it."""
SCROLL_BAR = 8
"""The width of a scroll bar. It has its place in the margin."""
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

_DOWN = (Path(__file__).parent / "images" / "down.svg").as_posix()

# Qt adds the width of two spaces behind the text of a tool button, which `texted` makes up for.
STYLE = f"""
QLabel, QPushButton, QToolButton, QCheckBox, QLineEdit, QAbstractSpinBox, QComboBox, QListWidget,
QMenu {{ font-size: 14px; }}
QFrame[panel="true"] {{
    background: {PANEL}; border: 1px solid {BORDER}; border-radius: {PANEL_RADIUS}px;
}}
QLabel[title="true"] {{ font-size: 22px; font-weight: 600; }}
QLabel[heading="true"] {{ font-weight: 600; }}
QLabel[note="true"] {{ font-size: 13px; color: {MUTED}; }}
QPushButton, QToolButton {{
    background: {BUTTON}; border: 1px solid {BUTTON_EDGE}; border-radius: {RADIUS}px;
    padding: 7px 14px;
    min-height: 24px;
}}
QPushButton:hover, QToolButton:hover {{ background: {HOVER}; }}
QPushButton:pressed, QToolButton:pressed {{ background: {PRESSED}; }}
QPushButton:focus, QToolButton:focus {{ border-color: {TEXT}; }}
QPushButton:checked, QToolButton:checked, QPushButton[primary="true"] {{
    background: {ACCENT}; border-color: {ACCENT}; color: {DARK_TEXT};
}}
QPushButton[primary="true"] {{ font-weight: 600; }}
QPushButton[primary="true"]:hover {{ background: #7cc0ff; }}
QPushButton[primary="true"]:focus {{ border-color: {TEXT}; }}
QPushButton:disabled, QToolButton:disabled, QPushButton[primary="true"]:disabled {{
    color: {DISABLED}; background: {PANEL}; border-color: {BORDER};
}}
QPushButton[quiet="true"], QPushButton[step="true"] {{
    background: transparent; border-color: transparent;
}}
QPushButton[quiet="true"]:hover {{ background: {BUTTON}; }}
QPushButton[step="true"] {{ font-size: 22px; padding: 0 4px 0 0; color: {MUTED}; }}
QPushButton[step="true"]:hover {{ color: {TEXT}; }}
QPushButton[quiet="true"]:focus, QPushButton[step="true"]:focus {{ border-color: {MUTED}; }}
QFrame[segment="true"] {{
    background: {FIELD}; border: 1px solid {BORDER}; border-radius: {RADIUS}px;
}}
QFrame[segment="true"] QPushButton {{
    background: transparent; border: 1px solid transparent; border-radius: {RADIUS - 2}px;
}}
QFrame[segment="true"] QPushButton:hover {{ background: {BUTTON}; }}
QFrame[segment="true"] QPushButton:focus {{ border-color: {MUTED}; }}
QFrame[segment="true"] QPushButton:checked {{ background: {ACCENT}; }}
QToolBar {{ border: none; spacing: 4px; padding: {MARGIN}px {MARGIN}px 0 {MARGIN}px; }}
QToolBar QToolButton {{ background: transparent; border-color: transparent; }}
QToolBar QToolButton, QToolBar QPushButton {{ min-height: 28px; max-height: 28px; }}
QToolBar QToolButton[texted="true"] {{ padding-right: 5px; }}
QToolBar QToolButton:disabled {{ background: transparent; border-color: transparent; }}
QToolBar QToolButton:hover {{ background: {BUTTON}; }}
QToolBar QToolButton:checked {{ background: {ACCENT}; }}
QLineEdit, QAbstractSpinBox, QComboBox {{
    background: {FIELD}; border: 1px solid {BORDER}; border-radius: {RADIUS}px;
    padding: 0 10px; min-height: 36px; selection-background-color: {ACCENT};
}}
QLineEdit:focus, QAbstractSpinBox:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QLineEdit:disabled, QAbstractSpinBox:disabled, QComboBox:disabled {{ color: {DISABLED}; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ width: 0; border: none; }}
QComboBox {{ background: {BUTTON}; border-color: {BUTTON_EDGE}; }}
QComboBox:hover {{ background: {HOVER}; }}
QComboBox::drop-down {{ border: none; width: 30px; }}
QComboBox::down-arrow {{ image: url("{_DOWN}"); width: 16px; height: 16px; }}
QComboBox QAbstractItemView {{
    background: {PANEL}; border: 1px solid {BORDER}; padding: 4px; outline: none;
}}
QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: {GROOVE}; }}
QSlider::sub-page:horizontal {{ border-radius: 2px; background: {ACCENT}; }}
QSlider::handle:horizontal {{
    width: 18px; margin: -7px 0; border-radius: 9px; background: {TEXT};
}}
QSlider::groove:horizontal:disabled, QSlider::sub-page:horizontal:disabled {{
    background: {BORDER};
}}
QSlider::handle:horizontal:disabled {{ background: {DISABLED}; }}
QListWidget {{
    background: {PANEL}; border: 1px solid {BORDER}; border-radius: {PANEL_RADIUS}px;
    padding: 6px; outline: none;
}}
QListWidget::item {{ min-height: 44px; padding: 0 8px; border-radius: {RADIUS}px; }}
QListWidget::item:hover {{ background: {BUTTON}; }}
QListWidget::item:selected {{ background: {HOVER}; color: {TEXT}; }}
QScrollBar:vertical {{ width: {SCROLL_BAR}px; background: transparent; margin: 0; }}
QScrollBar::handle:vertical {{ background: {BUTTON_EDGE}; border-radius: 3px; margin-left: 2px; }}
QScrollBar::handle:vertical:hover {{ background: {DISABLED}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QMenu {{
    background: {PANEL}; border: 1px solid {BORDER}; border-radius: {PANEL_RADIUS}px; padding: 6px;
}}
QMenu::item {{ padding: 10px 20px 10px 12px; border-radius: {RADIUS}px; }}
QMenu::icon {{ padding-left: 10px; }}
QMenu::item:selected {{ background: {HOVER}; }}
QMenu::item:disabled {{ color: {DISABLED}; }}
QMenu::separator {{ height: 1px; margin: 6px 0; background: {BORDER}; }}
QToolTip {{ background: {BUTTON}; color: {TEXT}; border: 1px solid {BORDER}; padding: 6px; }}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)  # Also for the title bars.
    role = QPalette.ColorRole
    palette = QPalette()
    for colour_role, colour in (
        (role.Window, WINDOW),
        (role.WindowText, TEXT),
        (role.Base, FIELD),
        (role.AlternateBase, PANEL),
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
