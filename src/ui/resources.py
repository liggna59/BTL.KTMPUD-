"""Resource path resolution and QSS theme loader for PySide6 desktop UI."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication


def project_root() -> Path:
    """Resolve application root directory in source mode or PyInstaller bundle."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(str(meipass))
    return Path(__file__).resolve().parents[2]


def load_theme(app: QApplication) -> None:
    """Apply high-contrast Segoe UI font and global QSS theme."""
    app.setFont(QFont("Segoe UI", 11))
    qss_path = project_root() / "src" / "ui" / "styles" / "theme.qss"
    if qss_path.exists():
        app.setStyleSheet(qss_path.read_text(encoding="utf-8"))
