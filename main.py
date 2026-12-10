"""Video Creator Pro — application entry point.

Launches the PySide6 application, configures logging and shows the main
window. Uses: ``python main.py`` (inside the virtualenv) or the generated
build scripts to produce a standalone executable.
"""

from __future__ import annotations

import os
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from core.logger import setup_logger
from core.settings import APP_NAME, ORG_NAME, SETTINGS_DIR, WINDOW_TITLE

log = setup_logger()


def resource_path(*parts: str) -> str:
    """Resolve a bundled resource path inside PyInstaller archives."""
    if getattr(sys, "frozen", False):  # PyInstaller bundle
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, *parts)


def main() -> int:
    """Application entry point. Returns the Qt event-loop exit code."""
    log.info("========================================")
    log.info("Starting %s", APP_NAME)
    log.info("Settings directory: %s", SETTINGS_DIR)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationDisplayName(WINDOW_TITLE)
    app.setQuitOnLastWindowClosed(True)

    icon_path = resource_path("resources", "icon.png")
    if os.path.isfile(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    from ui.main_window import MainWindow

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())