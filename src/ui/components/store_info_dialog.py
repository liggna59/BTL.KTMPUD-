"""Modal dialog for configuring store name, address, and contact phone."""

from __future__ import annotations

from pydantic import ValidationError
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.services.settings_service import SettingsService, StoreSettingsDTO
from src.ui.components import messages


class StoreInfoDialog(QDialog):
    """Collect and save core store identity shown on window chrome and invoices."""

    def __init__(
        self,
        settings_service: SettingsService,
        parent: QWidget | None = None,
        *,
        read_only: bool = False,
        first_run: bool = False,
    ) -> None:
        super().__init__(parent)
        self._settings_service = settings_service
        self._read_only = read_only
        self._current = settings_service.get_store_settings()
        self.saved_settings: StoreSettingsDTO | None = None

        self.setObjectName("storeInfoDialog")
        self.setWindowTitle("Thông tin cửa hàng")
        self.setMinimumWidth(620)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        heading = QLabel("THIẾT LẬP THÔNG TIN CỬA HÀNG")
        heading.setObjectName("screenTitle")
        root.addWidget(heading)

        intro_text = (
            "Vui lòng kiểm tra hoặc nhập thông tin cửa hàng của bạn. "
            "Tên cửa hàng sẽ hiển thị trực tiếp trên thanh tiêu đề, thanh menu bên trái "
            "và phần đầu phiếu bán hàng / hóa đơn bán lẻ."
            if first_run
            else "Cập nhật tên cửa hàng, địa chỉ và số điện thoại liên hệ. "
            "Thay đổi sẽ được áp dụng ngay cho giao diện và hóa đơn xuất ra."
        )
        intro = QLabel(intro_text)
        intro.setWordWrap(True)
        root.addWidget(intro)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setSpacing(10)

        self.store_name_input = QLineEdit(self._current.store_name)
        self.store_name_input.setObjectName("dlgStoreName")
        self.store_name_input.setPlaceholderText("VD: Cửa hàng Tuyên Ninh")

        self.store_address_input = QLineEdit(self._current.store_address)
        self.store_address_input.setObjectName("dlgStoreAddress")
        self.store_address_input.setPlaceholderText(
            "VD: 943 Nguyễn Tất Thành, Quỳnh Mai, Nghệ An"
        )
        self.store_address_input.setCursorPosition(0)

        self.store_phone_input = QLineEdit(self._current.store_phone)
        self.store_phone_input.setObjectName("dlgStorePhone")
        self.store_phone_input.setPlaceholderText("VD: 0986 082 318 - 0977 408 678")
        self.store_phone_input.setCursorPosition(0)

        form.addRow("Tên cửa hàng (*):", self.store_name_input)
        form.addRow("Địa chỉ (*):", self.store_address_input)
        form.addRow("Số điện thoại liên hệ (*):", self.store_phone_input)
        root.addLayout(form)

        note = QLabel(
            "Lưu ý: Mã số thuế và tài khoản ngân hàng VietQR (nếu dùng) được giữ nguyên "
            "và có thể chỉnh sửa thêm tại mục Sao lưu & Cài đặt."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #475569; font-size: 14px;")
        root.addWidget(note)

        self.lbl_error = QLabel("")
        self.lbl_error.setObjectName("dlgStoreError")
        self.lbl_error.setWordWrap(True)
        self.lbl_error.setStyleSheet("color: #b91c1c; font-weight: 600;")
        self.lbl_error.setVisible(False)
        root.addWidget(self.lbl_error)

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        self.btn_cancel = QPushButton("Để sau" if first_run else "Đóng")
        self.btn_cancel.setObjectName("btnStoreCancel")
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_save = QPushButton("Lưu && Áp dụng")
        self.btn_save.setObjectName("btnStoreSave")
        self.btn_save.setDefault(True)
        self.btn_save.setEnabled(not read_only)
        self.btn_save.clicked.connect(self._on_save)

        btn_row.addWidget(self.btn_cancel)
        btn_row.addWidget(self.btn_save)
        root.addLayout(btn_row)

        self.store_name_input.setFocus()
        self.store_name_input.selectAll()

    def _set_invalid(self, widget: QLineEdit, invalid: bool) -> None:
        widget.setProperty("invalid", "true" if invalid else "false")
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    def _on_save(self) -> None:
        if self._read_only:
            return
        name = self.store_name_input.text().strip()
        address = self.store_address_input.text().strip()
        phone = self.store_phone_input.text().strip()

        self._set_invalid(self.store_name_input, not name)
        self._set_invalid(self.store_address_input, not address)
        self._set_invalid(self.store_phone_input, not phone)

        missing: list[str] = []
        if not name:
            missing.append("tên cửa hàng")
        if not address:
            missing.append("địa chỉ")
        if not phone:
            missing.append("số điện thoại liên hệ")

        if missing:
            msg = f"Vui lòng nhập đầy đủ: {', '.join(missing)}."
            self.lbl_error.setText(msg)
            self.lbl_error.setVisible(True)
            messages.show_warning(self, "Thiếu thông tin cửa hàng", msg)
            return

        try:
            dto = StoreSettingsDTO(
                store_name=name,
                store_address=address,
                store_phone=phone,
                store_tax_code=self._current.store_tax_code,
                bank_bin=self._current.bank_bin,
                bank_account_no=self._current.bank_account_no,
                bank_account_name=self._current.bank_account_name,
            )
            self.saved_settings = self._settings_service.save_store_settings(dto)
        except (ValidationError, ValueError) as exc:
            self.lbl_error.setText(str(exc))
            self.lbl_error.setVisible(True)
            messages.show_error(self, str(exc))
            return

        self.lbl_error.clear()
        self.lbl_error.setVisible(False)
        self.accept()
