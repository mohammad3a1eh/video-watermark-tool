"""Application settings with automatic JSON persistence.

Settings are stored in a ``.video_creator_pro`` folder located in the user's
home directory and are restored automatically on every startup.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
APP_NAME = "Video Creator Pro"
ORG_NAME = "VideoCreatorPro"

SETTINGS_DIR = Path.home() / ".video_creator_pro"
SETTINGS_FILE = SETTINGS_DIR / "settings.json"

VIDEO_EXTENSIONS: tuple[str, ...] = (".mp4", ".mov", ".avi", ".mkv", ".webm")
WATERMARK_EXTENSIONS: tuple[str, ...] = (".png",)

POSITIONS: tuple[str, ...] = (
    "Bottom Right",
    "Bottom Left",
    "Top Right",
    "Top Left",
    "Center",
)

RESOLUTIONS: tuple[str, ...] = ("Original", "720p", "1080p", "1440p", "4K")

#: Minimum window size (width, height).
MIN_WINDOW_SIZE: tuple[int, int] = (1400, 900)

#: Window title.
WINDOW_TITLE = "Video Creator Pro"


@dataclass
class WatermarkSettings:
    """Watermark appearance configuration."""

    position: str = "Bottom Right"
    margin: int = 20
    scale: int = 20  # percentage 10..100
    opacity: int = 80  # percentage 0..100


@dataclass
class OutputSettings:
    """Output encoding configuration."""

    quality: str = "Medium"  # High | Medium | Small Size
    resolution: str = "Original"
    custom_filename: str = ""
    auto_filename: bool = True
    output_dir: str = ""


@dataclass
class AppSettings:
    """Root settings dataclass persisted to JSON."""

    theme: str = "dark"
    watermark: WatermarkSettings = field(default_factory=WatermarkSettings)
    output: OutputSettings = field(default_factory=OutputSettings)
    last_main_video: str = ""
    last_teaser_video: str = ""
    last_watermark_image: str = ""

    # ------------------------------------------------------------------
    # Persistence helpers
    # ------------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        """Convert the settings tree into a plain dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AppSettings":
        """Rebuild an ``AppSettings`` instance from a dictionary.

        Unknown keys and malformed values are silently ignored, falling back
        to the dataclass defaults.
        """
        settings = cls()
        _apply_nested(cls, settings, data)

        # Validate enum-like fields.
        if settings.watermark.position not in POSITIONS:
            settings.watermark.position = WatermarkSettings().position
        if settings.output.quality not in ("High", "Medium", "Small Size"):
            settings.output.quality = OutputSettings().quality
        if settings.output.resolution not in RESOLUTIONS:
            settings.output.resolution = OutputSettings().resolution
        settings.watermark.margin = _clamp(settings.watermark.margin, 0, 100)
        settings.watermark.scale = _clamp(settings.watermark.scale, 10, 100)
        settings.watermark.opacity = _clamp(settings.watermark.opacity, 0, 100)
        return settings

    # ------------------------------------------------------------------
    # File I/O
    # ------------------------------------------------------------------
    def save(self, path: Path | str = SETTINGS_FILE) -> None:
        """Persist settings to disk as pretty-printed JSON."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, indent=2, ensure_ascii=False)
        except OSError:
            # Non-fatal: application keeps working without persistence.
            return

    @classmethod
    def load(cls, path: Path | str = SETTINGS_FILE) -> "AppSettings":
        """Load settings from disk, returning defaults when unavailable."""
        path = Path(path)
        if not path.is_file():
            return cls()
        try:
            with path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return cls()
        if not isinstance(data, dict):
            return cls()
        return cls.from_dict(data)

    # ------------------------------------------------------------------
    # Path helpers
    # ------------------------------------------------------------------
    @property
    def output_directory(self) -> Path:
        """Directory used to store the final output file."""
        if self.output.output_dir:
            directory = Path(self.output.output_dir)
            if directory.is_dir():
                return directory
            # The configured folder may not exist yet; the worker creates it.
            return directory
        if self.last_main_video:
            main = Path(self.last_main_video)
            if main.parent.is_dir():
                return main.parent
        return Path.home()


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------
def _apply_nested(cls: type, target: Any, data: dict[str, Any]) -> None:
    """Populate dataclass ``target`` from ``data``, recursing into fields."""
    for f in fields(cls):
        if f.name not in data:
            continue
        value = data[f.name]
        field_type = f.type
        nested_cls = _resolve_dataclass(field_type)
        if nested_cls is not None and isinstance(value, dict):
            nested = nested_cls()
            _apply_nested(nested_cls, nested, value)
            setattr(target, f.name, nested)
        elif isinstance(value, (str, int, float, bool, list)) or value is None:
            setattr(target, f.name, value)


def _resolve_dataclass(annotation: str) -> type | None:
    """Resolve a dataclass from a string annotation or return ``None``."""
    # Support both ``WatermarkSettings`` and ``"WatermarkSettings"``.
    name = annotation.strip().strip("\"'").split("[")[0].split(".")[-1]
    for candidate in (WatermarkSettings, OutputSettings, AppSettings):
        if candidate.__name__ == name:
            return candidate
    return None


def _clamp(value: int, minimum: int, maximum: int) -> int:
    """Clamp ``value`` to the inclusive ``[minimum, maximum]`` range."""
    try:
        value = int(value)
    except (TypeError, ValueError):
        return minimum
    return max(minimum, min(maximum, value))
