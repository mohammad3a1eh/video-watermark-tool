"""Drop zone for one file: drag & drop, or click to browse.

``accept`` decides what is allowed:
  * "video"  - video files only (main video)
  * "media"  - a video OR a still image (intro / outro)
  * "png"    - PNG images only (watermark)
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QMouseEvent, QPixmap
from PySide6.QtWidgets import QFileDialog, QFrame, QLabel, QVBoxLayout, QWidget

from core.ffmpeg_manager import IMAGE_EXTENSIONS, VIDEO_EXTENSIONS, WATERMARK_EXTENSIONS

_FILTERS = {
    "video": ("Choose video", "Video files (" + " ".join(f"*{e}" for e in VIDEO_EXTENSIONS) + ")"),
    "media": ("Choose a video or an image",
              "Video or image (" + " ".join(f"*{e}" for e in VIDEO_EXTENSIONS + IMAGE_EXTENSIONS) + ")"),
    "png": ("Choose watermark image", "PNG image (*.png)"),
}
_ALLOWED = {
    "video": VIDEO_EXTENSIONS,
    "media": VIDEO_EXTENSIONS + IMAGE_EXTENSIONS,
    "png": WATERMARK_EXTENSIONS,
}


def is_allowed(path: str, accept: str) -> bool:
    return Path(path).suffix.lower() in _ALLOWED[accept]


class DropZone(QFrame):
    """Emits ``changed(path)`` when a file is chosen, and ``changed("")`` when cleared."""

    changed = Signal(str)
    rejected = Signal(str)

    def __init__(self, title: str, accept: str, hint: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._accept = accept
        self._title = title
        self._hint = hint
        self._path = ""
        self.setObjectName("dropZone")
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(110)
        self.setToolTip("Click to choose a file, or drag a file here.")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(4)
        self.thumb = QLabel(self)
        self.thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumb.setMinimumHeight(56)
        self.thumb.setWordWrap(True)
        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("dropTitle")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setWordWrap(True)
        self.hint_label = QLabel("", self)
        self.hint_label.setObjectName("dropHint")
        self.hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint_label.setWordWrap(True)
        layout.addWidget(self.thumb, 1)
        layout.addWidget(self.title_label)
        layout.addWidget(self.hint_label)
        self._refresh()

    # ----------------------------------------------------------- public --
    @property
    def path(self) -> str:
        return self._path

    def set_path(self, path: str) -> bool:
        if not path:
            self.clear()
            return True
        if not Path(path).is_file() or not is_allowed(path, self._accept):
            return False
        self._path = str(Path(path).resolve())
        self.thumb.clear()
        self._refresh()
        return True

    def set_thumbnail(self, pixmap: QPixmap | None, text: str = "") -> None:
        if pixmap is not None and not pixmap.isNull():
            self.thumb.setPixmap(pixmap.scaled(260, 120, Qt.AspectRatioMode.KeepAspectRatio,
                                               Qt.TransformationMode.SmoothTransformation))
        else:
            self.thumb.clear()
            self.thumb.setText(text)

    def clear(self) -> None:
        self._path = ""
        self.thumb.clear()
        self._refresh()

    # ----------------------------------------------------------- events --
    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._browse()
        super().mousePressEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if self._first_local_file(event) is not None:
            self._set_active(True)
            event.acceptProposedAction()

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        self._set_active(False)

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        self._set_active(False)
        path = self._first_local_file(event)
        if path is None:
            event.ignore()
            return
        event.acceptProposedAction()
        self._accept_path(path)

    # ---------------------------------------------------------- internals --
    def _browse(self) -> None:
        caption, flt = _FILTERS[self._accept]
        path, _ = QFileDialog.getOpenFileName(self, caption, "", f"{flt};;All files (*)")
        if path:
            self._accept_path(path)

    def _accept_path(self, path: str) -> None:
        if not is_allowed(path, self._accept):
            self.rejected.emit(path)
            return
        if self.set_path(path):
            self.changed.emit(self._path)

    @staticmethod
    def _first_local_file(event) -> str | None:
        if not event.mimeData().hasUrls():
            return None
        for url in event.mimeData().urls():
            if url.isLocalFile():
                return url.toLocalFile()
        return None

    def _set_active(self, active: bool) -> None:
        self.setProperty("dragActive", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def _refresh(self) -> None:
        loaded = bool(self._path)
        self.setProperty("loaded", "true" if loaded else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self.title_label.setText(self._title)
        if loaded:
            name = Path(self._path).name
            self.hint_label.setText(name)
            self.hint_label.setToolTip(self._path)
        else:
            self.thumb.clear()
            self.thumb.setText("")
            self.hint_label.setText(self._hint or self._default_hint())
            self.hint_label.setToolTip("")

    def _default_hint(self) -> str:
        return {
            "video": "Click or drop a video",
            "media": "Click or drop a video or an image",
            "png": "Click or drop a PNG (transparent background works best)",
        }[self._accept]
