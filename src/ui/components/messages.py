"""Centralized Vietnamese dialogs and external file helpers (easy to monkeypatch in tests)."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QInputDialog, QLineEdit, QMessageBox, QWidget

from src.core.errors import AppError


def show_info(parent: QWidget | None, title: str, text: str) -> None:
    """Show an informational message box in Vietnamese."""
    QMessageBox.information(parent, title, text)


def show_warning(parent: QWidget | None, title: str, text: str) -> None:
    """Show a warning message box in Vietnamese."""
    QMessageBox.warning(parent, title, text)


def show_error(parent: QWidget | None, err: AppError | str) -> None:
    """Show an error message box using standard AppError Vietnamese message."""
    msg = err.message if isinstance(err, AppError) else str(err)
    QMessageBox.critical(parent, "Lỗi", msg)


def confirm(parent: QWidget | None, title: str, text: str) -> bool:
    """Ask a Yes/No confirmation question in Vietnamese."""
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Icon.Question)
    btn_yes = box.addButton("Đồng ý", QMessageBox.ButtonRole.YesRole)
    btn_no = box.addButton("Hủy", QMessageBox.ButtonRole.NoRole)
    box.setDefaultButton(btn_yes)
    box.exec()
    return box.clickedButton() == btn_yes and box.clickedButton() != btn_no


def ask_text(
    parent: QWidget | None,
    title: str,
    label: str,
    default: str = "",
) -> str | None:
    """Prompt the user for a single line of text."""
    text, ok = QInputDialog.getText(parent, title, label, QLineEdit.EchoMode.Normal, default)
    return text if ok else None


def ask_decimal_text(
    parent: QWidget | None,
    title: str,
    label: str,
    default: str = "",
) -> str | None:
    """Prompt the user for a numeric/decimal string (parsed via Decimal in caller)."""
    text, ok = QInputDialog.getText(parent, title, label, QLineEdit.EchoMode.Normal, default)
    return text if ok else None


def ask_password(parent: QWidget | None, title: str, label: str) -> str | None:
    """Prompt the user for a masked password string."""
    text, ok = QInputDialog.getText(parent, title, label, QLineEdit.EchoMode.Password, "")
    return text if ok else None


def choose_open_file(
    parent: QWidget | None,
    title: str,
    file_filter: str,
) -> Path | None:
    """Open a file picker dialog and return selected Path or None."""
    selected, _ = QFileDialog.getOpenFileName(parent, title, "", file_filter)
    return Path(selected) if selected else None


def choose_save_file(
    parent: QWidget | None,
    title: str,
    default_name: str,
    file_filter: str,
) -> Path | None:
    """Open a save file dialog and return chosen Path or None."""
    selected, _ = QFileDialog.getSaveFileName(parent, title, default_name, file_filter)
    return Path(selected) if selected else None


def open_file_external(path: Path) -> bool:
    """Open an exported document immediately with the default OS app (Windows)."""
    target = path.resolve()
    if os.name == "nt":
        try:
            os.startfile(str(target))  # type: ignore[attr-defined]
            return True
        except OSError as exc:
            show_warning(
                None,
                "Không thể mở file tự động",
                f"Đã lưu tệp tại:\n{target}\n\n"
                f"Windows chưa mở được bằng Word/Excel ({exc}).",
            )
            return False
    return False
