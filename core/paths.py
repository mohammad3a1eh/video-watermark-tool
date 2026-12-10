"""Well-known locations, shared by the settings and logger modules."""

from __future__ import annotations

from pathlib import Path

APP_NAME = "Video Creator Pro"
ORG_NAME = "VideoCreatorPro"
WINDOW_TITLE = "Video Creator Pro"
APP_VERSION = "2.0.0"

SETTINGS_DIR = Path.home() / ".video_creator_pro"
SETTINGS_FILE = SETTINGS_DIR / "settings.json"
