"""Log panel widget.

Displays FFmpeg commands, task steps, warnings, errors and success messages
in a monospace read-only text area that auto-scrolls.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QTextCursor
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

_COLORS = {
    "info": QColor("#cbd5e1"),
    "success": QColor("#4ade80"),
    "warning": QColor("#facc15"),
    "error": QColor("#f87171"),
    "command": QColor("#60a5fa"),
}


class LogPanel(QGroupBox):
    """Colorized, scrolling log view."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Log", parent)
        layout = QVBoxLayout(self)
        layout.setSpacing(6)

        self.text = QPlainTextEdit(self)
        self.text.setReadOnly(True)
        self.text.setMaximumBlockCount(2000)
        monospace = QFont("DejaVu Sans Mono")
        monospace.setStyleHint(QFont.Monospace)
        monospace.setPointSize(9)
        self.text.setFont(monospace)
        layout.addWidget(self.text)

        actions = QHBoxLayout()
        self.clear_button = QPushButton("Clear Log", self)
        actions.addStretch(1)
        actions.addWidget(self.clear_button)
        layout.addLayout(actions)

        self.clear_button.clicked.connect(self.text.clear)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def info(self, message: str) -> None:
        self._append(message, "info")

    def success(self, message: str) -> None:
        self._append(message, "success")

    def warning(self, message: str) -> None:
        self._append(message, "warning")

    def error(self, message: str) -> None:
        self._append(message, "error")

    def command(self, message: str) -> None:
        self._append(message, "command")

    def clear_log(self) -> None:
        self.text.clear()

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    def _append(self, message: str, kind: str) -> None:
        color = _COLORS.get(kind, _COLORS["info"])
        self.text.setCurrentCharFormat(self._format(color))
        self.text.appendPlainText(message)
        self._scroll_to_end()

    def _format(self, color: QColor) -> QTextCharFormat:
        # Constructed lazily to avoid importing at module load.
        from PySide6.QtGui import QTextCharFormat

        char_format = QTextCharFormat()
        char_format.setForeground(QColor(color))
        return char_format

    def _scroll_to_end(self) -> None:
        cursor = self.text.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.text.setTextCursor(cursor)
        self.text.ensureCursorVisible()