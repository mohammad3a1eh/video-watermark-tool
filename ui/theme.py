"""Light and dark themes (Qt stylesheets) for the application.

Both stylesheets are generated from a small palette so the two themes stay
visually consistent and easy to adjust.
"""

from __future__ import annotations

DARK = {
    "window": "#17181c",
    "panel": "#202127",
    "field": "#131418",
    "field_solid": "#121317",
    "border": "#383a44",
    "border_strong": "#4b4e5b",
    "text": "#e8e9ee",
    "muted": "#9a9ca8",
    "heading": "#9ccfff",
    "accent": "#3a7bd5",
    "accent_hover": "#4a8be6",
    "accent_pressed": "#2c63b5",
    "button": "#2a2c34",
    "button_hover": "#33363f",
    "button_pressed": "#1f2026",
    "button_disabled": "#202127",
    "selection": "#2c4a73",
    "drop_active": "#1d2a3d",
    "scrollbar": "#3d404c",
}

LIGHT = {
    "window": "#f3f4f7",
    "panel": "#ffffff",
    "field": "#ffffff",
    "field_solid": "#ffffff",
    "border": "#cfd3da",
    "border_strong": "#aeb4bf",
    "text": "#1d2430",
    "muted": "#5f6674",
    "heading": "#1656b3",
    "accent": "#1f6fd1",
    "accent_hover": "#2a7be0",
    "accent_pressed": "#1759ad",
    "button": "#ffffff",
    "button_hover": "#eef2f7",
    "button_pressed": "#e2e7ef",
    "button_disabled": "#f1f2f5",
    "selection": "#1f6fd1",
    "drop_active": "#dcebff",
    "scrollbar": "#c3c8d1",
}


