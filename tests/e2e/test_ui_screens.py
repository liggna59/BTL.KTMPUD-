"""Milestone 3 UI & E2E tests for PySide6 desktop screens, QSS, shortcuts, and entry."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import openpyxl
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)
from PySide6.QtWidgets import QApplication
from scripts.keygen_ed25519 import sign_license

from src.core.errors import AppError, ErrorCode
from src.core.models import CartItemDTO, CartState, CreateInvoiceRequest
from src.infra.license_ed25519 import compute_machine_id
from src.main import build_app_config, create_app_services
from src.services.license_service import LicenseService
from src.ui.app_context import AppConfig, AppServices
from src.ui.components import (
    DuplicateItemDialog,
    EditModeDialog,
    ExcelImportPreviewDialog,
    InvoiceEditDialog,
    StoreInfoDialog,
    messages,
)
from src.ui.formatting import fmt_vnd, parse_money, parse_qty
from src.ui.main_window import SHORTCUT_BAR_TEXT, MainWindow
from src.ui.resources import load_theme, project_root
from src.ui.screens.history_screen import HistoryScreen
from src.ui.screens.inventory_screen import InventoryScreen
from src.ui.screens.pos_screen import PosScreen
from src.ui.screens.report_tax_screen import ReportTaxScreen
from src.ui.screens.settings_screen import SettingsScreen
from src.ui.state.undo_stack import CartHistory


@dataclass
class _KeyBundle:
    priv_raw: bytes
    pub_raw: bytes
    machine_id: str


@pytest.fixture()
def test_keys() -> _KeyBundle:
    priv = Ed25519PrivateKey.generate()
    return _KeyBundle(
        priv_raw=priv.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()),
        pub_raw=priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw),
        machine_id=compute_machine_id("CPU", "BOARD", "UUID"),
    )


@pytest.fixture()
def app_services(tmp_path: Path, test_keys: _KeyBundle) -> AppServices:
    """Create isolated SQLite AppServices in tmp_path with test Ed25519 LicenseService."""
    root = project_root()
    cfg = AppConfig(
        db_provider="sqlite",
        sqlite_path=tmp_path / "quanlybanhang.db",
        export_dir=tmp_path / "HoaDon",
        backup_dir=tmp_path / "backups",
        backup_max_keep=30,
        license_path=tmp_path / "license.key",
        default_invoice_format="docx",
        auto_open_exported_file=False,
        docx_template_path=root / "assets" / "templates" / "invoice_template.docx",
        xlsx_template_path=root / "assets" / "templates" / "invoice_template.xlsx",
    )
    base_services = create_app_services(cfg)
    lic_svc = LicenseService(
        public_key_bytes=test_keys.pub_raw,
        machine_id=test_keys.machine_id,
    )
    return replace(base_services, license=lic_svc)


@pytest.fixture()
def signed_license_bytes(test_keys: _KeyBundle) -> bytes:
    return sign_license(
        test_keys.priv_raw,
        machine_id=test_keys.machine_id,
        store_name="Cửa hàng Minh Đức",
        issued_at=date.today().isoformat(),
        expires_at="2030-12-31",
    )


@pytest.fixture(autouse=True)
def captured_messages(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[Any]]:
    """Prevent any blocking modal QMessageBox / external shell calls during UI tests."""
    log: dict[str, list[Any]] = {"info": [], "warning": [], "error": []}

    def rec_info(parent: Any, title: str, text: str) -> None:
        log["info"].append((title, text))

    def rec_warning(parent: Any, title: str, text: str) -> None:
        log["warning"].append((title, text))

    def rec_error(parent: Any, err: Any) -> None:
        log["error"].append(err)

    monkeypatch.setattr(messages, "show_info", rec_info)
    monkeypatch.setattr(messages, "show_warning", rec_warning)
    monkeypatch.setattr(messages, "show_error", rec_error)
    monkeypatch.setattr(messages, "confirm", lambda parent, title, text: True)
    monkeypatch.setattr(messages, "open_file_external", lambda path: None)
    return log


def test_qss_font_sizes_and_total_label_style() -> None:
    """Test 1: Every font-size in theme.qss >= 14px; #totalLabel >= 22px & #8b0000."""
    qss_path = project_root() / "src" / "ui" / "styles" / "theme.qss"
    qss = qss_path.read_text(encoding="utf-8")
    sizes = [int(m) for m in re.findall(r"font-size:\s*(\d+)px", qss)]
    assert sizes, "No font-size rules found in theme.qss"
    assert all(px >= 14 for px in sizes), f"Found font-size < 14px: {sizes}"

    match = re.search(r"QLabel#totalLabel\s*\{([^}]+)\}", qss)
    assert match is not None
    block = match.group(1)
    size_match = re.search(r"font-size:\s*(\d+)px", block)
    assert size_match is not None and int(size_match.group(1)) >= 22
    assert "#8b0000" in block.lower()


