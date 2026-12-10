"""FFmpeg background worker.

Runs the FFmpeg command inside a :class:`QThread` so the UI stays
responsive. FFmpeg's stderr output is parsed in real time and typed signals
are emitted. Cancellation is supported by feeding a ``q`` to the process's
stdin.
"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal

from core.ffmpeg_manager import FFmpegManager
from core.logger import get_logger
from core.utils import format_duration

log = get_logger(__name__)

_TIME_RE = re.compile(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)")
_OUT_TIME_US_RE = re.compile(r"out_time_us=(\d+)")
_FPS_RE = re.compile(r"fps=\s*([\d.]+)")
_SPEED_RE = re.compile(r"speed=\s*([\d.]+x)")
_BAD_DISCARD_RE = re.compile(
    r"^(frame|fps|bitrate|total_size|out_time|du|drop|speed|progress|out_time_us|out_time_ms)="
)


def _time_in_line(line: str) -> float:
    """Extract the current ``time=HH:MM:SS.mmm`` value from an FFmpeg line."""
    match = _TIME_RE.search(line)
    if not match:
        return -1.0
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def _out_time_us_in_line(line: str) -> float:
    """Extract the ``out_time_us`` value (microseconds) from a progress block."""
    match = _OUT_TIME_US_RE.search(line)
    if not match:
        return -1.0
    return int(match.group(1)) / 1_000_000.0


def _fps_in_line(line: str) -> float:
    """Extract the ``fps=`` value from an FFmpeg progress line."""
    match = _FPS_RE.search(line)
    return float(match.group(1)) if match else 0.0


def _shell_quote(command: str) -> str:
    """Shell-quote a command string so it is safe to display/log."""
    try:
        return shlex.join(shlex.split(command))
    except ValueError:
        return command


class JobStatus(str, Enum):
    """Lifecycle states of a single processing job."""

    WAITING = "Waiting"
    RUNNING = "Running"
    COMPLETED = "Completed"
    FAILED = "Failed"
    CANCELLED = "Cancelled"


@dataclass
class Job:
    """A single video processing task."""

    main_video: str
    teaser_video: str
    watermark_image: str
    output_path: str
    watermark_position: str = "Bottom Right"
    watermark_margin: int = 20
    watermark_scale: int = 20
    watermark_opacity: int = 80
    quality: str = "Medium"
    resolution: str = "Original"
    main_width: int = 1920
    main_height: int = 1080
    main_has_audio: bool = True
    teaser_has_audio: bool = True

    #: Estimated total output duration (teaser + main), used for progress.
    total_duration: float = 1.0
    status: JobStatus = JobStatus.WAITING
    label: str = ""


class FFmpegWorker(QThread):
    """Applies a single :class:`Job` inside a dedicated thread."""

    #: (percent 0..100, stage label, current time seconds, current fps)
    progress = Signal(float, str, float, float)
    #: (eta seconds, current speed as string, stage label)
    eta = Signal(int, str, str)
    log_line = Signal(str)          # Raw formatted FFmpeg/steps log line.
    warning_line = Signal(str)
    error_line = Signal(str)
    completed = Signal(object)      # Emits the finished Job.
    failed = Signal(object, str)    # Emits (Job, message).
    cancelled = Signal()

    STAGE_PREPARE = "Preparing"
    STAGE_PROBE = "Analyzing"
    STAGE_ENCODING = "Encoding"
    STAGE_FINALIZE = "Finalizing"

    def __init__(
        self,
        job: Job,
        manager: FFmpegManager,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._job = job
        self._manager = manager
        self._process: subprocess.Popen[bytes] | None = None
        self._cancel_requested = False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    @property
    def job(self) -> Job:
        """The job currently being processed."""
        return self._job

    def request_cancel(self) -> None:
        """Terminate the running FFmpeg process gracefully."""
        self._cancel_requested = True
        process = self._process
        if process is not None and process.poll() is None:
            try:
                if process.stdin is not None and process.stdin.writable():
                    process.stdin.write(b"q")
                    process.stdin.flush()
                else:
                    process.terminate()
            except (BrokenPipeError, OSError):
                process.terminate()

    @property
    def cancel_requested(self) -> bool:
        return self._cancel_requested

    # ------------------------------------------------------------------
    # Thread body
    # ------------------------------------------------------------------
    def run(self) -> None:  # noqa: C901 - single linear pipeline
        job = self._job
        job.status = JobStatus.RUNNING
        log.info("Job started: %s", job.label or Path(job.output_path).name)

        try:
            if self._prepare() and not self._cancel_requested:
                self._encode()
        except Exception as exc:  # noqa: BLE001 - last-resort guard
            log.exception("Unexpected job failure")
            self.failed.emit(job, f"Unexpected error: {exc}")

        if self.cancel_requested:
            self._cleanup_partial_output()
            job.status = JobStatus.CANCELLED
            self.cancelled.emit()
        elif job.status == JobStatus.RUNNING:
            job.status = JobStatus.COMPLETED
            log.info("Job completed: %s", job.output_path)
            self.completed.emit(job)

    # ------------------------------------------------------------------
    # Stage: probing & preparation
    # ------------------------------------------------------------------
    def _prepare(self) -> bool:
        job = self._job

        for path, kind in (
            (job.main_video, "main video"),
            (job.teaser_video, "teaser video"),
            (job.watermark_image, "watermark"),
        ):
            if not Path(path).is_file():
                self._emit_failure(f"The {kind} file could not be found:\n{path}")
                return False

        self.progress.emit(0, self.STAGE_PROBE, 0.0, 0.0)
        try:
            main_info = self._manager.probe(job.main_video)
            teaser_info = self._manager.probe(job.teaser_video)
        except Exception as exc:  # noqa: BLE001 - shown to the user
            self._emit_failure(f"Could not analyse the video files.\n{exc}")
            return False

        if main_info.width and main_info.height:
            job.main_width = main_info.width
            job.main_height = main_info.height
        job.main_has_audio = bool(main_info.audio_codec)
        job.teaser_has_audio = bool(teaser_info.audio_codec)

        main_duration = main_info.duration or 0.0
        teaser_duration = teaser_info.duration or 0.0
        job.total_duration = max(main_duration + teaser_duration, 1.0)
        log.info(
            "Progress base duration: %.2fs (%s + %s)",
            job.total_duration,
            format_duration(teaser_duration),
            format_duration(main_duration),
        )
        return True

    # ------------------------------------------------------------------
    # Stage: ffmpeg encode
    # ------------------------------------------------------------------
    def _encode(self) -> None:
        job = self._job
        self.progress.emit(1, self.STAGE_PREPARE, 0.0, 0.0)

        command = self._manager.build_output_command(
            teaser=job.teaser_video,
            main=job.main_video,
            watermark=job.watermark_image,
            watermark_position=job.watermark_position,
            watermark_margin=job.watermark_margin,
            watermark_scale=job.watermark_scale,
            watermark_opacity=job.watermark_opacity,
            output_path=job.output_path,
            quality=job.quality,
            resolution=job.resolution,
            main_width=job.main_width,
            main_height=job.main_height,
            main_has_audio=job.main_has_audio,
            teaser_has_audio=job.teaser_has_audio,
        )
        output = Path(job.output_path)
        output.parent.mkdir(parents=True, exist_ok=True)

        self.log_line.emit("$ " + _shell_quote(" ".join(command)))

        try:
            self._spawn(command)
        except OSError as exc:
            message = (
                "Failed to launch FFmpeg.\n"
                "Make sure it is installed and accessible from your PATH."
            )
            log.exception(message)
            self._emit_failure(f"{message}\n\n{exc}")
            return

        self._monitor()
        process = self._process
        if process is None:
            return

        exit_code = process.wait()
        if self.cancel_requested:
            return
        if exit_code != 0:
            self._emit_failure(
                "FFmpeg exited with an error code.\n"
                "The input files may be corrupt or unsupported, or the "
                "output location may not be writable."
            )
            return

        if not output.is_file() or output.stat().st_size == 0:
            self._emit_failure(
                "The output file was not produced. Check the output directory "
                "permissions and available disk space."
            )
            return

        self.progress.emit(100, self.STAGE_FINALIZE, 0.0, 0.0)
        log.info("Output written: %s", output)

    def _spawn(self, command: list[str]) -> None:
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self._process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.PIPE,
            creationflags=creationflags,
        )

    # ------------------------------------------------------------------
    # Stage: parsing ffmpeg output
    # ------------------------------------------------------------------
    def _monitor(self) -> None:
        """Stream FFmpeg log lines and extract progress attributes."""
        assert self._process is not None
        stdout = self._process.stdout
        if stdout is None:
            return
        total = self._job.total_duration or 1.0
        current_time = 0.0
        fps = 0.0

        for raw_line in stdout:
            if self.cancel_requested:
                break
            try:
                line = raw_line.decode("utf-8", errors="replace").strip()
            except (UnicodeDecodeError, AttributeError):
                line = ""
            if not line:
                continue

            # Drop the periodic progress=... blocks for readability.
            if line.startswith("["):
                self.log_line.emit(line)
            elif not _BAD_DISCARD_RE.match(line) and line != "progress=end":
                if "error" in line.lower() or "invalid" in line.lower():
                    self.warning_line.emit(line)
                else:
                    self.log_line.emit(line)

            parsed_time = _time_in_line(line)
            if parsed_time >= 0:
                current_time = parsed_time
            parsed_out = _out_time_us_in_line(line)
            if parsed_out >= 0:
                # The -progress blocks are explicitly flushed by FFmpeg, so
                # they give smoother, real-time updates than the stats lines.
                current_time = parsed_out
            parsed_fps = _fps_in_line(line)
            if parsed_fps:
                fps = parsed_fps

            percent = min(99.0, current_time / total * 100.0)
            if current_time > 0:
                eta = int((total - current_time) / max(fps, 0.5))
            else:
                eta = 0
            speed = ""
            match = _SPEED_RE.search(line)
            if match:
                speed = match.group(1)
            self.progress.emit(percent, self.STAGE_ENCODING, current_time, fps)
            self.eta.emit(eta, speed, self.STAGE_ENCODING)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _cleanup_partial_output(self) -> None:
        output = Path(self._job.output_path)
        if output.exists() and output.stat().st_size == 0:
            try:
                output.unlink()
            except OSError:
                pass

    def _emit_failure(self, message: str) -> None:
        self._job.status = JobStatus.FAILED
        log.error(message)
        self.error_line.emit(message)
        self.failed.emit(self._job, message)