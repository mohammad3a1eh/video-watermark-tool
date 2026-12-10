"""Rotating file log plus console output.

Logs go to ``logs/`` next to the source code when running from source, and to
the per-user settings folder for packaged builds (the install folder is often
read-only on Windows).
"""

from __future__ import annotations

import logging
import logging.handlers
import sys
from pathlib import Path

from core.paths import SETTINGS_DIR

LOG_FILENAME = "video_creator_pro.log"
_FORMATTER = logging.Formatter(
    "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
)
_configured = False


def _log_dir() -> Path:
    if getattr(sys, "frozen", False):
        return SETTINGS_DIR / "logs"
    project_logs = Path(__file__).resolve().parent.parent / "logs"
    try:
        project_logs.mkdir(parents=True, exist_ok=True)
        return project_logs
    except OSError:
        return SETTINGS_DIR / "logs"


def setup_logger(level: int = logging.INFO) -> logging.Logger:
    """Attach the file and console handlers to the root logger (once)."""
    global _configured
    root = logging.getLogger()
    root.setLevel(level)
    if _configured:
        return root
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    try:
        log_dir = _log_dir()
        log_dir.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.handlers.RotatingFileHandler(
            log_dir / LOG_FILENAME, maxBytes=2 * 1024 * 1024, backupCount=5, encoding="utf-8"))
    except OSError:
        pass
    for handler in handlers:
        handler.setFormatter(_FORMATTER)
        root.addHandler(handler)
    _configured = True
    return root


def get_logger(name: str = __name__) -> logging.Logger:
    if not _configured:
        setup_logger()
    return logging.getLogger(name)
