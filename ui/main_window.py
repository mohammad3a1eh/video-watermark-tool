"""Main application window.

Ties together the drop zones, preview panel, watermark/output settings,
progress panel and the batch queue. All processing is delegated to
:class:`FFmpegWorker` threads so the UI never blocks.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QColor, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core import AppSettings
from core.ffmpeg_manager import FFmpegManager, MediaInfo
from core.logger import get_logger
from core.settings import MIN_WINDOW_SIZE, POSITIONS, RESOLUTIONS, WINDOW_TITLE
from core.utils import (
    ensure_suffix,
    format_bytes,
    format_duration,
    unique_output_path,
)
from ui.dialogs import confirm_close, show_error, show_info, show_warning
from widgets.drop_area import DropArea
from widgets.progress_panel import ProgressPanel
from workers.ffmpeg_worker import FFmpegWorker, Job, JobStatus

log = get_logger(__name__)

_QUALITY_LABELS = ("High", "Medium", "Small Size")


class PreviewWorker(QThread):
    """Extracts a thumbnail and probe metadata without blocking the UI."""

    preview_ready = Signal(object, str)

    def __init__(
        self,
        video_path: str,
        manager: FFmpegManager,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._path = video_path
        self._manager = manager

    def run(self) -> None:
        info: MediaInfo | None = None
        thumbnail = ""
        try:
            info = self._manager.probe(self._path)
        except Exception as exc:  # noqa: BLE001 - surfaced to the window
            log.warning("Preview probe failed for %s: %s", self._path, exc)

        try:
            temp_dir = Path(tempfile.gettempdir()) / "video_creator_pro"
            temp_dir.mkdir(parents=True, exist_ok=True)
            target = temp_dir / f"thumb_{abs(hash(self._path))}.jpg"
            command = FFmpegManager.extract_frame_command(
                self._manager.ffmpeg_path, self._path, str(target), 1.5
            )
            creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            result = subprocess.run(
                command,
                capture_output=True,
                timeout=60,
                creationflags=creationflags,
            )
            if result.returncode == 0 and target.is_file():
                thumbnail = str(target)
        except Exception as exc:  # noqa: BLE001
            log.warning("Thumbnail extraction failed: %s", exc)

        self.preview_ready.emit(info, thumbnail)


class MainWindow(QMainWindow):
    """Top-level window of Video Creator Pro."""

    DARK_QSS = """
        QMainWindow, QWidget { background-color: #141a26; color: #e2e8f0; }
        QGroupBox {
            border: 1px solid #2b3446; border-radius: 8px;
            margin-top: 12px; padding-top: 6px; background-color: #1a2130;
        }
        QGroupBox::title { subcontrol-origin: margin; left: 10px; color: #94a3b8; }
        QLabel { color: #e2e8f0; }
        QPushButton {
            background-color: #26314a; color: #e2e8f0;
            border: 1px solid #33405c; border-radius: 6px; padding: 6px 14px;
        }
        QPushButton:hover { background-color: #2f3d5c; }
        QPushButton:disabled { background-color: #1f2738; color: #64748b; }
        QPushButton#primaryButton {
            background-color: #2563eb; border: none; color: white; font-weight: bold;
        }
        QPushButton#primaryButton:hover { background-color: #3b82f6; }
        QPushButton#primaryButton:disabled { background-color: #1e3a5c; color: #64748b; }
        QComboBox, QLineEdit, QSpinBox {
            background-color: #0f1521; color: #e2e8f0;
            border: 1px solid #2b3446; border-radius: 6px; padding: 4px 8px;
        }
        QComboBox QAbstractItemView {
            background-color: #1a2130; color: #e2e8f0; selection-background-color: #2563eb;
        }
        QSlider::groove:horizontal { height: 6px; background: #2b3446; border-radius: 3px; }
        QSlider::handle:horizontal {
            background: #2563eb; width: 14px; margin: -4px 0; border-radius: 7px;
        }
        QProgressBar {
            background-color: #0f172a; border: 1px solid #2b3446;
            border-radius: 6px; text-align: center; color: #e2e8f0;
        }
        QProgressBar::chunk { background-color: #2563eb; border-radius: 5px; }
        QTabWidget::pane { border: 1px solid #2b3446; border-radius: 6px; }
        QTabBar::tab { background: #141a26; padding: 6px 14px; color: #94a3b8; }
        QTabBar::tab:selected { background: #1a2130; color: #e2e8f0; }
        QListWidget { background-color: #0f172a; border: 1px solid #2b3446; }
        QSplitter::handle { background-color: #2b3446; }
        QStatusBar { background-color: #0f172a; color: #94a3b8; }
        QMenuBar { background-color: #0f172a; color: #e2e8f0; }
        QMenuBar::item:selected { background-color: #2563eb; }
        QMenu { background-color: #1a2130; color: #e2e8f0; }
        QMenu::item:selected { background-color: #2563eb; }
    """

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(WINDOW_TITLE)
        self.setMinimumSize(*MIN_WINDOW_SIZE)
        self.setStyleSheet(self.DARK_QSS)

        self._manager = FFmpegManager()
        self._settings = AppSettings.load()

        self._current_worker: FFmpegWorker | None = None
        self._preview_worker: PreviewWorker | None = None
        self._queue: list[Job] = []
        self._started_at = 0.0
        self._eta_seconds = 0
        self._speed_text = ""
        self._current_total = 0.0

        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.setInterval(250)
        self._elapsed_timer.timeout.connect(self._tick_elapsed)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(500)
        self._save_timer.timeout.connect(self._save_settings_now)

        self._build_ui()
        self._make_connections()
        self._restore_file_pickers()

        if not self._manager.available:
            QTimer.singleShot(0, self._announce_ffmpeg_missing)
        else:
            log.info("FFmpeg ready: %s", self._manager.version())
            self.statusBar().showMessage(f"FFmpeg ready • {self._manager.version()}", 8000)

    # ==================================================================
    # UI construction
    # ==================================================================
    def _build_ui(self) -> None:
        central = QWidget(self)
        root = QVBoxLayout(central)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        splitter = QSplitter(Qt.Horizontal, central)
        splitter.setChildrenCollapsible(False)

        left = QWidget(splitter)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(10)

        self.main_drop = DropArea("Main Video", kind="video", parent=left)
        self.teaser_drop = DropArea("Teaser Video", kind="video", parent=left)
        self.watermark_drop = DropArea("Watermark", kind="watermark", parent=left)
        left_layout.addWidget(self.main_drop)
        left_layout.addWidget(self.teaser_drop)
        left_layout.addWidget(self.watermark_drop)

        self.preview_panel = _PreviewPanel(left)
        left_layout.addWidget(self.preview_panel)

        right = QWidget(splitter)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(10)

        self.settings_tabs = QTabWidget(right)
        self._build_watermark_tab()
        self._build_output_tab()
        self._build_batch_tab()
        right_layout.addWidget(self.settings_tabs, stretch=4)

        self.progress_panel = ProgressPanel(self._settings, right)
        right_layout.addWidget(self.progress_panel, stretch=5)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([int(MIN_WINDOW_SIZE[0] * 0.45), int(MIN_WINDOW_SIZE[0] * 0.55)])
        root.addWidget(splitter, stretch=1)
        self.setCentralWidget(central)
        self._build_menus()
        self.statusBar().showMessage("Ready")

    def _build_watermark_tab(self) -> None:
        tab = QWidget()
        layout = QHBoxLayout(tab)
        layout.setSpacing(14)

        settings_box = QGroupBox("Watermark Settings", tab)
        form = QFormLayout(settings_box)
        self.position_combo = QComboBox(settings_box)
        self.position_combo.addItems(POSITIONS)
        form.addRow("Position:", self.position_combo)

        self.margin_spin = QSpinBox(settings_box)
        self.margin_spin.setRange(0, 100)
        self.margin_spin.setSuffix(" px")
        form.addRow("Margin:", self.margin_spin)

        self.scale_spin = QSpinBox(settings_box)
        self.scale_spin.setRange(10, 100)
        self.scale_spin.setSuffix(" %")
        form.addRow("Scale:", self.scale_spin)

        self.opacity_spin = QSpinBox(settings_box)
        self.opacity_spin.setRange(0, 100)
        self.opacity_spin.setSuffix(" %")
        form.addRow("Opacity:", self.opacity_spin)
        layout.addWidget(settings_box, stretch=2)

        preview_box = QGroupBox("Live Preview", tab)
        preview_layout = QVBoxLayout(preview_box)
        self.watermark_preview = _WatermarkPreview(preview_box)
        preview_layout.addWidget(self.watermark_preview)
        layout.addWidget(preview_box, stretch=3)

        self.tab_watermark = tab
        self.settings_tabs.addTab(tab, "Watermark")

    def _build_output_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)

        group = QGroupBox("Output Settings", tab)
        form = QFormLayout(group)

        self.quality_combo = QComboBox(tab)
        self.quality_combo.addItems(_QUALITY_LABELS)
        form.addRow("Quality:", self.quality_combo)

        self.resolution_combo = QComboBox(tab)
        self.resolution_combo.addItems(RESOLUTIONS)
        form.addRow("Resolution:", self.resolution_combo)

        name_row = QHBoxLayout()
        self.filename_edit = QLineEdit(tab)
        self.filename_edit.setPlaceholderText("video_final.mp4")
        self.auto_name_check = QCheckBox("Auto name", tab)
        self.auto_name_check.setToolTip("Generate the output filename automatically")
        name_row.addWidget(self.filename_edit, stretch=1)
        name_row.addWidget(self.auto_name_check)
        form.addRow("Filename:", name_row)

        dir_row = QHBoxLayout()
        self.output_dir_edit = QLineEdit(tab)
        self.output_dir_edit.setPlaceholderText("Empty = same folder as the main video")
        self.output_dir_edit.setToolTip("Choose where to save the final video")
        browse_button = QPushButton("Browse…", tab)
        browse_button.clicked.connect(self._browse_output_dir)
        dir_row.addWidget(self.output_dir_edit, stretch=1)
        dir_row.addWidget(browse_button)
        form.addRow("Output folder:", dir_row)

        layout.addWidget(group)
        layout.addStretch(1)
        self.tab_output = tab
        self.settings_tabs.addTab(tab, "Output")

    def _build_batch_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(8)

        controls = QHBoxLayout()
        self.add_batch_button = QPushButton("Add to Queue", tab)
        self.start_queue_button = QPushButton("Start Queue", tab)
        self.start_queue_button.setObjectName("primaryButton")
        controls.addWidget(self.add_batch_button)
        controls.addWidget(self.start_queue_button)
        layout.addLayout(controls)

        self.queue_list = QListWidget(tab)
        layout.addWidget(self.queue_list, stretch=1)
        self.tab_batch = tab
        self.settings_tabs.addTab(tab, "Batch")

    def _build_menus(self) -> None:
        menubar = self.menuBar()
        file_menu = menubar.addMenu("&File")
        clear_action = file_menu.addAction("&Clear All Selections")
        clear_action.triggered.connect(self._clear_all)
        quit_action = file_menu.addAction("&Quit")
        quit_action.setShortcut("Ctrl+Q")
        quit_action.triggered.connect(self.close)

        help_menu = menubar.addMenu("&Help")
        help_menu.addAction("&About").triggered.connect(self._show_about)

    # ==================================================================
    # Connections
    # ==================================================================
    def _make_connections(self) -> None:
        self.main_drop.file_selected.connect(self._main_selected)
        self.teaser_drop.file_selected.connect(self._teaser_selected)
        self.watermark_drop.file_selected.connect(self._watermark_selected)

        for combo in (self.position_combo, self.quality_combo, self.resolution_combo):
            combo.currentTextChanged.connect(self._on_settings_changed)
        for spin in (self.margin_spin, self.scale_spin, self.opacity_spin):
            spin.valueChanged.connect(self._on_settings_changed)

        self.position_combo.currentTextChanged.connect(
            self.watermark_preview.set_position
        )
        self.filename_edit.textChanged.connect(self._on_settings_changed)
        self.auto_name_check.toggled.connect(self._on_auto_name)
        self.output_dir_edit.textChanged.connect(self._on_settings_changed)

        self.progress_panel.run_button.clicked.connect(self._start_processing)
        self.progress_panel.cancel_button.clicked.connect(self._cancel_processing)
        self.add_batch_button.clicked.connect(self._add_to_queue)
        self.start_queue_button.clicked.connect(self._process_queue)

    # ==================================================================
    # File handling & preview
    # ==================================================================
    def _main_selected(self, path: str) -> None:
        self._settings.last_main_video = path
        self._save_settings_now()
        self._start_preview(path)

    def _teaser_selected(self, path: str) -> None:
        self._settings.last_teaser_video = path
        self._save_settings_now()

    def _watermark_selected(self, path: str) -> None:
        self._settings.last_watermark_image = path
        self._save_settings_now()
        self.watermark_preview.load_watermark(
            path, self.scale_spin.value(), self.opacity_spin.value()
        )

    def _start_preview(self, path: str) -> None:
        if self._preview_worker is not None and self._preview_worker.isRunning():
            self._preview_worker.requestInterruption()
        self.preview_panel.set_loading()
        self._preview_worker = PreviewWorker(path, self._manager, self)
        self._preview_worker.preview_ready.connect(self.preview_panel.set_info)
        self._preview_worker.start()

    # ==================================================================
    # Settings persistence
    # ==================================================================
    def _on_settings_changed(self, *_args: object) -> None:
        self.watermark_preview.load_watermark(
            self.watermark_drop.file_path,
            self.scale_spin.value(),
            self.opacity_spin.value(),
        )
        self._save_timer.start()

    def _on_auto_name(self, checked: bool) -> None:
        self.filename_edit.setEnabled(not checked)
        self._save_timer.start()

    def _browse_output_dir(self) -> None:
        directory = QFileDialog.getExistingDirectory(
            self, "Select output folder", self._settings.output_directory.as_posix()
        )
        if directory:
            self.output_dir_edit.setText(directory)

    def _gather_settings(self) -> None:
        self._settings.watermark.position = self.position_combo.currentText()
        self._settings.watermark.margin = self.margin_spin.value()
        self._settings.watermark.scale = self.scale_spin.value()
        self._settings.watermark.opacity = self.opacity_spin.value()
        self._settings.output.quality = self.quality_combo.currentText()
        self._settings.output.resolution = self.resolution_combo.currentText()
        self._settings.output.custom_filename = self.filename_edit.text().strip()
        self._settings.output.auto_filename = self.auto_name_check.isChecked()
        self._settings.output.output_dir = self.output_dir_edit.text().strip()

    def _save_settings_now(self) -> None:
        self._gather_settings()
        self._settings.save()

    def _restore_file_pickers(self) -> None:
        wm = self._settings.watermark
        out = self._settings.output
        self.position_combo.setCurrentText(wm.position)
        self.margin_spin.setValue(wm.margin)
        self.scale_spin.setValue(wm.scale)
        self.opacity_spin.setValue(wm.opacity)
        self.quality_combo.setCurrentText(out.quality)
        self.resolution_combo.setCurrentText(out.resolution)
        self.filename_edit.setText(out.custom_filename)
        self.auto_name_check.setChecked(out.auto_filename)
        self.filename_edit.setEnabled(not out.auto_filename)
        self.output_dir_edit.setText(out.output_dir)

        for path_attr, drop in (
            ("last_main_video", self.main_drop),
            ("last_teaser_video", self.teaser_drop),
            ("last_watermark_image", self.watermark_drop),
        ):
            path = getattr(self._settings, path_attr)
            if path and Path(path).is_file():
                drop.set_file(path)

        if self.watermark_drop.file_path:
            self.watermark_preview.load_watermark(
                self.watermark_drop.file_path, wm.scale, wm.opacity
            )

    # ==================================================================
    # Processing pipeline
    # ==================================================================
    def _build_job(self) -> Job | None:
        self._gather_settings()
        missing: list[str] = []
        if not self.main_drop.file_path:
            missing.append("a main video")
        if not self.teaser_drop.file_path:
            missing.append("a teaser video")
        if not self.watermark_drop.file_path:
            missing.append("a watermark image (PNG)")
        if missing:
            show_warning(self, "Missing inputs", "Please select " + ", ".join(missing) + ".")
            return None

        directory = Path(self._settings.output_directory)
        if self._settings.output.auto_filename:
            name = f"{Path(self.main_drop.file_path).stem}_final.mp4"
        else:
            name = ensure_suffix(
                self._settings.output.custom_filename or "video_final", ".mp4"
            )
        output_path = unique_output_path(directory, name)

        return Job(
            main_video=self.main_drop.file_path,
            teaser_video=self.teaser_drop.file_path,
            watermark_image=self.watermark_drop.file_path,
            output_path=str(output_path),
            watermark_position=self._settings.watermark.position,
            watermark_margin=self._settings.watermark.margin,
            watermark_scale=self._settings.watermark.scale,
            watermark_opacity=self._settings.watermark.opacity,
            quality=self._settings.output.quality,
            resolution=self._settings.output.resolution,
            label=output_path.name,
        )

    def _start_processing(self) -> None:
        job = self._build_job()
        if job is not None:
            self._run_job(job)

    def _add_to_queue(self) -> None:
        job = self._build_job()
        if job is None:
            return
        self._queue.append(job)
        item = QListWidgetItem(f"[Waiting] {job.label}")
        item.setData(Qt.UserRole, job)
        self.queue_list.addItem(item)
        show_info(self, "Added to queue", f'"{job.label}" was added to the queue.')

    def _process_queue(self) -> None:
        pending = [job for job in self._queue if job.status == JobStatus.WAITING]
        if not pending:
            show_warning(
                self, "Empty queue", "Add jobs to the queue first, then press Start Queue."
            )
            return
        self._start_next_in_queue()

    def _start_next_in_queue(self) -> None:
        if self._current_worker is not None:
            return
        for job in self._queue:
            if job.status == JobStatus.WAITING:
                self._run_job(job)
                return
        self.progress_panel.set_busy(False)
        self.statusBar().showMessage("Queue finished", 5000)

    def _run_job(self, job: Job) -> None:
        worker = FFmpegWorker(job, self._manager, parent=self)
        worker.progress.connect(self._on_progress)
        worker.eta.connect(self._on_eta)
        worker.log_line.connect(self.progress_panel.log_panel.info)
        worker.warning_line.connect(self.progress_panel.log_panel.warning)
        worker.error_line.connect(self.progress_panel.log_panel.error)
        worker.completed.connect(self._on_job_completed)
        worker.failed.connect(self._on_job_failed)
        worker.cancelled.connect(self._on_job_cancelled)

        self._current_worker = worker
        self.progress_panel.set_busy(True)
        self.progress_panel.log_panel.show()
        self._started_at = time.monotonic()
        self._elapsed_timer.start()
        self._current_total = job.total_duration
        worker.start()
        log.info("Worker started for %s", job.label or job.output_path)

    def _on_progress(
        self, percent: float, stage: str, current_time: float, fps: float
    ) -> None:
        elapsed = int(time.monotonic() - self._started_at)
        # The worker updates job.total_duration once it has probed the files;
        # read it live instead of the pre-probe default (1.0).
        total_duration = (
            self._current_worker.job.total_duration
            if self._current_worker is not None
            else self._current_total
        )
        self.progress_panel.update_progress(
            percent=percent,
            stage=stage,
            current_time=current_time,
            fps=fps,
            elapsed=elapsed,
            eta=self._eta_seconds,
            speed=self._speed_text,
            total_duration=total_duration,
        )

    def _on_eta(self, eta: int, speed: str, _stage: str) -> None:
        self._eta_seconds = eta
        self._speed_text = speed

    def _tick_elapsed(self) -> None:
        self.progress_panel.set_stat("elapsed", format_duration(time.monotonic() - self._started_at))

    def _finish_current_job(self) -> None:
        if self._current_worker is not None:
            worker = self._current_worker
            self._current_worker = None
            worker.wait(3000)
            worker.deleteLater()
        self._elapsed_timer.stop()
        self._start_next_in_queue()

    def _on_job_completed(self, job: Job) -> None:
        self._update_queue_item(job)
        self.progress_panel.log_panel.success(f"Completed: {job.output_path}")
        show_info(
            self,
            "Processing complete",
            f"The final video was saved to:\n\n{job.output_path}",
        )
        self._finish_current_job()

    def _on_job_failed(self, job: Job, message: str) -> None:
        self._update_queue_item(job)
        self.progress_panel.log_panel.error(message)
        show_error(self, "Processing failed", message)
        self._finish_current_job()

    def _on_job_cancelled(self) -> None:
        self.progress_panel.log_panel.warning("Processing cancelled by the user.")
        if self._current_worker is not None:
            self._update_queue_item(self._current_worker.job)
        self._finish_current_job()

    def _cancel_processing(self) -> None:
        if self._current_worker is not None:
            log.info("User requested cancellation")
            self._current_worker.request_cancel()

    def _update_queue_item(self, job: Job) -> None:
        colors = {
            JobStatus.COMPLETED: QColor("#4ade80"),
            JobStatus.FAILED: QColor("#f87171"),
            JobStatus.CANCELLED: QColor("#facc15"),
            JobStatus.RUNNING: QColor("#60a5fa"),
        }
        for index in range(self.queue_list.count()):
            item = self.queue_list.item(index)
            if item.data(Qt.UserRole) is job:
                item.setText(f"[{job.status.value}] {job.label}")
                item.setForeground(colors.get(job.status, QColor("#cbd5e1")))
                break

    # ==================================================================
    # Misc
    # ==================================================================
    def _announce_ffmpeg_missing(self) -> None:
        show_error(
            self,
            "FFmpeg not found",
            "FFmpeg / FFprobe could not be located on this system.\n\n"
            "Install FFmpeg (e.g. `sudo apt install ffmpeg` or `winget install ffmpeg`) "
            "or set the FFMPEG_PATH / FFPROBE_PATH environment variables, then "
            "restart the application.",
        )

    def _clear_all(self) -> None:
        self.main_drop.clear()
        self.teaser_drop.clear()
        self.watermark_drop.clear()
        self.preview_panel.clear()
        self._settings.last_main_video = ""
        self._settings.last_teaser_video = ""
        self._settings.last_watermark_image = ""
        self._save_settings_now()

    def _show_about(self) -> None:
        show_info(
            self,
            "About Video Creator Pro",
            "Video Creator Pro — v1.0.0\n\n"
            "Add watermarks, prepend a teaser and compress videos with FFmpeg.",
            "Built with Python 3.12 • PySide6 • FFmpeg\nMIT License",
        )

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._current_worker is not None and self._current_worker.isRunning():
            if not confirm_close(self):
                event.ignore()
                return
            self._current_worker.request_cancel()
            self._current_worker.wait(5000)
        self._save_settings_now()
        super().closeEvent(event)


class _PreviewPanel(QGroupBox):
    """Video thumbnail and metadata display."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Main Video Preview", parent)
        layout = QVBoxLayout(self)

        self.thumbnail_label = QLabel(self)
        self.thumbnail_label.setAlignment(Qt.AlignCenter)
        self.thumbnail_label.setMinimumHeight(140)
        self.thumbnail_label.setText("Select a video for its preview…")
        layout.addWidget(self.thumbnail_label)

        form = QFormLayout()
        self.duration_label = QLabel("--")
        self.resolution_label = QLabel("--")
        self.codec_label = QLabel("--")
        self.audio_label = QLabel("--")
        self.fps_label = QLabel("--")
        self.size_label = QLabel("--")
        for label, widget in (
            ("Duration", self.duration_label),
            ("Resolution", self.resolution_label),
            ("Video codec", self.codec_label),
            ("Audio codec", self.audio_label),
            ("Frame rate", self.fps_label),
            ("File size", self.size_label),
        ):
            form.addRow(label, widget)
        layout.addLayout(form)

    def set_loading(self) -> None:
        self.thumbnail_label.setText("Analyzing…")
        for widget in (
            self.duration_label,
            self.resolution_label,
            self.codec_label,
            self.audio_label,
            self.fps_label,
            self.size_label,
        ):
            widget.setText("…")

    def set_info(self, info: MediaInfo | None, thumbnail_path: str | None) -> None:
        if thumbnail_path and Path(thumbnail_path).is_file():
            pixmap = QPixmap(thumbnail_path)
            if not pixmap.isNull():
                self.thumbnail_label.setPixmap(
                    pixmap.scaled(
                        max(1, self.thumbnail_label.width()),
                        140,
                        Qt.KeepAspectRatio,
                        Qt.SmoothTransformation,
                    )
                )
            else:
                self.thumbnail_label.setText("Preview unavailable")
        else:
            self.thumbnail_label.setText("Preview unavailable")

        if info is None:
            for widget in (
                self.duration_label,
                self.resolution_label,
                self.codec_label,
                self.audio_label,
                self.fps_label,
                self.size_label,
            ):
                widget.setText("--")
            return

        self.duration_label.setText(format_duration(info.duration))
        self.resolution_label.setText(info.resolution_text)
        self.codec_label.setText(info.codec or "--")
        self.audio_label.setText(info.audio_codec or "none")
        fps = f"{info.frame_rate_value:.1f} fps" if info.frame_rate_value else "--"
        self.fps_label.setText(fps)
        self.size_label.setText(format_bytes(info.size_bytes))

    def clear(self) -> None:
        self.thumbnail_label.clear()
        self.thumbnail_label.setText("Select a video for its preview…")
        for widget in (
            self.duration_label,
            self.resolution_label,
            self.codec_label,
            self.audio_label,
            self.fps_label,
            self.size_label,
        ):
            widget.setText("--")


def _apply_pixmap_opacity(pixmap: QPixmap, opacity: float) -> QPixmap:
    """Return a copy of ``pixmap`` with its alpha channel scaled by ``opacity``.

    Avoids ``QGraphicsOpacityEffect``, which fails to render widgets at
    opacity values below 100%.
    """
    from PySide6.QtGui import QImage

    image = pixmap.toImage().convertToFormat(
        QImage.Format.Format_ARGB32_Premultiplied
    )
    width, height = image.width(), image.height()
    for y in range(height):
        for x in range(width):
            color = image.pixelColor(x, y)
            color.setAlpha(int(color.alpha() * opacity))
            image.setPixelColor(x, y, color)
    return QPixmap.fromImage(image)


class _WatermarkPreview(QFrame):
    """Approximate live preview of the watermark over a dark canvas.

    Shows the selected watermark scaled/positioned as configured; position
    mapping mirrors the FFmpeg ``overlay`` coordinates.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(170)
        self.setStyleSheet("background-color:#0f1521; border-radius:8px;")

        self._source_path = ""
        self._scale = 20
        self._opacity = 80
        self._position = "Bottom Right"
        self._drag_offset = (0, 0)

        self._canvas = QLabel(self)
        self._canvas.setAlignment(Qt.AlignCenter)
        self._canvas.setText("Load a PNG watermark to preview")
        self._canvas.setStyleSheet("background:transparent;")

        self._wm_label = QLabel(self)
        self._wm_label.setStyleSheet("background:transparent;")
        self._wm_label.hide()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._canvas.setGeometry(0, 0, self.width(), self.height())
        self._render()

    def load_watermark(self, path: str, scale: int, opacity: int) -> None:
        self._source_path = path
        self._scale = max(10, min(100, scale))
        self._opacity = max(0, min(100, opacity))
        if not path or not Path(path).is_file():
            self._canvas.setText("Load a PNG watermark to preview")
            self._wm_label.hide()
            return
        self._render()

    def _render(self) -> None:
        if not self._source_path:
            return
        pixmap = QPixmap(self._source_path)
        if pixmap.isNull():
            self._canvas.setText("Could not load the watermark image")
            self._wm_label.hide()
            return
        target_w = max(1, int(self.width() * (self._scale / 100.0)))
        scaled = pixmap.scaledToWidth(target_w, Qt.SmoothTransformation)
        # Apply the opacity directly to the pixmap's alpha channel.
        # (A QGraphicsOpacityEffect renders the widget blank below 100%.)
        if self._opacity < 100:
            scaled = _apply_pixmap_opacity(scaled, self._opacity / 100.0)

        self._wm_label.setPixmap(scaled)
        self._wm_label.resize(scaled.size())
        self._wm_label.adjustSize()

        canvas_w, canvas_h = self.width(), self.height()
        margin = 12
        position = self._position_hint()
        x, y = 0, 0
        if position == "Center":
            x = (canvas_w - scaled.width()) // 2
            y = (canvas_h - scaled.height()) // 2
        elif position == "Top Right":
            x, y = canvas_w - scaled.width() - margin, margin
        elif position == "Top Left":
            x, y = margin, margin
        elif position == "Bottom Left":
            x, y = margin, canvas_h - scaled.height() - margin
        else:  # Bottom Right (default)
            x, y = canvas_w - scaled.width() - margin, canvas_h - scaled.height() - margin
        self._drag_offset = (x, y)

        from PySide6.QtCore import QPoint

        self._wm_label.move(x, y)
        self._canvas.setText("")
        self._wm_label.show()

    def _position_hint(self) -> str:
        return self._position

    def set_position(self, position: str) -> None:
        self._position = position
        self._render()