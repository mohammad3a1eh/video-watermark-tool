"""Small cross-cutting helpers used across the application."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from core.settings import VIDEO_EXTENSIONS, WATERMARK_EXTENSIONS


def format_bytes(size: int | float) -> str:
    """Format a byte count into a human readable string."""
    try:
        size = float(size)
    except (TypeError, ValueError):
        return "Unknown"
    if size < 0:
        return "Unknown"
    units = ("B", "KB", "MB", "GB", "TB")
    magnitude = 0
    value = size
    while value >= 1024 and magnitude < len(units) - 1:
        value /= 1024.0
        magnitude += 1
    return f"{value:.1f} {units[magnitude]}"


def format_duration(seconds: float | None) -> str:
    """Format a duration in seconds as ``HH:MM:SS`` (or ``MM:SS``)."""
    if seconds is None:
        return "Unknown"
    try:
        seconds = max(0.0, float(seconds))
    except (TypeError, ValueError):
        return "Unknown"
    total = int(round(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def sanitize_filename(name: str) -> str:
    """Remove characters that are invalid on Windows / Linux filesystems."""
    invalid = '<>:"/\\|?*'
    cleaned = "".join("_" if char in invalid else char for char in name).strip()
    cleaned = cleaned.strip(". ")
    return cleaned or "video_final"


def ensure_suffix(name: str, extension: str = ".mp4") -> str:
    """Ensure ``name`` ends with ``extension`` (case-insensitive)."""
    name = sanitize_filename(name)
    if extension and name.lower().endswith(extension.lower()):
        return name
    return f"{name}{extension}"


def is_video_file(path: Path | str) -> bool:
    """Return ``True`` when the given path has a supported video extension."""
    return Path(path).suffix.lower() in VIDEO_EXTENSIONS


def is_watermark_file(path: Path | str) -> bool:
    """Return ``True`` when the given path is a supported watermark image."""
    return Path(path).suffix.lower() in WATERMARK_EXTENSIONS


def unique_output_path(directory: Path | str, base_name: str) -> Path:
    """Build a non-colliding output path by appending ``_1``, ``_2``, ..."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    candidate = directory / base_name
    stem = candidate.stem
    suffix = candidate.suffix
    counter = 1
    while candidate.exists():
        candidate = directory / f"{stem}_{counter}{suffix}"
        counter += 1
    return candidate


def parse_timecode(value: str) -> float:
    """Parse an FFmpeg timecode like ``00:01:23.45`` into seconds."""
    try:
        parts = value.strip().split(":")
        if len(parts) == 3:
            hours, minutes, seconds = parts
            return float(hours) * 3600 + float(minutes) * 60 + float(seconds)
        if len(parts) == 2:
            minutes, seconds = parts
            return float(minutes) * 60 + float(seconds)
        return float(parts[0])
    except (ValueError, IndexError):
        return 0.0


def parse_size_value(value: str) -> int:
    """Parse a size string produced by FFprobe (e.g. ``1048576``)."""
    try:
        return int(float(value.strip()))
    except (ValueError, AttributeError):
        return 0


def aspect_ratio_string(width: int, height: int) -> str:
    """Return a simplified aspect ratio string (e.g. ``16:9``)."""
    if not width or not height:
        return "Unknown"
    ratio = width / height
    tolerance = 0.05
    candidates: dict[str, float] = {
        "16:9": 16 / 9,
        "4:3": 4 / 3,
        "1:1": 1.0,
        "21:9": 21 / 9,
        "9:16": 9 / 16,
        "3:4": 3 / 4,
        "2.35:1": 2.35,
    }
    for label, value in candidates.items():
        if abs(ratio - value) <= tolerance:
            return label
    return f"{width}:{height}"


def clamp(value: Any, minimum: int, maximum: int) -> int:
    """Clamp ``value`` to the inclusive ``[minimum, maximum]`` range."""
    try:
        value = int(value)
    except (TypeError, ValueError):
        return minimum
    return max(minimum, min(maximum, value))
