"""Milestone 2 integration tests: F1-F5 services, Office/XML/VietQR exports, and security."""

from __future__ import annotations

import time
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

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
from lxml import etree
from scripts.keygen_ed25519 import sign_license

from src.core.errors import AppError, ErrorCode
from src.core.models import CartItemDTO, CreateInvoiceRequest, ProductDTO
from src.infra.crypto_aes import EFBAK_MAGIC, decrypt_efbak_bytes, encrypt_efbak_bytes
from src.infra.invoice_exporter import InvoiceExporter
from src.infra.license_ed25519 import (
    EMBEDDED_PUBLIC_KEY_BYTES,
    PORTABLE_EVAL_EDITION,
    PORTABLE_EVAL_MACHINE_ID,
    compute_machine_id,
)
from src.infra.logger import redact_sensitive, setup_logger
from src.infra.template_builder import (
    ensure_debt_statement_docx_template,
    ensure_invoice_docx_template,
    ensure_invoice_xlsx_template,
)
from src.infra.vietqr import build_vietqr_payload, crc16_ccitt_false, generate_vietqr_png
from src.repositories.sqlite_repo import SqliteUnitOfWork, init_sqlite_db
from src.services.backup_service import BackupService
from src.services.debt_service import DebtService
from src.services.invoice_service import InvoiceService
from src.services.license_service import LicenseService
from src.services.product_service import ProductService
from src.services.report_tax_service import ReportTaxService


@pytest.fixture()
def seeded_db(tmp_path: Path) -> Path:
    """Create a fresh SQLite WAL DB with 3NF schema + electrical/plumbing seed."""
    db_path = tmp_path / "quanlybanhang_m2.db"
    init_sqlite_db(db_path, apply_seed=True)
    return db_path


@pytest.fixture()
def exporter(tmp_path: Path) -> InvoiceExporter:
    """Create InvoiceExporter backed by fresh templates inside tmp_path."""
    tpl_dir = tmp_path / "templates"
    docx_tpl = ensure_invoice_docx_template(tpl_dir / "invoice_template.docx", overwrite=True)
    xlsx_tpl = ensure_invoice_xlsx_template(tpl_dir / "invoice_template.xlsx", overwrite=True)
    return InvoiceExporter(
        export_dir=tmp_path / "HoaDon",
        docx_template_path=docx_tpl,
        xlsx_template_path=xlsx_tpl,
    )


def test_f4_unit_conversion_weighted_avg_and_excel_7col_import(
    seeded_db: Path,
    tmp_path: Path,
) -> None:
    """AC-F4: Unit conversion, weighted average cost (stock>0 & stock<=0), and 7-col import."""

    def uow_factory() -> SqliteUnitOfWork:
        return SqliteUnitOfWork(seeded_db)

    svc = ProductService(uow_factory)

    # Product 1: stock=350m, cost=8500/m; import 1.5 Cuon (=150m) at 900,000/Cuon (=9,000/m)
    res1 = svc.import_stock(
        product_id=1,
        quantity=Decimal("1.5"),
        import_unit_cost=Decimal("900000"),
        unit_name="Cuộn",
        ref_code="IMP-001",
    )
    assert res1.added_base_qty == Decimal("150.00")
    assert res1.base_unit_cost == Decimal("9000.00")
    # (350*8500 + 150*9000) / 500 = 4,325,000 / 500 = 8650.00
    assert res1.new_average_cost == Decimal("8650.00")
    assert res1.product.stock_qty == Decimal("500.00")

    # Product with stock <= 0 takes exact incoming base cost
    zero_prod = svc.upsert_product(
        ProductDTO(
            sku="ZERO-TEST-01",
            category_id=1,
            name="Cáp âm kho test",
            base_unit="mét",
            current_cost=Decimal("5000"),
            selling_price=Decimal("7000"),
            stock_qty=Decimal("-10"),
        )
    )
    assert zero_prod.product_id is not None
    res2 = svc.import_stock(
        product_id=zero_prod.product_id,
        quantity=Decimal("20"),
        import_unit_cost=Decimal("6200"),
        ref_code="IMP-002",
    )
    assert res2.new_average_cost == Decimal("6200.00")
    assert res2.product.stock_qty == Decimal("10.00")

    # Build 7-column Excel import file with 2 valid rows + 1 invalid row
    import_xlsx = tmp_path / "import_7col.xlsx"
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
    ws.append(
        ["DAY-CAD-2X15", "Dây điện Cadisun 2x1.5 (Đỏ)", "Dây cáp điện", "Cuộn", 100, 1, 950000]
    )
    ws.append(["NEW-LED-30W", "Đèn Pha LED 30W", "Thiết bị chiếu sáng", "cái", 1, 15, 140000])
    ws.append(["BAD-ROW", "", "Dây cáp điện", "cái", 1, -5, 10000])
    wb.save(import_xlsx)

    preview = svc.preview_excel_import_7col(import_xlsx)
    assert len(preview.valid_rows) == 2
    assert len(preview.errors) == 1
    assert preview.errors[0].row_number == 4

    summary = svc.commit_excel_import_7col(list(preview.valid_rows), ref_code="IMP-XLSX-01")
    assert summary.total_rows_imported == 2
    assert summary.created_products == 1
    assert summary.updated_products == 1

    new_prod = svc.get_by_sku("NEW-LED-30W")
    assert new_prod is not None
    assert new_prod.stock_qty == Decimal("15.00")
    assert new_prod.current_cost == Decimal("140000.00")

    # Regression: Excel 7-col import at wholesale cost MUST preserve existing unit selling price
    existing_cad = svc.get_by_sku("DAY-CAD-2X15")
    assert existing_cad is not None
    cuon_unit = next(u for u in existing_cad.units if u.unit_name == "Cuộn")
    assert cuon_unit.unit_price == Decimal("1050000.00")


