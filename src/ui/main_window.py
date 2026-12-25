"""Main desktop QMainWindow coordinating 5 screens, license state, and global shortcuts."""

from __future__ import annotations

from datetime import datetime, timedelta

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.services.license_service import LicenseStatusDTO
from src.ui.app_context import AppServices
from src.ui.components.store_info_dialog import StoreInfoDialog
from src.ui.screens.history_screen import HistoryScreen
from src.ui.screens.inventory_screen import InventoryScreen
from src.ui.screens.pos_screen import PosScreen
from src.ui.screens.report_tax_screen import ReportTaxScreen
from src.ui.screens.settings_screen import SettingsScreen

SHORTCUT_BAR_TEXT = (
    "[F1] Đơn mới • [F2] Tìm hàng • [F4] Sửa SL • [Ctrl+Z/Y] Hoàn tác • "
    "[Ctrl+H] Giá vốn • [Ctrl+S] Chỉ lưu • [F8] Excel • [F9] Word • [Ctrl+Shift+S] Cả 2"
)


class MainWindow(QMainWindow):
    """Top-level desktop window following the Three Golden Rules of UI design."""

    def __init__(
        self,
        services: AppServices,
        license_status: LicenseStatusDTO,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._services = services
        self._read_only = bool(license_status.read_only)
        self.setObjectName("mainWindow")
        self.resize(1280, 780)

        central = QWidget()
        outer_layout = QVBoxLayout(central)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        self.read_only_banner = QLabel("")
        self.read_only_banner.setObjectName("readOnlyBanner")
        self.read_only_banner.setWordWrap(True)
        self.read_only_banner.setVisible(False)
        outer_layout.addWidget(self.read_only_banner)

        content_row = QHBoxLayout()
        content_row.setContentsMargins(0, 0, 0, 0)
        content_row.setSpacing(0)

        # Left fixed navigation sidebar
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(0, 8, 0, 8)
        sb_layout.setSpacing(4)

        self.brand_label = QLabel("")
        self.brand_label.setObjectName("brandTitle")
        self.brand_label.setWordWrap(True)
        self.brand_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        sb_layout.addWidget(self.brand_label)

        self.btn_store_info = QPushButton("Thông tin cửa hàng")
        self.btn_store_info.setObjectName("storeInfoButton")
        self.btn_store_info.clicked.connect(lambda: self.open_store_info_dialog(first_run=False))
        sb_layout.addWidget(self.btn_store_info)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: list[QPushButton] = []
        nav_labels = (
            "Bán hàng",
            "Kho hàng",
            "Hóa đơn cũ",
            "Thống kê && Thuế",
            "Sao lưu && Cài đặt",
        )
        for idx, label in enumerate(nav_labels):
            btn = QPushButton(label)
            btn.setObjectName("navButton")
            btn.setCheckable(True)
            btn.clicked.connect(lambda _checked=False, i=idx: self.switch_to(i))
            self.nav_group.addButton(btn, idx)
            self.nav_buttons.append(btn)
            sb_layout.addWidget(btn)
        sb_layout.addStretch()

        self.stack = QStackedWidget()
        self.stack.setObjectName("mainStack")

        self.pos_screen = PosScreen(services)
        self.inventory_screen = InventoryScreen(services)
        self.history_screen = HistoryScreen(services)
        self.report_screen = ReportTaxScreen(services)
        self.settings_screen = SettingsScreen(services)

        for scr in (
            self.pos_screen,
            self.inventory_screen,
            self.history_screen,
            self.report_screen,
            self.settings_screen,
        ):
            self.stack.addWidget(scr)

        content_row.addWidget(sidebar)
        content_row.addWidget(self.stack, stretch=1)
        outer_layout.addLayout(content_row, stretch=1)
        self.setCentralWidget(central)

        # Permanent bottom shortcut bar
        self.shortcut_bar = QLabel(SHORTCUT_BAR_TEXT)
        self.shortcut_bar.setObjectName("shortcutBar")
        self.statusBar().addPermanentWidget(self.shortcut_bar, 1)

        # Wire cross-screen signals
        self.pos_screen.invoice_saved.connect(self._on_invoice_saved)
        self.inventory_screen.receipt_saved.connect(self._on_receipt_saved)
        self.report_screen.supplier_data_changed.connect(self.inventory_screen.refresh)
        self.settings_screen.license_changed.connect(self.apply_license_status)
        self.settings_screen.store_settings_changed.connect(
            lambda _dto: self.refresh_store_branding()
        )

        self.refresh_store_branding()
        self.apply_license_status(license_status)
        self.switch_to(0)
        self._check_backup_reminder()

    def refresh_store_branding(self) -> None:
        """Display the configured store name directly in the title bar and sidebar."""
        dto = self._services.settings.get_store_settings()
        store_name = dto.store_name.strip()
        display_name = store_name or "Quản lý bán hàng & hóa đơn"
        self.setWindowTitle(display_name)
        self.brand_label.setText(display_name)
        details = [part for part in (dto.store_address.strip(), dto.store_phone.strip()) if part]
        tooltip = f"{display_name}\n" + "\n".join(details) if details else display_name
        self.brand_label.setToolTip(tooltip)

    def open_store_info_dialog(self, *, first_run: bool = False) -> bool:
        """Open the dedicated Store Info window and immediately refresh branding on save."""
        dlg = StoreInfoDialog(
            self._services.settings,
            parent=self,
            read_only=self._read_only,
            first_run=first_run,
        )
        accepted = dlg.exec() == dlg.DialogCode.Accepted
        if accepted:
            self.refresh_store_branding()
            self.settings_screen.reload_settings()
            self.statusBar().showMessage(
                f"Đã cập nhật thông tin cửa hàng: {self.brand_label.text()}",
                6000,
            )
        return accepted

    def prompt_store_info_if_needed(self) -> None:
        """Prompt once on interactive startup until store identity is confirmed."""
        if self._read_only:
            return
        if not self._services.settings.is_store_configured():
            self.open_store_info_dialog(first_run=True)

    def switch_to(self, index: int) -> None:
        """Switch active screen in QStackedWidget and refresh view if appropriate."""
        if index < 0 or index >= self.stack.count():
            return
        self.stack.setCurrentIndex(index)
        self.nav_buttons[index].setChecked(True)
        if index == 1:
            self.inventory_screen.refresh()
        elif index == 2:
            self.history_screen.refresh()
        elif index == 3:
            self.report_screen.refresh()
        elif index == 4:
            self.settings_screen.reload_settings()

    def apply_license_status(self, status: LicenseStatusDTO) -> None:
        """Apply Ed25519 license validation state across banner and all 5 screens."""
        self._read_only = bool(status.read_only)
        if status.read_only:
            self.read_only_banner.setText(
                f"CHẾ ĐỘ CHỈ ĐỌC — Bản quyền không hợp lệ ({status.message}). "
                "Vẫn xem và xuất lại hóa đơn cũ; vào Sao lưu & Cài đặt để nạp license.key."
            )
            self.read_only_banner.setVisible(True)
        else:
            self.read_only_banner.clear()
            self.read_only_banner.setVisible(False)

        self.btn_store_info.setEnabled(not status.read_only)
        for scr in (
            self.pos_screen,
            self.inventory_screen,
            self.history_screen,
            self.report_screen,
            self.settings_screen,
        ):
            scr.set_read_only(status.read_only)
        self.settings_screen.set_license_status(status)

    def _on_invoice_saved(self, invoice_code: str) -> None:
        self.history_screen.refresh()
        self.statusBar().showMessage(f"Đã lưu hóa đơn {invoice_code}", 8000)

    def _on_receipt_saved(self, receipt_code: str) -> None:
        self.report_screen.refresh()
        self.statusBar().showMessage(f"Đã lưu phiếu nhập kho {receipt_code}", 8000)

    def _check_backup_reminder(self) -> None:
        latest = self._services.backup.latest_backup_time(self._services.config.backup_dir)
        if latest is None or (datetime.now() - latest) > timedelta(hours=24):
            self.statusBar().showMessage(
                "Nhắc nhở: hôm nay chưa sao lưu dữ liệu (.efbak).",
                15000,
            )
