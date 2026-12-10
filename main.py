#!/usr/bin/env python3
"""Video Creator Pro - entry point.

    python main.py             start the application
    python main.py --selftest  run the engine checks (no window, exit code 0 = OK)
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    if "--selftest" in sys.argv:
        from core.selftest import run
        return run()

    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from core.logger import setup_logger
    from core.paths import APP_NAME, APP_VERSION, ORG_NAME, WINDOW_TITLE
    from core.ffmpeg_manager import FFmpegManager
    from ui.main_window import VideoEditorWindow

    setup_logger()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(WINDOW_TITLE)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName(ORG_NAME)
    icon = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))),
                        "resources", "icon.png")
    if os.path.isfile(icon):
        app.setWindowIcon(QIcon(icon))

    window = VideoEditorWindow(FFmpegManager())
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
