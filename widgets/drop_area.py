"""Drag & drop zone widget.

A large tappable area that accepts both file drops and click-to-browse
selection. File type validation happens here so invalid files are rejected
with immediate visual feedback.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QMimeData, Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QFont, QMouseEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QLabel,
    QVBoxLayout,
)

from core.settings import VIDEO_EXTENSIONS, WATERMARK_EXTENSIONS
from core.utils import format_bytes

_VIDEO_FILTER = "Video Files (*.mp4 *.mov *.avi *.mkv *.webm)"
_WATERMARK_FILTER = "Watermark Image (*.png);;PNG Images (*.png)"
_ANY_FILE_FILTER = "All Files (*)"

_STYLESHEET = """
QFrame#dropZone {
    background-color: #1e2430;
    border: 2px dashed #3b4659;
    border-radius: 12px;
}
QFrame#dropZone[accepting="true"] {
    background-color: #223048;
    border-color: #4a90d9;
}
QFrame#dropZone[loaded="true"] {
    border-style: solid;
    border-color: #2e8b57;
}
QLabel { background: transparent; }
"""


class DropArea(QFrame):
    """Select a single file by drag-and-drop or by clicking."""

    file_selected = Signal(str)

    def __init__(
        self,
        title: str,
        kind: str = "video",
        parent: object | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("dropZone")
        self._title = title
        self._kind = kind  # "video" or "watermark"
        self._file_path: str = ""
        self._accepting = False

        self.setStyleSheet(_STYLESHEET)
        self.setAcceptDrops(True)
        self.setMinimumHeight(170)
        self.setCursor(Qt.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(6)

        self._icon_label = QLabel(self)
        self._icon_label.setAlignment(Qt.AlignCenter)
        self._icon_label.setFixedHeight(52)
        layout.addWidget(self._icon_label)

        self._title_label = QLabel(title, self)
        self._title_label.setAlignment(Qt.AlignCenter)
        title_font = QFont()
        title_font.setPointSize(12)
        title_font.setBold(True)
        self._title_label.setFont(title_font)
        layout.addWidget(self._title_label)

        self._sub_label = QLabel(self._hint_text(), self)
        self._sub_label.setAlignment(Qt.AlignCenter)
        sub_font = QFont()
        sub_font.setPointSize(9)
        self._sub_label.setFont(sub_font)
        self._sub_label.setObjectName("subLabel")
        layout.addWidget(self._sub_label)

        self._refresh_style()
        self._update_icon()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    @property
    def file_path(self) -> str:
        """Currently selected file path (empty when none)."""
        return self._file_path

    def set_file(self, path: str | Path) -> bool:
        """Set a file programmatically. Returns ``True`` when accepted."""
        path = str(path)
        if not self._is_valid(path):
            self.clear()
            return False
        self._file_path = path
        self._update_icon()
        self._refresh_style()
        self.file_selected.emit(self._file_path)
        return True

    def clear(self) -> None:
        """Reset the zone to its empty state."""
        self._file_path = ""
        self._update_icon()
        self._refresh_style()

    def hint_text(self) -> str:
        """The current hint line describing the loaded file."""
        if not self._file_path:
            return self._hint_text()
        path = Path(self._file_path)
        details = []
        if path.is_file():
            details.append(format_bytes(path.stat().st_size))
        return f"{path.name}\n{', '.join(details)}"

    # ------------------------------------------------------------------
    # Event handling
    # ------------------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self._browse()
        super().mousePressEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if self._extract_file(event.mimeData()) is not None:
            self._accepting = True
            self._refresh_style()
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self._accepting = False
        self._refresh_style()
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        self._accepting = False
        candidate = self._extract_file(event.mimeData())
        if candidate is None:
            event.ignore()
            return
        if not self._is_valid(candidate):
            event.ignore()
            return
        self._file_path = candidate
        self._update_icon()
        self._refresh_style()
        self.file_selected.emit(self._file_path)
        event.acceptProposedAction()

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    def _browse(self) -> None:
        filters = (
            f"{_VIDEO_FILTER};;{_ANY_FILE_FILTER}"
            if self._kind == "video"
            else f"{_WATERMARK_FILTER};;{_ANY_FILE_FILTER}"
        )
        path, _ = QFileDialog.getOpenFileName(self, f"Select {self._title}", "", filters)
        if not path:
            return
        if not self._is_valid(path):
            self._show_invalid(path)
            return
        self._file_path = path
        self._update_icon()
        self._refresh_style()
        self.file_selected.emit(self._file_path)

    def _extract_file(self, mime_data: QMimeData) -> str | None:
        if not mime_data.hasUrls():
            return None
        urls = mime_data.urls()
        if not urls:
            return None
        path = urls[0].toLocalFile()
        return path or None

    def _is_valid(self, path: str) -> bool:
        suffix = Path(path).suffix.lower()
        if self._kind == "video":
            return suffix in VIDEO_EXTENSIONS
        return suffix in WATERMARK_EXTENSIONS

    def _show_invalid(self, path: str) -> None:
        valid = VIDEO_EXTENSIONS if self._kind == "video" else WATERMARK_EXTENSIONS
        self._sub_label.setText(f"Unsupported file type: {Path(path).suffix}\n\nSupported: {' '.join(valid)}")

    def _hint_text(self) -> str:
        if self._kind == "video":
            return "Drag & drop or click to browse\nSupported: " + " ".join(VIDEO_EXTENSIONS)
        return "Drag & drop or click to browse\nSupported: .png"

    def _update_icon(self) -> None:
        from PySide6.QtWidgets import QStyle

        loaded = bool(self._file_path)
        if loaded:
            icon = self.style().standardIcon(QStyle.StandardPixmap.SP_DialogYesButton)
        elif self._kind == "video":
            icon = self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay)
        else:
            icon = self.style().standardIcon(QStyle.StandardPixmap.SP_DialogOpenButton)
        self._icon_label.setPixmap(icon.pixmap(52, 52))
        if loaded:
            self._title_label.setText(f"{self._title}:")
            self._sub_label.setText(self.hint_text())
        else:
            self._title_label.setText(self._title)
            self._sub_label.setText(self._hint_text())

    def _refresh_style(self) -> None:
        self.setProperty("accepting", "true" if self._accepting else "false")
        self.setProperty("loaded", "true" if self._file_path else "false")
        # Force a style re-polish after the dynamic property changes.
        self.style().unpolish(self)
        self.style().polish(self)