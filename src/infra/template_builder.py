"""Idempotent generator for Word (.docx) and Excel (.xlsx) templates."""

from __future__ import annotations

from pathlib import Path

import openpyxl
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

DEFAULT_INVOICE_DOCX_TEMPLATE = Path("assets/templates/invoice_template.docx")
DEFAULT_INVOICE_XLSX_TEMPLATE = Path("assets/templates/invoice_template.xlsx")
DEFAULT_DEBT_DOCX_TEMPLATE = Path("assets/templates/debt_statement_template.docx")


def ensure_invoice_docx_template(
    path: Path = DEFAULT_INVOICE_DOCX_TEMPLATE,
    *,
    overwrite: bool = False,
) -> Path:
    """Create ``invoice_template.docx`` with Jinja2 tags for ``docxtpl``."""
    if path.exists() and not overwrite:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = Document()
    for section in doc.sections:
        section.top_margin = Cm(1.5)
        section.bottom_margin = Cm(1.5)
        section.left_margin = Cm(1.8)
        section.right_margin = Cm(1.8)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Times New Roman"
    normal_style.font.size = Pt(11)

    p_store = doc.add_paragraph()
    r_store = p_store.add_run("{{ store_name }}")
    r_store.bold = True
    r_store.font.size = Pt(13)

    p_addr = doc.add_paragraph("Địa chỉ: {{ store_address }}  |  ĐT: {{ store_phone }}")
    p_addr.paragraph_format.space_after = Pt(6)

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_title = p_title.add_run("PHIẾU BÁN HÀNG / HÓA ĐƠN BÁN LẺ")
    r_title.bold = True
    r_title.font.size = Pt(16)

    p_meta = doc.add_paragraph()
    p_meta.add_run("Số phiếu: {{ invoice_code }}   •   Ngày: {{ created_at_str }}\n")
    p_meta.add_run("Khách hàng: {{ customer_name }}   •   SĐT: {{ customer_phone }}")

    table = doc.add_table(rows=4, cols=6)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    headers = ["STT", "Tên hàng hóa", "ĐVT", "SL", "Đơn giá", "Thành tiền"]
    for idx, text in enumerate(headers):
        cell = table.rows[0].cells[idx]
        cell.text = ""
        run = cell.paragraphs[0].add_run(text)
        run.bold = True

    table.rows[1].cells[0].text = "{%tr for item in items %}"
    row_placeholders = [
        "{{ item.stt }}",
        "{{ item.name }}",
        "{{ item.unit }}",
        "{{ item.qty_str }}",
        "{{ item.unit_price_str }}",
        "{{ item.line_total_str }}",
    ]
    for idx, placeholder in enumerate(row_placeholders):
        table.rows[2].cells[idx].text = placeholder
    table.rows[3].cells[0].text = "{%tr endfor %}"

    p_totals = doc.add_paragraph()
    p_totals.paragraph_format.space_before = Pt(8)
    p_totals.add_run("Cộng tiền hàng: {{ subtotal_str }}\n")
    p_totals.add_run("Chiết khấu: {{ discount_str }}\n")
    p_totals.add_run("Thuế VAT ({{ vat_rate_str }}%): {{ vat_amount_str }}\n")
    r_grand = p_totals.add_run("TỔNG THANH TOÁN: {{ total_str }}\n")
    r_grand.bold = True
    r_grand.font.size = Pt(12)
    p_totals.add_run("Đã thanh toán: {{ paid_str }}   |   Còn nợ: {{ debt_str }}\n")
    r_words = p_totals.add_run("Bằng chữ: {{ total_in_words }}")
    r_words.italic = True

    p_note = doc.add_paragraph("Ghi chú: {{ note }}")
    p_note.paragraph_format.space_after = Pt(6)

    qr_tbl = doc.add_table(rows=1, cols=2)
    qr_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    qr_tbl.rows[0].cells[0].text = (
        "Thanh toán chuyển khoản VietQR:\n{{ bank_info }}\n\nKhách hàng ký nhận"
    )
    qr_tbl.rows[0].cells[1].text = "{{ vietqr_image }}\nNgười lập phiếu"

    doc.save(str(path))
    return path


