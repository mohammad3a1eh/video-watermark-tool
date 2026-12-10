"""FFmpeg / FFprobe discovery, probing and command building.

The command builder is pure Python (no Qt) so it can be unit tested.

Pipeline for one job (every step is optional except the main video):

    main  -> [watermark: fixed position OR random moves] -> normalize
    intro -> (video clip OR still image shown for N seconds) -> normalize
    outro -> (video clip OR still image shown for N seconds) -> normalize
    concat(intro, main, outro) -> encode (CRF preset from the quality setting)

Without watermark / intro / outro the same encode runs, which is how the app
compresses a video on its own.
"""

from __future__ import annotations

import json
import os
import random
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.logger import get_logger

log = get_logger(__name__)

VIDEO_EXTENSIONS = (".mp4", ".mov", ".avi", ".mkv", ".webm")
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".bmp", ".webp")
WATERMARK_EXTENSIONS = (".png",)

#: Quality presets -> (CRF, x264 preset).
QUALITY_PRESETS: dict[str, tuple[int, str]] = {
    "High": (20, "slow"),
    "Medium": (24, "medium"),
    "Small Size": (30, "fast"),
}

#: Resolution presets -> target height in pixels ("Original" keeps the main size).
RESOLUTION_HEIGHTS: dict[str, int] = {"720p": 720, "1080p": 1080, "1440p": 1440, "4K": 2160}

OUTPUT_FPS = 30
AUDIO_RATE = 48000
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class FFmpegNotFoundError(RuntimeError):
    """FFmpeg or FFprobe could not be located."""


class FFprobeError(RuntimeError):
    """FFprobe could not read a media file."""


# ---------------------------------------------------------------------------
# Media information
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class MediaInfo:
    path: str
    duration: float = 0.0
    width: int = 0
    height: int = 0
    codec: str = ""
    audio_codec: str = ""
    size_bytes: int = 0
    bitrate: int = 0
    frame_rate: str = ""

    @property
    def has_video(self) -> bool:
        return bool(self.codec) and self.width > 0 and self.height > 0

    @property
    def has_audio(self) -> bool:
        return bool(self.audio_codec)

    @property
    def resolution_text(self) -> str:
        return f"{self.width}x{self.height}" if self.width and self.height else "Unknown"

    @property
    def frame_rate_value(self) -> float:
        try:
            if "/" in self.frame_rate:
                num, den = self.frame_rate.split("/")
                return float(num) / float(den) if float(den) else 0.0
            return float(self.frame_rate or 0)
        except ValueError:
            return 0.0


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _find_tool(name: str, env_var: str) -> str | None:
    """Locate an executable: environment variable, PATH, then next to the app."""
    env = os.environ.get(env_var)
    if env and Path(env).is_file():
        return str(Path(env).resolve())
    found = shutil.which(name)
    if found:
        return str(Path(found).resolve())
    exe = f"{name}.exe" if os.name == "nt" else name
    bases: list[Path] = []
    if getattr(sys, "frozen", False):
        bases.append(Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)))
        bases.append(Path(sys.executable).parent)
        bases.append(Path(sys.executable).parent / "ffmpeg")
    bases.append(Path(__file__).resolve().parent.parent / "ffmpeg")
    for base in bases:
        candidate = base / exe
        if candidate.is_file():
            return str(candidate.resolve())
    return None


