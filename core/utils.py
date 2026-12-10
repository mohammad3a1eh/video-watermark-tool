"""Small helpers shared by the UI and the workers (no Qt)."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def format_bytes(size: float) -> str:
    try:
        value = float(size)
    except (TypeError, ValueError):
        return "Unknown"
    if value < 0:
        return "Unknown"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return "Unknown"


def format_duration(seconds: float | None) -> str:
    if seconds is None:
        return "Unknown"
    total = int(round(max(0.0, float(seconds))))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def safe_name(name: str, fallback: str = "video_final") -> str:
    cleaned = _INVALID.sub("_", name).strip().strip(". ")
    return cleaned or fallback


def unique_path(directory: Path, filename: str) -> Path:
    """Return ``directory/filename`` or ``name_1.ext``, ``name_2.ext``... if taken."""
    directory.mkdir(parents=True, exist_ok=True)
    candidate = directory / filename
    stem, suffix = candidate.stem, candidate.suffix
    counter = 1
    while candidate.exists():
        candidate = directory / f"{stem}_{counter}{suffix}"
        counter += 1
    return candidate


def stable_hash(text: str) -> str:
    """Deterministic short hash (Python's hash() changes between runs)."""
    return hashlib.md5(text.encode("utf-8")).hexdigest()[:12]