def ensure_invoice_xlsx_template(
    path: Path = DEFAULT_INVOICE_XLSX_TEMPLATE,
    *,
    overwrite: bool = False,
) -> Path:
    """Create ``invoice_template.xlsx`` formatted for A4/A5 ``fitToWidth=1``."""
    if path.exists() and not overwrite:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "HoaDonBanLe"

    ws["A1"] = "CỬA HÀNG VẬT TƯ ĐIỆN NƯỚC"
    ws["A1"].font = Font(name="Calibri", size=13, bold=True)
    ws["A2"] = "Địa chỉ & Điện thoại"
    ws["A2"].font = Font(name="Calibri", size=10)

    ws.merge_cells("A3:F3")
    ws["A3"] = "PHIẾU BÁN HÀNG / HÓA ĐƠN BÁN LẺ"
    ws["A3"].font = Font(name="Calibri", size=15, bold=True)
    ws["A3"].alignment = Alignment(horizontal="center", vertical="center")

    ws["A5"] = "Số HĐ:"
    ws["A5"].font = Font(bold=True)
    ws["E5"] = "Ngày lập:"
    ws["E5"].font = Font(bold=True)

    ws["A6"] = "Khách hàng:"
    ws["A6"].font = Font(bold=True)
    ws["E6"] = "SĐT:"
    ws["E6"].font = Font(bold=True)

    thin = Side(style="thin", color="94A3B8")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    header_fill = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
    headers = ["STT", "Tên hàng hóa", "ĐVT", "Số lượng", "Đơn giá", "Thành tiền"]
    for col_idx, label in enumerate(headers, start=1):
        cell = ws.cell(row=9, column=col_idx, value=label)
        cell.font = Font(name="Calibri", size=11, bold=True)
        cell.fill = header_fill
        cell.border = border
        cell.alignment = Alignment(horizontal="center", vertical="center")

    widths = {"A": 6, "B": 38, "C": 10, "D": 11, "E": 15, "F": 18}
    for col_letter, width in widths.items():
        ws.column_dimensions[col_letter].width = width

    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0

    wb.save(str(path))
    return path


def ensure_debt_statement_docx_template(
    path: Path = DEFAULT_DEBT_DOCX_TEMPLATE,
    *,
    overwrite: bool = False,
) -> Path:
    """Create ``debt_statement_template.docx`` for contractor debt reconciliation."""
    if path.exists() and not overwrite:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = Document()
    for section in doc.sections:
        section.top_margin = Cm(1.5)
        section.bottom_margin = Cm(1.5)
        section.left_margin = Cm(1.8)
        section.right_margin = Cm(1.8)

    p_store = doc.add_paragraph()
    r_store = p_store.add_run("{{ store_name }}")
    r_store.bold = True
    r_store.font.size = Pt(13)
    doc.add_paragraph("Địa chỉ: {{ store_address }}  |  ĐT: {{ store_phone }}")

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_title = p_title.add_run("BẢNG ĐỐI CHIẾU CÔNG NỢ KHÁCH HÀNG / THỢ THẦU")
    r_title.bold = True
    r_title.font.size = Pt(14)

    p_info = doc.add_paragraph()
    p_info.add_run("Khách hàng / Thợ thầu: {{ customer_name }}\n")
    p_info.add_run("Số điện thoại: {{ customer_phone }}   •   Ngày lập: {{ generated_at_str }}\n")
    r_debt = p_info.add_run("TỔNG DƯ NỢ HIỆN TẠI: {{ total_debt_str }}")
    r_debt.bold = True

    table = doc.add_table(rows=4, cols=6)
    table.style = "Table Grid"
    headers = ["STT", "Số hóa đơn", "Ngày lập", "Tổng tiền", "Đã trả", "Còn nợ"]
    for idx, text in enumerate(headers):
        cell = table.rows[0].cells[idx]
        cell.text = ""
        run = cell.paragraphs[0].add_run(text)
        run.bold = True

    table.rows[1].cells[0].text = "{%tr for inv in invoices %}"
    row_placeholders = [
        "{{ inv.stt }}",
        "{{ inv.invoice_code }}",
        "{{ inv.created_at_str }}",
        "{{ inv.total_str }}",
        "{{ inv.paid_str }}",
        "{{ inv.remaining_str }}",
    ]
    for idx, placeholder in enumerate(row_placeholders):
        table.rows[2].cells[idx].text = placeholder
    table.rows[3].cells[0].text = "{%tr endfor %}"

    doc.add_paragraph("Bằng chữ tổng dư nợ: {{ total_debt_words }}")
    doc.save(str(path))
    return path


def ensure_all_templates(*, overwrite: bool = False) -> tuple[Path, Path, Path]:
    """Ensure all 3 default Office templates exist on disk."""
    return (
        ensure_invoice_docx_template(overwrite=overwrite),
        ensure_invoice_xlsx_template(overwrite=overwrite),
        ensure_debt_statement_docx_template(overwrite=overwrite),
    )


if __name__ == "__main__":
    p1, p2, p3 = ensure_all_templates(overwrite=True)
    print(f"Templates ready: {p1}, {p2}, {p3}")