class FFmpegManager:
    """Owns the FFmpeg/FFprobe paths and builds the processing commands."""

    def __init__(self) -> None:
        self._ffmpeg = _find_tool("ffmpeg", "FFMPEG_PATH")
        self._ffprobe = _find_tool("ffprobe", "FFPROBE_PATH")

    # ------------------------------------------------------------ paths --
    @property
    def available(self) -> bool:
        return bool(self._ffmpeg and self._ffprobe)

    @property
    def ffmpeg_path(self) -> str:
        if not self._ffmpeg:
            raise FFmpegNotFoundError(
                "FFmpeg was not found.\n\nInstall FFmpeg (Windows: winget install ffmpeg, "
                "Linux: sudo apt install ffmpeg), or set the FFMPEG_PATH environment variable."
            )
        return self._ffmpeg

    @property
    def ffprobe_path(self) -> str:
        if not self._ffprobe:
            raise FFmpegNotFoundError(
                "FFprobe was not found.\n\nFFprobe normally comes with FFmpeg. "
                "Install it or set the FFPROBE_PATH environment variable."
            )
        return self._ffprobe

    def version(self) -> str:
        try:
            out = subprocess.run([self.ffmpeg_path, "-version"], capture_output=True,
                                 text=True, timeout=15, creationflags=CREATE_NO_WINDOW)
            return out.stdout.splitlines()[0].strip() if out.stdout else "unknown"
        except (OSError, subprocess.SubprocessError, FFmpegNotFoundError):
            return "unknown"

    # ----------------------------------------------------------- probing --
    def probe(self, path: str | Path) -> MediaInfo:
        path = str(path)
        cmd = [self.ffprobe_path, "-v", "error", "-print_format", "json",
               "-show_format", "-show_streams", path]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120,
                                creationflags=CREATE_NO_WINDOW)
        if result.returncode != 0:
            raise FFprobeError(f"Could not read this file:\n{path}\n\n"
                               f"{result.stderr.strip() or 'Unknown error'}")
        try:
            data = json.loads(result.stdout or "{}")
        except json.JSONDecodeError as exc:
            raise FFprobeError(f"Unexpected FFprobe output: {exc}") from exc
        return self._parse(path, data)

    @staticmethod
    def _parse(path: str, data: dict[str, Any]) -> MediaInfo:
        streams = data.get("streams") or []
        fmt = data.get("format") or {}
        video = next((s for s in streams if s.get("codec_type") == "video"), None)
        audio = next((s for s in streams if s.get("codec_type") == "audio"), None)

        width = int(video.get("width", 0)) if video else 0
        height = int(video.get("height", 0)) if video else 0
        rotation = 0
        if video:
            tags = video.get("tags") or {}
            rotation = int(abs(_to_float(tags.get("rotate", 0)))) % 360
            side = video.get("side_data_list") or []
            for item in side:
                if "rotation" in item:
                    rotation = int(abs(_to_float(item["rotation"]))) % 360
        if rotation in (90, 270):
            width, height = height, width

        duration = _to_float(video.get("duration")) if video else 0.0
        if duration <= 0:
            duration = _to_float(fmt.get("duration"))

        return MediaInfo(
            path=path,
            duration=max(0.0, duration),
            width=width,
            height=height,
            codec=video.get("codec_name", "") if video else "",
            audio_codec=audio.get("codec_name", "") if audio else "",
            size_bytes=int(_to_float(fmt.get("size"))),
            bitrate=int(_to_float(fmt.get("bit_rate"))),
            frame_rate=(video.get("avg_frame_rate", "") or "") if video else "",
        )

    # ---------------------------------------------------- building blocks --
    @staticmethod
    def thumbnail_command(ffmpeg: str, video: str, output: str, seconds: float) -> list[str]:
        return [ffmpeg, "-y", "-v", "error", "-ss", f"{max(0.0, seconds):.3f}",
                "-i", video, "-frames:v", "1", "-q:v", "3", output]

    @staticmethod
    def target_size(resolution: str, main_w: int, main_h: int) -> tuple[int, int]:
        """Even output canvas for the chosen resolution preset."""
        main_w = max(2, main_w or 1920)
        main_h = max(2, main_h or 1080)
        if resolution in RESOLUTION_HEIGHTS:
            height = RESOLUTION_HEIGHTS[resolution]
            width = round(height * main_w / main_h)
        else:
            width, height = main_w, main_h
        width -= width % 2
        height -= height % 2
        return max(2, width), max(2, height)

    @staticmethod
    def random_schedule(duration: float, interval: float, seed: int | None) -> list[tuple[float, float, float, float]]:
        """Return (start, end, fx, fy) segments for the random watermark.

        ``fx``/``fy`` are fractions 0..1 of the free space on each axis. Consecutive
        positions are kept apart so the watermark visibly moves each time.
        """
        interval = max(1.0, float(interval))
        duration = max(duration, interval)
        count = max(1, int(-(-duration // interval)))  # ceil
        count = min(count, 2000)
        rng = random.Random(seed)
        segments: list[tuple[float, float, float, float]] = []
        prev = None
        for k in range(count):
            start = k * interval
            end = duration + 1.0 if k == count - 1 else (k + 1) * interval
            while True:
                fx, fy = rng.random(), rng.random()
                if prev is None or abs(fx - prev[0]) + abs(fy - prev[1]) > 0.6:
                    break
            prev = (fx, fy)
            segments.append((start, end, fx, fy))
        return segments

    @staticmethod
    def _watermark_chain(width: int, opacity: int, in_index: int) -> str:
        alpha = max(0.0, min(1.0, opacity / 100.0))
        chain = f"[{in_index}:v]format=rgba,scale=w={width}:h=-2"
        if alpha < 1.0:
            chain += f",colorchannelmixer=aa={alpha:.3f}"
        return chain

    # ----------------------------------------------------- full command --
    def build_command(self, plan: "ProcessPlan") -> tuple[list[str], float]:
        """Return (ffmpeg argv, expected output duration in seconds)."""
        main = plan.main
        if not main.has_video:
            raise ValueError("The main video has no usable video stream.")

        main_dur = main.duration or 0.0
        if plan.preview_seconds:
            main_dur = min(main_dur or plan.preview_seconds, plan.preview_seconds)
        if main_dur <= 0:
            main_dur = 1.0

        inputs: list[str] = []
        filters: list[str] = []
        segments: list[str] = []  # "[vX][aX]" pairs in playback order
        total = 0.0

        # ---- main video input (index 0) -----------------------------------
        if plan.preview_seconds:
            inputs += ["-t", f"{plan.preview_seconds:.3f}"]
        inputs += ["-i", main.path]
        main_index = 0
        next_index = 1

        target_w, target_h = self.target_size(plan.resolution, main.width, main.height)
        wm_width = max(2, int(main.width * max(0.0, min(100.0, plan.wm_scale)) / 100.0 / 2) * 2)

        # ---- watermark input -----------------------------------------------
        wm_index: int | None = None
        if plan.watermark:
            wm_index = next_index
            next_index += 1
            inputs += ["-i", plan.watermark]

        if wm_index is None:
            filters.append(f"[{main_index}:v]null[mv]")
        elif plan.wm_mode == "random":
            schedule = self.random_schedule(main_dur, plan.wm_interval, plan.wm_seed)
            k = len(schedule)
            base = self._watermark_chain(wm_width, plan.wm_opacity, wm_index)
            split_labels = "".join(f"[w{i}]" for i in range(k))
            filters.append(f"{base},split={k}{split_labels}")
            margin = max(0, int(plan.wm_margin))
            prev_label = f"{main_index}:v"
            for i, (start, end, fx, fy) in enumerate(schedule):
                x = f"{margin}+(main_w-overlay_w-{2 * margin})*{fx:.4f}"
                y = f"{margin}+(main_h-overlay_h-{2 * margin})*{fy:.4f}"
                out = "mv" if i == k - 1 else f"s{i}"
                enable = f"between(t,{start:.3f},{end:.3f})"
                filters.append(
                    f"[{prev_label}][w{i}]overlay=x={x}:y={y}:enable='{enable}'[{out}]"
                )
                prev_label = out
        else:
            base = self._watermark_chain(wm_width, plan.wm_opacity, wm_index)
            filters.append(f"{base}[wmk]")
            x_expr, y_expr = self._fixed_position(plan.wm_position, plan.wm_margin)
            filters.append(f"[{main_index}:v][wmk]overlay=x={x_expr}:y={y_expr}[mv]")

        # ---- helper that builds one normalized (video, audio) pair -----------
        def normalized_chain(v_src: str, a_src: str | None, dur: float, tag: str) -> None:
            filters.append(
                f"[{v_src}]scale=w={target_w}:h={target_h}:force_original_aspect_ratio=decrease,"
                f"pad=w={target_w}:h={target_h}:x=(ow-iw)/2:y=(oh-ih)/2:color=black,"
                f"setsar=1,fps={OUTPUT_FPS},format=yuv420p,trim=end={dur:.3f},"
                f"setpts=PTS-STARTPTS[v{tag}]"
            )
            audio_fmt = f"aresample={AUDIO_RATE},aformat=sample_fmts=fltp:sample_rates={AUDIO_RATE}:channel_layouts=stereo"
            if a_src is None:
                filters.append(
                    f"anullsrc=r={AUDIO_RATE}:cl=stereo,atrim=end={dur:.3f},asetpts=PTS-STARTPTS,"
                    f"{audio_fmt}[a{tag}]"
                )
            else:
                filters.append(
                    f"[{a_src}]{audio_fmt},apad,atrim=end={dur:.3f},asetpts=PTS-STARTPTS[a{tag}]"
                )

        # ---- intro --------------------------------------------------------
        if plan.intro:
            seg_index, dur = self._add_segment(plan.intro, inputs, next_index, plan.work_dir, "intro")
            next_index = seg_index[0]
            tag = "intro"
            v_src = f"{seg_index[1]}:v"
            a_src = f"{seg_index[1]}:a" if seg_index[2] else None
            normalized_chain(v_src, a_src, dur, tag)
            segments.append(tag)
            total += dur

        # ---- main ---------------------------------------------------------
        main_a = f"{main_index}:a" if main.has_audio else None
        normalized_chain("mv", main_a, main_dur, "main")
        segments.append("main")
        total += main_dur

        # ---- outro --------------------------------------------------------
        if plan.outro:
            seg_index, dur = self._add_segment(plan.outro, inputs, next_index, plan.work_dir, "outro")
            next_index = seg_index[0]
            v_src = f"{seg_index[1]}:v"
            a_src = f"{seg_index[1]}:a" if seg_index[2] else None
            normalized_chain(v_src, a_src, dur, "outro")
            segments.append("outro")
            total += dur

        concat_inputs = "".join(f"[v{s}][a{s}]" for s in segments)
        filters.append(f"{concat_inputs}concat=n={len(segments)}:v=1:a=1[vout][aout]")

        crf, preset = QUALITY_PRESETS.get(plan.quality, QUALITY_PRESETS["Medium"])
        command = [
            self.ffmpeg_path, "-y", "-hide_banner", "-nostats",
            "-stats_period", "0.5", "-progress", "pipe:1",
            *inputs,
            "-filter_complex", ";".join(filters),
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-crf", str(crf), "-preset", preset,
            "-c:a", "aac", "-b:a", "160k",
            "-movflags", "+faststart",
            str(plan.output),
        ]
        return command, total

    # ------------------------------------------------------ internals --
    @staticmethod
    def _fixed_position(position: str, margin: int) -> tuple[str, str]:
        m = max(0, int(margin))
        if position == "Center":
            return "main_w/2-overlay_w/2", "main_h/2-overlay_h/2"
        # Labels are "Top Left", "Bottom Right", ...; check each keyword so the
        # word order does not matter.
        left = "Left" in position
        top = "Top" in position
        x = f"{m}" if left else f"main_w-overlay_w-{m}"
        y = f"{m}" if top else f"main_h-overlay_h-{m}"
        return x, y

    def _add_segment(self, spec: "SegmentSpec", inputs: list[str], next_index: int,
                     work_dir: Path, tag: str) -> tuple[tuple[int, int, bool], float]:
        """Append the input(s) for an intro/outro and return its indices and duration.

        Returns ``((next_index, input_index, has_audio), duration)``.
        """
        if spec.kind == "image":
            image = spec.path
            dur = max(0.5, float(spec.duration or 3.0))
            inputs += ["-loop", "1", "-framerate", str(OUTPUT_FPS), "-t", f"{dur:.3f}", "-i", image]
            return (next_index + 1, next_index, False), dur
        info = spec.info
        dur = max(0.5, info.duration if info and info.duration else 1.0)
        inputs += ["-i", spec.path]
        has_audio = bool(info and info.has_audio)
        return (next_index + 1, next_index, has_audio), dur


@dataclass
class SegmentSpec:
    """An intro or outro: a video clip or a still image shown for N seconds."""

    path: str
    kind: str = "video"              # "video" | "image"
    duration: float | None = None    # seconds, images only
    info: MediaInfo | None = None    # probed info, videos only


@dataclass
class ProcessPlan:
    """Everything needed to build one output file."""

    main: MediaInfo
    output: str
    work_dir: Path
    watermark: str = ""
    wm_mode: str = "fixed"           # fixed | random
    wm_position: str = "Bottom Right"
    wm_margin: int = 20
    wm_scale: int = 20
    wm_opacity: int = 80
    wm_interval: float = 5.0
    wm_seed: int | None = None
    intro: SegmentSpec | None = None
    outro: SegmentSpec | None = None
    quality: str = "Medium"
    resolution: str = "Original"
    preview_seconds: float = 0.0
