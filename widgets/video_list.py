"""Upload list: any number of main videos, all processed with the same settings."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QAbstractItemView, QListWidget, QListWidgetItem, QWidget

from core.ffmpeg_manager import VIDEO_EXTENSIONS
from core.utils import format_bytes


class VideoListWidget(QListWidget):
    """List of main videos. Accepts several video files at once, by drop or by dialog."""

    changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setToolTip("Drop several videos here. Each one gets the same intro, outro and watermark.")

    # ----------------------------------------------------------- public --
    def paths(self) -> list[str]:
        return [self.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.count())]

    def add_paths(self, paths: list[str]) -> tuple[int, list[str]]:
        """Add valid video files. Returns (added count, rejected names)."""
        known = set(self.paths())
        added = 0
        rejected: list[str] = []
        for raw in paths:
            full = os.path.abspath(raw)
            if Path(full).suffix.lower() not in VIDEO_EXTENSIONS or not os.path.isfile(full):
                rejected.append(Path(full).name)
                continue
            if full in known:
                continue
            item = QListWidgetItem(f"{Path(full).name}   ({format_bytes(os.path.getsize(full))})")
            item.setToolTip(full)
            item.setData(Qt.ItemDataRole.UserRole, full)
            self.addItem(item)
            known.add(full)
            added += 1
        if added:
            self.changed.emit()
        return added, rejected

    def remove_selected(self) -> None:
        for item in self.selectedItems():
            self.takeItem(self.row(item))
        self.changed.emit()

    def clear_all(self) -> None:
        self.clear()
        self.changed.emit()

    def current_path(self) -> str:
        item = self.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else ""

    # ----------------------------------------------------------- events --
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        self.add_paths(paths)
        event.acceptProposedAction()
