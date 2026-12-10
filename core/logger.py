"""Rotating file + console logging.

Log files are written to ``logs/`` (project) or ``~/.video_creator_pro/logs``
for frozen builds, and rotated automatically once they reach the configured
size (default 2 MiB, keeping 5 backups).
"""

from __future__ import annotations

import logging
import logging.handlers
import sys
from logging import Logger
from pathlib import Path

from core.settings import SETTINGS_DIR


def _default_log_dir() -> Path:
    """Return the directory used for log files.

    Source checkouts write to the project-local ``logs/`` folder; bundled
    executables fall back to the user's settings directory (which is always
    writable, unlike the install folder).
    """
    if getattr(sys, "frozen", False):
        return SETTINGS_DIR / "logs"
    project = Path(__file__).resolve().parent.parent
    logs = project / "logs"
    try:
        logs.mkdir(parents=True, exist_ok=True)
        return logs
    except OSError:
        return SETTINGS_DIR / "logs"


#: Default log directory. Can be overridden via :func:`setup_logger`.
LOG_DIR = _default_log_dir()
LOG_FILENAME = "video_creator_pro.log"
MAX_BYTES = 2 * 1024 * 1024  # 2 MiB per file
BACKUP_COUNT = 5

_FORMATTER = logging.Formatter(
    "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

_root_configured: bool = False


def setup_logger(
    log_dir: Path | str = LOG_DIR,
    level: int = logging.INFO,
) -> Logger:
    """Configure the root logger with a rotating file handler + console.

    Calling this function multiple times is safe: the handlers are only
    attached once. Returns the root logger.
    """
    global _root_configured
    logger = logging.getLogger()
    logger.setLevel(level)

    if _root_configured:
        return logger

    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)

    file_handler = logging.handlers.RotatingFileHandler(
        log_dir / LOG_FILENAME,
        maxBytes=MAX_BYTES,
        backupCount=BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setFormatter(_FORMATTER)
    logger.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(_FORMATTER)
    logger.addHandler(console_handler)

    _root_configured = True
    return logger


def get_logger(name: str = __name__) -> Logger:
    """Return a namespaced logger, configuring the root logger if needed."""
    if not _root_configured:
        setup_logger()
    return logging.getLogger(name)