def _build_qss(p: dict[str, str]) -> str:
    return f"""
* {{
    font-family: "Segoe UI", "Helvetica Neue", "Noto Sans", "DejaVu Sans", sans-serif;
    font-size: 13px;
    outline: none;
}}
QMainWindow, QWidget#central, QDialog {{
    background-color: {p['window']};
    color: {p['text']};
}}
QWidget {{ color: {p['text']}; }}
QMenuBar {{ background-color: {p['panel']}; color: {p['text']}; }}
QMenuBar::item:selected {{ background-color: {p['button_hover']}; }}
QMenu {{
    background-color: {p['panel']}; color: {p['text']};
    border: 1px solid {p['border']};
}}
QMenu::item {{ padding: 6px 24px 6px 12px; }}
QMenu::item:selected {{ background-color: {p['accent']}; color: white; }}
QMenu::separator {{ height: 1px; background: {p['border']}; margin: 4px 8px; }}

QGroupBox {{
    background-color: {p['panel']};
    border: 1px solid {p['border']};
    border-radius: 8px;
    margin-top: 16px;
    padding: 12px 10px 10px 10px;
    font-weight: 600;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    top: 2px;
    padding: 0 6px;
    color: {p['heading']};
}}
QLabel {{ background: transparent; }}
QLabel#appTitle {{ font-size: 20px; font-weight: 700; }}
QLabel#appSubtitle {{ font-size: 12px; color: {p['muted']}; }}
QLabel#hint {{ color: {p['muted']}; font-size: 12px; }}
QLabel#stepBadge {{
    background-color: {p['accent']}; color: white;
    border-radius: 10px; padding: 1px 8px; font-weight: 700;
}}
QLabel#counter {{ color: {p['muted']}; font-weight: 600; }}

QTabWidget::pane {{
    border: 1px solid {p['border']};
    border-radius: 8px;
    background: {p['panel']};
    top: -1px;
}}
QTabBar::tab {{
    background: {p['button']};
    border: 1px solid {p['border']};
    border-bottom: none;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    padding: 8px 16px;
    margin-right: 3px;
    color: {p['muted']};
    font-weight: 600;
}}
QTabBar::tab:selected {{ background: {p['panel']}; color: {p['text']}; }}
QTabBar::tab:hover:!selected {{ background: {p['button_hover']}; }}

QPushButton {{
    background-color: {p['button']};
    border: 1px solid {p['border_strong']};
    border-radius: 6px;
    padding: 6px 14px;
    min-height: 20px;
}}
QPushButton:hover {{ background-color: {p['button_hover']}; }}
QPushButton:pressed {{ background-color: {p['button_pressed']}; }}
QPushButton:disabled {{
    color: {p['muted']}; background-color: {p['button_disabled']};
    border-color: {p['border']};
}}
QPushButton#primary {{
    background-color: {p['accent']};
    border: none;
    color: white;
    font-size: 14px;
    font-weight: 700;
    padding: 10px 26px;
}}
QPushButton#primary:hover {{ background-color: {p['accent_hover']}; }}
QPushButton#primary:pressed {{ background-color: {p['accent_pressed']}; }}
QPushButton#primary:disabled {{ background-color: {p['border']}; color: {p['muted']}; }}
QPushButton#danger:hover {{ background-color: #c94545; border-color: #c94545; color: white; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit {{
    background-color: {p['field']};
    border: 1px solid {p['border']};
    border-radius: 6px;
    padding: 5px 8px;
    selection-background-color: {p['accent']};
    selection-color: white;
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QComboBox:focus, QPlainTextEdit:focus {{ border-color: {p['accent']}; }}
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {{
    color: {p['muted']};
}}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background-color: {p['panel']};
    border: 1px solid {p['border']};
    selection-background-color: {p['accent']};
    selection-color: white;
}}

QListWidget {{
    background-color: {p['field_solid']};
    border: 1px solid {p['border']};
    border-radius: 6px;
}}
QListWidget::item {{ padding: 6px; border-radius: 4px; }}
QListWidget::item:selected {{ background-color: {p['selection']}; color: white; }}
QListWidget::item:hover:!selected {{ background-color: {p['button_hover']}; }}

QProgressBar {{
    border: 1px solid {p['border']};
    border-radius: 6px;
    background-color: {p['field_solid']};
    text-align: center;
    height: 22px;
}}
QProgressBar::chunk {{ border-radius: 5px; background-color: {p['accent']}; }}

QSlider::groove:horizontal {{ height: 6px; border-radius: 3px; background: {p['border']}; }}
QSlider::sub-page:horizontal {{ height: 6px; border-radius: 3px; background: {p['accent']}; }}
QSlider::handle:horizontal {{
    width: 16px; height: 16px; margin: -6px 0; border-radius: 8px;
    background: {p['accent']};
}}
QSlider::handle:horizontal:hover {{ background: {p['accent_hover']}; }}

QCheckBox, QRadioButton {{ spacing: 8px; padding: 3px 0; }}
QRadioButton::indicator {{
    width: 16px; height: 16px; border-radius: 9px;
    border: 2px solid {p['border_strong']}; background: {p['field_solid']};
}}
QRadioButton::indicator:checked {{
    background: {p['accent']}; border: 2px solid {p['accent']};
}}
QRadioButton::indicator:hover {{ border-color: {p['accent']}; }}
QCheckBox::indicator {{
    width: 16px; height: 16px; border-radius: 4px;
    border: 2px solid {p['border_strong']}; background: {p['field_solid']};
}}
QCheckBox::indicator:checked {{
    background: {p['accent']}; border: 2px solid {p['accent']};
}}
QCheckBox::indicator:hover {{ border-color: {p['accent']}; }}
QCheckBox:disabled, QRadioButton:disabled {{ color: {p['muted']}; }}

QScrollArea {{ background: transparent; border: none; }}
QWidget#scrollContent {{ background-color: {p['window']}; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 0; }}
QScrollBar::handle:vertical {{
    background: {p['scrollbar']}; border-radius: 5px; min-height: 28px;
}}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {p['scrollbar']}; border-radius: 5px; min-width: 28px; }}

QStatusBar {{ background-color: {p['panel']}; color: {p['muted']}; }}
QToolTip {{
    background-color: {p['panel']}; color: {p['text']};
    border: 1px solid {p['border_strong']}; padding: 5px;
}}

QLabel#dropZone {{
    background-color: {p['field_solid']};
    border: 2px dashed {p['border_strong']};
    border-radius: 10px;
    color: {p['muted']};
    padding: 12px;
}}
QLabel#dropZone[dragActive="true"] {{
    border-color: {p['accent']};
    background-color: {p['drop_active']};
    color: {p['text']};
}}
QFrame#dropZone {{
    background-color: {p['field_solid']};
    border: 2px dashed {p['border_strong']};
    border-radius: 10px;
}}
QFrame#dropZone[dragActive="true"] {{
    border-color: {p['accent']};
    background-color: {p['drop_active']};
}}
QFrame#dropZone[loaded="true"] {{
    border-style: solid;
    border-color: #2e8b57;
}}
QLabel#dropTitle {{ font-weight: 700; font-size: 13px; }}
QLabel#dropHint {{ color: {p['muted']}; font-size: 11px; }}
QLabel#thumbnail {{
    background-color: {p['field_solid']};
    border: 1px solid {p['border']};
    border-radius: 6px;
}}
"""


THEMES: dict[str, str] = {
    "dark": _build_qss(DARK),
    "light": _build_qss(LIGHT),
}


def theme_stylesheet(theme: str) -> str:
    return THEMES.get(theme, THEMES["dark"])


def is_dark(theme: str) -> bool:
    return theme == "dark"
