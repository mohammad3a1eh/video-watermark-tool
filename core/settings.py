"""Settings persisted as JSON in the user's settings folder.

Every value is type-checked and clamped when loaded, so a damaged or
hand-edited file falls back to defaults instead of breaking the app.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

from core.paths import SETTINGS_FILE

POSITIONS = ("Bottom Right", "Bottom Left", "Top Right", "Top Left", "Center")
WM_MODES = ("fixed", "random")
QUALITIES = ("High", "Medium", "Small Size")
RESOLUTIONS = ("Original", "720p", "1080p", "1440p", "4K")
NAMING = ("auto", "custom")


@dataclass
class AppSettings:
    theme: str = "dark"

    # watermark
    watermark_path: str = ""
    wm_mode: str = "fixed"           # fixed | random
    wm_position: str = "Bottom Right"
    wm_margin: int = 20              # px, 0..200
    wm_scale: int = 20               # % of main width, 5..100
    wm_opacity: int = 80             # %, 5..100
    wm_interval: float = 5.0         # seconds between random moves, 1..600

    # intro / outro (video or image)
    intro_path: str = ""
    intro_duration: float = 3.0      # seconds, used when the intro is an image
    outro_path: str = ""
    outro_duration: float = 3.0

    # output
    quality: str = "Medium"
    resolution: str = "Original"
    naming: str = "auto"             # auto -> "<name>_final.mp4"; custom -> pattern
    custom_name: str = "video_final"
    output_dir: str = ""             # empty = same folder as each main video

    # last main-video list (restored on start)
    last_videos: list[str] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.last_videos is None:
            self.last_videos = []

    # -------------------------------------------------------------- io --
    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def save(self, path: Path | str = SETTINGS_FILE) -> None:
        path = Path(path)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, path)
        except OSError:
            pass  # persistence is optional

    @classmethod
    def load(cls, path: Path | str = SETTINGS_FILE) -> "AppSettings":
        path = Path(path)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        return cls.from_dict(data if isinstance(data, dict) else {})

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AppSettings":
        defaults = cls()
        values: dict[str, Any] = {}
        for f in fields(cls):
            default = getattr(defaults, f.name)
            if f.name not in data:
                continue
            values[f.name] = _coerce(data[f.name], default)
        settings = cls(**values)
        if settings.wm_position not in POSITIONS:
            settings.wm_position = defaults.wm_position
        if settings.wm_mode not in WM_MODES:
            settings.wm_mode = defaults.wm_mode
        if settings.quality not in QUALITIES:
            settings.quality = defaults.quality
        if settings.resolution not in RESOLUTIONS:
            settings.resolution = defaults.resolution
        if settings.naming not in NAMING:
            settings.naming = defaults.naming
        if settings.theme not in ("dark", "light"):
            settings.theme = defaults.theme
        settings.wm_margin = _clamp(settings.wm_margin, 0, 200)
        settings.wm_scale = _clamp(settings.wm_scale, 5, 100)
        settings.wm_opacity = _clamp(settings.wm_opacity, 5, 100)
        settings.wm_interval = _clampf(settings.wm_interval, 1.0, 600.0)
        settings.intro_duration = _clampf(settings.intro_duration, 0.5, 600.0)
        settings.outro_duration = _clampf(settings.outro_duration, 0.5, 600.0)
        settings.last_videos = [str(p) for p in (settings.last_videos or []) if isinstance(p, str)]
        return settings


def _coerce(value: Any, default: Any) -> Any:
    try:
        if isinstance(default, bool):
            if isinstance(value, str):
                return value.strip().lower() in ("1", "true", "yes", "on")
            return bool(value)
        if isinstance(default, int):
            return int(float(value))
        if isinstance(default, float):
            return float(value)
        if isinstance(default, str):
            return str(value)
        if isinstance(default, list):
            return list(value) if isinstance(value, list) else default
    except (TypeError, ValueError):
        pass
    return default


def _clamp(value: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, int(value)))


def _clampf(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(value)))
