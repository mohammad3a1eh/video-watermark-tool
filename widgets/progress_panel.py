"""Progress bars, live statistics and the colour-coded log."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.utils import format_duration

_COLORS = {
    "info": "#cbd5e1",
    "command": "#60a5fa",
    "success": "#4ade80",
    "warning": "#facc15",
    "error": "#f87171",
}


class ProgressPanel(QGroupBox):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Progress", parent)
        v = QVBoxLayout(self)

        self.batch_label = QLabel("No job running.", self)
        self.batch_label.setObjectName("counter")
        v.addWidget(self.batch_label)

        self.batch_bar = QProgressBar(self)
        self.batch_bar.setRange(0, 1000)
        self.batch_bar.setValue(0)
        self.batch_bar.setFormat("All videos: %p %")
        v.addWidget(self.batch_bar)

        self.job_label = QLabel("", self)
        self.job_label.setObjectName("hint")
        v.addWidget(self.job_label)

        self.job_bar = QProgressBar(self)
        self.job_bar.setRange(0, 1000)
        self.job_bar.setValue(0)
        self.job_bar.setFormat("Current video: %p %")
        v.addWidget(self.job_bar)

        grid = QGridLayout()
        self._stats: dict[str, QLabel] = {}
        for col, name in enumerate(("Stage", "Done so far", "Remaining", "Speed", "FPS")):
            caption = QLabel(name, self)
            caption.setObjectName("hint")
            value = QLabel("--", self)
            value.setAlignment(Qt.AlignmentFlag.AlignCenter)
            font = QFont()
            font.setBold(True)
            value.setFont(font)
            grid.addWidget(caption, 0, col, Qt.AlignmentFlag.AlignCenter)
            grid.addWidget(value, 1, col)
            self._stats[name] = value
        v.addLayout(grid)

        self.log = QPlainTextEdit(self)
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(3000)
        mono = QFont()
        mono.setFamilies(["Consolas", "DejaVu Sans Mono", "Menlo", "monospace"])
        mono.setStyleHint(QFont.StyleHint.Monospace)
        mono.setPointSize(9)
        self.log.setFont(mono)
        self.log.setMinimumHeight(60)
        self.log.setMaximumHeight(110)
        v.addWidget(self.log, 1)

        row = QHBoxLayout()
        row.addStretch(1)
        self.clear_log_button = QPushButton("Clear Log", self)
        self.clear_log_button.clicked.connect(self.log.clear)
        row.addWidget(self.clear_log_button)
        v.addLayout(row)

    # ----------------------------------------------------------- stats --
    def reset(self, total_jobs: int) -> None:
        self.batch_bar.setValue(0)
        self.job_bar.setValue(0)
        self.batch_label.setText(f"Starting {total_jobs} video(s)...")
        self.job_label.setText("")
        for label in self._stats.values():
            label.setText("--")

    def set_job(self, index: int, total: int, name: str) -> None:
        self.batch_label.setText(f"Video {index} of {total}")
        self.job_label.setText(name)
        self.job_bar.setValue(0)
        self._stats["Stage"].setText("Encoding")

    def set_job_progress(self, percent: float, out_time: float, total: float, fps: str, speed: str) -> None:
        self.job_bar.setValue(int(percent * 10))
        self._stats["Done so far"].setText(format_duration(out_time))
        self._stats["Speed"].setText(speed or "--")
        try:
            self._stats["FPS"].setText(f"{float(fps):.0f}" if float(fps) else "--")
        except ValueError:
            self._stats["FPS"].setText("--")

    def set_eta(self, seconds: int) -> None:
        self._stats["Remaining"].setText(format_duration(seconds) if seconds else "--")

    def set_batch_done(self, done: int, total: int) -> None:
        if total:
            self.batch_bar.setValue(int(done / total * 1000))

    def set_finished(self, text: str) -> None:
        self.batch_label.setText(text)
        self.job_label.setText("")
        self._stats["Stage"].setText("Idle")
        self._stats["Remaining"].setText("--")

    # ------------------------------------------------------------- log --
    def write(self, text: str, kind: str = "info") -> None:
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(_COLORS.get(kind, _COLORS["info"])))
        self.log.setCurrentCharFormat(fmt)
        self.log.appendPlainText(text)
        cursor = self.log.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.log.setTextCursor(cursor)