def test_f1_create_invoice_acid_snapshot_debt_and_rollback(
    seeded_db: Path,
    exporter: InvoiceExporter,
) -> None:
    """AC-05: F1 ACID checkout, cost snapshot immutability, validations, and ROLLBACK."""

    def uow_factory() -> SqliteUnitOfWork:
        return SqliteUnitOfWork(seeded_db)

    inv_svc = InvoiceService(uow_factory, exporter=exporter)
    prod_svc = ProductService(uow_factory)

    # Search < 50ms
    hits = inv_svc.search_products("cadisun 2x1.5")
    assert any(p.sku == "DAY-CAD-2X15" for p in hits)

    # Error: debt without customer -> ERR_DEBT_NO_CUSTOMER
    with pytest.raises(AppError) as exc_debt:
        inv_svc.create_invoice(
            CreateInvoiceRequest(
                customer_id=None,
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
    assert exc_debt.value.code == ErrorCode.ERR_DEBT_NO_CUSTOMER

    # Error: stock insufficient when allow_negative_stock=False (Product 10 stock=3)
    with pytest.raises(AppError) as exc_stock:
        inv_svc.create_invoice(
            CreateInvoiceRequest(
                customer_id=2,
                paid_amount=Decimal("500000"),
                allow_negative_stock=False,
                export_format="none",
                items=(
                    CartItemDTO(
                        product_id=10,
                        sku="VAN-MH-27",
                        product_name="Van khóa đồng Minh Hòa 27",
                        unit_name="cái",
                        conversion_rate=Decimal("1"),
                        quantity=Decimal("5"),
                        unit_price=Decimal("98000"),
                    ),
                ),
            )
        )
    assert exc_stock.value.code == ErrorCode.ERR_STOCK_INSUFFICIENT

    # Allow negative stock succeeds cleanly
    neg_res = inv_svc.create_invoice(
        CreateInvoiceRequest(
            customer_id=2,
            paid_amount=Decimal("490000"),
            allow_negative_stock=True,
            export_format="none",
            items=(
                CartItemDTO(
                    product_id=10,
                    sku="VAN-MH-27",
                    product_name="Van khóa đồng Minh Hòa 27",
                    unit_name="cái",
                    conversion_rate=Decimal("1"),
                    quantity=Decimal("5"),
                    unit_price=Decimal("98000"),
                ),
            ),
        )
    )
    assert neg_res.invoice.payment_status == "PAID"
    p10_after = prod_svc.get_product(10)
    assert p10_after is not None and p10_after.stock_qty == Decimal("-2.00")

    # Normal checkout with unit conversion (1 Cuon = 100m) + partial debt
    sale_dt = datetime(2025, 11, 20, 10, 30, 0)
    res = inv_svc.create_invoice(
        CreateInvoiceRequest(
            customer_id=2,
            paid_amount=Decimal("500000"),
            export_format="none",
            items=(
                CartItemDTO(
                    product_id=1,
                    sku="DAY-CAD-2X15",
                    product_name="Dây điện Cadisun 2x1.5 (Đỏ)",
                    unit_name="Cuộn",
                    conversion_rate=Decimal("100"),
                    quantity=Decimal("1"),
                    unit_price=Decimal("1050000"),
                ),
            ),
        ),
        created_at=sale_dt,
    )
    assert res.invoice.invoice_code == "HD-20251120-0001"
    assert res.invoice.items[0].cost_price_at_sale == Decimal("8500.00")
    assert res.invoice.payment_status == "PARTIAL"

    p1_after_sale = prod_svc.get_product(1)
    assert p1_after_sale is not None and p1_after_sale.stock_qty == Decimal("250.00")

    # Change product 1 cost later -> snapshot on invoice must stay 8500.00
    prod_svc.import_stock(
        product_id=1,
        quantity=Decimal("250"),
        import_unit_cost=Decimal("12500"),
        ref_code="IMP-HIKE",
    )
    refetched = inv_svc.get_invoice(res.invoice.invoice_id or 0)
    assert refetched is not None
    assert refetched.items[0].cost_price_at_sale == Decimal("8500.00")

    # Simulated DB failure inside UoW -> ROLLBACK leaves stock & invoice count unchanged
    with uow_factory() as uow:
        stock_before = uow.products.get_by_id(4).stock_qty  # type: ignore[union-attr]
        inv_count_before = len(uow.invoices.list_by_criteria(limit=1000))

    def broken_adjust(*args: object, **kwargs: object) -> None:
        raise RuntimeError("Simulated disk failure mid-transaction")

    with patch(
        "src.repositories.sqlite_repo.SqliteProductRepository.adjust_stock_and_cost",
        side_effect=broken_adjust,
    ):
        with pytest.raises(RuntimeError, match="Simulated disk failure"):
            inv_svc.create_invoice(
                CreateInvoiceRequest(
                    customer_id=1,
                    paid_amount=Decimal("50000"),
                    export_format="none",
                    items=(
                        CartItemDTO(
                            product_id=4,
                            sku="CO-PVC-27BM",
                            product_name="Co nối PVC 27",
                            unit_name="cái",
                            conversion_rate=Decimal("1"),
                            quantity=Decimal("10"),
                            unit_price=Decimal("5000"),
                        ),
                    ),
                )
            )

    with uow_factory() as uow:
        stock_after = uow.products.get_by_id(4).stock_qty  # type: ignore[union-attr]
        inv_count_after = len(uow.invoices.list_by_criteria(limit=1000))
    assert stock_after == stock_before
    assert inv_count_after == inv_count_before


def test_f2_vietqr_word_excel_export_and_permission_error_fallback(
    seeded_db: Path,
    exporter: InvoiceExporter,
    tmp_path: Path,
) -> None:
    """AC-07: Offline VietQR CRC, Word legal title/QR/words, Excel formulas, PermissionError."""
    payload = build_vietqr_payload(
        "970436",
        "0011001234567",
        Decimal("1480000"),
        "HD-20261215-0001",
    )
    assert payload.startswith("000201010212")
    assert "38570010A00000072701270006970436011300110012345670208QRIBFTTA" in payload
    assert "5303704" in payload
    assert "54071480000" in payload
    assert "HD-20261215-0001" in payload
    assert payload[-4:] == crc16_ccitt_false(payload[:-4])

    # NAPAS247 v1.5.2 TLV limits: sub-tag 62/08 <= 25 chars; account no <= 19 chars
    long_note_payload = build_vietqr_payload(
        "970418",
        "5150460396",
        Decimal("250000"),
        "Thanh toan hoa don HD-20261222-0009 Tuyen Ninh",
    )
    assert "62290825THANH TOAN HOA DON HD-202" in long_note_payload
    assert long_note_payload[-4:] == crc16_ccitt_false(long_note_payload[:-4])
    with pytest.raises(AppError) as exc_acc:
        build_vietqr_payload("970418", "12345678901234567890", Decimal("100000"), "TEST")
    assert exc_acc.value.code == ErrorCode.ERR_INVALID_INPUT

    qr_png = generate_vietqr_png(
        "970436",
        "0011001234567",
        Decimal("1480000"),
        "HD-20261215-0001",
        tmp_path / "qr_test.png",
    )
    assert qr_png.exists() and qr_png.stat().st_size > 100

    inv_svc = InvoiceService(lambda: SqliteUnitOfWork(seeded_db), exporter=exporter)
    sale_dt = datetime(2026, 12, 15, 14, 20, 0)
    res = inv_svc.create_invoice(
        CreateInvoiceRequest(
            customer_id=2,
            paid_amount=Decimal("1480000"),
            export_format="both",
            note="Giao cổng công trình",
            items=(
                CartItemDTO(
                    product_id=1,
                    sku="DAY-CAD-2X15",
                    product_name="Dây điện Cadisun 2x1.5 (Đỏ)",
                    unit_name="Cuộn",
                    conversion_rate=Decimal("100"),
                    quantity=Decimal("1"),
                    unit_price=Decimal("1050000"),
                ),
                CartItemDTO(
                    product_id=5,
                    sku="CB-PANA-20A",
                    product_name="Aptomat MCB Panasonic 2P 20A",
                    unit_name="cái",
                    conversion_rate=Decimal("1"),
                    quantity=Decimal("3"),
                    unit_price=Decimal("125000"),
                ),
            ),
        ),
        created_at=sale_dt,
    )

    assert res.export_warning is None
    assert res.docx_path is not None and res.docx_path.exists()
    assert res.xlsx_path is not None and res.xlsx_path.exists()
    assert res.docx_path.parent.name == "2026-12"
    assert res.docx_path.name == "Anh_Hung_Tho_Dien_15-12-2026.docx"
    assert res.xlsx_path.name == "Anh_Hung_Tho_Dien_15-12-2026.xlsx"

    # Verify Word document content & legal separation
    doc = Document(str(res.docx_path))
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "PHIẾU BÁN HÀNG / HÓA ĐƠN BÁN LẺ" in full_text
    assert "Hóa đơn điện tử" not in full_text
    assert "Một triệu bốn trăm hai mươi lăm nghìn đồng chẵn" in full_text
    assert len(doc.inline_shapes) >= 1  # Embedded VietQR PNG
    items_table_text = "\n".join(
        cell.text for row in doc.tables[0].rows for cell in row.cells
    )
    assert "Dây điện Cadisun 2x1.5 (Đỏ)" in items_table_text
    assert "Aptomat MCB Panasonic 2P 20A" in items_table_text

    # Verify Excel dynamic formulas & A4/A5 fitToWidth=1 print setup
    wb = openpyxl.load_workbook(str(res.xlsx_path), data_only=False)
    ws = wb.active
    assert ws["A3"].value == "PHIẾU BÁN HÀNG / HÓA ĐƠN BÁN LẺ"
    assert ws["F10"].value == "=ROUND(D10*E10,0)"
    assert ws["F11"].value == "=ROUND(D11*E11,0)"
    assert ws["F12"].value == "=SUM(F10:F11)"
    assert ws.sheet_properties.pageSetUpPr.fitToPage is True
    assert ws.page_setup.fitToWidth == 1
    assert ws.page_setup.fitToHeight == 0
    assert len(ws._images) >= 1  # Embedded VietQR XLImage
    wb.close()

    # Simulate PermissionError when Office file is locked -> fallback _HHMMSS without DB rollback
    locked_target = res.xlsx_path
    with open(locked_target, "rb"):
        orig_save = openpyxl.Workbook.save

        def flaky_save(self_wb: openpyxl.Workbook, filename: str) -> None:
            if Path(filename) == locked_target:
                raise PermissionError("Locked by Excel")
            orig_save(self_wb, filename)

        with patch.object(openpyxl.Workbook, "save", new=flaky_save):
            reexp = inv_svc.reexport_invoice(res.invoice.invoice_id or 0, "xlsx")

    assert reexp.export_warning is not None
    assert reexp.xlsx_path is not None
    assert reexp.xlsx_path != locked_target
    assert reexp.xlsx_path.exists()
    assert reexp.xlsx_path.stem.startswith(locked_target.stem + "_")


def test_f5_overwrite_revision_r1_and_cancel_no_delete(
    seeded_db: Path,
    exporter: InvoiceExporter,
) -> None:
    """AC-06: F5 Overwrite, Revision -R1/-R2 preserving cost snapshot, and Cancel (never DELETE)."""

    def uow_factory() -> SqliteUnitOfWork:
        return SqliteUnitOfWork(seeded_db)

    inv_svc = InvoiceService(uow_factory, exporter=exporter)
    prod_svc = ProductService(uow_factory)

    # Create base invoice for customer 2: 10m product 1 (stock 350 -> 340), partial debt 10,000
    sale_dt = datetime(2026, 12, 15, 9, 0, 0)
    base_res = inv_svc.create_invoice(
        CreateInvoiceRequest(
            customer_id=2,
            paid_amount=Decimal("100000"),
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
        ),
        created_at=sale_dt,
    )
    inv_id = base_res.invoice.invoice_id or 0
    assert prod_svc.get_product(1).stock_qty == Decimal("340.00")  # type: ignore[union-attr]

    # Change product 1 cost to 99,999 -> overwrite/revision MUST keep original 8,500 cost!
    prod_svc.import_stock(
        product_id=1,
        quantity=Decimal("10"),
        import_unit_cost=Decimal("99999"),
        ref_code="IMP-SPIKE",
    )
    # stock is now 340 + 10 = 350

    # 1) F5 Overwrite: increase qty 10 -> 15 (stock delta = -5 => 345)
    ow_res = inv_svc.edit_overwrite(
        inv_id,
        CreateInvoiceRequest(
            customer_id=2,
            paid_amount=Decimal("100000"),
            export_format="none",
            items=(
                CartItemDTO(
                    product_id=1,
                    sku="DAY-CAD-2X15",
                    product_name="Dây điện Cadisun 2x1.5 (Đỏ)",
                    unit_name="mét",
                    conversion_rate=Decimal("1"),
                    quantity=Decimal("15"),
                    unit_price=Decimal("11000"),
                ),
            ),
        ),
        reason="Khách lấy thêm 5m ngay tại quầy",
    )
    assert ow_res.invoice.total_amount == Decimal("165000")
    assert ow_res.invoice.items[0].cost_price_at_sale == Decimal("8500.00")
    assert prod_svc.get_product(1).stock_qty == Decimal("345.00")  # type: ignore[union-attr]

    # 2) F5 Revision (-R1): replace 15m product 1 -> 5m product 1 + 2 cai product 5 (exports -R1)
    rev1 = inv_svc.edit_revision(
        inv_id,
        CreateInvoiceRequest(
            customer_id=2,
            paid_amount=Decimal("200000"),
            export_format="docx",
            items=(
                CartItemDTO(
                    product_id=1,
                    sku="DAY-CAD-2X15",
                    product_name="Dây điện Cadisun 2x1.5 (Đỏ)",
                    unit_name="mét",
                    conversion_rate=Decimal("1"),
                    quantity=Decimal("5"),
                    unit_price=Decimal("11000"),
                ),
                CartItemDTO(
                    product_id=5,
                    sku="CB-PANA-20A",
                    product_name="Aptomat MCB Panasonic 2P 20A",
                    unit_name="cái",
                    conversion_rate=Decimal("1"),
                    quantity=Decimal("2"),
                    unit_price=Decimal("125000"),
                ),
            ),
        ),
        reason="Đổi sang dây ngắn + thêm 2 CB",
    )
    assert rev1.invoice.invoice_code == "HD-20261215-0001-R1"
    assert rev1.invoice.parent_invoice_id == inv_id
    assert rev1.invoice.version_no == 2
    assert rev1.invoice.record_status == "ACTIVE"
    # Preserved historical snapshot cost for product 1 = 8500
    assert rev1.invoice.items[0].cost_price_at_sale == Decimal("8500.00")
    assert rev1.docx_path is not None and "_R1." in rev1.docx_path.name
    assert rev1.docx_path.name.startswith("Anh_Hung_Tho_Dien_")
    # Old invoice is REPLACED
    old_after = inv_svc.get_invoice(inv_id)
    assert old_after is not None and old_after.record_status == "REPLACED"
    # Stock: product 1 was 345 + 15 refund - 5 new = 355; product 5 was 24 - 2 = 22
    assert prod_svc.get_product(1).stock_qty == Decimal("355.00")  # type: ignore[union-attr]
    assert prod_svc.get_product(5).stock_qty == Decimal("22.00")  # type: ignore[union-attr]

    # Attempting to edit REPLACED invoice must raise ERR_INVOICE_NOT_ACTIVE
    with pytest.raises(AppError) as exc_not_active:
        inv_svc.cancel_invoice(inv_id, reason="Thử hủy bản cũ")
    assert exc_not_active.value.code == ErrorCode.ERR_INVOICE_NOT_ACTIVE

    # 3) F5 Cancel active -R1 -> CANCELLED, refunds 100% stock & customer debt
    cancelled = inv_svc.cancel_invoice(rev1.invoice.invoice_id or 0, reason="Khách trả lại toàn bộ")
    assert cancelled.record_status == "CANCELLED"
    assert prod_svc.get_product(1).stock_qty == Decimal("360.00")  # type: ignore[union-attr]
    assert prod_svc.get_product(5).stock_qty == Decimal("24.00")  # type: ignore[union-attr]
    with uow_factory() as uow:
        cust2 = uow.customers.get_by_id(2)
        logs = uow.audit_logs.list_recent(limit=10)
    assert cust2 is not None and cust2.total_debt == Decimal("0.00")
    assert any(log.action_type == "CANCEL_INVOICE" for log in logs)


def test_f3_tax_excel_xml_and_debt_fifo(
    seeded_db: Path,
    tmp_path: Path,
) -> None:
    """AC-08: Profit summary (ACTIVE only), 2-sheet Excel (no COGS leak), XML, and FIFO debt."""

    def uow_factory() -> SqliteUnitOfWork:
        return SqliteUnitOfWork(seeded_db)

    inv_svc = InvoiceService(uow_factory)
    report_svc = ReportTaxService(uow_factory)
    debt_svc = DebtService(uow_factory)

    # Create 2 unpaid/partial invoices on customer 2 (debt starts at 0), plus 1 cancelled invoice
    d1 = datetime(2026, 12, 10, 9, 0, 0)
    d2 = datetime(2026, 12, 12, 15, 0, 0)
    inv1 = inv_svc.create_invoice(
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
        ),
        created_at=d1,
    )
    inv2 = inv_svc.create_invoice(
        CreateInvoiceRequest(
            customer_id=2,
            paid_amount=Decimal("0"),
            export_format="none",
            items=(
                CartItemDTO(
                    product_id=5,
                    sku="CB-PANA-20A",
                    product_name="Aptomat MCB Panasonic 2P 20A",
                    unit_name="cái",
                    conversion_rate=Decimal("1"),
                    quantity=Decimal("2"),
                    unit_price=Decimal("125000"),
                ),
            ),
        ),
        created_at=d2,
    )
    inv3_cancel = inv_svc.create_invoice(
        CreateInvoiceRequest(
            customer_id=1,
            paid_amount=Decimal("58000"),
            export_format="none",
            items=(
                CartItemDTO(
                    product_id=7,
                    sku="LED-RD-20W",
                    product_name="Bóng đèn LED 20W",
                    unit_name="cái",
                    conversion_rate=Decimal("1"),
                    quantity=Decimal("1"),
                    unit_price=Decimal("58000"),
                ),
            ),
        ),
        created_at=d2,
    )
    inv_svc.cancel_invoice(inv3_cancel.invoice.invoice_id or 0, reason="Hủy thử")

    # Profit summary: inv1 rev=110k cogs=85k; inv2 rev=250k cogs=190k; cancelled excluded
    summary = report_svc.get_profit_summary(
        datetime(2026, 12, 1, 0, 0, 0),
        datetime(2027, 1, 1, 0, 0, 0),
    )
    assert summary.active_invoice_count == 2
    assert summary.total_revenue == Decimal("360000")
    assert summary.total_cogs == Decimal("275000")
    assert summary.gross_profit == Decimal("85000")

    # Export Tax Excel 2 sheets: Sheet 1 must have exact 12 columns and ZERO cost/profit fields
    tax_xlsx = tmp_path / "BangKeThue_2026_12.xlsx"
    out_xlsx, warn_xlsx = report_svc.export_tax_excel(
        datetime(2026, 12, 1, 0, 0, 0),
        datetime(2027, 1, 1, 0, 0, 0),
        tax_xlsx,
    )
    assert warn_xlsx is None and out_xlsx.exists()
    wb = openpyxl.load_workbook(str(out_xlsx), data_only=False)
    assert wb.sheetnames == ["BangKe_BanRa_Thue", "TongHop_LoiNhuan_NoiBo"]
    ws1 = wb["BangKe_BanRa_Thue"]
    headers1 = [ws1.cell(row=1, column=c).value for c in range(1, ws1.max_column + 1)]
    assert len(headers1) == 12
    assert headers1 == [
        "STT",
        "Ngày CT",
        "Số hiệu HĐ",
        "Tên khách",
        "MST khách",
        "SKU",
        "Tên hàng",
        "ĐVT",
        "Số lượng",
        "Đơn giá",
        "Doanh thu",
        "Ghi chú",
    ]
    sheet1_all_text = " ".join(
        str(ws1.cell(row=r, column=c).value or "")
        for r in range(1, ws1.max_row + 1)
        for c in range(1, ws1.max_column + 1)
    ).lower()
    assert "vốn" not in sheet1_all_text
    assert "lợi nhuận" not in sheet1_all_text
    assert "85000" not in sheet1_all_text
    ws2 = wb["TongHop_LoiNhuan_NoiBo"]
    assert ws2["B5"].value == 360000
    assert ws2["B6"].value == 275000
    assert ws2["B7"].value == 85000
    wb.close()

    # Export Tax XML UTF-8
    tax_xml = tmp_path / "BangKeBanRa_202612.xml"
    out_xml, warn_xml = report_svc.export_tax_xml(2026, 12, tax_xml)
    assert warn_xml is None and out_xml.exists()
    root = etree.fromstring(out_xml.read_bytes())
    assert root.tag == "BangKeBanRa"
    assert root.attrib["version"] == "1.0"
    assert root.attrib["kyKeKhai"] == "2026-12"
    chung_tu_codes = [el.text for el in root.xpath("//ChungTu/SoHieu")]
    assert chung_tu_codes == [inv1.invoice.invoice_code, inv2.invoice.invoice_code]
    assert inv3_cancel.invoice.invoice_code not in chung_tu_codes

    # Debt FIFO: Customer 2 owes 110,000 + 250,000 = 360,000
    with pytest.raises(AppError) as exc_over:
        debt_svc.pay_debt_fifo(2, Decimal("400000"))
    assert exc_over.value.code == ErrorCode.ERR_DEBT_OVERPAY

    pay_res = debt_svc.pay_debt_fifo(2, Decimal("200000"), note="Trả đợt 1")
    assert pay_res.customer.total_debt == Decimal("160000.00")
    assert len(pay_res.allocations) == 2
    assert pay_res.allocations[0].invoice_code == inv1.invoice.invoice_code
    assert pay_res.allocations[0].new_payment_status == "PAID"
    assert pay_res.allocations[1].invoice_code == inv2.invoice.invoice_code
    assert pay_res.allocations[1].new_payment_status == "PARTIAL"
    assert pay_res.allocations[1].new_paid_amount == Decimal("90000")

    debt_tpl = ensure_debt_statement_docx_template(
        tmp_path / "debt_statement_template.docx",
        overwrite=True,
    )
    stmt_docx, _ = debt_svc.export_debt_statement(
        2,
        tmp_path / "CongNo",
        fmt="docx",
        docx_tpl_path=debt_tpl,
    )
    assert stmt_docx.exists()


def test_security_efbak_backup_restore_ed25519_license_and_logging(
    seeded_db: Path,
    tmp_path: Path,
) -> None:
    """AC-09: AES-256-GCM .efbak, Backup/Restore safety, Ed25519 Read-Only, & log redaction."""
    # 1. Low-level .efbak binary header & GCM tamper detection
    blob = encrypt_efbak_bytes(b"SQLite format 3\x00dummy", "MatKhauChuTiem@2026")
    assert blob[:5] == EFBAK_MAGIC
    assert blob[5:6] == b"\x01"
    assert decrypt_efbak_bytes(blob, "MatKhauChuTiem@2026") == b"SQLite format 3\x00dummy"

    with pytest.raises(AppError) as exc_pw:
        decrypt_efbak_bytes(blob, "SaiMatKhau")
    assert exc_pw.value.code == ErrorCode.ERR_BACKUP_AUTH_FAILED

    tampered = bytearray(blob)
    tampered[-5] ^= 0xFF
    with pytest.raises(AppError) as exc_tag:
        decrypt_efbak_bytes(bytes(tampered), "MatKhauChuTiem@2026")
    assert exc_tag.value.code == ErrorCode.ERR_BACKUP_AUTH_FAILED

    # 2. BackupService create, rotation, cloud uploader receiving ONLY .efbak, and safe restore
    class FakeCloudUploader:
        def __init__(self) -> None:
            self.uploaded_files: list[Path] = []

        def upload_encrypted_backup(self, efbak_path: Path) -> str:
            assert efbak_path.suffix == ".efbak"
            assert efbak_path.read_bytes()[:5] == EFBAK_MAGIC
            self.uploaded_files.append(efbak_path)
            return "gdrive_file_123"

    uow_factory = lambda: SqliteUnitOfWork(seeded_db)  # noqa: E731
    prod_svc = ProductService(uow_factory)
    bak_svc = BackupService(seeded_db, uow_factory=uow_factory)
    backup_dir = tmp_path / "Backups"
    uploader = FakeCloudUploader()

    res1 = bak_svc.create_backup("Secret#123", backup_dir, max_keep=2, cloud_uploader=uploader)
    assert res1.cloud_file_id == "gdrive_file_123"
    assert len(uploader.uploaded_files) == 1

    # Rotate test: create 2 more with slight mtime difference and max_keep=2
    time.sleep(0.02)
    bak_svc.create_backup("Secret#123", backup_dir, max_keep=2)
    time.sleep(0.02)
    res_latest = bak_svc.create_backup("Secret#123", backup_dir, max_keep=2)
    remaining_baks = list(backup_dir.glob("SaoLuu_*.efbak"))
    assert len(remaining_baks) == 2
    assert all("electroflow" not in p.name.lower() for p in remaining_baks)

    # Mutate live DB after backup
    prod_svc.upsert_product(
        ProductDTO(
            sku="POST-BAK-ONLY",
            category_id=1,
            name="Sản phẩm sau backup",
            base_unit="cái",
            current_cost=Decimal("1000"),
            selling_price=Decimal("2000"),
            stock_qty=Decimal("5"),
        )
    )
    assert prod_svc.get_by_sku("POST-BAK-ONLY") is not None

    # Wrong password restore MUST fail and keep live DB untouched
    with pytest.raises(AppError) as exc_bad_res:
        bak_svc.restore_backup(res_latest.backup_path, "WrongPass")
    assert exc_bad_res.value.code == ErrorCode.ERR_BACKUP_AUTH_FAILED
    assert prod_svc.get_by_sku("POST-BAK-ONLY") is not None

    # Valid restore recovers pre-mutation DB and creates safety_backup
    safety_dir = tmp_path / "SafetyBackups"
    restored = bak_svc.restore_backup(
        res_latest.backup_path,
        "Secret#123",
        safety_backup_dir=safety_dir,
    )
    assert restored.integrity_status == "ok"
    assert restored.safety_backup_path is not None and restored.safety_backup_path.exists()
    assert prod_svc.get_by_sku("POST-BAK-ONLY") is None

    # 3. Ed25519 License verification & 1-byte tamper Read-Only fallback
    priv = Ed25519PrivateKey.generate()
    priv_raw = priv.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    pub_raw = priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    mid = compute_machine_id("CPU-1", "BOARD-1", "UUID-1")

    lic_bytes = sign_license(
        priv_raw,
        machine_id=mid,
        store_name="Cửa hàng Minh Đức",
        issued_at="2026-12-15",
        expires_at="2027-12-15",
    )
    lic_path = tmp_path / "license.key"
    lic_svc = LicenseService(public_key_bytes=pub_raw, machine_id=mid)
    installed = lic_svc.install_license(lic_bytes, lic_path, today=date(2026, 12, 16))
    assert installed.is_valid is True and installed.read_only is False

    # Tamper 1 byte inside license.key -> Read-Only + ERR_LICENSE_INVALID
    tampered_lic = bytearray(lic_bytes)
    sig_pos = tampered_lic.index(b'"signature"') + 20
    tampered_lic[sig_pos] = ord("A") if tampered_lic[sig_pos] != ord("A") else ord("B")
    lic_path.write_bytes(bytes(tampered_lic))
    bad_status = lic_svc.check_license(lic_path, today=date(2026, 12, 16))
    assert bad_status.is_valid is False
    assert bad_status.read_only is True
    assert bad_status.error_code == ErrorCode.ERR_LICENSE_INVALID

    # Wrong MachineID -> Read-Only
    other_lic_svc = LicenseService(
        public_key_bytes=pub_raw,
        machine_id=compute_machine_id("OTHER", "OTHER", "OTHER"),
    )
    lic_path.write_bytes(lic_bytes)
    mismatch = other_lic_svc.check_license(lic_path, today=date(2026, 12, 16))
    assert mismatch.read_only is True
    assert mismatch.error_code == ErrorCode.ERR_LICENSE_INVALID

    # Expired license message must not leak legacy product name
    expired_bytes = sign_license(
        priv_raw,
        machine_id=mid,
        store_name="Cửa hàng Tuyên Ninh",
        issued_at="2025-01-01",
        expires_at="2025-12-31",
    )
    expired_path = tmp_path / "expired.key"
    expired_path.write_bytes(expired_bytes)
    expired_status = lic_svc.check_license(expired_path, today=date(2026, 12, 16))
    assert expired_status.read_only is True
    assert expired_status.error_code == ErrorCode.ERR_LICENSE_INVALID
    assert "electroflow" not in expired_status.message.lower()

    # Portable EVAL_DEMO license unlocks any MachineID, still rejects tamper/expiry/wrong edition
    eval_bytes = sign_license(
        priv_raw,
        machine_id=PORTABLE_EVAL_MACHINE_ID,
        store_name="Cửa hàng Tuyên Ninh",
        issued_at="2026-12-22",
        expires_at="2027-12-31",
        edition=PORTABLE_EVAL_EDITION,
    )
    eval_path = tmp_path / "eval_license.key"
    eval_path.write_bytes(eval_bytes)
    for other_mid in (
        compute_machine_id("LECTURER-PC-1", "MB-1", "UUID-1"),
        compute_machine_id("REVIEWER-PC-2", "MB-2", "UUID-2"),
    ):
        eval_svc = LicenseService(public_key_bytes=pub_raw, machine_id=other_mid)
        eval_status = eval_svc.check_license(eval_path, today=date(2026, 12, 22))
        assert eval_status.is_valid is True and eval_status.read_only is False
        expired_eval = eval_svc.check_license(eval_path, today=date(2028, 1, 1))
        assert expired_eval.read_only is True
        assert expired_eval.error_code == ErrorCode.ERR_LICENSE_INVALID

    # Flip 1 byte in EVAL_DEMO license -> must still fall back to Read-Only
    bad_eval = bytearray(eval_bytes)
    sig_idx = bad_eval.index(b'"signature"') + 20
    bad_eval[sig_idx] = ord("Z") if bad_eval[sig_idx] != ord("Z") else ord("W")
    eval_path.write_bytes(bytes(bad_eval))
    assert other_lic_svc.check_license(eval_path, today=date(2026, 12, 22)).read_only is True

    # PRO_V1 must NOT accept ANY-MACHINE-DEMO wildcard
    pro_wild = sign_license(
        priv_raw,
        machine_id=PORTABLE_EVAL_MACHINE_ID,
        store_name="Cửa hàng Tuyên Ninh",
        issued_at="2026-12-22",
        expires_at="2027-12-31",
        edition="PRO_V1",
    )
    pro_wild_path = tmp_path / "pro_wild.key"
    pro_wild_path.write_bytes(pro_wild)
    assert other_lic_svc.check_license(pro_wild_path, today=date(2026, 12, 22)).read_only is True

    # Shipped repository license.key verifies against EMBEDDED_PUBLIC_KEY_BYTES on any PC
    shipped_license = Path(__file__).resolve().parents[2] / "license.key"
    assert shipped_license.is_file()
    reviewer_svc = LicenseService(
        public_key_bytes=EMBEDDED_PUBLIC_KEY_BYTES,
        machine_id=compute_machine_id("ANY-GRADER-CPU", "ANY-BOARD", "ANY-UUID"),
    )
    shipped_status = reviewer_svc.check_license(shipped_license, today=date(2026, 12, 22))
    assert shipped_status.is_valid is True and shipped_status.read_only is False

    # 4. Logger redaction & 14-day file output
    redacted = redact_sensitive(
        {
            "invoice_code": "HD-20261215-0001",
            "password": "my-secret-password",
            "cost_price_at_sale": "8500",
            "total_amount": "110000",
            "phone": "0912345678",
        }
    )
    assert redacted["invoice_code"] == "HD-20261215-0001"
    assert redacted["password"] == "[REDACTED]"
    assert redacted["cost_price_at_sale"] == "[REDACTED]"
    assert redacted["total_amount"] == "[REDACTED]"
    assert redacted["phone"] == "[REDACTED]"

    log_dir = tmp_path / "logs"
    logger = setup_logger(log_dir=log_dir, name="quanlybanhang.test_m2")
    logger.info("M2 log check ok")
    for h in list(logger.handlers):
        logger.removeHandler(h)
        h.close()
    assert any(p.name.startswith("app_") and p.suffix == ".log" for p in log_dir.iterdir())


def test_tuyen_ninh_invoice_export_and_excel_import_reactivates_out_of_stock(
    seeded_db: Path,
    exporter: InvoiceExporter,
    tmp_path: Path,
) -> None:
    """Verify seeded Tuyên Ninh store metadata renders in Word/Excel and OOS import reactivates."""

    def uow_factory() -> SqliteUnitOfWork:
        return SqliteUnitOfWork(seeded_db)

    inv_svc = InvoiceService(uow_factory, exporter=exporter)
    res = inv_svc.create_invoice(
        CreateInvoiceRequest(
            customer_id=1,
            paid_amount=Decimal("46000"),
            export_format="both",
            items=(
                CartItemDTO(
                    product_id=3,
                    sku="ONG-PVC-27BM",
                    product_name="Ống nhựa PVC Bình Minh phi 27 (4m)",
                    unit_name="cây",
                    conversion_rate=Decimal("1"),
                    quantity=Decimal("1"),
                    unit_price=Decimal("46000"),
                ),
            ),
        ),
        created_at=datetime(2026, 12, 21, 9, 15, 0),
    )
    assert res.docx_path is not None and res.docx_path.exists()
    assert res.xlsx_path is not None and res.xlsx_path.exists()

    doc = Document(str(res.docx_path))
    full_text = "\n".join(p.text for p in doc.paragraphs)
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                full_text += "\n" + cell.text
    assert "Cửa hàng Tuyên Ninh" in full_text
    assert "943 Nguyễn Tất Thành, Quỳnh Mai, Nghệ An" in full_text
    assert "0986 082 318 - 0977 408 678" in full_text
    assert "5150460396" in full_text
    assert "BIDV" in full_text

    wb = openpyxl.load_workbook(str(res.xlsx_path), data_only=False)
    ws = wb.active
    assert ws["A1"].value == "Cửa hàng Tuyên Ninh"
    assert "943 Nguyễn Tất Thành, Quỳnh Mai, Nghệ An" in str(ws["A2"].value)
    assert "0986 082 318 - 0977 408 678" in str(ws["A2"].value)
    wb.close()

    # Importing stock via Excel 7-col into OUT_OF_STOCK product reactivates it
    prod_svc = ProductService(uow_factory)
    oos = prod_svc.upsert_product(
        ProductDTO(
            sku="OOS-REACT-01",
            category_id=1,
            name="Dây thử hết hàng",
            base_unit="mét",
            current_cost=Decimal("5000"),
            selling_price=Decimal("8000"),
            stock_qty=Decimal("0"),
            status="OUT_OF_STOCK",
        )
    )
    assert oos.product_id is not None
    imp_xlsx = tmp_path / "reactivate.xlsx"
    wb2 = openpyxl.Workbook()
    ws2 = wb2.active
    ws2.append(["sku", "name", "category", "unit", "rate", "qty", "unit_cost"])
    ws2.append(["OOS-REACT-01", "Dây thử hết hàng", "Dây cáp điện", "mét", 1, 25, 5200])
    wb2.save(str(imp_xlsx))
    wb2.close()

    preview = prod_svc.preview_excel_import_7col(imp_xlsx)
    assert len(preview.valid_rows) == 1 and not preview.errors
    prod_svc.commit_excel_import_7col(list(preview.valid_rows))
    reloaded = prod_svc.get_product(oos.product_id)
    assert reloaded is not None
    assert reloaded.status == "ACTIVE"
    assert reloaded.stock_qty == Decimal("25.00")
