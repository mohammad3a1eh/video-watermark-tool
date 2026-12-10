"""Background workers (QThread). The GUI thread never runs FFmpeg directly.

* :class:`BatchWorker` processes a list of jobs one after another.
* :class:`MediaInspectWorker` probes a file and extracts a thumbnail for the UI.
"""

from __future__ import annotations

import random
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from core.ffmpeg_manager import (
    IMAGE_EXTENSIONS,
    CREATE_NO_WINDOW,
    FFmpegManager,
    ProcessPlan,
    SegmentSpec,
)
from core.logger import get_logger
from core.settings import AppSettings
from core.utils import format_duration, stable_hash

log = get_logger(__name__)


@dataclass
class JobSpec:
    """One output video to create (or a short preview clip)."""

    main_path: str
    output_path: str
    settings: AppSettings
    preview_seconds: float = 0.0
    label: str = ""


@dataclass
class JobResult:
    index: int
    main_path: str
    output_path: str = ""
    ok: bool = False
    cancelled: bool = False
    error: str = ""
    seconds: float = 0.0


def _image_as_jpeg(image_path: str, work_dir: Path) -> str:
    """Flatten a still image onto black and save it as JPEG (no alpha for FFmpeg)."""
    from PIL import Image

    target = work_dir / f"still_{stable_hash(image_path)}.jpg"
    with Image.open(image_path) as im:
        im.load()
        rgba = im.convert("RGBA")
    background = Image.new("RGB", rgba.size, (0, 0, 0))
    background.paste(rgba, mask=rgba.getchannel("A"))
    background.save(target, "JPEG", quality=95)
    return str(target)


def _segment_from_settings(path: str, duration: float, manager: FFmpegManager,
                           work_dir: Path) -> SegmentSpec | None:
    if not path:
        return None
    if not Path(path).is_file():
        raise FileNotFoundError(f"The file could not be found:\n{path}")
    if Path(path).suffix.lower() in IMAGE_EXTENSIONS:
        jpg = _image_as_jpeg(path, work_dir)
        return SegmentSpec(path=jpg, kind="image", duration=duration)
    info = manager.probe(path)
    if not info.has_video:
        raise ValueError(f"The intro/outro video has no picture stream:\n{path}")
    return SegmentSpec(path=path, kind="video", info=info)


