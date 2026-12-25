"""Milestone 4 Black-box System E2E, Security (AC-09), POS shortcuts & Packaging tests."""

from __future__ import annotations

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
from docx import Document
from scripts.build_exe import build_pyinstaller_args, verify_no_keygen_import
from scripts.keygen_ed25519 import sign_license

from src.core.errors import AppError, ErrorCode
from src.core.models import ProductDTO
from src.infra.license_ed25519 import compute_machine_id
from src.main import create_app_services
from src.services.license_service import LicenseService
from src.ui.app_context import AppConfig, AppServices
from src.ui.components import CustomerPickerDialog, messages
from src.ui.main_window import MainWindow
from src.ui.resources import project_root


@dataclass
class _E2EKeys:
    priv_raw: bytes
    pub_raw: bytes
    machine_id: str


@pytest.fixture()
def e2e_keys() -> _E2EKeys:
    priv = Ed25519PrivateKey.generate()
    return _E2EKeys(
        priv_raw=priv.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()),
        pub_raw=priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw),
        machine_id=compute_machine_id("E2E-CPU", "E2E-BOARD", "E2E-UUID"),
    )


@pytest.fixture()
def e2e_services(tmp_path: Path, e2e_keys: _E2EKeys) -> AppServices:
    """Provision full SQLite WAL AppServices with valid signed Ed25519 license.key."""
    root = project_root()
    cfg = AppConfig(
        db_provider="sqlite",
        sqlite_path=tmp_path / "e2e_quanlybanhang.db",
        export_dir=tmp_path / "HoaDon",
        backup_dir=tmp_path / "Backups",
        backup_max_keep=30,
        license_path=tmp_path / "license.key",
        default_invoice_format="docx",
        auto_open_exported_file=False,
        docx_template_path=root / "assets" / "templates" / "invoice_template.docx",
        xlsx_template_path=root / "assets" / "templates" / "invoice_template.xlsx",
    )
    base = create_app_services(cfg)
    lic_svc = LicenseService(public_key_bytes=e2e_keys.pub_raw, machine_id=e2e_keys.machine_id)
    lic_bytes = sign_license(
        e2e_keys.priv_raw,
        machine_id=e2e_keys.machine_id,
        store_name="Cửa hàng Vật tư Minh Đức",
        issued_at=date.today().isoformat(),
        expires_at="2030-12-31",
    )
    lic_svc.install_license(lic_bytes, cfg.license_path)
    return replace(base, license=lic_svc)


@pytest.fixture(autouse=True)
def captured_messages(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[Any]]:
    """Capture UI info/warning/error dialogs without blocking headless Qt execution."""
    log: dict[str, list[Any]] = {"info": [], "warning": [], "error": []}
    monkeypatch.setattr(messages, "show_info", lambda _p, t, txt: log["info"].append((t, txt)))
    monkeypatch.setattr(
        messages, "show_warning", lambda _p, t, txt: log["warning"].append((t, txt))
    )
    monkeypatch.setattr(messages, "show_error", lambda _p, err: log["error"].append(err))
    monkeypatch.setattr(messages, "confirm", lambda _p, _t, _txt: True)
    monkeypatch.setattr(messages, "open_file_external", lambda _path: None)
    return log


