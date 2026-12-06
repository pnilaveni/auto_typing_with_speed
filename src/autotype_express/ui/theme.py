"""Light and dark themes built on Qt's Fusion style plus a small stylesheet."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class Palette:
    name: str
    window: str
    surface: str
    surface_alt: str
    border: str
    text: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_text: str
    danger: str
    success: str
    warning: str
    selection: str


LIGHT = Palette(
    name="light",
    window="#F3F4F8",
    surface="#FFFFFF",
    surface_alt="#F7F8FB",
    border="#DADDE6",
    text="#1B1D24",
    text_muted="#5F6577",
    accent="#3D63F2",
    accent_hover="#2F52D6",
    accent_text="#FFFFFF",
    danger="#D93A3A",
    success="#178A4C",
    warning="#B26A00",
    selection="#C9D6FF",
)

DARK = Palette(
    name="dark",
    window="#15171C",
    surface="#1E2128",
    surface_alt="#252932",
    border="#343946",
    text="#E9EBF1",
    text_muted="#A0A6B5",
    accent="#6E8BFF",
    accent_hover="#86A0FF",
    accent_text="#0E1320",
    danger="#FF6B6B",
    success="#4FD18B",
    warning="#FFB547",
    selection="#33457F",
)


def system_prefers_dark() -> bool:
    hints = QGuiApplication.styleHints()
    return bool(hints.colorScheme() == Qt.ColorScheme.Dark)


def resolve(theme: str) -> Palette:
    if theme == "dark":
        return DARK
    if theme == "light":
        return LIGHT
    return DARK if system_prefers_dark() else LIGHT


def _qpalette(p: Palette) -> QPalette:
    pal = QPalette()
    role = QPalette.ColorRole
    group = QPalette.ColorGroup
    pal.setColor(role.Window, QColor(p.window))
    pal.setColor(role.WindowText, QColor(p.text))
    pal.setColor(role.Base, QColor(p.surface))
    pal.setColor(role.AlternateBase, QColor(p.surface_alt))
    pal.setColor(role.Text, QColor(p.text))
    pal.setColor(role.Button, QColor(p.surface_alt))
    pal.setColor(role.ButtonText, QColor(p.text))
    pal.setColor(role.Highlight, QColor(p.accent))
    pal.setColor(role.HighlightedText, QColor(p.accent_text))
    pal.setColor(role.ToolTipBase, QColor(p.surface))
    pal.setColor(role.ToolTipText, QColor(p.text))
    pal.setColor(role.PlaceholderText, QColor(p.text_muted))
    pal.setColor(role.Link, QColor(p.accent))
    pal.setColor(role.Mid, QColor(p.border))
    for r in (role.WindowText, role.Text, role.ButtonText):
        pal.setColor(group.Disabled, r, QColor(p.text_muted))
    return pal


_ASSETS = {
    "up": '<path d="M3 7.5L6 4.5L9 7.5" fill="none" stroke="{c}" stroke-width="1.6" '
    'stroke-linecap="round" stroke-linejoin="round"/>',
    "down": '<path d="M3 4.5L6 7.5L9 4.5" fill="none" stroke="{c}" stroke-width="1.6" '
    'stroke-linecap="round" stroke-linejoin="round"/>',
    "check": '<path d="M2.5 6.2L5 8.6L9.5 3.6" fill="none" stroke="{c}" stroke-width="1.8" '
    'stroke-linecap="round" stroke-linejoin="round"/>',
}


def _asset_dir(p: Palette) -> str:
    """Write the small themed SVGs the stylesheet references; return a QSS-friendly path."""
    folder = Path(tempfile.gettempdir()) / "autotype-express-theme" / p.name
    folder.mkdir(parents=True, exist_ok=True)
    colours = {"up": p.text_muted, "down": p.text_muted, "check": p.accent_text}
    for name, body in _ASSETS.items():
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 12">'
            + body.replace("{c}", colours[name])
            + "</svg>"
        )
        target = folder / f"{name}.svg"
        if not target.exists() or target.read_text(encoding="utf-8") != svg:
            target.write_text(svg, encoding="utf-8")
    return folder.as_posix()


def stylesheet(p: Palette) -> str:
    try:
        a = _asset_dir(p)
    except OSError:  # unwritable temp folder: fall back to Qt's default sub-controls
        a = ""
    return f"""
    QWidget {{ font-size: 10pt; }}
    QMainWindow, QDialog {{ background: {p.window}; }}
    QFrame#card {{
        background: {p.surface}; border: 1px solid {p.border}; border-radius: 12px;
    }}
    QLabel#title {{ font-size: 15pt; font-weight: 600; }}
    QLabel#subtitle, QLabel#muted, QLabel#counter {{ color: {p.text_muted}; }}
    QLabel#sectionTitle {{ font-size: 11pt; font-weight: 600; }}
    QLabel#hint {{ color: {p.text_muted}; font-size: 9pt; }}
    QLabel#statusPill {{
        border-radius: 10px; padding: 3px 10px; font-weight: 600;
        background: {p.surface_alt}; border: 1px solid {p.border};
    }}
    QLabel#statusPill[tone="accent"] {{ color: {p.accent}; border-color: {p.accent}; }}
    QLabel#statusPill[tone="success"] {{ color: {p.success}; border-color: {p.success}; }}
    QLabel#statusPill[tone="warning"] {{ color: {p.warning}; border-color: {p.warning}; }}
    QLabel#statusPill[tone="danger"] {{ color: {p.danger}; border-color: {p.danger}; }}
    QPlainTextEdit {{
        background: {p.surface_alt}; border: 1px solid {p.border}; border-radius: 8px;
        padding: 8px; selection-background-color: {p.selection}; selection-color: {p.text};
        font-size: 11pt;
    }}
    QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
        border: 1px solid {p.accent};
    }}
    QSpinBox, QDoubleSpinBox, QComboBox, QLineEdit {{
        background: {p.surface_alt}; border: 1px solid {p.border}; border-radius: 6px;
        padding: 4px 6px; min-height: 22px;
    }}
    QSpinBox, QDoubleSpinBox {{ padding-right: 22px; }}
    QSpinBox::up-button, QDoubleSpinBox::up-button,
    QSpinBox::down-button, QDoubleSpinBox::down-button {{
        subcontrol-origin: border; width: 20px; border-left: 1px solid {p.border};
        background: transparent;
    }}
    QSpinBox::up-button, QDoubleSpinBox::up-button {{
        subcontrol-position: top right; border-top-right-radius: 6px;
    }}
    QSpinBox::down-button, QDoubleSpinBox::down-button {{
        subcontrol-position: bottom right; border-bottom-right-radius: 6px;
    }}
    QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
    QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
        background: {p.border};
    }}
    QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
        image: url({a}/up.svg); width: 10px; height: 10px;
    }}
    QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
        image: url({a}/down.svg); width: 10px; height: 10px;
    }}
    QComboBox {{ padding-right: 24px; }}
    QComboBox::drop-down {{ border: none; width: 24px; }}
    QComboBox::down-arrow {{ image: url({a}/down.svg); width: 12px; height: 12px; }}
    QCheckBox::indicator {{
        width: 16px; height: 16px; border-radius: 4px; border: 1px solid {p.text_muted};
        background: {p.surface_alt};
    }}
    QCheckBox::indicator:hover {{ border-color: {p.accent}; }}
    QCheckBox::indicator:checked {{
        background: {p.accent}; border-color: {p.accent}; image: url({a}/check.svg);
    }}
    QCheckBox::indicator:disabled {{ border-color: {p.border}; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {p.border}; border-radius: 3px; min-height: 30px; }}
    QScrollBar::handle:vertical:hover {{ background: {p.text_muted}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    QComboBox QAbstractItemView {{
        background: {p.surface}; border: 1px solid {p.border};
        selection-background-color: {p.selection}; selection-color: {p.text};
    }}
    QPushButton, QToolButton {{
        background: {p.surface_alt}; border: 1px solid {p.border}; border-radius: 8px;
        padding: 6px 14px; min-height: 22px;
    }}
    QToolButton {{ padding: 5px; }}
    QPushButton:hover, QToolButton:hover {{ border-color: {p.accent}; }}
    QPushButton:pressed, QToolButton:pressed {{ background: {p.border}; }}
    QPushButton:disabled, QToolButton:disabled {{
        color: {p.text_muted}; border-color: {p.border};
    }}
    QPushButton#primary {{
        background: {p.accent}; color: {p.accent_text}; border: none; font-weight: 600;
        padding: 8px 22px;
    }}
    QPushButton#primary:hover {{ background: {p.accent_hover}; }}
    QPushButton#primary:disabled {{ background: {p.border}; color: {p.text_muted}; }}
    QPushButton#danger {{ color: {p.danger}; font-weight: 600; }}
    QPushButton#danger:hover {{ border-color: {p.danger}; }}
    QPushButton#danger:disabled {{ color: {p.text_muted}; border-color: {p.border}; }}
    QProgressBar {{
        background: {p.surface_alt}; border: 1px solid {p.border}; border-radius: 6px;
        height: 12px; text-align: center; color: {p.text};
    }}
    QProgressBar::chunk {{ background: {p.accent}; border-radius: 5px; }}
    QSlider::groove:horizontal {{ height: 6px; background: {p.border}; border-radius: 3px; }}
    QSlider::sub-page:horizontal {{ background: {p.accent}; border-radius: 3px; }}
    QSlider::handle:horizontal {{
        background: {p.surface}; border: 2px solid {p.accent}; width: 14px; height: 14px;
        margin: -6px 0; border-radius: 8px;
    }}
    QCheckBox {{ spacing: 8px; }}
    QScrollArea {{ background: transparent; border: none; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QSplitter::handle {{ background: transparent; }}
    QStatusBar {{ color: {p.text_muted}; }}
    QToolTip {{ background: {p.surface}; color: {p.text}; border: 1px solid {p.border}; }}
    QMenu {{ background: {p.surface}; border: 1px solid {p.border}; }}
    QMenu::item:selected {{ background: {p.selection}; color: {p.text}; }}
    """


def native_scheme(theme: str) -> Qt.ColorScheme | None:
    """The scheme to request from the platform for ``theme`` (None = follow the system)."""
    return {"dark": Qt.ColorScheme.Dark, "light": Qt.ColorScheme.Light}.get(theme)


def apply(app: QApplication, theme: str) -> Palette:
    # Tell Qt which scheme is in use so native parts (the Windows title bar) match the app.
    # "system" clears the override so the operating-system setting is read again.
    scheme = native_scheme(theme)
    if scheme is None:
        app.styleHints().unsetColorScheme()
    else:
        app.styleHints().setColorScheme(scheme)
    palette = resolve(theme)
    app.setStyle("Fusion")
    app.setPalette(_qpalette(palette))
    app.setStyleSheet(stylesheet(palette))
    return palette
