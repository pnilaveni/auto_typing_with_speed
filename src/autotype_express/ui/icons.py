"""Small inline SVG icon set, tinted at runtime to match the active theme."""

from __future__ import annotations

from functools import cache

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_STROKE = 'fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'

_PATHS: dict[str, str] = {
    "play": '<path d="M7 4.5v15l12-7.5z" fill="{c}" stroke="{c}" stroke-width="1.5" '
    'stroke-linejoin="round"/>',
    "pause": '<rect x="6" y="4.5" width="4" height="15" rx="1" fill="{c}"/>'
    '<rect x="14" y="4.5" width="4" height="15" rx="1" fill="{c}"/>',
    "stop": '<rect x="5.5" y="5.5" width="13" height="13" rx="2" fill="{c}"/>',
    "reset": f'<path d="M4 12a8 8 0 1 0 2.4-5.7" {_STROKE}/><path d="M4 4v4.5h4.5" {_STROKE}/>',
    "sun": f'<circle cx="12" cy="12" r="4" {_STROKE}/>'
    f'<path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2'
    f'M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" {_STROKE}/>',
    "moon": f'<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z" {_STROKE}/>',
    "auto": f'<circle cx="12" cy="12" r="8.5" {_STROKE}/>'
    '<path d="M12 3.5a8.5 8.5 0 0 1 0 17z" fill="{c}"/>',
    "paste": f'<rect x="6" y="4" width="12" height="17" rx="2" {_STROKE}/>'
    f'<path d="M9 4V3h6v1M9 10h6M9 14h6M9 18h3" {_STROKE}/>',
    "clear": f'<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3" {_STROKE}/>',
    "open": f'<path d="M3 6.5A1.5 1.5 0 0 1 4.5 5H9l2 2h8.5A1.5 1.5 0 0 1 21 8.5v9a1.5 1.5 0 0 '
    f'1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5z" {_STROKE}/>',
    "lorem": f'<path d="M4 6h16M4 10h16M4 14h16M4 18h10" {_STROKE}/>',
    "save": f'<path d="M5 4h11l3 3v13H5z" {_STROKE}/><path d="M8 4v5h7V4M8 20v-6h8v6" {_STROKE}/>',
    "delete": f'<path d="M6 6l12 12M18 6L6 18" {_STROKE}/>',
    "info": f'<circle cx="12" cy="12" r="9" {_STROKE}/><path d="M12 11v6M12 7.5v.5" {_STROKE}/>',
    "keyboard": f'<rect x="2.5" y="6" width="19" height="12" rx="2" {_STROKE}/>'
    f'<path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10" {_STROKE}/>',
}

_LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="#4F7CFF"/><stop offset="1" stop-color="#7A4DFF"/>
</linearGradient></defs>
<rect x="8" y="8" width="240" height="240" rx="56" fill="url(#g)"/>
<rect x="44" y="84" width="168" height="104" rx="18" fill="none" stroke="#fff" stroke-width="14"/>
<g fill="#fff"><rect x="70" y="110" width="20" height="18" rx="4"/><rect x="102" y="110" width="20"
height="18" rx="4"/><rect x="134" y="110" width="20" height="18" rx="4"/><rect x="166" y="110"
width="20" height="18" rx="4"/><rect x="82" y="146" width="92" height="18" rx="6"/></g>
<path d="M150 40l-30 36h22l-12 30 36-42h-22l12-24z" fill="#FFD84D"/>
</svg>"""


def logo_svg() -> str:
    return _LOGO_SVG


def _render(svg: str, size: int) -> QPixmap:
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pixmap = QPixmap(QSize(size, size))
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pixmap


def _svg(name: str, color: str) -> str:
    body = _PATHS[name].replace("{c}", QColor(color).name())
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{body}</svg>'


@cache
def icon(name: str, color: str, disabled_color: str | None = None) -> QIcon:
    result = QIcon()
    for size in (16, 20, 24, 32, 48, 64):
        result.addPixmap(_render(_svg(name, color), size))
        if disabled_color:
            result.addPixmap(_render(_svg(name, disabled_color), size), QIcon.Mode.Disabled)
    return result


@cache
def app_icon() -> QIcon:
    result = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        result.addPixmap(_render(_LOGO_SVG, size))
    return result
