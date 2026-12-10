"""FFmpeg / FFprobe discovery, media probing and command building.

All interaction with FFmpeg tools happens through this module. Errors are
raised as :class:`FFmpegNotFoundError` or :class:`FFprobeError` and surfaced
to the UI as friendly dialogs.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.logger import get_logger

log = get_logger(__name__)


def _to_float(value: Any) -> float | None:
    """Convert ``value`` to float, returning ``None`` on failure."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


class FFmpegNotFoundError(RuntimeError):
    """Raised when the FFmpeg binary cannot be located on the system."""


class FFprobeError(RuntimeError):
    """Raised when FFprobe fails to inspect a media file."""


@dataclass(frozen=True)
class MediaInfo:
    """Normalized metadata returned by FFprobe for a single media file."""

    path: str
    duration: float | None = None
    width: int = 0
    height: int = 0
    codec: str = ""
    audio_codec: str = ""
    size_bytes: int = 0
    bitrate: int = 0
    frame_rate: str = ""

    @property
    def has_video(self) -> bool:
        return bool(self.codec)

    @property
    def resolution_text(self) -> str:
        if self.width and self.height:
            return f"{self.width}x{self.height}"
        return "Unknown"

    @property
    def frame_rate_value(self) -> float:
        try:
            if "/" in self.frame_rate:
                num, den = self.frame_rate.split("/")
                return float(num) / float(den)
            return float(self.frame_rate)
        except (ValueError, ZeroDivisionError):
            return 0.0


@dataclass
class ProbeResult:
    """The outcome of a batch probe (main + teaser videos)."""

    main: MediaInfo | None = None
    teaser: MediaInfo | None = None

    def all_valid(self) -> bool:
        return self.main is not None and self.main.has_video