class BatchWorker(QThread):
    """Runs the jobs sequentially. All signals are queued to the GUI thread."""

    job_started = Signal(int, int, str)               # index, total, label
    progress = Signal(float, float, float, str, str)   # percent, out_time, total, fps, speed
    eta = Signal(int)                                  # remaining seconds
    log_line = Signal(str)
    warning_line = Signal(str)
    job_finished = Signal(object)                      # JobResult
    batch_finished = Signal(bool)                      # True when the user cancelled

    def __init__(self, jobs: list[JobSpec], manager: FFmpegManager, parent=None) -> None:
        super().__init__(parent)
        self._jobs = list(jobs)
        self._manager = manager
        self._cancel = threading.Event()
        self._process: subprocess.Popen | None = None

    # ------------------------------------------------------------------
    def request_cancel(self) -> None:
        self._cancel.set()
        process = self._process
        if process is not None and process.poll() is None:
            try:
                if process.stdin is not None:
                    process.stdin.write(b"q")
                    process.stdin.flush()
            except OSError:
                process.terminate()

    @property
    def cancel_requested(self) -> bool:
        return self._cancel.is_set()

    # ------------------------------------------------------------------
    def run(self) -> None:  # noqa: C901 - linear pipeline per job
        total = len(self._jobs)
        for index, spec in enumerate(self._jobs, start=1):
            if self.cancel_requested:
                break
            label = spec.label or Path(spec.output_path).name
            self.job_started.emit(index, total, label)
            started = time.monotonic()
            result = self._run_job(index, spec)
            result.seconds = time.monotonic() - started
            self.job_finished.emit(result)
            if result.cancelled:
                break
        self.batch_finished.emit(self.cancel_requested)

    # ------------------------------------------------------------------
    def _run_job(self, index: int, spec: JobSpec) -> JobResult:
        result = JobResult(index=index, main_path=spec.main_path, output_path=spec.output_path)
        s = spec.settings
        try:
            with tempfile.TemporaryDirectory(prefix="vcp_work_") as tmp:
                work_dir = Path(tmp)
                main = self._manager.probe(spec.main_path)
                if not main.has_video:
                    raise ValueError("The main file has no video stream.")

                wm = s.watermark_path if s.watermark_path and Path(s.watermark_path).is_file() else ""
                if s.watermark_path and not wm:
                    self.warning_line.emit(f"Watermark image not found, skipped: {s.watermark_path}")

                # The preview shows the intro (so it can be checked) but not the outro.
                intro = _segment_from_settings(s.intro_path, s.intro_duration,
                                               self._manager, work_dir)
                outro = None if spec.preview_seconds else _segment_from_settings(
                    s.outro_path, s.outro_duration, self._manager, work_dir)

                plan = ProcessPlan(
                    main=main,
                    output=spec.output_path,
                    work_dir=work_dir,
                    watermark=wm,
                    wm_mode=s.wm_mode,
                    wm_position=s.wm_position,
                    wm_margin=s.wm_margin,
                    wm_scale=s.wm_scale,
                    wm_opacity=s.wm_opacity,
                    wm_interval=float(s.wm_interval),
                    wm_seed=random.randrange(1, 2**31 - 1),
                    intro=intro,
                    outro=outro,
                    quality=s.quality,
                    resolution=s.resolution,
                    preview_seconds=float(spec.preview_seconds or 0.0),
                )
                command, total = self._manager.build_command(plan)
                Path(spec.output_path).parent.mkdir(parents=True, exist_ok=True)
                self.log_line.emit(f"Job {index}: {Path(spec.main_path).name}")
                self.log_line.emit("$ " + " ".join(command))
                self._encode(command, total)

                if self.cancel_requested:
                    result.cancelled = True
                    self._remove_partial(spec.output_path)
                    return result
                out = Path(spec.output_path)
                if not out.is_file() or out.stat().st_size == 0:
                    raise RuntimeError("FFmpeg finished but no output file was written.")
                result.ok = True
                self.log_line.emit(f"Saved: {out}")
        except Exception as exc:  # noqa: BLE001 - reported per job, batch continues
            log.exception("Job %s failed", index)
            result.error = str(exc) or exc.__class__.__name__
            self.warning_line.emit(f"FAILED: {result.error}")
        return result

    def _encode(self, command: list[str], total: float) -> None:
        try:
            self._process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=CREATE_NO_WINDOW,
            )
        except OSError as exc:
            raise RuntimeError(f"Could not start FFmpeg: {exc}") from exc

        stderr_lines: list[str] = []

        def read_stderr() -> None:
            assert self._process is not None and self._process.stderr is not None
            for raw in self._process.stderr:
                line = raw.decode("utf-8", errors="replace").rstrip()
                if line:
                    stderr_lines.append(line)
                    if len(stderr_lines) > 400:
                        del stderr_lines[:100]

        reader = threading.Thread(target=read_stderr, daemon=True)
        reader.start()

        values: dict[str, str] = {}
        started = time.monotonic()
        assert self._process.stdout is not None
        for raw in self._process.stdout:
            line = raw.decode("utf-8", errors="replace").strip()
            if "=" not in line:
                continue
            key, _, value = line.partition("=")
            values[key] = value
            if key != "progress":
                continue
            out_time = _to_seconds(values.get("out_time_us"))
            fps = values.get("fps", "0")
            speed = values.get("speed", "").strip()
            percent = 0.0 if total <= 0 else min(99.9, out_time / total * 100.0)
            self.progress.emit(percent, out_time, total, fps, speed)
            if out_time > 0.2:
                elapsed = time.monotonic() - started
                rate = out_time / max(elapsed, 0.001)
                remaining = max(0.0, total - out_time) / max(rate, 0.01)
                self.eta.emit(int(remaining))
            if value == "end":
                break

        code = self._process.wait()
        reader.join(timeout=5)
        if self.cancel_requested:
            return
        if code != 0:
            tail = "\n".join(stderr_lines[-12:])
            raise RuntimeError(
                "FFmpeg could not create the video. The input may be corrupt or unsupported.\n\n"
                + (tail or f"FFmpeg exit code {code}")
            )
        self.progress.emit(100.0, total, total, "", "")
        self.log_line.emit(f"Encoded in {format_duration(time.monotonic() - started)}")

    @staticmethod
    def _remove_partial(path: str) -> None:
        try:
            Path(path).unlink(missing_ok=True)
        except OSError:
            pass


def _to_seconds(micro: str | None) -> float:
    try:
        return int(micro or 0) / 1_000_000.0
    except ValueError:
        return 0.0


class MediaInspectWorker(QThread):
    """Probe a media file and extract one frame, without blocking the GUI."""

    ready = Signal(str, object, str, str)  # path, MediaInfo|None, thumbnail, error

    def __init__(self, path: str, manager: FFmpegManager, seconds: float = 1.0, parent=None) -> None:
        super().__init__(parent)
        self._path = path
        self._manager = manager
        self._seconds = seconds

    def run(self) -> None:
        info = None
        thumb = ""
        error = ""
        is_image = Path(self._path).suffix.lower() in IMAGE_EXTENSIONS
        try:
            if is_image:
                thumb = self._path
            else:
                info = self._manager.probe(self._path)
                target_dir = Path(tempfile.gettempdir()) / "video_creator_pro"
                target_dir.mkdir(parents=True, exist_ok=True)
                target = target_dir / f"thumb_{stable_hash(self._path)}.jpg"
                cmd = FFmpegManager.thumbnail_command(
                    self._manager.ffmpeg_path, self._path, str(target), self._seconds)
                result = subprocess.run(cmd, capture_output=True, timeout=60,
                                        creationflags=CREATE_NO_WINDOW)
                if result.returncode == 0 and target.is_file():
                    thumb = str(target)
        except Exception as exc:  # noqa: BLE001
            error = str(exc) or exc.__class__.__name__
            log.warning("Inspect failed for %s: %s", self._path, error)
        self.ready.emit(self._path, info, thumb, error)


__all__ = ["BatchWorker", "JobSpec", "JobResult", "MediaInspectWorker"]
