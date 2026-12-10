"""Preview widgets: the watermark placement preview and a media info grid."""

from __future__ import annotations

import random

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap, QLinearGradient
from PySide6.QtWidgets import QFormLayout, QLabel, QWidget

from core.ffmpeg_manager import MediaInfo
from core.utils import format_bytes, format_duration


class WatermarkPreview(QWidget):
    """A 16:9 frame with the watermark drawn at the configured place.

    The drawing follows the same rules as the FFmpeg filter: scale in % of the
    frame width, margin from the edges, opacity, and for "random" mode a
    position chosen by :meth:`shuffle`.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(190)
        self._pixmap = QPixmap()
        self._mode = "fixed"
        self._position = "Bottom Right"
        self._margin = 20
        self._scale = 20
        self._opacity = 80
        self._fraction = (0.5, 0.5)
        self._dark = True
        self._rng = random.Random()
        self.shuffle()

    # ----------------------------------------------------------- public --
    def set_image(self, path: str) -> None:
        pm = QPixmap(path) if path else QPixmap()
        self._pixmap = pm if not pm.isNull() else QPixmap()
        self.update()

    def set_settings(self, mode: str, position: str, margin: int, scale: int, opacity: int) -> None:
        self._mode = mode
        self._position = position
        self._margin = margin
        self._scale = scale
        self._opacity = opacity
        self.update()

    def set_dark(self, dark: bool) -> None:
        self._dark = dark
        self.update()

    def shuffle(self) -> None:
        """Pick a new random position (random mode)."""
        self._fraction = (self._rng.random(), self._rng.random())
        self.update()

    # ----------------------------------------------------------- paint --
    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = QColor("#0f1521") if self._dark else QColor("#dfe4ec")
        p.fillRect(self.rect(), bg)

        # frame with 16:9 aspect ratio, centred
        w = min(self.width() - 16, (self.height() - 30) * 16 / 9)
        h = w * 9 / 16
        frame = QRectF((self.width() - w) / 2, (self.height() - h) / 2 - 6, w, h)
        grad = QLinearGradient(frame.topLeft(), frame.bottomRight())
        grad.setColorAt(0, QColor("#2d3a55"))
        grad.setColorAt(1, QColor("#16202f"))
        p.fillRect(frame, grad)
        p.setPen(QPen(QColor("#4a5570"), 1))
        p.drawRect(frame)

        if self._pixmap.isNull():
            p.setPen(QColor("#8b95a8"))
            p.drawText(frame, Qt.AlignmentFlag.AlignCenter, "Choose a watermark image\nto see the preview")
            p.end()
            return

        scale = max(5, min(100, self._scale)) / 100.0
        img_w = frame.width() * scale
        img_h = img_w * self._pixmap.height() / max(1, self._pixmap.width())
        margin = max(0.0, self._margin) * frame.width() / 1280.0  # px at 1280 wide

        if self._mode == "random":
            fx, fy = self._fraction
            free_w = max(0.0, frame.width() - img_w - 2 * margin)
            free_h = max(0.0, frame.height() - img_h - 2 * margin)
            x = frame.x() + margin + free_w * fx
            y = frame.y() + margin + free_h * fy
        else:
            left = "Left" in self._position
            top = "Top" in self._position
            center = self._position == "Center"
            if center:
                x = frame.x() + (frame.width() - img_w) / 2
                y = frame.y() + (frame.height() - img_h) / 2
            else:
                x = frame.x() + margin if left else frame.right() - margin - img_w
                y = frame.y() + margin if top else frame.bottom() - margin - img_h

        p.setOpacity(max(0.05, min(1.0, self._opacity / 100.0)))
        p.drawPixmap(QRectF(x, y, img_w, img_h), self._pixmap, QRectF(self._pixmap.rect()))
        p.setOpacity(1.0)

        p.setPen(QColor("#9aa6bd") if self._dark else QColor("#4b5563"))
        font = QFont()
        font.setPointSize(9)
        p.setFont(font)
        label = "Random position (changes over time)" if self._mode == "random" else self._position
        p.drawText(QRectF(0, self.height() - 22, self.width(), 20),
                   Qt.AlignmentFlag.AlignHCenter, f"Preview - {label}")
        p.end()


class MediaInfoGrid(QWidget):
    """Thumbnail-less key/value grid describing a probed file."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        self._labels: dict[str, QLabel] = {}
        for key in ("Duration", "Resolution", "Video", "Audio", "Frame rate", "File size"):
            value = QLabel("--", self)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            form.addRow(f"{key}:", value)
            self._labels[key] = value

    def show_info(self, info: MediaInfo | None) -> None:
        if info is None:
            self.clear()
            return
        self._labels["Duration"].setText(format_duration(info.duration))
        self._labels["Resolution"].setText(info.resolution_text)
        self._labels["Video"].setText(info.codec or "none")
        self._labels["Audio"].setText(info.audio_codec or "no audio")
        fps = info.frame_rate_value
        self._labels["Frame rate"].setText(f"{fps:.2f} fps" if fps else "--")
        self._labels["File size"].setText(format_bytes(info.size_bytes))

    def clear(self) -> None:
        for label in self._labels.values():
            label.setText("--")