class FFmpegManager:
    """Manages FFmpeg/FFprobe binaries and builds processing commands."""

    def __init__(self) -> None:
        self._ffmpeg_path: str | None = None
        self._ffprobe_path: str | None = None
        self._detect()

    # ------------------------------------------------------------------
    # Binary detection
    # ------------------------------------------------------------------
    def _detect(self) -> None:
        """Locate FFmpeg and FFprobe on the system."""
        ffmpeg = os.environ.get("FFMPEG_PATH") or shutil.which("ffmpeg")
        ffprobe = os.environ.get("FFPROBE_PATH") or shutil.which("ffprobe")

        # Fall back to searching relative to the bundled executable
        # (important for PyInstaller one-file builds).
        if not ffmpeg:
            ffmpeg = self._bundle_binary("ffmpeg")
        if not ffprobe:
            ffprobe = self._bundle_binary("ffprobe")

        if ffmpeg:
            self._ffmpeg_path = str(Path(ffmpeg).resolve())
        if ffprobe:
            self._ffprobe_path = str(Path(ffprobe).resolve())

    @staticmethod
    def _bundle_binary(name: str) -> str | None:
        """Look for a tool shipped next to the frozen executable."""
        base = getattr(FFmpegManager, "_base_dir", Path.cwd())
        if getattr(FFmpegManager, "_frozen", False):
            base = Path(getattr(FFmpegManager, "_executable", base))
            base = base.parent
        windows_ext = ".exe" if os.name == "nt" else ""
        candidate = Path(base) / f"{name}{windows_ext}"
        return str(candidate) if candidate.is_file() else None

    @property
    def ffmpeg_path(self) -> str:
        if not self._ffmpeg_path:
            raise FFmpegNotFoundError(
                "FFmpeg was not found on this system.\n\n"
                "Please install FFmpeg (or set the FFMPEG_PATH environment "
                "variable) and restart the application."
            )
        return self._ffmpeg_path

    @property
    def ffprobe_path(self) -> str:
        if not self._ffprobe_path:
            raise FFmpegNotFoundError(
                "FFprobe was not found on this system.\n\n"
                "Please install FFprobe (usually bundled with FFmpeg) and "
                "restart the application."
            )
        return self._ffprobe_path

    @property
    def available(self) -> bool:
        """Return ``True`` when both binaries were located."""
        return bool(self._ffmpeg_path and self._ffprobe_path)

    # ------------------------------------------------------------------
    # Probes
    # ------------------------------------------------------------------
    def probe(self, media_path: str | Path) -> MediaInfo:
        """Inspect a media file and return its :class:`MediaInfo`."""
        media_path = str(media_path)
        command = [
            self.ffprobe_path,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            media_path,
        ]
        log.debug("FFprobe: %s", " ".join(command))
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        if result.returncode != 0:
            raise FFprobeError(
                f"FFprobe could not read the file:\n{media_path}\n\n"
                f"{result.stderr.strip() or 'Unknown error'}"
            )
        try:
            data: dict[str, Any] = json.loads(result.stdout or "{}")
        except json.JSONDecodeError as exc:
            raise FFprobeError(f"FFprobe returned malformed data: {exc}") from exc
        return self._parse_media_info(media_path, data)

    @staticmethod
    def _parse_media_info(path: str, data: dict[str, Any]) -> MediaInfo:
        streams = data.get("streams", []) or []
        fmt = data.get("format", {}) or {}

        video_stream: dict[str, Any] | None = None
        audio_codec = ""
        for stream in streams:
            if stream.get("codec_type") == "video" and video_stream is None:
                video_stream = stream
            elif stream.get("codec_type") == "audio" and not audio_codec:
                audio_codec = stream.get("codec_name", "")

        duration = _to_float(video_stream.get("duration") if video_stream else None)
        if duration is None:
            duration = _to_float(fmt.get("duration"))

        width = int(video_stream.get("width", 0)) if video_stream else 0
        height = int(video_stream.get("height", 0)) if video_stream else 0

        # Normalize rotated videos: swap dimensions for 90/270 rotations.
        rotation = int(float(video_stream.get("tags", {}).get("rotate", 0))) if video_stream else 0
        if rotation in (90, 270) and width and height:
            width, height = height, width

        codec = video_stream.get("codec_name", "") if video_stream else ""
        frame_rate = video_stream.get("avg_frame_rate", "") or "" if video_stream else ""

        return MediaInfo(
            path=path,
            duration=duration,
            width=width,
            height=height,
            codec=codec,
            audio_codec=audio_codec,
            size_bytes=int(_to_float(fmt.get("size", 0)) or 0),
            bitrate=int(_to_float(fmt.get("bit_rate", 0)) or 0),
            frame_rate=frame_rate,
        )

    def probe_batch(self, main: str | Path, teaser: str | Path) -> ProbeResult:
        """Probe both videos, tolerating errors on the teaser alone."""
        result = ProbeResult()
        if main:
            try:
                result.main = self.probe(main)
            except FFprobeError as exc:
                log.warning("Main video probe failed: %s", exc)
        if teaser:
            try:
                result.teaser = self.probe(teaser)
            except FFprobeError as exc:
                log.warning("Teaser video probe failed: %s", exc)
        return result

    # ------------------------------------------------------------------
    # Command building
    # ------------------------------------------------------------------
    @staticmethod
    def extract_frame_command(ffmpeg: str, video: str, output: str, time: float = 1.0) -> list[str]:
        """Build a command that extracts a single preview frame (JPEG)."""
        return [
            ffmpeg,
            "-y",
            "-ss",
            f"{time:.3f}",
            "-i",
            video,
            "-frames:v",
            "1",
            "-q:v",
            "2",
            output,
        ]

    @staticmethod
    def watermark_filter(
        position: str,
        margin: int,
        scale: int,
        opacity: int,
        main_width: int = 1920,
    ) -> str:
        """Build the FFmpeg filter graph applying a scaled watermark.

        Inputs: ``[0:v]`` main video, ``[1:v]`` watermark image.
        Output: ``[wm]`` watermarked video.

        The watermark is scaled to an explicit pixel width derived from the
        main video's width (so its relative size stays constant across
        resolutions). ``format=rgba`` is applied before the opacity mixer to
        guarantee a real alpha plane; without it, ``colorchannelmixer`` turns
        the whole watermark fully transparent.
        """
        scale_factor = max(0.0, scale / 100.0)
        # Normalize opacity to the 0..1 range used by colorchannelmixer.
        alpha = max(0.0, min(1.0, opacity / 100.0))

        watermark_width = max(2, int(main_width * scale_factor / 2) * 2)
        filters: list[str] = [
            f"[1:v]scale=w={watermark_width}:h=-2"
            f":force_original_aspect_ratio=decrease[wm0]"
        ]
        overlay_source = "wm0"
        if alpha < 1.0:
            filters.append(
                f"[wm0]format=rgba,colorchannelmixer=aa={alpha:.3f}[wm1]"
            )
            overlay_source = "wm1"

        # Positioning expression relative to the main video (first overlay input).
        margin_expr = f"{max(0, int(margin))}"
        x_expr = {"left": margin_expr, "right": f"main_w-overlay_w-{margin_expr}"}
        y_expr = {"top": margin_expr, "bottom": f"main_h-overlay_h-{margin_expr}"}

        if position == "Center":
            x_expr = "main_w/2-overlay_w/2"
            y_expr = "main_h/2-overlay_h/2"
        else:
            parts = position.split(" ")
            horizontal = parts[0] if parts else "right"
            vertical = parts[1] if len(parts) > 1 else "bottom"
            x_expr = x_expr.get(horizontal, x_expr["right"])
            y_expr = y_expr.get(vertical, y_expr["bottom"])

        filters.append(
            f"[base][{overlay_source}]overlay=x={x_expr}:y={y_expr}[wm]"
        )
        return ";".join(filters)

    def build_output_command(
        self,
        *,
        teaser: str,
        main: str,
        watermark: str,
        watermark_position: str,
        watermark_margin: int,
        watermark_scale: int,
        watermark_opacity: int,
        output_path: str | Path,
        quality: str = "Medium",
        resolution: str = "Original",
        main_width: int = 1920,
        main_height: int = 1080,
        main_has_audio: bool = True,
        teaser_has_audio: bool = True,
    ) -> list[str]:
        """Build the full ffmpeg command for the processing pipeline.

        Steps: watermark the main video, concat the teaser in front, then
        encode the final output. Both parts are normalized to a common
        resolution / frame rate so the ``concat`` filter can join them.
        """
        crf, preset = QUALITY_PRESETS.get(quality, QUALITY_PRESETS["Medium"])

        # Determine the target canvas (width x height) for the output.
        target_w, target_h = self._target_dimensions(
            resolution, main_width, main_height
        )

        watermark_filter = self.watermark_filter(
            position=watermark_position,
            margin=watermark_margin,
            scale=watermark_scale,
            opacity=watermark_opacity,
            main_width=main_width,
        )

        filters: list[str] = []

        # --- Main video: watermark + scale to target canvas ---------------
        filters.append(watermark_filter)  # outputs [wm]
        filters.append(
            f"[wm]scale=w={target_w}:h={target_h}:force_original_aspect_ratio=decrease,"
            f"pad=w={target_w}:h={target_h}:x=(ow-iw)/2:y=(oh-ih)/2:color=black,"
            f"fps=30,format=yuv420p[vm]"
        )

        # --- Teaser video: scale to target canvas -------------------------
        filters.append(
            f"[2:v]scale=w={target_w}:h={target_h}:force_original_aspect_ratio=decrease,"
            f"pad=w={target_w}:h={target_h}:x=(ow-iw)/2:y=(oh-ih)/2:color=black,"
            f"fps=30,format=yuv420p[vt]"
        )

        # --- Concatenate teaser + main video ------------------------------
        filters.append("[vt][vm]concat=n=2:v=1:a=0[vcat]")
        filters.append("[vcat]format=yuv420p[vout]")

        # --- Audio --------------------------------------------------------
        audio_maps: list[str] = ["-map", "0:a?"]
        if main_has_audio and teaser_has_audio:
            filters.append(
                "[2:a]aresample=48000,aformat=channel_layouts=stereo[a1]"
            )
            filters.append(
                "[0:a]aresample=48000,aformat=channel_layouts=stereo[a2]"
            )
            filters.append("[a1][a2]concat=n=2:v=0:a=1[aout]")
            audio_maps = ["-map", "[aout]"]
        elif teaser_has_audio:
            audio_maps = ["-map", "2:a?"]

        filter_complex = ";".join(filters)

        command: list[str] = [
            self.ffmpeg_path,
            "-y",
            "-stats_period",
            "0.2",
            "-progress",
            "pipe:2",
            "-i",
            str(main),
            "-i",
            watermark,
            "-i",
            str(teaser),
            "-filter_complex",
            filter_complex,
            "-map",
            "[vout]",
            *audio_maps,
            "-c:v",
            "libx264",
            "-crf",
            str(crf),
            "-preset",
            preset,
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(output_path),
        ]
        return command

    @staticmethod
    def _target_dimensions(
        resolution: str, main_width: int, main_height: int
    ) -> tuple[int, int]:
        """Compute the even-numbered output canvas for a resolution preset."""
        width_map: dict[str, int] = {
            "720p": 1280,
            "1080p": 1920,
            "1440p": 2560,
            "4K": 3840,
        }
        width = width_map.get(resolution, main_width or 1920)
        if width == (main_width or 1920):
            height = main_height or 1080
        else:
            height = int(round(width * (main_height or 1080) / max(main_width or 1920, 1)))
        # Even dimensions are required by libx264.
        width -= width % 2
        height -= height % 2
        return max(width, 2), max(height, 2)

    def version(self) -> str:
        """Return the FFmpeg version string (used for diagnostics)."""
        try:
            result = subprocess.run(
                [self.ffmpeg_path, "-version"],
                capture_output=True,
                text=True,
                timeout=10,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            first_line = result.stdout.splitlines()[0] if result.stdout else ""
            return first_line.strip()
        except (OSError, subprocess.SubprocessError):
            return "Unknown"


#: Quality presets -> (CRF, x264 preset).
QUALITY_PRESETS: dict[str, tuple[int, str]] = {
    "High": (20, "slow"),
    "Medium": (24, "medium"),
    "Small Size": (30, "fast"),
}
