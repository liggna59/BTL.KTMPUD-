"""Word (.docx) and Excel (.xlsx) invoice exporter with PermissionError backup fallback."""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import openpyxl
from docx.shared import Cm
from docxtpl import DocxTemplate, InlineImage
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, Side
from pydantic import BaseModel, ConfigDict

from src.core.invoice_naming import build_invoice_export_filename, parse_invoice_code
from src.core.models import CustomerDTO, InvoiceExportFormat, InvoiceRecordDTO
from src.core.pricing import ensure_decimal, format_vnd
from src.core.vn_currency_text import number_to_vn_words
from src.infra.template_builder import (
    DEFAULT_INVOICE_DOCX_TEMPLATE,
    DEFAULT_INVOICE_XLSX_TEMPLATE,
    ensure_invoice_docx_template,
    ensure_invoice_xlsx_template,
)
from src.infra.vietqr import generate_vietqr_png


class ExportResultDTO(BaseModel):
    """Paths and optional non-fatal lock warnings produced by invoice export."""

    model_config = ConfigDict(frozen=True)

    docx_path: Path | None = None
    xlsx_path: Path | None = None
    export_warning: str | None = None


def save_safe_with_lock_fallback(
    save_fn: Callable[[Path], None],
    target: Path,
) -> tuple[Path, str | None]:
    """Save via ``save_fn(target)``; on ``PermissionError`` write a ``_HHMMSS`` backup."""
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        save_fn(target)
        return target, None
    except PermissionError:
        stamp = datetime.now().strftime("%H%M%S")
        candidate = target.with_stem(f"{target.stem}_{stamp}")
        suffix_idx = 1
        while candidate.exists():
            candidate = target.with_stem(f"{target.stem}_{stamp}_{suffix_idx}")
            suffix_idx += 1
        save_fn(candidate)
        warning = (
            f"File đang được mở trong Word/Excel nên đã lưu sang bản dự phòng: {candidate.name}"
        )
        return candidate, warning