def test_e2e_full_pos_shortcuts_f1_f2_f4_ctrlz_ctrlh_f8_f9(
    qtbot,
    e2e_services: AppServices,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Black-box E2E: full keyboard workflow F1, F2, F4, Ctrl+Z/Y, Ctrl+H, F8 Excel, F9 Word."""
    lic_status = e2e_services.license.check_license(e2e_services.config.license_path)
    assert lic_status.read_only is False

    win = MainWindow(e2e_services, lic_status)
    qtbot.addWidget(win)
    win.show()
    pos = win.pos_screen

    # [F2] focus & search Cadisun 2x1.5 (11,000 đ/m)
    pos.shortcuts["F2"].activated.emit()
    pos.pos_search.setText("cadisun 2x1.5")
    assert pos.search_popup.isVisible() is True
    assert pos.search_popup.choose_current() is True
    assert pos.cart_table.rowCount() == 1

    # [F4] edit quantity -> 4 (44,000 đ)
    monkeypatch.setattr(messages, "ask_decimal_text", lambda *args, **kwargs: "4")
    pos.shortcuts["F4"].activated.emit()
    assert pos.history.current.items[0].quantity == Decimal("4")
    assert "44.000 đ" in pos.total_label.text()

    # [Ctrl+Z] / [Ctrl+Y]
    pos.shortcuts["Ctrl+Z"].activated.emit()
    assert pos.history.current.items[0].quantity == Decimal("1")
    pos.shortcuts["Ctrl+Y"].activated.emit()
    assert pos.history.current.items[0].quantity == Decimal("4")

    # [Ctrl+H] cost & profit visibility toggle (hidden by default)
    assert pos.cart_table.isColumnHidden(6) is True
    assert pos.cart_table.isColumnHidden(7) is True
    pos.shortcuts["Ctrl+H"].activated.emit()
    assert pos.cart_table.isColumnHidden(6) is False
    assert pos.cart_table.isColumnHidden(7) is False
    pos.shortcuts["Ctrl+H"].activated.emit()
    assert pos.cart_table.isColumnHidden(6) is True

    # [F1] New order clears cart after confirmation
    pos.shortcuts["F1"].activated.emit()
    assert pos.cart_table.rowCount() == 0

    # [F8] Save & Export Excel (.xlsx)
    pos.pos_search.setText("cadisun 2x1.5")
    pos.search_popup.choose_current()
    pos.shortcuts["F8"].activated.emit()

    month_dir = e2e_services.config.export_dir / datetime.now().strftime("%Y-%m")
    xlsx_files = list(month_dir.glob("*.xlsx"))
    assert len(xlsx_files) == 1
    wb = openpyxl.load_workbook(str(xlsx_files[0]), data_only=False)
    try:
        ws = wb.active
        assert ws["A3"].value == "PHIẾU BÁN HÀNG / HÓA ĐƠN BÁN LẺ"
        assert ws["F10"].value == "=ROUND(D10*E10,0)"
        assert ws["F11"].value == "=SUM(F10:F10)"
        assert ws.page_setup.fitToWidth == 1
    finally:
        wb.close()

    # [F9] Save & Export Word (.docx)
    pos.pos_search.setText("cadisun 2x1.5")
    pos.search_popup.choose_current()
    pos.shortcuts["F9"].activated.emit()

    docx_files = list(month_dir.glob("*.docx"))
    assert len(docx_files) == 1
    doc = Document(str(docx_files[0]))
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "PHIẾU BÁN HÀNG / HÓA ĐƠN BÁN LẺ" in full_text
    assert "Hóa đơn điện tử" not in full_text
    assert "Mười một nghìn đồng chẵn" in full_text
    assert len(doc.inline_shapes) >= 1

    # History screen reflects both saved invoices
    assert win.history_screen.invoice_table.rowCount() == 2


def test_e2e_edge_debt_no_customer_reports_error_and_recovers(
    qtbot,
    e2e_services: AppServices,
    captured_messages: dict[str, list[Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Edge case: partial payment without customer raises ERR_DEBT_NO_CUSTOMER, then recovers."""
    lic_status = e2e_services.license.check_license(e2e_services.config.license_path)
    win = MainWindow(e2e_services, lic_status)
    qtbot.addWidget(win)
    win.show()
    pos = win.pos_screen

    pos.pos_search.setText("cadisun 2x1.5")
    pos.search_popup.choose_current()
    pos.paid_input.setText("5000")

    # User cancels customer selection -> ERR_DEBT_NO_CUSTOMER logged & 0 invoices persisted
    monkeypatch.setattr(CustomerPickerDialog, "ask", lambda *args: None)
    pos.shortcuts["F9"].activated.emit()

    assert any(
        isinstance(e, AppError) and e.code == ErrorCode.ERR_DEBT_NO_CUSTOMER
        for e in captured_messages["error"]
    )
    assert len(e2e_services.invoice.search_history(limit=50)) == 0

    # User picks contractor #2 in recovery dialog -> invoice saved as PARTIAL with debt 6,000
    contractor = e2e_services.debt.search_customers("Anh Hùng")[0]
    debt_before = contractor.total_debt
    monkeypatch.setattr(CustomerPickerDialog, "ask", lambda *args: contractor)
    pos.shortcuts["F9"].activated.emit()

    saved = e2e_services.invoice.search_history(limit=50)
    assert len(saved) == 1
    assert saved[0].payment_status == "PARTIAL"
    assert saved[0].customer_id == contractor.customer_id
    updated_cust = e2e_services.debt.get_customer_debt_detail(contractor.customer_id or 0).customer
    assert updated_cust.total_debt == debt_before + Decimal("6000")


def test_e2e_edge_stock_insufficient_decline_then_approve(
    qtbot,
    e2e_services: AppServices,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Edge case: selling over stock triggers confirmation; decline aborts, approve commits."""
    lic_status = e2e_services.license.check_license(e2e_services.config.license_path)
    win = MainWindow(e2e_services, lic_status)
    qtbot.addWidget(win)
    win.show()
    pos = win.pos_screen

    # Product 10 has stock_qty=3.00
    pos.pos_search.setText("VAN-MH-27")
    pos.search_popup.choose_current()
    monkeypatch.setattr(messages, "ask_decimal_text", lambda *args, **kwargs: "5")
    pos.shortcuts["F4"].activated.emit()

    confirm_prompts: list[str] = []

    def decline_confirm(_parent: Any, _title: str, text: str) -> bool:
        confirm_prompts.append(text)
        return False

    monkeypatch.setattr(messages, "confirm", decline_confirm)
    pos.shortcuts["F9"].activated.emit()

    assert len(confirm_prompts) == 1
    assert len(e2e_services.invoice.search_history(limit=50)) == 0
    assert e2e_services.product.get_product(10).stock_qty == Decimal("3.00")  # type: ignore[union-attr]

    # Now approve negative stock override -> commits & stock drops to -2.00
    monkeypatch.setattr(messages, "confirm", lambda *_args: True)
    pos.shortcuts["F9"].activated.emit()
    assert len(e2e_services.invoice.search_history(limit=50)) == 1
    assert e2e_services.product.get_product(10).stock_qty == Decimal("-2.00")  # type: ignore[union-attr]


def test_e2e_ac09_backup_wrong_password_and_full_restore_via_ui(
    qtbot,
    e2e_services: AppServices,
    captured_messages: dict[str, list[Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-09 E2E: Create .efbak via UI, reject wrong password restore, restore & verify DB."""
    lic_status = e2e_services.license.check_license(e2e_services.config.license_path)
    win = MainWindow(e2e_services, lic_status)
    qtbot.addWidget(win)
    win.show()

    # Create 1 invoice via POS
    win.pos_screen.pos_search.setText("cadisun 2x1.5")
    win.pos_screen.search_popup.choose_current()
    win.pos_screen.shortcuts["F9"].activated.emit()
    assert len(e2e_services.invoice.search_history(limit=50)) == 1

    # Create encrypted .efbak via SettingsScreen
    win.switch_to(4)
    monkeypatch.setattr(messages, "ask_password", lambda *_args: "ChuTiem@2026")
    win.settings_screen.btn_backup_now.click()
    efbak_files = list(e2e_services.config.backup_dir.glob("SaoLuu_*.efbak"))
    assert len(efbak_files) == 1

    # Mutate live DB after backup
    e2e_services.product.upsert_product(
        ProductDTO(
            sku="POST-BACKUP-SKU",
            category_id=1,
            name="Sản phẩm sau sao lưu",
            base_unit="cái",
            current_cost=Decimal("1000"),
            selling_price=Decimal("2000"),
            stock_qty=Decimal("10"),
        )
    )
    assert e2e_services.product.get_by_sku("POST-BACKUP-SKU") is not None

    # Wrong password restore -> ERR_BACKUP_AUTH_FAILED and live DB stays untouched
    monkeypatch.setattr(messages, "choose_open_file", lambda *_args: efbak_files[0])
    monkeypatch.setattr(messages, "ask_password", lambda *_args: "SaiMatKhau")
    win.settings_screen.btn_restore.click()

    assert any(
        isinstance(e, AppError) and e.code == ErrorCode.ERR_BACKUP_AUTH_FAILED
        for e in captured_messages["error"]
    )
    assert e2e_services.product.get_by_sku("POST-BACKUP-SKU") is not None

    # Correct password restore -> recovers pre-mutation DB & writes safety_backup
    monkeypatch.setattr(messages, "ask_password", lambda *_args: "ChuTiem@2026")
    win.settings_screen.btn_restore.click()

    assert e2e_services.product.get_by_sku("POST-BACKUP-SKU") is None
    assert len(e2e_services.invoice.search_history(limit=50)) == 1
    safety_dir = e2e_services.config.sqlite_path.parent / "safety_backups"
    assert any(safety_dir.glob("safety_backup_*.db"))


def test_e2e_ac09_tamper_1_byte_license_key_enforces_read_only(
    qtbot,
    e2e_services: AppServices,
) -> None:
    """AC-09 E2E: Flip 1 byte in license.key -> Read-Only mode disables writes, allows reexport."""
    valid_status = e2e_services.license.check_license(e2e_services.config.license_path)
    win1 = MainWindow(e2e_services, valid_status)
    qtbot.addWidget(win1)
    win1.show()

    # Save 1 invoice before tampering
    win1.pos_screen.pos_search.setText("cadisun 2x1.5")
    win1.pos_screen.search_popup.choose_current()
    win1.pos_screen.shortcuts["F9"].activated.emit()

    # Tamper 1 byte inside license.key on disk
    raw = bytearray(e2e_services.config.license_path.read_bytes())
    sig_pos = raw.index(b'"signature"') + 20
    raw[sig_pos] = ord("X") if raw[sig_pos] != ord("X") else ord("Y")
    e2e_services.config.license_path.write_bytes(bytes(raw))

    tampered_status = e2e_services.license.check_license(e2e_services.config.license_path)
    assert tampered_status.is_valid is False
    assert tampered_status.read_only is True
    assert tampered_status.error_code == ErrorCode.ERR_LICENSE_INVALID

    win2 = MainWindow(e2e_services, tampered_status)
    qtbot.addWidget(win2)
    win2.show()

    assert win2.read_only_banner.isVisible() is True
    assert win2.pos_screen.btn_save_xlsx.isEnabled() is False
    assert win2.pos_screen.btn_save_docx.isEnabled() is False
    assert win2.pos_screen.btn_save_both.isEnabled() is False
    assert win2.inventory_screen.purchase_panel.btn_save_receipt.isEnabled() is False
    assert win2.inventory_screen.btn_add_product.isEnabled() is False
    assert win2.inventory_screen.btn_import_excel.isEnabled() is False
    assert win2.report_screen.btn_pay_fifo.isEnabled() is False
    assert win2.report_screen.supplier_payable_panel.btn_record_sup_payment.isEnabled() is False
    assert win2.settings_screen.btn_save_settings.isEnabled() is False

    # Read-Only still permits viewing & re-exporting historical invoices
    win2.switch_to(2)
    assert win2.history_screen.invoice_table.rowCount() == 1
    win2.history_screen.invoice_table.selectRow(0)
    assert win2.history_screen.btn_edit_invoice.isEnabled() is False
    assert win2.history_screen.btn_cancel_invoice.isEnabled() is False
    assert win2.history_screen.btn_reexport_docx.isEnabled() is True

    month_dir = e2e_services.config.export_dir / datetime.now().strftime("%Y-%m")
    for old_doc in month_dir.glob("*.docx"):
        old_doc.unlink()
    win2.history_screen.btn_reexport_docx.click()
    assert len(list(month_dir.glob("*.docx"))) == 1


def test_packaging_script_audits_and_excludes_keygen() -> None:
    """Verify AST audit passes and PyInstaller CLI excludes keygen_ed25519."""
    verify_no_keygen_import(project_root() / "src")
    args = build_pyinstaller_args()
    joined = " ".join(args)
    assert "--exclude-module scripts.keygen_ed25519" in joined
    assert "--exclude-module scripts" in joined
    assert "assets/templates" in joined
    assert "src/ui/styles" in joined
    assert "db/migrations" in joined
    assert "db/seeds" in joined
