"""User-facing dialog helpers.

Centralises error, warning and information messages so the rest of the
application can present user-friendly dialogs without repeating QMessageBox
boilerplate.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QMessageBox,
    QWidget,
)


def show_error(
    parent: QWidget | None,
    title: str,
    message: str,
    details: str = "",
) -> None:
    """Display a modal error dialog with optional expandable details."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Critical)
    box.setWindowTitle(title)
    box.setText(message)
    if details:
        box.setDetailedText(details)
    box.exec()


def show_warning(
    parent: QWidget | None,
    title: str,
    message: str,
    details: str = "",
) -> None:
    """Display a modal warning dialog with optional expandable details."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle(title)
    box.setText(message)
    if details:
        box.setDetailedText(details)
    box.exec()


def show_info(
    parent: QWidget | None,
    title: str,
    message: str,
    details: str = "",
) -> None:
    """Display a modal information dialog with optional expandable details."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Information)
    box.setWindowTitle(title)
    box.setText(message)
    if details:
        box.setDetailedText(details)
    box.exec()


def confirm_close(parent: QWidget | None) -> bool:
    """Ask for confirmation while a job is still running."""
    answer = QMessageBox.question(
        parent,
        "Processing in progress",
        "A video is still being processed. Are you sure you want to quit?",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    return answer == QMessageBox.StandardButton.Yes