def _fmt_qty(val: Decimal) -> str:
    dec = ensure_decimal(val)
    text = format(dec.normalize(), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def build_invoice_export_context(
    invoice: InvoiceRecordDTO,
    customer: CustomerDTO | None,
    store_settings: dict[str, str],
) -> dict[str, Any]:
    """Build rendering context for Word/Excel invoice templates."""
    created_at = invoice.created_at or datetime.now()
    customer_name = customer.full_name if customer is not None else "Khách lẻ"
    customer_phone = (customer.phone or "") if customer is not None else ""
    debt_amount = max(Decimal("0"), invoice.total_amount - invoice.paid_amount)

    items_ctx: list[dict[str, Any]] = []
    for idx, item in enumerate(invoice.items, start=1):
        items_ctx.append(
            {
                "stt": idx,
                "name": item.product_name_snapshot,
                "unit": item.unit_name_snapshot,
                "qty": item.quantity,
                "qty_str": _fmt_qty(item.quantity),
                "unit_price": item.unit_price,
                "unit_price_str": format_vnd(item.unit_price, suffix=""),
                "line_total": item.line_total,
                "line_total_str": format_vnd(item.line_total, suffix=""),
            }
        )

    bank_bin = store_settings.get("bank_bin", "").strip()
    bank_acc = store_settings.get("bank_account_no", "").strip()
    bank_holder = store_settings.get("bank_account_name", "").strip()
    bank_names = {
        "970418": "BIDV",
        "970436": "Vietcombank",
        "970415": "VietinBank",
        "970405": "Agribank",
        "970407": "Techcombank",
        "970422": "MB Bank",
        "970416": "ACB",
        "970432": "VPBank",
        "970403": "Sacombank",
        "970423": "TPBank",
    }
    bank_label = bank_names.get(bank_bin, f"BIN {bank_bin}" if bank_bin else "")
    if bank_acc:
        parts = [f"STK: {bank_acc}"]
        if bank_holder:
            parts.append(bank_holder)
        if bank_label:
            parts.append(bank_label)
        bank_info = " - ".join(parts)
    else:
        bank_info = "Tiền mặt / Chuyển khoản tại quầy"

    raw_store_name = store_settings.get("store_name", "").strip()
    return {
        "store_name": raw_store_name or "Cửa hàng Vật tư Điện nước",
        "store_address": store_settings.get("store_address", ""),
        "store_phone": store_settings.get("store_phone", ""),
        "invoice_code": invoice.invoice_code,
        "created_at": created_at,
        "created_at_str": created_at.strftime("%d/%m/%Y %H:%M"),
        "customer_name": customer_name,
        "customer_phone": customer_phone,
        "items": items_ctx,
        "subtotal_amount": invoice.subtotal_amount,
        "subtotal_str": format_vnd(invoice.subtotal_amount),
        "discount_amount": invoice.discount_amount,
        "discount_str": format_vnd(invoice.discount_amount),
        "vat_rate": invoice.vat_rate,
        "vat_rate_str": _fmt_qty(invoice.vat_rate),
        "vat_amount": invoice.vat_amount,
        "vat_amount_str": format_vnd(invoice.vat_amount),
        "total_amount": invoice.total_amount,
        "total_str": format_vnd(invoice.total_amount),
        "paid_amount": invoice.paid_amount,
        "paid_str": format_vnd(invoice.paid_amount),
        "debt_amount": debt_amount,
        "debt_str": format_vnd(debt_amount),
        "total_in_words": number_to_vn_words(invoice.total_amount),
        "note": invoice.note or "",
        "bank_bin": bank_bin,
        "bank_account_no": bank_acc,
        "bank_info": bank_info,
    }


def export_invoice_docx(
    ctx: dict[str, Any],
    tpl_path: Path,
    out_dir: Path,
    qr_png: Path | None = None,
) -> tuple[Path, str | None]:
    """Render retail invoice to ``.docx`` with Jinja2 repeating table and VietQR."""
    ensure_invoice_docx_template(tpl_path)
    doc = DocxTemplate(str(tpl_path))
    qr_value: object = (
        InlineImage(doc, str(qr_png), width=Cm(2.8))
        if qr_png is not None and qr_png.exists()
        else ""
    )
    doc.render({**ctx, "vietqr_image": qr_value})

    created_at: datetime = ctx["created_at"]
    month_dir = out_dir / created_at.strftime("%Y-%m")
    month_dir.mkdir(parents=True, exist_ok=True)
    filename = _resolve_invoice_filename(
        month_dir,
        ctx["invoice_code"],
        ctx["customer_name"],
        "docx",
        created_at,
    )
    return save_safe_with_lock_fallback(lambda p: doc.save(str(p)), month_dir / filename)


def export_invoice_xlsx(
    ctx: dict[str, Any],
    tpl_path: Path,
    out_dir: Path,
    qr_png: Path | None = None,
) -> tuple[Path, str | None]:
    """Render retail invoice to ``.xlsx`` preserving dynamic ROUND/SUM formulas."""
    ensure_invoice_xlsx_template(tpl_path)
    wb = openpyxl.load_workbook(str(tpl_path))
    ws = wb.active

    ws["A1"] = ctx["store_name"]
    ws["A2"] = f"Đ/C: {ctx['store_address']}   |   ĐT: {ctx['store_phone']}"
    ws["B5"] = ctx["invoice_code"]
    ws["F5"] = ctx["created_at_str"]
    ws["B6"] = ctx["customer_name"]
    ws["F6"] = ctx["customer_phone"]

    start_r = 10
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    items: list[dict[str, Any]] = ctx["items"]
    for idx, item in enumerate(items, start=1):
        r = start_r + idx - 1
        if idx > 1:
            ws.insert_rows(r)
        row_values: list[object] = [
            idx,
            item["name"],
            item["unit"],
            ensure_decimal(item["qty"]),
            ensure_decimal(item["unit_price"]),
            f"=ROUND(D{r}*E{r},0)",
        ]
        for col_idx, val in enumerate(row_values, start=1):
            cell = ws.cell(row=r, column=col_idx, value=val)
            cell.border = border
            if col_idx in (1, 3):
                cell.alignment = Alignment(horizontal="center")
            elif col_idx == 4:
                cell.number_format = "#,##0.##"
            elif col_idx in (5, 6):
                cell.number_format = "#,##0"

    last_r = start_r + max(len(items), 1) - 1
    sub_r = last_r + 1
    disc_r = last_r + 2
    vat_r = last_r + 3
    tot_r = last_r + 4
    paid_r = last_r + 5
    debt_r = last_r + 6
    words_r = last_r + 7

    vat_rate_dec = ensure_decimal(ctx["vat_rate"])
    summary_rows: list[tuple[int, str, object, bool]] = [
        (sub_r, "Cộng tiền hàng", f"=SUM(F{start_r}:F{last_r})", False),
        (disc_r, "Chiết khấu", ensure_decimal(ctx["discount_amount"]), False),
        (
            vat_r,
            f"Thuế VAT ({_fmt_qty(vat_rate_dec)}%)",
            f"=ROUND((F{sub_r}-F{disc_r})*{vat_rate_dec}/100,0)",
            False,
        ),
        (tot_r, "TỔNG THANH TOÁN", f"=F{sub_r}-F{disc_r}+F{vat_r}", True),
        (paid_r, "Đã thanh toán", ensure_decimal(ctx["paid_amount"]), False),
        (debt_r, "Còn nợ", f"=MAX(0,F{tot_r}-F{paid_r})", False),
    ]
    for r_idx, label, formula_or_val, is_bold in summary_rows:
        lbl_cell = ws.cell(row=r_idx, column=5, value=label)
        val_cell = ws.cell(row=r_idx, column=6, value=formula_or_val)
        val_cell.number_format = "#,##0"
        lbl_cell.font = Font(bold=is_bold)
        val_cell.font = Font(bold=is_bold)

    words_cell = ws.cell(
        row=words_r,
        column=2,
        value=f"Bằng chữ: {ctx['total_in_words']}",
    )
    words_cell.font = Font(italic=True)

    if qr_png is not None and qr_png.exists():
        img = XLImage(str(qr_png))
        img.width = 110
        img.height = 110
        ws.add_image(img, f"B{words_r + 2}")

    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0

    created_at: datetime = ctx["created_at"]
    month_dir = out_dir / created_at.strftime("%Y-%m")
    month_dir.mkdir(parents=True, exist_ok=True)
    filename = _resolve_invoice_filename(
        month_dir,
        ctx["invoice_code"],
        ctx["customer_name"],
        "xlsx",
        created_at,
    )
    return save_safe_with_lock_fallback(lambda p: wb.save(str(p)), month_dir / filename)


def _resolve_invoice_filename(
    month_dir: Path,
    invoice_code: str,
    customer_name: str | None,
    ext: str,
    sale_date: datetime,
) -> str:
    """Use ``Customer_DD-MM-YYYY[_Rn].ext``; append ``_02`` only on same-day collision."""
    filename = build_invoice_export_filename(
        invoice_code,
        customer_name,
        ext,  # type: ignore[arg-type]
        sale_date=sale_date,
    )
    parsed = parse_invoice_code(invoice_code)
    if parsed is not None and parsed.daily_seq > 1 and (month_dir / filename).exists():
        return build_invoice_export_filename(
            invoice_code,
            customer_name,
            ext,  # type: ignore[arg-type]
            sale_date=sale_date,
            seq_suffix=parsed.daily_seq,
        )
    return filename


class InvoiceExporter:
    """Facade coordinating offline VietQR generation and post-commit Word/Excel export."""

    def __init__(
        self,
        export_dir: Path,
        docx_template_path: Path = DEFAULT_INVOICE_DOCX_TEMPLATE,
        xlsx_template_path: Path = DEFAULT_INVOICE_XLSX_TEMPLATE,
    ) -> None:
        self.export_dir = export_dir
        self.docx_template_path = docx_template_path
        self.xlsx_template_path = xlsx_template_path

    def export(
        self,
        invoice: InvoiceRecordDTO,
        customer: CustomerDTO | None,
        store_settings: dict[str, str],
        export_format: InvoiceExportFormat,
    ) -> ExportResultDTO:
        """Export invoice according to ``export_format`` (runs AFTER DB commit)."""
        if export_format == "none":
            return ExportResultDTO()

        ctx = build_invoice_export_context(invoice, customer, store_settings)
        bank_bin = ctx["bank_bin"]
        bank_acc = ctx["bank_account_no"]

        docx_path: Path | None = None
        xlsx_path: Path | None = None
        warnings: list[str] = []

        with tempfile.TemporaryDirectory(prefix="ef_qr_") as tmp_dir:
            qr_png: Path | None = None
            if bank_bin and bank_acc and invoice.total_amount > Decimal("0"):
                qr_png = generate_vietqr_png(
                    bank_bin=bank_bin,
                    account_no=bank_acc,
                    amount_vnd=invoice.total_amount,
                    add_info=invoice.invoice_code,
                    output_path=Path(tmp_dir) / f"{invoice.invoice_code}_qr.png",
                )

            if export_format in ("docx", "both"):
                docx_path, warn_docx = export_invoice_docx(
                    ctx,
                    self.docx_template_path,
                    self.export_dir,
                    qr_png,
                )
                if warn_docx:
                    warnings.append(warn_docx)

            if export_format in ("xlsx", "both"):
                xlsx_path, warn_xlsx = export_invoice_xlsx(
                    ctx,
                    self.xlsx_template_path,
                    self.export_dir,
                    qr_png,
                )
                if warn_xlsx:
                    warnings.append(warn_xlsx)

        return ExportResultDTO(
            docx_path=docx_path,
            xlsx_path=xlsx_path,
            export_warning=" | ".join(warnings) if warnings else None,
        )