def test_cart_history_50_steps_and_formatting_helpers() -> None:
    """Test 2: CartHistory bounded 50 steps and pure formatting/parsing helpers."""
    history = CartHistory()
    for i in range(1, 61):
        history.apply(CartState(note=f"step-{i}"))
    assert history.undo_count == 50
    assert history.current.note == "step-60"

    undone = history.undo()
    assert undone.note == "step-59"
    redone = history.redo()
    assert redone.note == "step-60"

    assert fmt_vnd(Decimal("1250000")) == "1.250.000 đ"
    assert parse_money("1.250.000 đ") == Decimal("1250000")
    assert parse_qty("0,5") == Decimal("0.5")
    with pytest.raises(AppError) as exc:
        parse_qty("abc")
    assert exc.value.code == ErrorCode.ERR_INVALID_INPUT


def test_main_window_navigation_shortcut_bar_and_license_read_only(
    qtbot,
    app_services: AppServices,
    signed_license_bytes: bytes,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test 3: Valid vs invalid license Read-Only banner, nav buttons, shortcutBar, hot install."""
    # Invalid / missing license -> Read-Only
    invalid_status = app_services.license.check_license(app_services.config.license_path)
    assert invalid_status.read_only is True

    win = MainWindow(app_services, invalid_status)
    qtbot.addWidget(win)
    win.show()

    assert [btn.text() for btn in win.nav_buttons] == [
        "Bán hàng",
        "Kho hàng",
        "Hóa đơn cũ",
        "Thống kê && Thuế",
        "Sao lưu && Cài đặt",
    ]
    assert win.shortcut_bar.text() == SHORTCUT_BAR_TEXT
    assert win.read_only_banner.isVisible() is True
    assert win.pos_screen.btn_save_docx.isEnabled() is False
    assert win.inventory_screen.purchase_panel.btn_save_receipt.isEnabled() is False
    assert win.report_screen.supplier_payable_panel.btn_record_sup_payment.isEnabled() is False

    win.switch_to(2)
    assert win.stack.currentWidget() is win.history_screen

    # Install signed license via SettingsScreen -> banner hides & buttons enable
    key_src = app_services.config.backup_dir.parent / "incoming.key"
    key_src.write_bytes(signed_license_bytes)
    monkeypatch.setattr(messages, "choose_open_file", lambda *args: key_src)
    win.switch_to(4)
    win.settings_screen.btn_install_license.click()

    assert win.read_only_banner.isVisible() is False
    assert win.pos_screen.btn_save_docx.isEnabled() is True

    # Construct MainWindow directly with valid license
    valid_status = app_services.license.check_license(app_services.config.license_path)
    win_valid = MainWindow(app_services, valid_status)
    qtbot.addWidget(win_valid)
    win_valid.show()
    assert win_valid.read_only_banner.isVisible() is False


def test_pos_screen_search_duplicate_undo_cost_toggle_and_save(
    qtbot,
    app_services: AppServices,
    captured_messages: dict[str, list[Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test 4: [F2] search, DuplicateItemDialog, Ctrl+Z/Y, Ctrl+H, F8 empty, F9 checkout."""
    pos = PosScreen(app_services)
    qtbot.addWidget(pos)
    pos.show()

    # Empty cart F8 -> ERR_CART_EMPTY
    pos.shortcuts["F8"].activated.emit()
    assert any(
        isinstance(e, AppError) and e.code == ErrorCode.ERR_CART_EMPTY
        for e in captured_messages["error"]
    )

    # [F2] Accent-free reversed token search '27 pvc'
    pos.pos_search.setText("27 pvc")
    assert pos.search_popup.isVisible() is True
    assert 1 <= pos.search_popup.count() <= 15
    popup_texts = [pos.search_popup.item(i).text() for i in range(pos.search_popup.count())]
    assert any("Ống nhựa PVC Bình Minh phi 27" in t for t in popup_texts)

    # Pick first suggestion -> 1 cart row
    assert pos.search_popup.choose_current() is True
    assert pos.cart_table.rowCount() == 1
    assert pos.history.current.items[0].quantity == Decimal("1")

    # Add same product again with DuplicateItemDialog.ask -> True (merge qty -> 2)
    monkeypatch.setattr(DuplicateItemDialog, "ask", lambda *args: True)
    pos.pos_search.setText("27 pvc")
    pos.search_popup.choose_current()
    assert pos.history.current.items[0].quantity == Decimal("2")

    # Add same product again with DuplicateItemDialog.ask -> False (skip -> stays 2)
    monkeypatch.setattr(DuplicateItemDialog, "ask", lambda *args: False)
    pos.pos_search.setText("27 pvc")
    pos.search_popup.choose_current()
    assert pos.history.current.items[0].quantity == Decimal("2")

    # Ctrl+Z / Ctrl+Y undo & redo
    pos.shortcuts["Ctrl+Z"].activated.emit()
    assert pos.history.current.items[0].quantity == Decimal("1")
    pos.shortcuts["Ctrl+Y"].activated.emit()
    assert pos.history.current.items[0].quantity == Decimal("2")

    # Cost/profit columns hidden by default, toggled via Ctrl+H
    assert pos.cart_table.isColumnHidden(6) is True
    assert pos.cart_table.isColumnHidden(7) is True
    pos.shortcuts["Ctrl+H"].activated.emit()
    assert pos.cart_table.isColumnHidden(6) is False
    assert pos.cart_table.isColumnHidden(7) is False
    pos.shortcuts["Ctrl+H"].activated.emit()
    assert pos.cart_table.isColumnHidden(6) is True

    # [F9] Save & export Word (.docx)
    pos.shortcuts["F9"].activated.emit()
    invoices = app_services.invoice.search_history(limit=50)
    assert len(invoices) == 1
    month_dir = app_services.config.export_dir / datetime.now().strftime("%Y-%m")
    assert any(p.suffix == ".docx" for p in month_dir.iterdir())
    assert pos.cart_table.rowCount() == 0


def test_pos_screen_double_submit_guard(
    qtbot,
    app_services: AppServices,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test 5: Save buttons are disabled during create_invoice to block double-submit."""
    pos = PosScreen(app_services)
    qtbot.addWidget(pos)
    pos.show()

    pos.pos_search.setText("27 pvc")
    pos.search_popup.choose_current()

    orig_create = app_services.invoice.create_invoice
    calls = {"count": 0}

    def guarded_create(req: CreateInvoiceRequest, **kwargs: Any):
        calls["count"] += 1
        assert pos.btn_save_xlsx.isEnabled() is False
        assert pos.btn_save_docx.isEnabled() is False
        if calls["count"] == 1:
            pos.shortcuts["F8"].activated.emit()
        return orig_create(req, **kwargs)

    monkeypatch.setattr(app_services.invoice, "create_invoice", guarded_create)
    pos.shortcuts["F8"].activated.emit()

    assert calls["count"] == 1
    assert len(app_services.invoice.search_history(limit=50)) == 1
    assert pos.btn_save_xlsx.isEnabled() is True


def test_pos_screen_f4_qty_edit_and_negative_stock_confirm(
    qtbot,
    app_services: AppServices,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test 6: Edit qty via [F4] on product 10 (stock=3) -> 5 and confirm negative stock."""
    pos = PosScreen(app_services)
    qtbot.addWidget(pos)
    pos.show()

    pos.pos_search.setText("VAN-MH-27")
    pos.search_popup.choose_current()
    pos.cart_table.selectRow(0)

    monkeypatch.setattr(messages, "ask_decimal_text", lambda *args, **kwargs: "5")
    pos.shortcuts["F4"].activated.emit()
    assert pos.history.current.items[0].quantity == Decimal("5")

    monkeypatch.setattr(messages, "confirm", lambda *args: True)
    pos.shortcuts["F9"].activated.emit()

    assert len(app_services.invoice.search_history(limit=50)) == 1
    prod10 = app_services.product.get_product(10)
    assert prod10 is not None and prod10.stock_qty == Decimal("-2.00")


def test_inventory_screen_excel_7col_import(
    qtbot,
    app_services: AppServices,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test 7: Import 7-column Excel via InventoryScreen & ExcelImportPreviewDialog."""
    inv_screen = InventoryScreen(app_services)
    qtbot.addWidget(inv_screen)
    inv_screen.show()

    xlsx_path = tmp_path / "import_ui.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(
        [
            "sku",
            "product_name",
            "category_name",
            "unit_name",
            "conversion_rate",
            "import_qty",
            "import_unit_cost",
        ]
    )
    ws.append(["UI-LED-99W", "Đèn LED 99W UI Test", "Thiết bị chiếu sáng", "cái", 1, 12, 95000])
    wb.save(xlsx_path)
    wb.close()

    monkeypatch.setattr(messages, "choose_open_file", lambda *args: xlsx_path)
    monkeypatch.setattr(ExcelImportPreviewDialog, "ask", lambda *args: True)

    inv_screen.btn_import_excel.click()
    created = app_services.product.get_by_sku("UI-LED-99W")
    assert created is not None
    assert created.stock_qty == Decimal("12.00")


def test_history_screen_revision_r1_reexport_and_cancel(
    qtbot,
    app_services: AppServices,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test 8: F5 revision -R1, disabled edit on REPLACED, re-export Word, and Cancel."""
    res = app_services.invoice.create_invoice(
        CreateInvoiceRequest(
            customer_id=2,
            paid_amount=Decimal("58000"),
            export_format="none",
            items=(
                CartItemDTO(
                    product_id=7,
                    sku="LED-RD-20W",
                    product_name="Bóng đèn LED Bulb Rạng Đông 20W",
                    unit_name="cái",
                    conversion_rate=Decimal("1"),
                    quantity=Decimal("1"),
                    unit_price=Decimal("58000"),
                ),
            ),
        )
    )

    hist = HistoryScreen(app_services)
    qtbot.addWidget(hist)
    hist.show()
    hist.refresh()
    assert hist.invoice_table.rowCount() == 1
    hist.invoice_table.selectRow(0)
    assert hist.btn_edit_invoice.isEnabled() is True
    assert hist.btn_cancel_invoice.isEnabled() is True

    rev_req = CreateInvoiceRequest(
        customer_id=2,
        paid_amount=Decimal("116000"),
        export_format="docx",
        items=(
            CartItemDTO(
                product_id=7,
                sku="LED-RD-20W",
                product_name="Bóng đèn LED Bulb Rạng Đông 20W",
                unit_name="cái",
                conversion_rate=Decimal("1"),
                quantity=Decimal("2"),
                unit_price=Decimal("58000"),
            ),
        ),
    )
    monkeypatch.setattr(EditModeDialog, "ask", lambda *args: "revision")
    monkeypatch.setattr(InvoiceEditDialog, "ask", lambda *args: rev_req)
    monkeypatch.setattr(messages, "ask_text", lambda *args: "Khách tăng lên 2 bóng")

    hist.btn_edit_invoice.click()

    rev_inv = app_services.invoice.search_history(code_or_customer=f"{res.invoice.invoice_code}-R1")
    assert len(rev_inv) == 1 and rev_inv[0].record_status == "ACTIVE"

    # Selecting old REPLACED row disables edit/cancel
    replaced_row = next(
        idx
        for idx in range(hist.invoice_table.rowCount())
        if hist.invoice_table.item(idx, 0).text() == res.invoice.invoice_code
    )
    hist.invoice_table.selectRow(replaced_row)
    assert hist.btn_edit_invoice.isEnabled() is False
    assert hist.btn_cancel_invoice.isEnabled() is False

    # Select -R1 row, re-export Word, then cancel it
    active_row = next(
        idx
        for idx in range(hist.invoice_table.rowCount())
        if hist.invoice_table.item(idx, 0).text() == f"{res.invoice.invoice_code}-R1"
    )
    hist.invoice_table.selectRow(active_row)
    hist.btn_reexport_docx.click()
    month_dir = app_services.config.export_dir / datetime.now().strftime("%Y-%m")
    assert any("_R1." in p.name and p.suffix == ".docx" for p in month_dir.iterdir())

    monkeypatch.setattr(messages, "ask_text", lambda *args: "Khách trả lại hàng")
    monkeypatch.setattr(messages, "confirm", lambda *args: True)
    hist.btn_cancel_invoice.click()
    cancelled = app_services.invoice.get_invoice(rev_inv[0].invoice_id or 0)
    assert cancelled is not None and cancelled.record_status == "CANCELLED"


def test_report_tax_screen_profit_visibility_and_fifo_debt(
    qtbot,
    app_services: AppServices,
    captured_messages: dict[str, list[Any]],
) -> None:
    """Test 9: ReportTaxScreen revenue, hidden COGS by default, ERR_DEBT_OVERPAY, valid FIFO."""
    app_services.invoice.create_invoice(
        CreateInvoiceRequest(
            customer_id=2,
            paid_amount=Decimal("0"),
            export_format="none",
            items=(
                CartItemDTO(
                    product_id=1,
                    sku="DAY-CAD-2X15",
                    product_name="Dây điện Cadisun 2x1.5 (Đỏ)",
                    unit_name="mét",
                    conversion_rate=Decimal("1"),
                    quantity=Decimal("10"),
                    unit_price=Decimal("11000"),
                ),
            ),
        )
    )

    rpt = ReportTaxScreen(app_services)
    qtbot.addWidget(rpt)
    rpt.show()
    rpt.refresh()

    assert "110.000 đ" in rpt.lbl_revenue.text()
    assert rpt.lbl_cogs.isVisible() is False

    # Select customer 2 in debtCustomerTable
    row_c2 = next(
        i
        for i in range(rpt.debt_customer_table.rowCount())
        if "Anh Hùng" in rpt.debt_customer_table.item(i, 0).text()
    )
    rpt.debt_customer_table.selectRow(row_c2)

    # Overpay -> ERR_DEBT_OVERPAY
    rpt.debt_pay_input.setText("400000")
    rpt.btn_pay_fifo.click()
    assert any(
        isinstance(e, AppError) and e.code == ErrorCode.ERR_DEBT_OVERPAY
        for e in captured_messages["error"]
    )

    # Valid payment -> debt reduced from 110,000 to 60,000
    rpt.debt_pay_input.setText("50000")
    rpt.btn_pay_fifo.click()
    detail = app_services.debt.get_customer_debt_detail(2)
    assert detail.customer.total_debt == Decimal("60000.00")


def test_settings_screen_save_store_and_create_efbak_backup(
    qtbot,
    app_services: AppServices,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test 10: Save store settings and create AES-256-GCM .efbak backup via SettingsScreen."""
    settings_ui = SettingsScreen(app_services)
    qtbot.addWidget(settings_ui)
    settings_ui.show()

    settings_ui.store_name_input.setText("ĐIỆN NƯỚC HOÀNG LONG")
    settings_ui.btn_save_settings.click()
    assert app_services.settings.get_store_settings().store_name == "ĐIỆN NƯỚC HOÀNG LONG"

    monkeypatch.setattr(messages, "ask_password", lambda *args: "MatKhauBackup@123")
    settings_ui.btn_backup_now.click()
    backups = list(app_services.config.backup_dir.glob("SaoLuu_*.efbak"))
    assert len(backups) == 1


def test_entry_wiring_build_app_config_and_main_window(
    qtbot,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test 11: build_app_config env wiring, create_app_services, load_theme, and MainWindow."""
    db_file = tmp_path / "entry.db"
    export_dir = tmp_path / "entry_hoadon"
    bak_dir = tmp_path / "entry_bak"
    lic_file = tmp_path / "entry_license.key"

    monkeypatch.setenv("DB_PROVIDER", "sqlite")
    monkeypatch.setenv("SQLITE_PATH", str(db_file))
    monkeypatch.setenv("INVOICE_EXPORT_DIR", str(export_dir))
    monkeypatch.setenv("BACKUP_LOCAL_DIR", str(bak_dir))
    monkeypatch.setenv("LICENSE_PATH", str(lic_file))
    monkeypatch.setenv("AUTO_OPEN_EXPORTED_FILE", "false")

    cfg = build_app_config()
    assert cfg.sqlite_path == db_file
    assert cfg.export_dir == export_dir
    assert cfg.backup_dir == bak_dir
    assert cfg.license_path == lic_file
    assert cfg.auto_open_exported_file is False

    app = QApplication.instance()
    assert isinstance(app, QApplication)
    load_theme(app)

    services = create_app_services(cfg)
    lic_status = services.license.check_license(cfg.license_path)
    win = MainWindow(services, lic_status)
    qtbot.addWidget(win)
    win.show()
    assert "electroflow" not in win.windowTitle().lower()
    assert "electroflow" not in win.brand_label.text().lower()
    assert win.windowTitle() == "Cửa hàng Tuyên Ninh"
    assert win.brand_label.text() == "Cửa hàng Tuyên Ninh"
    assert services.settings.is_store_configured() is False


def test_store_info_dialog_validation_persistence_and_live_branding(
    qtbot,
    app_services: AppServices,
    captured_messages: dict[str, list[Any]],
) -> None:
    """Test 12: StoreInfoDialog validates 3 fields, preserves bank info, updates MainWindow."""
    lic_status = app_services.license.check_license(app_services.config.license_path)
    win = MainWindow(app_services, lic_status)
    qtbot.addWidget(win)
    win.show()

    # Initial seeded store info matches Tuyên Ninh invoice header
    initial = app_services.settings.get_store_settings()
    assert initial.store_name == "Cửa hàng Tuyên Ninh"
    assert initial.store_address == "943 Nguyễn Tất Thành, Quỳnh Mai, Nghệ An"
    assert initial.store_phone == "0986 082 318 - 0977 408 678"
    assert initial.bank_bin == "970418"
    assert initial.bank_account_no == "5150460396"
    assert initial.bank_account_name == "NGUYEN THI NINH"
    assert win.windowTitle() == "Cửa hàng Tuyên Ninh"
    assert win.brand_label.text() == "Cửa hàng Tuyên Ninh"

    # Empty required field rejected with inline error and warning
    dlg = StoreInfoDialog(app_services.settings, parent=win, first_run=True)
    qtbot.addWidget(dlg)
    dlg.show()
    dlg.store_name_input.setText("   ")
    dlg.store_address_input.setText("")
    dlg.store_phone_input.setText("")
    dlg.btn_save.click()
    assert dlg.saved_settings is None
    assert dlg.lbl_error.isVisible() is True
    assert dlg.store_name_input.property("invalid") == "true"
    assert captured_messages["warning"]

    # Valid update persists 3 fields, marks configured, preserves BIDV bank info
    dlg.store_name_input.setText("Vật tư Điện nước An Phát")
    dlg.store_address_input.setText("12 Lê Lợi, Quỳnh Mai, Nghệ An")
    dlg.store_phone_input.setText("0911 222 333")
    dlg.btn_save.click()
    assert dlg.saved_settings is not None
    assert app_services.settings.is_store_configured() is True
    updated = app_services.settings.get_store_settings()
    assert updated.store_name == "Vật tư Điện nước An Phát"
    assert updated.store_address == "12 Lê Lợi, Quỳnh Mai, Nghệ An"
    assert updated.store_phone == "0911 222 333"
    assert updated.bank_bin == "970418"
    assert updated.bank_account_no == "5150460396"

    win.refresh_store_branding()
    assert win.windowTitle() == "Vật tư Điện nước An Phát"
    assert win.brand_label.text() == "Vật tư Điện nước An Phát"
    assert "electroflow" not in win.windowTitle().lower()

    # SettingsScreen save also updates MainWindow title and sidebar live
    win.switch_to(4)
    win.settings_screen.store_name_input.setText("Cửa hàng Tuyên Ninh")
    win.settings_screen.store_addr_input.setText("943 Nguyễn Tất Thành, Quỳnh Mai, Nghệ An")
    win.settings_screen.store_phone_input.setText("0986 082 318 - 0977 408 678")
    win.settings_screen._read_only = False
    win.settings_screen.btn_save_settings.setEnabled(True)
    win.settings_screen.btn_save_settings.click()
    assert win.windowTitle() == "Cửa hàng Tuyên Ninh"
    assert win.brand_label.text() == "Cửa hàng Tuyên Ninh"


def test_inventory_hides_sku_and_pos_save_only_no_export(
    qtbot,
    app_services: AppServices,
) -> None:
    """Verify SKU column/field removed from UI and Ctrl+S saves invoice without Word/Excel."""
    from src.ui.components.product_dialog import ProductEditDialog

    inv = InventoryScreen(app_services)
    qtbot.addWidget(inv)
    headers = [inv.product_table.horizontalHeaderItem(i).text() for i in range(8)]
    assert inv.product_table.columnCount() == 8
    assert "SKU" not in headers
    assert headers[0] == "Tên hàng"
    assert headers[7] == "Giá vốn"
    assert inv.product_table.isColumnHidden(7)
    inv.chk_show_cost.setChecked(True)
    assert not inv.product_table.isColumnHidden(7)

    # ProductEditDialog auto-generates SKU internally when blank
    cats = app_services.product.list_categories()
    dlg = ProductEditDialog(cats, product=None)
    qtbot.addWidget(dlg)
    dlg.name_input.setText("Cút nối PVC phi 34")
    dlg.price_input.setText("12000")
    dlg._on_save()
    assert dlg._result is not None
    assert dlg._result.sku.startswith("VT-")

    # PosScreen Ctrl+S save-only writes DB invoice with zero exported files
    pos = PosScreen(app_services)
    qtbot.addWidget(pos)
    pos.pos_search.setText("27 pvc")
    pos.search_popup.choose_current()
    assert len(pos.history.current.items) == 1

    saved_codes: list[str] = []
    pos.invoice_saved.connect(saved_codes.append)
    pos.shortcuts["Ctrl+S"].activated.emit()

    assert len(saved_codes) == 1
    assert len(pos.history.current.items) == 0
    assert list(app_services.config.export_dir.rglob("*.docx")) == []
    assert list(app_services.config.export_dir.rglob("*.xlsx")) == []


def test_export_auto_opens_word_excel_without_blocking_modal(
    qtbot,
    app_services: AppServices,
    captured_messages: dict[str, list[Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When auto_open_exported_file=True, Word/Excel open immediately with no info modal."""
    from dataclasses import replace

    auto_services = replace(
        app_services,
        config=replace(app_services.config, auto_open_exported_file=True),
    )
    opened: list[Path] = []
    monkeypatch.setattr(messages, "open_file_external", lambda p: opened.append(p) or True)

    pos = PosScreen(auto_services)
    qtbot.addWidget(pos)
    pos.pos_search.setText("27 pvc")
    pos.search_popup.choose_current()
    captured_messages["info"].clear()

    pos.shortcuts["F8"].activated.emit()
    assert len(opened) == 1 and opened[0].suffix == ".xlsx"
    assert captured_messages["info"] == []

    # History re-export Word opens immediately without blocking modal
    hist = HistoryScreen(auto_services)
    qtbot.addWidget(hist)
    hist.refresh()
    hist.invoice_table.selectRow(0)
    captured_messages["info"].clear()
    hist.btn_reexport_docx.click()
    assert len(opened) == 2 and opened[1].suffix == ".docx"
    assert captured_messages["info"] == []

    # Debt statement Excel opens immediately without blocking modal
    rpt = ReportTaxScreen(auto_services)
    qtbot.addWidget(rpt)
    rpt.load_debt_customers()
    captured_messages["info"].clear()
    rpt.btn_debt_xlsx.click()
    assert len(opened) == 3 and opened[2].suffix == ".xlsx"
    assert captured_messages["info"] == []


def test_purchase_screen_receipt_and_supplier_fifo(
    qtbot,
    app_services: AppServices,
    captured_messages: dict[str, list[Any]],
) -> None:
    """UI E2E: Create receipt in InventoryScreen and pay supplier FIFO in ReportTaxScreen."""
    inv = InventoryScreen(app_services)
    qtbot.addWidget(inv)
    inv.show()
    inv.tabs.setCurrentIndex(1)
    p_panel = inv.purchase_panel

    assert p_panel.supplier_combo.count() >= 3
    p_panel.prod_filter_edit.setText("cadisun 2x1.5")
    assert p_panel.product_combo.count() >= 1
    before_prod = app_services.product.get_by_sku("DAY-CAD-2X15")
    assert before_prod is not None

    # Add 10m @ 9,000 = 90,000 đ; pay 40,000 -> owe 50,000 đ
    p_panel.qty_edit.setText("10")
    p_panel.cost_edit.setText("9000")
    p_panel.btn_add_line.click()
    assert p_panel.cart_table.rowCount() == 1

    p_panel.paid_edit.setText("40000")
    p_panel.receipt_note_edit.setText("Nhập test UI trong Kho")
    p_panel.btn_save_receipt.click()
    assert p_panel.cart_table.rowCount() == 0
    assert p_panel.recent_receipts_table.rowCount() >= 1

    after_prod = app_services.product.get_by_sku("DAY-CAD-2X15")
    assert after_prod is not None
    assert after_prod.stock_qty == before_prod.stock_qty + Decimal("10")

    # Open ReportTaxScreen -> Supplier Payable FIFO tab, select supplier with debt, and pay 50,000 đ
    rpt = ReportTaxScreen(app_services)
    qtbot.addWidget(rpt)
    rpt.show()
    rpt.debt_tabs.setCurrentIndex(1)
    sup_panel = rpt.supplier_payable_panel
    sup_panel.chk_only_payable.setChecked(True)
    assert sup_panel.supplier_table.rowCount() == 1
    sup_panel.supplier_table.selectRow(0)
    assert sup_panel.receipt_history_table.rowCount() == 1

    sup_panel.sup_pay_amount.setText("50000")
    sup_panel.sup_pay_note.setText("Trả đủ test UI trong Thống kê")
    sup_panel.btn_record_sup_payment.click()

    assert sup_panel.supplier_table.rowCount() == 0
    assert captured_messages["error"] == []


def test_inventory_warehouse_adjust_stock_card_and_excel_export(
    qtbot,
    app_services: AppServices,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """UI E2E: Verify warehouse stock count (ADJUST), stock card, and Excel report export."""
    from src.ui.components.product_dialog import StockAdjustDialog, StockCardDialog

    inv = InventoryScreen(app_services)
    qtbot.addWidget(inv)
    inv.show()
    inv.product_table.selectRow(0)
    prod = inv._products[0]
    assert prod.product_id is not None

    monkeypatch.setattr(
        StockAdjustDialog,
        "ask",
        staticmethod(lambda _p, _pr: (prod.stock_qty - Decimal("3"), "Kiểm kê UI")),
    )
    inv.btn_adjust_stock.click()

    reloaded = app_services.product.get_product(prod.product_id)
    assert reloaded is not None
    assert reloaded.stock_qty == prod.stock_qty - Decimal("3")

    shown_cards: list[int] = []
    monkeypatch.setattr(
        StockCardDialog,
        "show_for",
        staticmethod(lambda _p, _pr, mvs: shown_cards.append(len(mvs))),
    )
    inv.product_table.selectRow(0)
    inv.btn_stock_card.click()
    assert shown_cards and shown_cards[0] >= 1

    out_xlsx = tmp_path / "bao_cao_kho_ui.xlsx"
    monkeypatch.setattr(messages, "choose_save_file", lambda *_a: out_xlsx)
    inv.btn_export_inventory.click()
    assert out_xlsx.exists() and out_xlsx.stat().st_size > 1000
