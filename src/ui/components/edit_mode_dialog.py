"""Decision Table 2 dialog for choosing Revision (-R1) vs Overwrite on historical invoices."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)


class EditModeDialog(QDialog):
    """Modal dialog letting the user choose between Revision (-R1) and Overwrite."""

    def __init__(
        self,
        invoice_code: str,
        created_at: datetime | None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("editModeDialog")
        self.setWindowTitle(f"Chọn chế độ sửa hóa đơn {invoice_code}")
        self.setModal(True)

        layout = QVBoxLayout(self)
        intro = QLabel(f"Đang chỉnh sửa hóa đơn hiệu lực: {invoice_code}")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        if created_at is not None and created_at.date() != datetime.now().date():
            warn = QLabel("Hóa đơn khác ngày hôm nay — nên dùng Tạo bản mới")
            warn.setObjectName("oldInvoiceWarningLabel")
            warn.setStyleSheet("color: #b91c1c; font-weight: bold;")
            warn.setWordWrap(True)
            layout.addWidget(warn)

        self.rad_revision = QRadioButton("Tạo bản mới (-R1) — khuyến nghị")
        self.rad_revision.setObjectName("radEditRevision")
        self.rad_revision.setChecked(True)

        self.rad_overwrite = QRadioButton("Lưu đè")
        self.rad_overwrite.setObjectName("radEditOverwrite")

        layout.addWidget(self.rad_revision)
        layout.addWidget(self.rad_overwrite)

        btn_row = QHBoxLayout()
        self.btn_cancel = QPushButton("Hủy")
        self.btn_cancel.setObjectName("btnEditModeCancel")
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_ok = QPushButton("Tiếp tục")
        self.btn_ok.setObjectName("btnEditModeOk")
        self.btn_ok.setDefault(True)
        self.btn_ok.clicked.connect(self.accept)

        btn_row.addWidget(self.btn_cancel)
        btn_row.addWidget(self.btn_ok)
        layout.addLayout(btn_row)

    def selected_mode(self) -> Literal["revision", "overwrite"]:
        """Return selected edit mode string."""
        return "revision" if self.rad_revision.isChecked() else "overwrite"

    @staticmethod
    def ask(
        parent: QWidget | None,
        invoice_code: str,
        created_at: datetime | None,
    ) -> Literal["revision", "overwrite"] | None:
        """Open modal dialog and return 'revision', 'overwrite', or None if cancelled."""
        dlg = EditModeDialog(invoice_code, created_at, parent=parent)
        if dlg.exec() == int(QDialog.DialogCode.Accepted):
            return dlg.selected_mode()
        return None
