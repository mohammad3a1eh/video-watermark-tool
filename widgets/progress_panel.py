"""Progress panel: percentage, stage, ETA, current speed and fps.

Also hosts the run/cancel buttons and the log output panel as a tabbed
section, keeping the main window layout manageable.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core import AppSettings
from core.utils import format_duration
from widgets.log_panel import LogPanel


class ProgressPanel(QFrame):
    """Displays live encoding statistics and the run/cancel controls."""

    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._current_time = 0.0
        self._total_duration = 0.0

        root = QVBoxLayout(self)
        root.setSpacing(10)

        # --- Stats grid -------------------------------------------------
        stats_box = QGroupBox("Processing Status", self)
        stats_layout = QVBoxLayout(stats_box)
        stats_layout.setSpacing(8)

        self.progress_bar = QProgressBar(stats_box)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        stats_layout.addWidget(self.progress_bar)

        self.status_label = QLabel("Ready", stats_box)
        stats_layout.addWidget(self.status_label)

        stats_row = QHBoxLayout()
        stats_row.addWidget(self._stat_widget("Stage", "stage", stats_box))
        stats_row.addWidget(self._stat_widget("Elapsed", "elapsed", stats_box))
        stats_row.addWidget(self._stat_widget("Remaining (ETA)", "eta", stats_box))
        stats_row.addWidget(self._stat_widget("Speed", "speed", stats_box))
        stats_row.addWidget(self._stat_widget("FPS", "fps", stats_box))
        stats_layout.addLayout(stats_row)
        root.addWidget(stats_box)

        # --- Controls ----------------------------------------------------
        controls = QHBoxLayout()
        self.run_button = QPushButton("Start Processing", self)
        self.run_button.setObjectName("primaryButton")
        self.run_button.setMinimumHeight(40)
        self.cancel_button = QPushButton("Cancel", self)
        self.cancel_button.setMinimumHeight(40)
        self.cancel_button.setEnabled(False)
        controls.addWidget(self.run_button)
        controls.addWidget(self.cancel_button)
        root.addLayout(controls)

        # --- Log output ---------------------------------------------------
        self.log_panel = LogPanel(self)
        root.addWidget(self.log_panel, stretch=1)
        self.log_panel.hide()

    # ------------------------------------------------------------------
    # Stats helpers
    # ------------------------------------------------------------------
    def _stat_widget(self, label: str, name: str, parent: QWidget) -> QWidget:
        from PySide6.QtCore import Qt

        box = QGroupBox(label, parent)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(6, 6, 6, 6)
        value = QLabel("--")
        value.setObjectName(f"stat_{name}")
        value.setAlignment(Qt.AlignCenter)
        layout.addWidget(value)
        return box

    def set_stat(self, name: str, text: str) -> None:
        label = self.findChild(QLabel, f"stat_{name}")
        if label is not None:
            label.setText(text)

    def update_progress(
        self,
        percent: float,
        stage: str,
        current_time: float,
        fps: float,
        elapsed: float,
        eta: int,
        speed: str,
        total_duration: float,
    ) -> None:
        """Apply a full progress update."""
        self._current_time = current_time
        self._total_duration = total_duration
        self.progress_bar.setValue(int(percent))
        self.status_label.setText(
            f"{stage}  •  {format_duration(current_time)} / {format_duration(total_duration)}"
        )
        self.set_stat("stage", stage or "--")
        self.set_stat("elapsed", format_duration(elapsed))
        self.set_stat("eta", format_duration(eta))
        self.set_stat("speed", speed or "--")
        self.set_stat("fps", f"{fps:.1f}" if fps else "--")

    def set_busy(self, busy: bool) -> None:
        """Enable/disable the control buttons while processing."""
        self.run_button.setEnabled(not busy)
        self.cancel_button.setEnabled(busy)

    def reset(self, total_duration: float | None = None) -> None:
        """Reset the panel and optionally set the expected output duration."""
        self.progress_bar.setValue(0)
        self.status_label.setText("Ready")
        self.set_stat("stage", "--")
        self.set_stat("elapsed", "--")
        self.set_stat("eta", "--")
        self.set_stat("speed", "--")
        self.set_stat("fps", "--")