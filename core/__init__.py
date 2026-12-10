"""Core package: settings, logging, utilities and FFmpeg management."""

from core.settings import AppSettings
from core.ffmpeg_manager import FFmpegManager

__all__ = ["AppSettings", "FFmpegManager"]
