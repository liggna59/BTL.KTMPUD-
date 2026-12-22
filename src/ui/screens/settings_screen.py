"""Settings, encrypted .efbak Backup/Restore, and offline Ed25519 License screen."""

from __future__ import annotations

from pydantic import ValidationError
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.errors import AppError
from src.services.license_service import LicenseStatusDTO
from src.services.settings_service import StoreSettingsDTO
from src.ui.app_context import AppServices
from src.ui.components import messages


class SettingsScreen(QWidget):
    """Store configuration, .efbak encrypted backup/restore, and Ed25519 license install."""

    license_changed = Signal(object)
    store_settings_changed = Signal(object)

    def __init__(self, services: AppServices, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._services = services
        self._read_only = False

        self.setObjectName("settingsScreen")
        self._build_ui()
        self.reload_settings()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(12)

        title = QLabel("SAO LƯU DỮ LIỆU & CÀI ĐẶT CỬA HÀNG")
        title.setObjectName("screenTitle")
        root.addWidget(title)

        # Store & VietQR settings
        store_box = QGroupBox("Thông tin cửa hàng && Tài khoản VietQR")
        form = QFormLayout(store_box)
        self.store_name_input = QLineEdit()
        self.store_name_input.setObjectName("setStoreName")
        self.store_addr_input = QLineEdit()
        self.store_addr_input.setObjectName("setStoreAddress")
        self.store_phone_input = QLineEdit()
        self.store_phone_input.setObjectName("setStorePhone")
        self.store_tax_input = QLineEdit()
        self.store_tax_input.setObjectName("setStoreTaxCode")
        self.bank_bin_input = QLineEdit()
        self.bank_bin_input.setObjectName("setBankBin")
        self.bank_acc_input = QLineEdit()
        self.bank_acc_input.setObjectName("setBankAccountNo")
        self.bank_holder_input = QLineEdit()
        self.bank_holder_input.setObjectName("setBankAccountName")

        form.addRow("Tên cửa hàng (*):", self.store_name_input)
        form.addRow("Địa chỉ:", self.store_addr_input)
        form.addRow("Số điện thoại:", self.store_phone_input)
        form.addRow("Mã số thuế:", self.store_tax_input)
        form.addRow("Mã BIN ngân hàng (6 số):", self.bank_bin_input)
        form.addRow("Số tài khoản VietQR:", self.bank_acc_input)
        form.addRow("Tên chủ tài khoản:", self.bank_holder_input)

        self.btn_save_settings = QPushButton("Lưu thông tin cửa hàng")
        self.btn_save_settings.setObjectName("btnSaveSettings")
        self.btn_save_settings.clicked.connect(self._on_save_settings)
        form.addRow(self.btn_save_settings)
        root.addWidget(store_box)

        # Encrypted .efbak backup/restore group
        self.backup_box = QGroupBox("Sao lưu && Khôi phục Dữ liệu Mã hóa (.efbak)")
        bak_layout = QVBoxLayout(self.backup_box)
        bak_btns = QHBoxLayout()

        self.btn_backup_now = QPushButton("Sao lưu ngay (.efbak)")
        self.btn_backup_now.setObjectName("btnBackupNow")
        self.btn_backup_now.clicked.connect(self._on_backup_now)

        self.btn_restore = QPushButton("Khôi phục từ file .efbak")
        self.btn_restore.setObjectName("btnRestoreBackup")
        self.btn_restore.clicked.connect(self._on_restore)

        bak_btns.addWidget(self.btn_backup_now)
        bak_btns.addWidget(self.btn_restore)
        bak_btns.addStretch()
        bak_layout.addLayout(bak_btns)

        self.lbl_backup_note = QLabel("")
        self.lbl_backup_note.setObjectName("lblBackupNote")
        if self._services.config.db_provider != "sqlite":
            self.btn_backup_now.setEnabled(False)
            self.btn_restore.setEnabled(False)
            self.lbl_backup_note.setText(
                "SQL Server: sao lưu bằng lệnh BACKUP DATABASE của hệ quản trị CSDL"
            )
        else:
            self.lbl_backup_note.setText(
                f"Thư mục sao lưu: {self._services.config.backup_dir}"
            )
        bak_layout.addWidget(self.lbl_backup_note)
        root.addWidget(self.backup_box)

        # Offline Ed25519 License group
        lic_box = QGroupBox("Bản quyền Offline (Ed25519)")
        lic_layout = QVBoxLayout(lic_box)

        self.lbl_machine_id = QLabel(f"Mã máy (MachineID): {self._services.license.machine_id}")
        self.lbl_machine_id.setObjectName("lblMachineId")
        self.lbl_machine_id.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        self.lbl_license_status = QLabel("Trạng thái: Chưa kiểm tra")
        self.lbl_license_status.setObjectName("lblLicenseStatus")
        self.lbl_license_status.setWordWrap(True)

        self.btn_install_license = QPushButton("Nạp tệp bản quyền (license.key)")
        self.btn_install_license.setObjectName("btnInstallLicense")
        self.btn_install_license.clicked.connect(self._on_install_license)

        lic_layout.addWidget(self.lbl_machine_id)
        lic_layout.addWidget(self.lbl_license_status)
        lic_layout.addWidget(self.btn_install_license, alignment=Qt.AlignmentFlag.AlignLeft)
        root.addWidget(lic_box)
        root.addStretch()

    def set_read_only(self, flag: bool) -> None:
        """Disable store settings save in Read-Only mode while keeping backup/license open."""
        self._read_only = flag
        self.btn_save_settings.setEnabled(not flag)

    def set_license_status(self, status: LicenseStatusDTO) -> None:
        """Update visible license status label."""
        prefix = "HỢP LỆ" if status.is_valid else "CHẾ ĐỘ CHỈ ĐỌC"
        self.lbl_license_status.setText(f"Trạng thái: {prefix} — {status.message}")

    def reload_settings(self) -> None:
        """Load store configuration from SettingsService."""
        dto = self._services.settings.get_store_settings()
        self.store_name_input.setText(dto.store_name)
        self.store_addr_input.setText(dto.store_address)
        self.store_phone_input.setText(dto.store_phone)
        self.store_tax_input.setText(dto.store_tax_code)
        self.bank_bin_input.setText(dto.bank_bin)
        self.bank_acc_input.setText(dto.bank_account_no)
        self.bank_holder_input.setText(dto.bank_account_name)

    def _on_save_settings(self) -> None:
        if self._read_only:
            return
        try:
            dto = StoreSettingsDTO(
                store_name=self.store_name_input.text().strip(),
                store_address=self.store_addr_input.text().strip(),
                store_phone=self.store_phone_input.text().strip(),
                store_tax_code=self.store_tax_input.text().strip(),
                bank_bin=self.bank_bin_input.text().strip(),
                bank_account_no=self.bank_acc_input.text().strip(),
                bank_account_name=self.bank_holder_input.text().strip(),
            )
            saved = self._services.settings.save_store_settings(dto)
            self.store_settings_changed.emit(saved)
            messages.show_info(self, "Lưu cài đặt", "Đã lưu thông tin cửa hàng thành công.")
        except (ValidationError, ValueError) as exc:
            messages.show_error(self, str(exc))

    def _on_backup_now(self) -> None:
        pw1 = messages.ask_password(
            self,
            "Mật khẩu sao lưu AES-256-GCM",
            "Nhập mật khẩu mã hóa file sao lưu (.efbak):",
        )
        if pw1 is None or not pw1:
            if pw1 == "":
                messages.show_warning(
                    self,
                    "Mật khẩu trống",
                    "Mật khẩu sao lưu không được để trống.",
                )
            return
        pw2 = messages.ask_password(
            self,
            "Xác nhận mật khẩu",
            "Nhập lại mật khẩu sao lưu để xác nhận:",
        )
        if pw2 is None:
            return
        if pw1 != pw2:
            messages.show_warning(
                self,
                "Mật khẩu không khớp",
                "Hai lần nhập mật khẩu sao lưu không trùng khớp.",
            )
            return
        try:
            res = self._services.backup.create_backup(
                pw1,
                self._services.config.backup_dir,
                max_keep=self._services.config.backup_max_keep,
            )
            messages.show_info(
                self,
                "Sao lưu thành công",
                f"Đã tạo bản sao lưu mã hóa:\n{res.backup_path}",
            )
        except AppError as exc:
            messages.show_error(self, exc)

    def _on_restore(self) -> None:
        efbak_path = messages.choose_open_file(
            self,
            "Chọn tệp sao lưu .efbak",
            "Tệp sao lưu dữ liệu (*.efbak)",
        )
        if efbak_path is None:
            return
        pw = messages.ask_password(
            self,
            "Mật khẩu giải mã sao lưu",
            "Nhập mật khẩu đã dùng khi tạo file .efbak:",
        )
        if pw is None:
            return
        ok = messages.confirm(
            self,
            "Xác nhận khôi phục cơ sở dữ liệu",
            "Cơ sở dữ liệu hiện tại sẽ được thay thế bằng bản sao lưu "
            "(hệ thống tự tạo safety_backup trước khi ghi đè). Tiếp tục?",
        )
        if not ok:
            return
        try:
            self._services.backup.restore_backup(efbak_path, pw)
            messages.show_info(
                self,
                "Khôi phục hoàn tất",
                "Khôi phục thành công. Vui lòng khởi động lại ứng dụng.",
            )
        except AppError as exc:
            messages.show_error(self, exc)

    def _on_install_license(self) -> None:
        key_path = messages.choose_open_file(
            self,
            "Chọn tệp bản quyền license.key",
            "License Key (*.key);;All Files (*.*)",
        )
        if key_path is None:
            return
        try:
            raw = key_path.read_bytes()
            status = self._services.license.install_license(
                raw,
                self._services.config.license_path,
            )
            self.set_license_status(status)
            self.license_changed.emit(status)
            messages.show_info(self, "Kích hoạt thành công", status.message)
        except AppError as exc:
            messages.show_error(self, exc)
