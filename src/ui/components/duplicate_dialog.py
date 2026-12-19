"""Duplicate-item confirmation dialog for POS cart additions."""

from __future__ import annotations

from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


class DuplicateItemDialog(QDialog):
    """Decision Table 1 dialog: skip or merge duplicate (product_id, unit_name) row."""

    def __init__(
        self,
        product_name: str,
        unit_name: str,
        old_qty: str,
        add_qty: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("duplicateItemDialog")
        self.setWindowTitle("Mặt hàng đã có trong giỏ")
        self.setModal(True)

        layout = QVBoxLayout(self)
        msg = QLabel(
            f"Mặt hàng «{product_name}» ({unit_name}) đã có trong giỏ với SL {old_qty}.\n"
            f"Bạn muốn làm gì với lần thêm mới (+{add_qty})?"
        )
        msg.setObjectName("duplicatePromptLabel")
        msg.setWordWrap(True)
        layout.addWidget(msg)

        btn_row = QHBoxLayout()
        self.btn_cancel = QPushButton("[Esc] Bấm nhầm (Bỏ qua)")
        self.btn_cancel.setObjectName("btnDuplicateSkip")
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_merge = QPushButton("[Enter] Khách lấy thêm (Cộng gộp số lượng)")
        self.btn_merge.setObjectName("btnDuplicateMerge")
        self.btn_merge.setDefault(True)
        self.btn_merge.setAutoDefault(True)
        self.btn_merge.clicked.connect(self.accept)

        btn_row.addWidget(self.btn_cancel)
        btn_row.addWidget(self.btn_merge)
        layout.addLayout(btn_row)
        self.btn_merge.setFocus()

    @staticmethod
    def ask(
        parent: QWidget | None,
        product_name: str,
        unit_name: str,
        old_qty: str,
        add_qty: str,
    ) -> bool:
        """Show modal dialog; return True to merge quantities or False to skip."""
        dlg = DuplicateItemDialog(product_name, unit_name, old_qty, add_qty, parent=parent)
        return dlg.exec() == int(QDialog.DialogCode.Accepted)
