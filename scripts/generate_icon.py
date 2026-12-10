"""Generate the application icon (PNG + ICO) used by the build scripts.

Run once during development: ``python scripts/generate_icon.py``.
Outputs ``resources/icon.png`` (Linux) and ``resources/icon.ico`` (Windows).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESOURCES = ROOT / "resources"

BACKGROUND = (20, 30, 60)      # dark navy
ACCENT = (37, 99, 235)         # bright blue
WHITE = (245, 247, 250)


def build_pixmap(size: int):
    """Render the icon as a QImage at the requested size."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPen

    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)

    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Rounded background.
    margin = int(size * 0.04)
    painter.setBrush(QBrush(QColor(*BACKGROUND)))
    painter.setPen(QPen(QColor(*BACKGROUND), 0))
    painter.drawRoundedRect(
        margin, margin, size - 2 * margin, size - 2 * margin,
        int(size * 0.2), int(size * 0.2),
    )

    # Play triangle.
    play = QColor(*WHITE)
    painter.setBrush(QBrush(play))
    painter.setPen(Qt.PenStyle.NoPen)
    cx = size * 0.50
    cy = size * 0.48
    r = size * 0.34
    painter.drawPolygon(
        [
            QPointF(cx - r * 0.5, cy - r),
            QPointF(cx - r * 0.5, cy + r),
            QPointF(cx + r * 0.9, cy),
        ]
    )

    # Film-strip dots on top of the triangle (film motif).
    painter.setBrush(QBrush(QColor(*ACCENT)))
    dot = max(2, int(size * 0.035))
    for i, angle in enumerate((-0.5, 0.0, 0.5)):
        px = cx + r * 0.6
        py = cy + angle * r * 1.2
        painter.drawEllipse(QPointF(px, py), dot, dot)

    painter.end()
    return image


def main() -> int:
    if getattr(sys, "frozen", False):
        print("Run this script from a source checkout.")
        return 1

    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    RESOURCES.mkdir(parents=True, exist_ok=True)

    png_path = RESOURCES / "icon.png"
    png_ok = build_pixmap(256).save(str(png_path), "PNG")
    print(f"icon.png  -> {png_path} ({'ok' if png_ok else 'FAILED'})")

    ico_path = RESOURCES / "icon.ico"
    try:
        ico_ok = build_pixmap(256).save(str(ico_path), "ICO")
    except Exception as exc:  # noqa: BLE001
        ico_ok = False
        print(f"ICO generation skipped: {exc}")
    print(f"icon.ico  -> {ico_path} ({'ok' if ico_ok else 'FAILED'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())