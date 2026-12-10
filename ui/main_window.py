"""Main window.

Layout (same structure as the watermark tool):
  left   : 1. videos to process (list) and the selected video's preview
  right  : tabs 2. Watermark, 3. Intro & Outro, 4. Output
  bottom : progress and log, with the action buttons
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QActionGroup, QCloseEvent, QDesktopServices, QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.ffmpeg_manager import IMAGE_EXTENSIONS, FFmpegManager
from core.logger import get_logger
from core.paths import APP_VERSION, WINDOW_TITLE
from core.settings import POSITIONS, QUALITIES, RESOLUTIONS, AppSettings
from core.utils import safe_name, unique_path
from ui.theme import theme_stylesheet
from widgets.drop_zone import DropZone
from widgets.previews import MediaInfoGrid, WatermarkPreview
from widgets.progress_panel import ProgressPanel
from widgets.video_list import VideoListWidget
from workers.ffmpeg_worker import (
    BatchWorker,
    JobResult,
    JobSpec,
    MediaInspectWorker,
)

log = get_logger(__name__)

PREVIEW_SECONDS = 8.0

HOW_TO_USE = """\
<h2>How to use</h2>
<ol>
<li><b>Add videos (1).</b> Click the list or drop several video files at once.
All of them get the same settings.</li>
<li><b>Watermark (2).</b> Choose a PNG. Pick a fixed place, or
<i>Random</i> so it moves to new places every few seconds.</li>
<li><b>Intro & Outro (3).</b> Optional. Choose a video or an image for the start
and/or the end. For an image you are asked how many seconds to show it.</li>
<li><b>Output (4).</b> Quality, resolution, file name and folder.</li>
<li>Press <b>Start Processing</b>. Use <b>Preview 8 Seconds</b> to check the result first.</li>
</ol>
<p>Leave the watermark, intro or outro empty to skip it. The video is still
re-encoded, so you can use the app only to compress videos.</p>
<p>The original files are never changed.</p>
"""


class VideoEditorWindow(QMainWindow):
    def __init__(self, manager: FFmpegManager) -> None:
        super().__init__()
        self.setWindowTitle(WINDOW_TITLE)
        self.setMinimumSize(1180, 820)
        self.resize(1360, 940)

        self._manager = manager
        self._settings = AppSettings.load()
        self._batch: BatchWorker | None = None
        self._inspectors: list[MediaInspectWorker] = []
        self._results: list[JobResult] = []
        self._batch_total = 0
        self._batch_done = 0
        self._preview_mode = False
        self._last_output_dir = ""
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(400)
        self._save_timer.timeout.connect(self._save_settings)

        self._build_ui()
        self._build_menus()
        self._connect()
        self._restore()

        if not manager.available:
            QTimer.singleShot(200, self._warn_missing_ffmpeg)
        else:
            self.statusBar().showMessage(f"FFmpeg ready - {manager.version()}", 8000)

    # ================================================================ UI ==
    def _build_menus(self) -> None:
        menubar = self.menuBar()
        file_menu = menubar.addMenu("&File")
        add = file_menu.addAction("&Add Videos...")
        add.setShortcut(QKeySequence("Ctrl+O"))
        add.triggered.connect(self._on_add_videos)
        remove = file_menu.addAction("&Remove Selected")
        remove.setShortcut(QKeySequence(Qt.Key.Key_Delete))
        remove.triggered.connect(self.video_list.remove_selected)
        clear = file_menu.addAction("&Clear List")
        clear.triggered.connect(self.video_list.clear_all)
        file_menu.addSeparator()
        quit_action = file_menu.addAction("&Quit")
        quit_action.setShortcut(QKeySequence("Ctrl+Q"))
        quit_action.triggered.connect(self.close)

        view_menu = menubar.addMenu("&View")
        group = QActionGroup(self)
        self._theme_actions: dict[str, object] = {}
        for label, value in (("Dark theme", "dark"), ("Light theme", "light")):
            action = view_menu.addAction(label)
            action.setCheckable(True)
            group.addAction(action)
            action.triggered.connect(lambda _c=False, v=value: self._set_theme(v))
            self._theme_actions[value] = action

        help_menu = menubar.addMenu("&Help")
        how = help_menu.addAction("&How to Use")
        how.setShortcut(QKeySequence("F1"))
        how.triggered.connect(self._show_help)
        help_menu.addAction("&About").triggered.connect(self._show_about)

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(10)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        title = QLabel(WINDOW_TITLE)
        title.setObjectName("appTitle")
        sub = QLabel("Add an intro, an outro and a watermark to one or many videos, then compress them.")
        sub.setObjectName("appSubtitle")
        titles.addWidget(title)
        titles.addWidget(sub)
        header.addLayout(titles, 1)
        steps = QLabel("1 Videos   \u2192   2 Watermark   \u2192   3 Intro & Outro   \u2192   4 Output")
        steps.setObjectName("hint")
        header.addWidget(steps, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(header)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._build_left())
        splitter.addWidget(self._build_tabs())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([400, 900])
        root.addWidget(splitter, 1)

        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        self.progress = ProgressPanel()
        bottom.addWidget(self.progress, 1)
        bottom.addWidget(self._build_actions(), 0)
        root.addLayout(bottom)
        self.statusBar().showMessage("Ready. Step 1: add one or more videos.")

    def _build_left(self) -> QWidget:
        wrap = QWidget()
        v = QVBoxLayout(wrap)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)

        box = QGroupBox("Step 1 - Videos to process")
        bv = QVBoxLayout(box)
        self.video_list = VideoListWidget()
        self.video_list.setMinimumHeight(120)
        bv.addWidget(self.video_list, 1)
        row = QHBoxLayout()
        self.btn_add = QPushButton("Add Videos...")
        self.btn_remove = QPushButton("Remove")
        self.btn_clear = QPushButton("Clear")
        row.addWidget(self.btn_add)
        row.addWidget(self.btn_remove)
        row.addWidget(self.btn_clear)
        bv.addLayout(row)
        self.count_label = QLabel("No videos added yet.")
        self.count_label.setObjectName("counter")
        bv.addWidget(self.count_label)
        hint = QLabel("Click the list to preview a video. Drop several files at once.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        bv.addWidget(hint)
        v.addWidget(box, 1)

        preview = QGroupBox("Selected video")
        preview.setMinimumHeight(300)
        pv = QVBoxLayout(preview)
        self.main_thumb = QLabel("Select a video to see its preview.")
        self.main_thumb.setObjectName("thumbnail")
        self.main_thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.main_thumb.setMinimumSize(220, 124)
        self.main_thumb.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        pv.addWidget(self.main_thumb)
        self.main_info = MediaInfoGrid()
        pv.addWidget(self.main_info)
        v.addWidget(preview)
        return wrap

    def _build_tabs(self) -> QTabWidget:
        self.tabs = QTabWidget()
        self.tabs.addTab(self._scroll(self._watermark_tab()), "2. Watermark")
        self.tabs.addTab(self._scroll(self._intro_outro_tab()), "3. Intro && Outro")
        self.tabs.addTab(self._scroll(self._output_tab()), "4. Output")
        return self.tabs

    @staticmethod
    def _scroll(widget: QWidget) -> QScrollArea:
        widget.setObjectName("scrollContent")
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(widget)
        return area

    def _watermark_tab(self) -> QWidget:
        page = QWidget()
        h = QHBoxLayout(page)
        h.setContentsMargins(12, 14, 12, 12)
        h.setSpacing(14)

        left = QVBoxLayout()
        img_box = QGroupBox("Watermark image (optional)")
        iv = QVBoxLayout(img_box)
        self.wm_zone = DropZone("Watermark", "png", parent=img_box)
        iv.addWidget(self.wm_zone)
        remove = QPushButton("Remove Watermark")
        remove.clicked.connect(self._on_remove_watermark)
        iv.addWidget(remove)
        left.addWidget(img_box)

        mode_box = QGroupBox("Placement")
        mv = QVBoxLayout(mode_box)
        self.mode_fixed = QRadioButton("Fixed place")
        self.mode_random = QRadioButton("Random: moves to new places during the video")
        self.mode_fixed.setChecked(True)
        self._mode_group = QButtonGroup(self)
        self._mode_group.addButton(self.mode_fixed)
        self._mode_group.addButton(self.mode_random)
        mv.addWidget(self.mode_fixed)
        mv.addWidget(self.mode_random)
        form = QFormLayout()
        self.position_combo = QComboBox()
        self.position_combo.addItems(POSITIONS)
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(1, 600)
        self.interval_spin.setSuffix(" s")
        self.interval_spin.setToolTip("How often the watermark jumps to a new random place.")
        form.addRow("Position:", self.position_combo)
        form.addRow("Move every:", self.interval_spin)
        mv.addLayout(form)
        left.addWidget(mode_box)
        left.addStretch(1)
        h.addLayout(left, 1)

        right = QVBoxLayout()
        look = QGroupBox("Size and opacity")
        lf = QFormLayout(look)
        self.margin_spin = QSpinBox()
        self.margin_spin.setRange(0, 200)
        self.margin_spin.setSuffix(" px")
        self.scale_spin = QSpinBox()
        self.scale_spin.setRange(5, 100)
        self.scale_spin.setSuffix(" % of width")
        opacity_row = QHBoxLayout()
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(5, 100)
        self.opacity_label = QLabel("80 %")
        self.opacity_label.setMinimumWidth(44)
        opacity_row.addWidget(self.opacity_slider, 1)
        opacity_row.addWidget(self.opacity_label)
        lf.addRow("Margin from edge:", self.margin_spin)
        lf.addRow("Width:", self.scale_spin)
        lf.addRow("Opacity:", opacity_row)
        right.addWidget(look)

        preview_box = QGroupBox("Live preview")
        pv = QVBoxLayout(preview_box)
        self.wm_preview = WatermarkPreview()
        pv.addWidget(self.wm_preview, 1)
        self.shuffle_button = QPushButton("Show Another Random Place")
        self.shuffle_button.setToolTip("Random mode: show the watermark in another place.")
        pv.addWidget(self.shuffle_button)
        right.addWidget(preview_box, 1)
        h.addLayout(right, 1)
        return page

    def _intro_outro_tab(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(12, 14, 12, 12)
        v.setSpacing(12)
        intro_hint = QLabel(
            "Intro plays before the main video, outro after it. Each one can be a video or a still "
            "image. For an image you choose how many seconds it stays on screen. Leave empty to skip."
        )
        intro_hint.setObjectName("hint")
        intro_hint.setWordWrap(True)
        v.addWidget(intro_hint)

        row = QHBoxLayout()
        row.setSpacing(14)
        self.intro_zone, self.intro_duration = self._segment_box(row, "Intro (start)", "intro")
        self.outro_zone, self.outro_duration = self._segment_box(row, "Outro (end)", "outro")
        v.addLayout(row, 1)
        return page

    def _segment_box(self, row: QHBoxLayout, title: str, key: str) -> tuple[DropZone, QDoubleSpinBox]:
        box = QGroupBox(title)
        bv = QVBoxLayout(box)
        zone = DropZone(title, "media", parent=box)
        zone.setMinimumHeight(150)
        bv.addWidget(zone, 1)
        form = QFormLayout()
        duration = QDoubleSpinBox()
        duration.setRange(0.5, 600.0)
        duration.setDecimals(1)
        duration.setSuffix(" s")
        duration.setToolTip("Only used when the selected file is an image.")
        duration.setEnabled(False)
        form.addRow("Image duration:", duration)
        bv.addLayout(form)
        remove = QPushButton(f"Remove {title.split(' ')[0]}")
        remove.clicked.connect(lambda: self._clear_segment(key))
        bv.addWidget(remove)
        row.addWidget(box, 1)
        return zone, duration

    def _output_tab(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(12, 14, 12, 12)
        v.setSpacing(12)

        quality_box = QGroupBox("Quality and size")
        qf = QFormLayout(quality_box)
        self.quality_combo = QComboBox()
        self.quality_combo.addItems(QUALITIES)
        self.quality_combo.setToolTip("High = best quality, bigger file. Small Size = smaller file.")
        self.resolution_combo = QComboBox()
        self.resolution_combo.addItems(RESOLUTIONS)
        self.resolution_combo.setToolTip("Original keeps the size of the main video.")
        qf.addRow("Quality:", self.quality_combo)
        qf.addRow("Resolution:", self.resolution_combo)
        v.addWidget(quality_box)

        name_box = QGroupBox("File name and folder")
        nf = QFormLayout(name_box)
        self.auto_name = QRadioButton("Automatic: <video name>_final.mp4")
        self.custom_name_radio = QRadioButton("Custom name:")
        self.auto_name.setChecked(True)
        self._name_group = QButtonGroup(self)
        self._name_group.addButton(self.auto_name)
        self._name_group.addButton(self.custom_name_radio)
        self.custom_name_edit = QLineEdit()
        self.custom_name_edit.setPlaceholderText("video_final")
        nf.addRow(self.auto_name)
        nf.addRow(self.custom_name_radio, self.custom_name_edit)
        dir_row = QHBoxLayout()
        self.output_dir_edit = QLineEdit()
        self.output_dir_edit.setPlaceholderText("Empty = same folder as each original video")
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse_output_dir)
        dir_row.addWidget(self.output_dir_edit, 1)
        dir_row.addWidget(browse)
        nf.addRow("Output folder:", dir_row)
        v.addWidget(name_box)
        v.addStretch(1)
        return page

    def _build_actions(self) -> QWidget:
        wrap = QWidget()
        v = QVBoxLayout(wrap)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        self.btn_start = QPushButton("Start Processing")
        self.btn_start.setObjectName("primary")
        self.btn_start.setMinimumHeight(48)
        self.btn_preview = QPushButton("Preview 8 Seconds")
        self.btn_preview.setToolTip("Make a short test clip (intro + first 8 seconds) and open it.")
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setEnabled(False)
        self.btn_open = QPushButton("Open Output Folder")
        self.btn_open.setEnabled(False)
        v.addStretch(1)
        for button in (self.btn_start, self.btn_preview, self.btn_cancel, self.btn_open):
            button.setMinimumWidth(190)
            v.addWidget(button)
        v.addStretch(1)
        return wrap

    # ============================================================ wiring ==
    def _connect(self) -> None:
        self.btn_add.clicked.connect(self._on_add_videos)
        self.btn_remove.clicked.connect(self.video_list.remove_selected)
        self.btn_clear.clicked.connect(self.video_list.clear_all)
        self.video_list.changed.connect(self._on_list_changed)
        self.video_list.currentItemChanged.connect(lambda *_: self._on_video_selected())

        self.wm_zone.changed.connect(self._on_wm_changed)
        self.wm_zone.rejected.connect(lambda p: self._warn("Unsupported file", f"Please choose a PNG image.\n{p}"))
        self.intro_zone.changed.connect(lambda p: self._on_segment_changed("intro", p))
        self.outro_zone.changed.connect(lambda p: self._on_segment_changed("outro", p))
        self.intro_zone.rejected.connect(lambda p: self._reject_segment(p))
        self.outro_zone.rejected.connect(lambda p: self._reject_segment(p))
        self.intro_duration.valueChanged.connect(self._on_settings_changed)
        self.outro_duration.valueChanged.connect(self._on_settings_changed)

        self.mode_fixed.toggled.connect(self._on_settings_changed)
        self.mode_random.toggled.connect(self._on_settings_changed)
        self.position_combo.currentIndexChanged.connect(self._on_settings_changed)
        self.interval_spin.valueChanged.connect(self._on_settings_changed)
        self.margin_spin.valueChanged.connect(self._on_settings_changed)
        self.scale_spin.valueChanged.connect(self._on_settings_changed)
        self.opacity_slider.valueChanged.connect(self._on_settings_changed)
        self.shuffle_button.clicked.connect(self.wm_preview.shuffle)

        self.quality_combo.currentIndexChanged.connect(self._on_settings_changed)
        self.resolution_combo.currentIndexChanged.connect(self._on_settings_changed)
        self.auto_name.toggled.connect(self._on_settings_changed)
        self.custom_name_radio.toggled.connect(self._on_settings_changed)
        self.custom_name_edit.textChanged.connect(self._on_settings_changed)
        self.output_dir_edit.textChanged.connect(self._on_settings_changed)

        self.btn_start.clicked.connect(self._on_start)
        self.btn_preview.clicked.connect(self._on_preview)
        self.btn_cancel.clicked.connect(self._on_cancel)
        self.btn_open.clicked.connect(self._on_open_output)

    # ========================================================= settings ==
    def _restore(self) -> None:
        s = self._settings
        self._set_theme(s.theme, remember=False)
        self.mode_random.setChecked(s.wm_mode == "random")
        self.mode_fixed.setChecked(s.wm_mode != "random")
        self._set_combo(self.position_combo, s.wm_position)
        self.margin_spin.setValue(s.wm_margin)
        self.scale_spin.setValue(s.wm_scale)
        self.opacity_slider.setValue(s.wm_opacity)
        self.interval_spin.setValue(int(round(s.wm_interval)))
        self._set_combo(self.quality_combo, s.quality)
        self._set_combo(self.resolution_combo, s.resolution)
        self.custom_name_radio.setChecked(s.naming == "custom")
        self.auto_name.setChecked(s.naming != "custom")
        self.custom_name_edit.setText(s.custom_name)
        self.output_dir_edit.setText(s.output_dir)
        self.intro_duration.setValue(s.intro_duration)
        self.outro_duration.setValue(s.outro_duration)

        if s.watermark_path and Path(s.watermark_path).is_file():
            self.wm_zone.set_path(s.watermark_path)
        if s.intro_path and Path(s.intro_path).is_file():
            self._load_segment("intro", s.intro_path)
        if s.outro_path and Path(s.outro_path).is_file():
            self._load_segment("outro", s.outro_path)
        existing = [p for p in s.last_videos if Path(p).is_file()]
        if existing:
            self.video_list.add_paths(existing)
        self._refresh_all()

    @staticmethod
    def _set_combo(combo: QComboBox, value: str) -> None:
        index = combo.findText(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _gather(self) -> AppSettings:
        s = self._settings
        s.wm_mode = "random" if self.mode_random.isChecked() else "fixed"
        s.wm_position = self.position_combo.currentText()
        s.wm_margin = self.margin_spin.value()
        s.wm_scale = self.scale_spin.value()
        s.wm_opacity = self.opacity_slider.value()
        s.wm_interval = float(self.interval_spin.value())
        s.watermark_path = self.wm_zone.path
        s.intro_path = self.intro_zone.path
        s.outro_path = self.outro_zone.path
        s.intro_duration = float(self.intro_duration.value())
        s.outro_duration = float(self.outro_duration.value())
        s.quality = self.quality_combo.currentText()
        s.resolution = self.resolution_combo.currentText()
        s.naming = "custom" if self.custom_name_radio.isChecked() else "auto"
        s.custom_name = self.custom_name_edit.text().strip()
        s.output_dir = self.output_dir_edit.text().strip()
        s.last_videos = self.video_list.paths()
        return s

    def _save_settings(self) -> None:
        self._gather().save()

    def _on_settings_changed(self, *_args) -> None:
        self.opacity_label.setText(f"{self.opacity_slider.value()} %")
        self._refresh_all()
        self._save_timer.start()

    def _refresh_all(self) -> None:
        random_mode = self.mode_random.isChecked()
        self.position_combo.setEnabled(not random_mode)
        self.interval_spin.setEnabled(random_mode)
        self.shuffle_button.setEnabled(random_mode)
        self.custom_name_edit.setEnabled(self.custom_name_radio.isChecked())
        self.wm_preview.set_image(self.wm_zone.path)
        self.wm_preview.set_settings(
            "random" if random_mode else "fixed",
            self.position_combo.currentText(),
            self.margin_spin.value(),
            self.scale_spin.value(),
            self.opacity_slider.value(),
        )
        self.wm_preview.set_dark(self._settings.theme == "dark")
        self.btn_start.setEnabled(self._batch is None)
        self.btn_preview.setEnabled(self._batch is None)

    # ============================================================ videos ==
    def _on_add_videos(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Choose videos", "",
            "Video files (*.mp4 *.mov *.avi *.mkv *.webm);;All files (*)",
        )
        if paths:
            self._add_videos(paths)

    def _add_videos(self, paths: list[str]) -> None:
        added, rejected = self.video_list.add_paths(paths)
        if rejected:
            self._warn("Some files were skipped",
                       "These files are not supported videos:\n\n" + "\n".join(rejected))
        if added:
            self.statusBar().showMessage(f"Added {added} video(s).", 5000)

    def _on_list_changed(self) -> None:
        n = self.video_list.count()
        if n == 0:
            self.count_label.setText("No videos added yet.")
        else:
            self.count_label.setText(f"{n} video(s) in the list - all get the same settings")
        self._on_settings_changed()
        if n == 0:
            self.main_thumb.clear()
            self.main_thumb.setText("Select a video to see its preview.")
            self.main_info.clear()

    def _on_video_selected(self) -> None:
        path = self.video_list.current_path()
        if not path:
            return
        self.main_thumb.setText("Analysing...")
        self._inspect(path, self._on_main_inspected)

    def _on_main_inspected(self, path: str, info, thumb: str, error: str) -> None:
        if path != self.video_list.current_path():
            return
        if thumb:
            pix = QPixmap(thumb)
            self.main_thumb.setPixmap(pix.scaled(
                220, 124, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        else:
            self.main_thumb.setText("Preview unavailable" + (f"\n{error}" if error else ""))
        self.main_info.show_info(info)

    def _inspect(self, path: str, callback) -> None:
        worker = MediaInspectWorker(path, self._manager, 1.0, self)
        worker.ready.connect(callback)
        worker.finished.connect(lambda w=worker: self._forget_inspector(w))
        self._inspectors.append(worker)
        worker.start()

    def _forget_inspector(self, worker) -> None:
        if worker in self._inspectors:
            self._inspectors.remove(worker)
        worker.deleteLater()

    # ========================================================= watermark ==
    def _on_wm_changed(self, path: str) -> None:
        self.wm_zone.set_thumbnail(QPixmap(path) if path else None, "")
        self._on_settings_changed()

    def _on_remove_watermark(self) -> None:
        self.wm_zone.clear()
        self._on_settings_changed()

    # ============================================================ intro/outro ==
    def _reject_segment(self, path: str) -> None:
        self._warn("Unsupported file", "Please choose a video file or an image (PNG, JPG, BMP, WEBP).\n" + path)

    def _on_segment_changed(self, key: str, path: str) -> None:
        if not path:
            self._refresh_all()
            return
        self._load_segment(key, path, ask=True)
        self._on_settings_changed()

    def _load_segment(self, key: str, path: str, ask: bool = False) -> None:
        zone = self.intro_zone if key == "intro" else self.outro_zone
        spin = self.intro_duration if key == "intro" else self.outro_duration
        zone.set_path(path)  # no-op for invalid files; makes the zone know its file
        is_image = Path(path).suffix.lower() in IMAGE_EXTENSIONS
        spin.setEnabled(is_image)
        if is_image:
            zone.set_thumbnail(QPixmap(path), "")
            if ask:
                label = "intro" if key == "intro" else "outro"
                seconds, ok = QInputDialog.getDouble(
                    self, f"{label.capitalize()} image duration",
                    f"How many seconds should this image be shown as the {label}?",
                    value=spin.value(), minValue=0.5, maxValue=600.0, decimals=1,
                )
                if not ok:
                    zone.clear()
                    spin.setEnabled(False)
                    return
                spin.setValue(seconds)
        else:
            zone.set_thumbnail(None, "Loading preview...")
            zone_ref = zone

            def done(p, info, thumb, error, z=zone_ref):
                if z.path != p:
                    return
                if thumb:
                    z.set_thumbnail(QPixmap(thumb), "")
                else:
                    z.set_thumbnail(None, "Preview unavailable")

            self._inspect(path, done)

    def _clear_segment(self, key: str) -> None:
        (self.intro_zone if key == "intro" else self.outro_zone).clear()
        (self.intro_duration if key == "intro" else self.outro_duration).setEnabled(False)
        self._on_settings_changed()

    # ============================================================ output ==
    def _browse_output_dir(self) -> None:
        start = self.output_dir_edit.text() or os.path.expanduser("~")
        folder = QFileDialog.getExistingDirectory(self, "Choose output folder", start)
        if folder:
            self.output_dir_edit.setText(folder)

    def _output_path_for(self, main: str, reserved: set[str], settings: AppSettings) -> str:
        """Free output path for ``main``; names already planned in this batch are skipped."""
        directory = Path(settings.output_dir) if settings.output_dir else Path(main).parent
        if settings.naming == "custom" and settings.custom_name:
            base = safe_name(settings.custom_name)
        else:
            base = f"{Path(main).stem}_final"
        candidate = unique_path(directory, f"{base}.mp4")
        counter = 1
        while str(candidate) in reserved:
            candidate = directory / f"{base}_{counter}.mp4"
            counter += 1
        reserved.add(str(candidate))
        return str(candidate)

    def _validate(self, settings: AppSettings) -> str | None:  # noqa: C901
        if not self._manager.available:
            return "FFmpeg is not installed."
        if settings.watermark_path and not Path(settings.watermark_path).is_file():
            return "The watermark image no longer exists. Please choose it again."
        for key, path in (("intro", settings.intro_path), ("outro", settings.outro_path)):
            if path and not Path(path).is_file():
                return f"The {key} file no longer exists. Please choose it again."
        if settings.output_dir:
            try:
                Path(settings.output_dir).mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                return f"The output folder cannot be used:\n{exc}"
        if settings.naming == "custom" and not settings.custom_name.strip():
            return "Please type a custom file name, or choose the automatic name."
        return None

    def _build_jobs(self, mains: list[str], settings: AppSettings) -> list[JobSpec]:
        jobs: list[JobSpec] = []
        reserved: set[str] = set()
        for main in mains:
            output = self._output_path_for(main, reserved, settings)
            jobs.append(JobSpec(main_path=main, output_path=output, settings=settings,
                                label=Path(output).name))
        return jobs

    # ========================================================= running ==
    def _on_start(self) -> None:
        mains = self.video_list.paths()
        if not mains:
            self._warn("No videos", "Step 1: add at least one video to the list.")
            return
        settings = self._gather()
        problem = self._validate(settings)
        if problem:
            self._warn("Please check the settings", problem)
            return
        self._save_settings()
        jobs = self._build_jobs(mains, settings)
        self._launch(jobs, "Processing")

    def _on_preview(self) -> None:
        main = self.video_list.current_path() or (self.video_list.paths() or [""])[0]
        if not main:
            self._warn("No video", "Add a video first, then press Preview.")
            return
        settings = self._gather()
        problem = self._validate(settings)
        if problem:
            self._warn("Please check the settings", problem)
            return
        preview_dir = Path(tempfile.gettempdir()) / "video_creator_pro" / "previews"
        preview_dir.mkdir(parents=True, exist_ok=True)
        output = str(preview_dir / f"preview_{Path(main).stem}.mp4")
        job = JobSpec(main_path=main, output_path=output, settings=settings,
                      preview_seconds=PREVIEW_SECONDS, label="Preview")
        self._launch([job], "Preview", preview=True)

    def _launch(self, jobs: list[JobSpec], title: str, preview: bool = False) -> None:
        self._preview_mode = preview
        self._results = []
        self._batch_total = len(jobs)
        self._batch_done = 0
        self.progress.reset(len(jobs))
        self.progress.write(f"--- {title}: {len(jobs)} video(s) ---", "info")
        self._set_busy(True)
        self._batch = BatchWorker(jobs, self._manager, self)
        self._batch.job_started.connect(self._on_job_started)
        self._batch.progress.connect(self.progress.set_job_progress)
        self._batch.eta.connect(self.progress.set_eta)
        self._batch.log_line.connect(lambda t: self.progress.write(t, "command" if t.startswith("$") else "info"))
        self._batch.warning_line.connect(lambda t: self.progress.write(t, "error" if t.startswith("FAILED") else "warning"))
        self._batch.job_finished.connect(self._on_job_finished)
        self._batch.batch_finished.connect(self._on_batch_finished)
        self._batch.finished.connect(self._on_thread_finished)
        self.statusBar().showMessage(f"{title} started...")
        self._batch.start()

    def _set_busy(self, busy: bool) -> None:
        self.btn_start.setEnabled(not busy)
        self.btn_preview.setEnabled(not busy)
        self.btn_cancel.setEnabled(busy)
        for w in (self.btn_add, self.btn_remove, self.btn_clear, self.video_list, self.tabs):
            w.setEnabled(not busy)
        self.btn_open.setEnabled(bool(self._last_output_dir))

    def _on_job_started(self, index: int, total: int, label: str) -> None:
        self.progress.set_job(index, total, label)
        self.progress.write(f"[{index}/{total}] Starting: {label}", "info")

    def _on_job_finished(self, result: JobResult) -> None:
        self._results.append(result)
        self._batch_done += 1
        self.progress.set_batch_done(self._batch_done, self._batch_total)
        if result.ok:
            self.progress.write(f"Done: {Path(result.output_path).name} ({result.seconds:.1f} s)", "success")
            self._last_output_dir = str(Path(result.output_path).parent)
            self.btn_open.setEnabled(True)
        elif result.cancelled:
            self.progress.write(f"Cancelled: {Path(result.main_path).name}", "warning")
        else:
            self.progress.write(f"Failed: {Path(result.main_path).name}\n{result.error}", "error")

    def _on_batch_finished(self, cancelled: bool) -> None:
        ok = [r for r in self._results if r.ok]
        failed = [r for r in self._results if not r.ok and not r.cancelled]
        if self._preview_mode and ok:
            QDesktopServices.openUrl(QUrl.fromLocalFile(ok[0].output_path))
            self.progress.write("Preview opened in your video player.", "success")
        if cancelled:
            text = f"Cancelled. {len(ok)} finished, {len(failed)} failed."
        else:
            text = f"Finished. {len(ok)} succeeded, {len(failed)} failed."
        self.progress.set_finished(text)
        self.progress.write(text, "success" if not failed else "warning")
        self.statusBar().showMessage(text, 10000)

        if self._preview_mode:
            if not ok and failed:
                self._show_failures(failed)
            return
        if cancelled:
            QMessageBox.information(self, "Cancelled", text)
        elif failed and not ok:
            self._show_failures(failed)
        elif failed:
            QMessageBox.warning(self, "Finished with errors",
                                f"{len(ok)} video(s) were created, {len(failed)} failed.\n\n"
                                + self._failure_text(failed))
        else:
            folder = self._last_output_dir
            QMessageBox.information(self, "Finished",
                                    f"{len(ok)} video(s) were created successfully.\n\nSaved in:\n{folder}")

    def _on_thread_finished(self) -> None:
        self._batch = None
        self._set_busy(False)
        self._refresh_all()

    def _on_cancel(self) -> None:
        if self._batch is not None:
            self.progress.write("Cancelling...", "warning")
            self.btn_cancel.setEnabled(False)
            self._batch.request_cancel()

    def _on_open_output(self) -> None:
        if self._last_output_dir and Path(self._last_output_dir).is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._last_output_dir))

    def _show_failures(self, failed: list[JobResult]) -> None:
        QMessageBox.critical(self, "Processing failed", self._failure_text(failed))

    @staticmethod
    def _failure_text(failed: list[JobResult]) -> str:
        lines = []
        for r in failed[:6]:
            first = (r.error or "Unknown error").splitlines()[0]
            lines.append(f"{Path(r.main_path).name}: {first}")
        if len(failed) > 6:
            lines.append(f"... and {len(failed) - 6} more (see the log)")
        return "\n".join(lines)

    # ============================================================ misc ==
    def _warn(self, title: str, text: str) -> None:
        QMessageBox.warning(self, title, text)

    def _warn_missing_ffmpeg(self) -> None:
        QMessageBox.critical(
            self, "FFmpeg not found",
            "FFmpeg and FFprobe could not be found.\n\n"
            "Windows: install with  winget install ffmpeg  (then restart the program).\n"
            "Linux: install with  sudo apt install ffmpeg\n\n"
            "Or set the FFMPEG_PATH and FFPROBE_PATH environment variables.",
        )

    def _set_theme(self, theme: str, remember: bool = True) -> None:
        if theme not in ("dark", "light"):
            theme = "dark"
        QApplication.instance().setStyleSheet(theme_stylesheet(theme))
        self._theme_actions[theme].setChecked(True)
        self._settings.theme = theme
        self.wm_preview.set_dark(theme == "dark")
        if remember:
            self._save_timer.start()

    def _show_help(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("How to Use")
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(HOW_TO_USE)
        box.exec()

    def _show_about(self) -> None:
        QMessageBox.about(
            self, "About",
            f"<h3>{WINDOW_TITLE}</h3><p>Version {APP_VERSION}</p>"
            "<p>Intro, outro, watermark and compression for one or many videos.</p>"
            "<p>Built with Python, PySide6 and FFmpeg.</p>",
        )

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if self._batch is not None and self._batch.isRunning():
            answer = QMessageBox.question(
                self, "Processing in progress",
                "A video is still being processed. Cancel it and quit?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self._batch.request_cancel()
            self._batch.wait(20000)
        self._save_settings()
        super().closeEvent(event)
