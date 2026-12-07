"""Regenerate the application icon (.ico and .png) from the SVG logo in ui/icons.py.

Usage:  python scripts/make_icon.py
Writes src/autotype_express/assets/icon.ico (Windows, 16-256 px), icon.icns (macOS, 16-1024 px),
icon.png (256 px, Linux) and icon.svg. All entries are PNG-compressed.
"""

from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

from autotype_express.ui.icons import logo_svg

ASSETS = Path(__file__).resolve().parents[1] / "src" / "autotype_express" / "assets"
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def render_png(size: int) -> bytes:
    renderer = QSvgRenderer(QByteArray(logo_svg().encode()))
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data().data())


def build_ico(images: list[tuple[int, bytes]]) -> bytes:
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, blobs = b"", b""
    for size, png in images:
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset)
        blobs += png
        offset += len(png)
    return header + entries + blobs


# ICNS entry types that hold PNG data, by pixel size (Apple "Icon Composer" types).
ICNS_TYPES = (
    (b"icp4", 16),
    (b"icp5", 32),
    (b"icp6", 64),
    (b"ic07", 128),
    (b"ic08", 256),
    (b"ic09", 512),
    (b"ic10", 1024),
    (b"ic11", 32),  # 16 pt @2x
    (b"ic12", 64),  # 32 pt @2x
    (b"ic13", 256),  # 128 pt @2x
    (b"ic14", 512),  # 256 pt @2x
)


def build_icns(render: dict[int, bytes]) -> bytes:
    body = b"".join(
        kind + struct.pack(">I", 8 + len(render[size])) + render[size] for kind, size in ICNS_TYPES
    )
    return b"icns" + struct.pack(">I", 8 + len(body)) + body


def main() -> int:
    _app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    ASSETS.mkdir(parents=True, exist_ok=True)
    images = [(s, render_png(s)) for s in SIZES]
    (ASSETS / "icon.ico").write_bytes(build_ico(images))
    (ASSETS / "icon.png").write_bytes(dict(images)[256])
    mac_sizes = sorted({size for _kind, size in ICNS_TYPES})
    (ASSETS / "icon.icns").write_bytes(build_icns({s: render_png(s) for s in mac_sizes}))
    (ASSETS / "icon.svg").write_text(logo_svg(), encoding="utf-8")
    print(f"Wrote icon.ico, icon.icns, icon.png and icon.svg to {ASSETS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
