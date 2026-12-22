"""Tax Excel (2-sheet clean/internal), UTF-8 XML (<BangKeBanRa>), and Debt statement exporters."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal

import openpyxl
from docxtpl import DocxTemplate
from lxml import etree
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from src.core.models import CustomerDTO, InvoiceRecordDTO, ProfitSummaryDTO, TaxLineDTO
from src.core.pricing import ensure_decimal, format_vnd
from src.core.text_normalizer import build_safe_customer_slug
from src.core.vn_currency_text import number_to_vn_words
from src.infra.invoice_exporter import save_safe_with_lock_fallback
from src.infra.template_builder import (
    DEFAULT_DEBT_DOCX_TEMPLATE,
    ensure_debt_statement_docx_template,
)

TAX_SHEET1_HEADERS: tuple[str, ...] = (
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
)


def export_tax_excel(
    tax_rows: list[TaxLineDTO],
    summary: ProfitSummaryDTO,
    store_info: dict[str, str],
    period_label: str,
    output_path: Path,
) -> tuple[Path, str | None]:
    """Export 2-sheet tax workbook:
    - Sheet 1 ``BangKe_BanRa_Thue``: strictly 12 clean columns (NO cost/COGS/profit).
    - Sheet 2 ``TongHop_LoiNhuan_NoiBo``: internal COGS, gross profit, and tax estimate.
    """
    wb = openpyxl.Workbook()
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    header_fill = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")

    # Sheet 1: Clean 12-column sales ledger (no COGS/profit leakage)
    ws1 = wb.active
    ws1.title = "BangKe_BanRa_Thue"
    for col_idx, header in enumerate(TAX_SHEET1_HEADERS, start=1):
        cell = ws1.cell(row=1, column=col_idx, value=header)
        cell.font = Font(bold=True)
        cell.fill = header_fill
        cell.border = border
        cell.alignment = Alignment(horizontal="center")

    for r_idx, line in enumerate(tax_rows, start=2):
        values: list[object] = [
            line.stt,
            line.created_at.strftime("%Y-%m-%d %H:%M"),
            line.invoice_code,
            line.customer_name,
            line.customer_tax_code,
            line.sku,
            line.product_name,
            line.unit_name,
            ensure_decimal(line.quantity),
            ensure_decimal(line.unit_price),
            ensure_decimal(line.line_revenue),
            line.note,
        ]
        for c_idx, val in enumerate(values, start=1):
            c = ws1.cell(row=r_idx, column=c_idx, value=val)
            c.border = border
            if c_idx == 9:
                c.number_format = "#,##0.##"
            elif c_idx in (10, 11):
                c.number_format = "#,##0"

    ws1.freeze_panes = "A2"
    ws1.auto_filter.ref = f"A1:L{max(len(tax_rows) + 1, 1)}"
    widths1 = {
        "A": 6,
        "B": 18,
        "C": 22,
        "D": 24,
        "E": 15,
        "F": 15,
        "G": 34,
        "H": 10,
        "I": 11,
        "J": 14,
        "K": 16,
        "L": 22,
    }
    for col, width in widths1.items():
        ws1.column_dimensions[col].width = width
    ws1.sheet_properties.pageSetUpPr.fitToPage = True
    ws1.page_setup.fitToWidth = 1
    ws1.page_setup.fitToHeight = 0

    # Sheet 2: Internal COGS, Gross Profit & HKD Estimated Tax
    ws2 = wb.create_sheet(title="TongHop_LoiNhuan_NoiBo")
    raw_store_name = (store_info.get("store_name") or "").strip()
    ws2["A1"] = raw_store_name or "Cửa hàng Vật tư Điện nước"
    ws2["A1"].font = Font(size=13, bold=True)
    ws2["A2"] = f"TỔNG HỢP LỢI NHUẬN NỘI BỘ — KỲ: {period_label}"
    ws2["A2"].font = Font(size=12, bold=True)

    kpis: list[tuple[str, object, str | None]] = [
        ("Tổng số hóa đơn hiệu lực (ACTIVE)", summary.active_invoice_count, "#,##0"),
        ("Tổng doanh thu", ensure_decimal(summary.total_revenue), "#,##0"),
        ("Tổng giá vốn (Snapshot)", ensure_decimal(summary.total_cogs), "#,##0"),
        ("Lợi nhuận gộp", ensure_decimal(summary.gross_profit), "#,##0"),
        ("Tỷ suất lợi nhuận gộp (%)", ensure_decimal(summary.gross_margin_pct), "0.00"),
        ("Thuế GTGT ước tính HKD (1%)", ensure_decimal(summary.estimated_vat_1pct), "#,##0"),
        ("Thuế TNCN ước tính HKD (0.5%)", ensure_decimal(summary.estimated_pit_05pct), "#,##0"),
    ]
    for offset, (label, val, num_fmt) in enumerate(kpis, start=4):
        c_lbl = ws2.cell(row=offset, column=1, value=label)
        c_lbl.font = Font(bold=True)
        c_val = ws2.cell(row=offset, column=2, value=val)
        if num_fmt:
            c_val.number_format = num_fmt

    tbl_start = 13
    daily_headers = ["Ngày bán", "Số HĐ", "Doanh thu", "Giá vốn", "Lợi nhuận gộp"]
    for c_idx, h in enumerate(daily_headers, start=1):
        c = ws2.cell(row=tbl_start, column=c_idx, value=h)
        c.font = Font(bold=True)
        c.fill = header_fill
        c.border = border

    first_data = tbl_start + 1
    for idx, day_row in enumerate(summary.daily_rows):
        r = first_data + idx
        vals: list[object] = [
            day_row.sale_date,
            day_row.invoice_count,
            ensure_decimal(day_row.revenue),
            ensure_decimal(day_row.cogs),
            f"=C{r}-D{r}",
        ]
        for c_idx, val in enumerate(vals, start=1):
            cell = ws2.cell(row=r, column=c_idx, value=val)
            cell.border = border
            if c_idx == 2:
                cell.number_format = "#,##0"
            elif c_idx in (3, 4, 5):
                cell.number_format = "#,##0"

    if summary.daily_rows:
        last_data = first_data + len(summary.daily_rows) - 1
        tot_r = last_data + 1
        ws2.cell(row=tot_r, column=1, value="Tổng cộng").font = Font(bold=True)
        ws2.cell(row=tot_r, column=2, value=f"=SUM(B{first_data}:B{last_data})").number_format = (
            "#,##0"
        )
        for col_idx, col_let in ((3, "C"), (4, "D"), (5, "E")):
            tc = ws2.cell(
                row=tot_r,
                column=col_idx,
                value=f"=SUM({col_let}{first_data}:{col_let}{last_data})",
            )
            tc.font = Font(bold=True)
            tc.number_format = "#,##0"

    for col, width in (("A", 34), ("B", 16), ("C", 18), ("D", 18), ("E", 18)):
        ws2.column_dimensions[col].width = width
    ws2.sheet_properties.pageSetUpPr.fitToPage = True
    ws2.page_setup.fitToWidth = 1
    ws2.page_setup.fitToHeight = 0

    return save_safe_with_lock_fallback(lambda p: wb.save(str(p)), output_path)


def export_tax_xml(
    invoices: list[InvoiceRecordDTO],
    customers_by_id: dict[int, CustomerDTO],
    store_info: dict[str, str],
    period_yyyymm: str,
    output_path: Path,
) -> tuple[Path, str | None]:
    """Export UTF-8 XML tax sales declaration ``<BangKeBanRa>`` (ACTIVE invoices only)."""
    active_invoices = [inv for inv in invoices if inv.record_status == "ACTIVE"]

    root = etree.Element("BangKeBanRa", version="1.0", kyKeKhai=period_yyyymm)

    store_el = etree.SubElement(root, "ThongTinCuaHang")
    etree.SubElement(store_el, "TenCuaHang").text = store_info.get("store_name", "")
    etree.SubElement(store_el, "DiaChi").text = store_info.get("store_address", "")
    etree.SubElement(store_el, "DienThoai").text = store_info.get("store_phone", "")
    etree.SubElement(store_el, "MaSoThue").text = store_info.get("store_tax_code", "")

    sum_el = etree.SubElement(root, "TongHop")
    etree.SubElement(sum_el, "SoLuongChungTu").text = str(len(active_invoices))
    etree.SubElement(sum_el, "TongTienHang").text = str(
        sum((inv.subtotal_amount for inv in active_invoices), Decimal("0"))
    )
    etree.SubElement(sum_el, "TongChietKhau").text = str(
        sum((inv.discount_amount for inv in active_invoices), Decimal("0"))
    )
    etree.SubElement(sum_el, "TongThueGTGT").text = str(
        sum((inv.vat_amount for inv in active_invoices), Decimal("0"))
    )
    etree.SubElement(sum_el, "TongThanhToan").text = str(
        sum((inv.total_amount for inv in active_invoices), Decimal("0"))
    )

    docs_el = etree.SubElement(root, "DanhSachChungTu")
    for inv in active_invoices:
        cust = customers_by_id.get(inv.customer_id) if inv.customer_id is not None else None
        ct_el = etree.SubElement(docs_el, "ChungTu")
        etree.SubElement(ct_el, "SoHieu").text = inv.invoice_code
        created_str = (inv.created_at or datetime.now()).strftime("%Y-%m-%d")
        etree.SubElement(ct_el, "NgayLap").text = created_str
        etree.SubElement(ct_el, "TenKhachHang").text = (
            cust.full_name if cust is not None else "Khách lẻ"
        )
        etree.SubElement(ct_el, "MaSoThueKhach").text = (
            (cust.tax_code or "") if cust is not None else ""
        )
        etree.SubElement(ct_el, "TienHang").text = str(inv.subtotal_amount)
        etree.SubElement(ct_el, "ChietKhau").text = str(inv.discount_amount)
        etree.SubElement(ct_el, "ThueSuatGTGT").text = str(inv.vat_rate)
        etree.SubElement(ct_el, "TienThueGTGT").text = str(inv.vat_amount)
        etree.SubElement(ct_el, "TongThanhToan").text = str(inv.total_amount)

        items_el = etree.SubElement(ct_el, "DanhSachHangHoa")
        for item in inv.items:
            hh_el = etree.SubElement(items_el, "HangHoa")
            etree.SubElement(hh_el, "TenHang").text = item.product_name_snapshot
            etree.SubElement(hh_el, "DonViTinh").text = item.unit_name_snapshot
            etree.SubElement(hh_el, "SoLuong").text = str(item.quantity)
            etree.SubElement(hh_el, "DonGia").text = str(item.unit_price)
            etree.SubElement(hh_el, "ThanhTien").text = str(item.line_total)

    xml_bytes = etree.tostring(
        root,
        xml_declaration=True,
        encoding="UTF-8",
        pretty_print=True,
    )
    return save_safe_with_lock_fallback(lambda p: p.write_bytes(xml_bytes), output_path)


def export_debt_statement(
    customer: CustomerDTO,
    unpaid_invoices: list[InvoiceRecordDTO],
    store_info: dict[str, str],
    output_dir: Path,
    fmt: Literal["docx", "xlsx"] = "docx",
    docx_tpl_path: Path = DEFAULT_DEBT_DOCX_TEMPLATE,
) -> tuple[Path, str | None]:
    """Export customer/contractor debt reconciliation statement to Word or Excel."""
    now = datetime.now()
    slug = build_safe_customer_slug(customer.full_name)
    out_file = output_dir / f"CongNo_{slug}_{now.strftime('%Y%m%d')}.{fmt}"

    if fmt == "docx":
        ensure_debt_statement_docx_template(docx_tpl_path)
        doc = DocxTemplate(str(docx_tpl_path))
        inv_rows = []
        for idx, inv in enumerate(unpaid_invoices, start=1):
            remaining = max(Decimal("0"), inv.total_amount - inv.paid_amount)
            inv_rows.append(
                {
                    "stt": idx,
                    "invoice_code": inv.invoice_code,
                    "created_at_str": (inv.created_at or now).strftime("%d/%m/%Y"),
                    "total_str": format_vnd(inv.total_amount),
                    "paid_str": format_vnd(inv.paid_amount),
                    "remaining_str": format_vnd(remaining),
                }
            )
        doc.render(
            {
                "store_name": (
                    (store_info.get("store_name") or "").strip()
                    or "Cửa hàng Vật tư Điện nước"
                ),
                "store_address": store_info.get("store_address", ""),
                "store_phone": store_info.get("store_phone", ""),
                "customer_name": customer.full_name,
                "customer_phone": customer.phone or "",
                "generated_at_str": now.strftime("%d/%m/%Y %H:%M"),
                "total_debt_str": format_vnd(customer.total_debt),
                "total_debt_words": number_to_vn_words(customer.total_debt),
                "invoices": inv_rows,
            }
        )
        return save_safe_with_lock_fallback(lambda p: doc.save(str(p)), out_file)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "DoiChieuCongNo"
    ws["A1"] = (store_info.get("store_name") or "").strip() or "Cửa hàng Vật tư Điện nước"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = f"BẢNG ĐỐI CHIẾU CÔNG NỢ: {customer.full_name} ({customer.phone or 'Không có SĐT'})"
    ws["A2"].font = Font(bold=True, size=12)

    headers = ["STT", "Số hóa đơn", "Ngày lập", "Tổng tiền", "Đã trả", "Còn nợ"]
    for c_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=4, column=c_idx, value=h)
        cell.font = Font(bold=True)

    for idx, inv in enumerate(unpaid_invoices, start=1):
        r = 4 + idx
        ws.cell(row=r, column=1, value=idx)
        ws.cell(row=r, column=2, value=inv.invoice_code)
        ws.cell(row=r, column=3, value=(inv.created_at or now).strftime("%d/%m/%Y"))
        ws.cell(row=r, column=4, value=ensure_decimal(inv.total_amount)).number_format = "#,##0"
        ws.cell(row=r, column=5, value=ensure_decimal(inv.paid_amount)).number_format = "#,##0"
        ws.cell(row=r, column=6, value=f"=D{r}-E{r}").number_format = "#,##0"

    tot_r = 5 + len(unpaid_invoices)
    ws.cell(row=tot_r, column=5, value="Tổng cộng còn nợ:").font = Font(bold=True)
    if unpaid_invoices:
        ws.cell(row=tot_r, column=6, value=f"=SUM(F5:F{tot_r - 1})").number_format = "#,##0"
    else:
        ws.cell(row=tot_r, column=6, value=ensure_decimal(customer.total_debt)).number_format = (
            "#,##0"
        )
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    return save_safe_with_lock_fallback(lambda p: wb.save(str(p)), out_file)
