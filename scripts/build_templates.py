"""Generate Office templates in assets/templates/ and verify InvoiceExporter compatibility."""

from __future__ import annotations

import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import openpyxl
from docxtpl import DocxTemplate

from src.core.models import CustomerDTO, InvoiceItemRecordDTO, InvoiceRecordDTO
from src.infra.invoice_exporter import build_invoice_export_context
from src.infra.template_builder import (
    DEFAULT_DEBT_DOCX_TEMPLATE,
    DEFAULT_INVOICE_DOCX_TEMPLATE,
    DEFAULT_INVOICE_XLSX_TEMPLATE,
    ensure_debt_statement_docx_template,
    ensure_invoice_docx_template,
    ensure_invoice_xlsx_template,
)


def build_and_verify_templates() -> tuple[Path, Path, Path]:
    """Regenerate all templates and verify exact placeholder & print layout compatibility."""
    docx_path = ensure_invoice_docx_template(DEFAULT_INVOICE_DOCX_TEMPLATE, overwrite=True)
    xlsx_path = ensure_invoice_xlsx_template(DEFAULT_INVOICE_XLSX_TEMPLATE, overwrite=True)
    debt_path = ensure_debt_statement_docx_template(DEFAULT_DEBT_DOCX_TEMPLATE, overwrite=True)

    sample_items = (
        InvoiceItemRecordDTO(
            item_id=1,
            invoice_id=1,
            product_id=1,
            product_name_snapshot="Dây điện Cadisun 2x1.5 (Đỏ)",
            unit_name_snapshot="Cuộn",
            conversion_rate=Decimal("100"),
            quantity=Decimal("1"),
            unit_price=Decimal("1050000"),
            cost_price_at_sale=Decimal("8500"),
            line_total=Decimal("1050000"),
        ),
        InvoiceItemRecordDTO(
            item_id=2,
            invoice_id=1,
            product_id=5,
            product_name_snapshot="Aptomat MCB Panasonic 2P 20A",
            unit_name_snapshot="cái",
            conversion_rate=Decimal("1"),
            quantity=Decimal("3"),
            unit_price=Decimal("125000"),
            cost_price_at_sale=Decimal("95000"),
            line_total=Decimal("375000"),
        ),
    )
    sample_inv = InvoiceRecordDTO(
        invoice_id=1,
        invoice_code="HD-20261215-0001",
        customer_id=2,
        created_at=datetime(2026, 12, 15, 10, 0, 0),
        subtotal_amount=Decimal("1425000"),
        discount_amount=Decimal("0"),
        vat_rate=Decimal("0"),
        vat_amount=Decimal("0"),
        total_amount=Decimal("1425000"),
        paid_amount=Decimal("1425000"),
        payment_status="PAID",
        record_status="ACTIVE",
        note="Mẫu kiểm tra",
        items=sample_items,
    )
    sample_cust = CustomerDTO(
        customer_id=2,
        full_name="Anh Hùng Thợ Điện",
        phone="0912345678",
        customer_type="CONTRACTOR",
    )
    sample_settings = {
        "store_name": "Cửa hàng Tuyên Ninh",
        "store_address": "943 Nguyễn Tất Thành, Quỳnh Mai, Nghệ An",
        "store_phone": "0986 082 318 - 0977 408 678",
        "bank_bin": "970418",
        "bank_account_no": "5150460396",
        "bank_account_name": "NGUYEN THI NINH",
    }

    ctx = build_invoice_export_context(sample_inv, sample_cust, sample_settings)
    doc = DocxTemplate(str(docx_path))
    undeclared = doc.get_undeclared_template_variables()
    allowed = set(ctx.keys()) | {"vietqr_image", "item", "items"}
    unknown = undeclared - allowed
    if unknown:
        raise RuntimeError(f"DOCX template contains unknown Jinja2 variables: {sorted(unknown)}")

    wb = openpyxl.load_workbook(str(xlsx_path), data_only=False)
    try:
        ws = wb.active
        if ws["A3"].value != "PHIẾU BÁN HÀNG / HÓA ĐƠN BÁN LẺ":
            raise RuntimeError(f"Unexpected XLSX legal title: {ws['A3'].value!r}")
        expected_headers = ["STT", "Tên hàng hóa", "ĐVT", "Số lượng", "Đơn giá", "Thành tiền"]
        actual_headers = [ws.cell(row=9, column=i).value for i in range(1, 7)]
        if actual_headers != expected_headers:
            raise RuntimeError(f"Unexpected XLSX row 9 headers: {actual_headers!r}")
        if ws.page_setup.fitToWidth != 1:
            raise RuntimeError(f"Expected fitToWidth == 1, got {ws.page_setup.fitToWidth!r}")
    finally:
        wb.close()

    return docx_path, xlsx_path, debt_path


def main() -> int:
    try:
        p1, p2, p3 = build_and_verify_templates()
    except Exception as exc:
        print(f"TEMPLATES_ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"TEMPLATES_OK: {p1}, {p2}, {p3}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
