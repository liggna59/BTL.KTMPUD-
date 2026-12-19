"""Build Word (.docx), PowerPoint (.pptx), and Overleaf .zip deliverables for ET3260."""

from __future__ import annotations

import tempfile
import zipfile
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt, RGBColor
from pptx import Presentation
from pptx.dml.color import RGBColor as PptRGB
from pptx.util import Inches
from pptx.util import Pt as PptPt

DELIV_DIR = Path("deliverables")
REPORT_LATEX_DIR = DELIV_DIR / "report_latex"
SLIDES_LATEX_DIR = DELIV_DIR / "slides_latex"
SCREENSHOT_DIR = DELIV_DIR / "assets" / "screenshots"
FIGURES_DIR = DELIV_DIR / "assets" / "figures"
LOGO_HUST = DELIV_DIR / "assets" / "logo-hust.png"

REPORT_ZIP = DELIV_DIR / "Bao_Cao_BTL_ET3260_ElectroFlowPOS_Overleaf.zip"
SLIDES_ZIP = DELIV_DIR / "Slide_Thuyet_Trinh_ET3260_ElectroFlowPOS_Overleaf.zip"
REPORT_DOCX = DELIV_DIR / "Bao_Cao_BTL_ET3260_ElectroFlowPOS.docx"
SLIDES_PPTX = DELIV_DIR / "Slide_Thuyet_Trinh_ET3260_ElectroFlowPOS.pptx"


def pack_overleaf_zip(src_dir: Path, zip_path: Path) -> Path:
    """Package a LaTeX directory cleanly into an Overleaf-ready .zip archive."""
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(src_dir.rglob("*")):
            if file_path.is_file():
                rel = file_path.relative_to(src_dir).as_posix()
                zf.write(file_path, arcname=rel)
    return zip_path


def _generate_survey_charts(tmp_dir: Path) -> tuple[Path, Path]:
    """Render selected survey N=22 (Nghe An) and MoSCoW charts for Word and PowerPoint decks."""
    plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Segoe UI", "Arial"]
    plt.rcParams["axes.unicode_minus"] = False

    # Chart 1: 6 key context indicators (Real survey N=22, Hoang Mai - Quynh Luu, Nghe An)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.0), dpi=180)
    labels1 = ["Phần mềm", "Excel tự lập", "Sổ tay / giấy"]
    vals1 = [9.1, 50.0, 72.7]
    bars1 = ax1.barh(labels1, vals1, color="#00338D", height=0.52)
    ax1.set_xlim(0, 92)
    ax1.set_title("Công cụ quản lý hiện tại (%, chọn nhiều)", fontsize=10.8, fontweight="bold")
    ax1.bar_label(bars1, fmt="%.1f%%", padding=4, fontsize=9.5, fontweight="bold")
    ax1.tick_params(axis="both", labelsize=9.5)
    ax1.grid(axis="x", linestyle="--", alpha=0.4)

    labels2 = ["Mạng quầy yếu / k lắp", "Ngại Cloud hãng", "Mua đứt 1 lần"]
    vals2 = [36.4, 77.3, 95.5]
    bars2 = ax2.barh(labels2, vals2, color="#10B981", height=0.52)
    ax2.set_xlim(0, 114)
    ax2.set_title("Rào cản SaaS & Mô hình ưu tiên (%)", fontsize=10.8, fontweight="bold")
    ax2.bar_label(bars2, fmt="%.1f%%", padding=4, fontsize=9.5, fontweight="bold")
    ax2.tick_params(axis="both", labelsize=9.5)
    ax2.grid(axis="x", linestyle="--", alpha=0.4)
    fig.tight_layout()
    chart1 = tmp_dir / "survey_n22_nghe_an.png"
    fig.savefig(chart1)
    plt.close(fig)

    # Chart 2: 7 single-purpose MoSCoW decision bars (Real survey N=22, Nghe An)
    fig2, ax = plt.subplots(figsize=(9.8, 4.6), dpi=180)
    feats = [
        "Phân quyền đăng nhập RBAC UI",
        "Xuất bảng kê Excel kê khai thuế (F3)",
        "Sửa HĐ linh hoạt Lưu đè / -R1 (F5)",
        "Ghi & đối chiếu nợ thợ thầu (F3)",
        "Tìm hàng gõ không dấu [F2] (F1)",
        "Quy đổi ĐVT lớn – bán lẻ nhỏ (F4)",
        "Tính lãi thực theo giá vốn lúc bán",
    ]
    pcts = [22.7, 40.9, 54.5, 81.8, 86.4, 95.5, 100.0]
    colors = ["#94A3B8" if v < 40 else "#D97706" if v < 70 else "#00338D" for v in pcts]
    bars = ax.barh(feats, pcts, color=colors, height=0.58)
    ax.axvline(70, color="#BA0C2F", linestyle="--", linewidth=1.6, label="Ngưỡng Must-have 70%")
    ax.set_xlim(0, 116)
    ax.set_title(
        "Chọn lọc yêu cầu cốt lõi theo MoSCoW (N = 22, Nghệ An)",
        fontsize=11.5,
        fontweight="bold",
    )
    ax.set_xlabel("Tỷ lệ cửa hàng xác nhận nhu cầu / đánh giá mức 4–5 (%)", fontsize=9.8)
    ax.bar_label(bars, fmt="%.1f%%", padding=4, fontsize=9.5, fontweight="bold")
    ax.tick_params(axis="both", labelsize=9.8)
    ax.legend(loc="lower right", fontsize=9.2)
    ax.grid(axis="x", linestyle="--", alpha=0.4)
    fig2.tight_layout()
    chart2 = tmp_dir / "moscow_n22_nghe_an.png"
    fig2.savefig(chart2)
    plt.close(fig2)
    return chart1, chart2


def _add_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.style = "Table Grid"
    for c_idx, h in enumerate(headers):
        run = tbl.rows[0].cells[c_idx].paragraphs[0].add_run(h)
        run.bold = True
    for r_idx, row in enumerate(rows, start=1):
        for c_idx, val in enumerate(row):
            tbl.rows[r_idx].cells[c_idx].text = val


def _add_figure(doc: Document, img_path: Path, caption: str, width_cm: float = 15.0) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(img_path), width=Cm(width_cm))
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = cap.add_run(caption)
    r.italic = True
    r.font.size = Pt(10.5)


def build_word_report(out_docx: Path, chart1: Path, chart2: Path) -> Path:
    """Create the complete 7-chapter ET3260 Vietnamese Word report."""
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Cm(2.5)
        sec.bottom_margin = Cm(2.5)
        sec.left_margin = Cm(3.0)
        sec.right_margin = Cm(2.0)

    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(12)

    # HUST Cover Page
    for txt, sz, bold in (
        ("ĐẠI HỌC BÁCH KHOA HÀ NỘI", 15, True),
        ("TRƯỜNG ĐIỆN - ĐIỆN TỬ", 14, False),
    ):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(txt)
        r.bold = bold
        r.font.size = Pt(sz)

    if LOGO_HUST.exists():
        p_logo = doc.add_paragraph()
        p_logo.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_logo.add_run().add_picture(str(LOGO_HUST), width=Cm(3.2))

    for txt, sz, bold, color in (
        ("BÁO CÁO BÀI TẬP LỚN", 18, True, RGBColor(0, 51, 141)),
        ("ĐỀ TÀI:", 14, True, None),
        (
            "ELECTROFLOW POS — HỆ THỐNG QUẢN LÝ BÁN HÀNG, KHO\n"
            "VÀ HÓA ĐƠN NỘI BỘ CHO CỬA HÀNG VẬT TƯ ĐIỆN NƯỚC",
            16,
            True,
            RGBColor(0, 51, 141),
        ),
        ("Học phần: Kỹ thuật phần mềm ứng dụng (ET3260)", 13, False, None),
    ):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(txt)
        r.bold = bold
        r.font.size = Pt(sz)
        if color is not None:
            r.font.color.rgb = color

    _add_table(
        doc,
        ["Vai trò", "Họ và tên / MSSV"],
        [
            ["Giảng viên hướng dẫn", "TS. Phạm Doãn Tĩnh"],
            [
                "Sinh viên thực hiện",
                "Nguyễn Thị Linh Giang — 202414091\n"
                "Nguyễn Quỳnh Trang — 202414405\n"
                "Phạm Anh Quân — 202414325\n"
                "Hoàng Bá Tín — 202414398\n"
                "Nguyễn Gia Phong — 202414307\n"
                "Đặng Minh Tâm — 202414361",
            ],
        ],
    )
    p_date = doc.add_paragraph("\nHà Nội, tháng 12 năm 2026")
    p_date.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_page_break()

    # Preface
    doc.add_heading("LỜI NÓI ĐẦU", level=1)
    doc.add_paragraph(
        "Đồ án ElectroFlow POS v1.0 được nhóm sinh viên Trường Điện - Điện tử, Đại học Bách khoa "
        "Hà Nội thực hiện trong khuôn khổ học phần Kỹ thuật phần mềm ứng dụng (ET3260, Đề cương "
        "ngày 21/06/2026) dưới sự hướng dẫn của TS. Phạm Doãn Tĩnh. Hệ thống giải quyết trọn vẹn "
        "bài toán quản lý bán hàng, kho vật tư quy đổi ĐVT, công nợ thợ thầu FIFO, xuất hóa đơn "
        "Word/Excel kèm VietQR offline và bảng kê thuế sạch cho chủ cửa hàng điện nước trung niên."
    )

    # Chapter 1
    doc.add_heading(
        "CHƯƠNG 1. TỔNG QUAN ĐỀ TÀI, KỸ THUẬT HỆ THỐNG VÀ TIẾN TRÌNH PHÁT TRIỂN",
        level=1,
    )
    doc.add_paragraph(
        "Áp dụng ET3260 Chương I & II (CLO1, CLO2): khảo sát thực địa N=22 cửa hàng vật tư "
        "điện nước tại Thị xã Hoàng Mai – Huyện Quỳnh Lưu, Nghệ An cho thấy 72,7% vẫn ghi sổ "
        "giấy, 72,7% mất >= 5 phút hoặc thất lạc đơn cũ, 100% không tính được lãi thực, "
        "36,4% không có Internet ổn định tại quầy, 77,3% hộ gia đình tự bán và 95,5% chọn "
        "mô hình mua đứt một lần (77,3% chưa/không cần RBAC ở v1.0). Nhóm chọn mô hình Phát "
        "triển Tăng dần (M1–M4) kết hợp Bản mẫu và quản trị nhóm theo mô hình 4P / CD."
    )
    _add_figure(
        doc,
        chart1,
        "Hình 1.1: Khảo sát thực trạng và mô hình chi phí (N=22, Hoàng Mai - Quỳnh Lưu, Nghệ An)",
        15.0,
    )
    _add_figure(
        doc,
        chart2,
        "Hình 1.2: Phân loại tính năng theo phương pháp MoSCoW (N=22, Nghệ An)",
        14.5,
    )
    _add_figure(
        doc,
        FIGURES_DIR / "fig01_incremental_4p_process.png",
        "Hình 1.3: Kỹ thuật hệ thống, tiến trình Tăng dần + Bản mẫu (M1–M4) và quản trị 4P",
        15.5,
    )
    _add_table(
        doc,
        ["Nguyên tắc bất biến", "Cụ thể hóa trong ElectroFlow POS"],
        [
            [
                "1. Local-First & Bảo mật",
                "100% lưu cục bộ; Cloud tùy chọn chỉ tải tệp .efbak mã hóa AES-256-GCM.",
            ],
            [
                "2. Không RBAC UI v1.0",
                "Bỏ đăng nhập UI; chống xóa ở tầng DB (DENY DELETE / SQLite Triggers).",
            ],
            [
                "3. Snapshot Giá vốn",
                "Chụp cứng cost_price_at_sale vào invoice_items tại thời điểm bán.",
            ],
            [
                "4. Tách pháp lý hóa đơn",
                "Tiêu đề PHIẾU BÁN HÀNG / HÓA ĐƠN BÁN LẺ; thuế xuất Excel 2 Sheet & XML.",
            ],
            [
                "5. Decimal + ACID + Lock-Safe",
                "Cấm float; xuất Word/Excel sau COMMIT và bắt PermissionError lưu _HHMMSS.",
            ],
        ],
    )

    # Chapter 2
    doc.add_heading("CHƯƠNG 2. PHÂN TÍCH HỆ THỐNG: CHỨC NĂNG, DỮ LIỆU VÀ HÀNH VI", level=1)
    doc.add_paragraph(
        "Áp dụng ET3260 Chương IV & Slide Chương 2a (CLO2, CLO3): xây dựng Sơ đồ Use Case "
        "tổng quát (6 ca sử dụng UC1–UC6 trực diện với 4 tác nhân), Biểu đồ phân cấp "
        "chức năng (BPC 3 mức), DFD Mức 0 và Mức 1 phân tách Luồng giao tác (F1, F4, F5) "
        "với Luồng biến đổi (F2, F3), 3 PSpec lõi, 2 Bảng quyết định, Từ điển dữ liệu và "
        "hai Sơ đồ luồng hoạt động (Activity Swimlane) cho chốt đơn ACID & sửa hóa đơn -R1."
    )
    ch2_figs = (
        ("fig02_bpc_hierarchy.png", "BPC 3 mức (bao hàm tĩnh, khớp 5 menu MainWindow)"),
        ("fig03_usecase_overview.png", "Sơ đồ Use Case tổng quát hệ thống ElectroFlow POS v1.0"),
        ("fig04_dfd_level0_context.png", "DFD Mức 0 (Ngữ cảnh) — Tiến trình 0 và 4 tác nhân"),
        ("fig05_dfd_level1_top.png", "DFD Mức 1 — tách Luồng giao tác ACID & Luồng biến đổi"),
        ("fig06_activity_pos_acid_export.png", "Luồng lập hóa đơn ACID, Snapshot & chống khóa tệp"),
        ("fig07_activity_revision_fifo.png", "Luồng sửa/hủy hóa đơn (-R1 / Lưu đè) & gạch nợ FIFO"),
        (
            "fig08_state_transitions.png",
            "Chuyển trạng thái record_status, payment_status, bản quyền",
        ),
    )
    for idx, (fname, cap) in enumerate(ch2_figs, start=1):
        _add_figure(doc, FIGURES_DIR / fname, f"Hình 2.{idx}: {cap}", 15.5)

    # Chapter 3
    doc.add_heading("CHƯƠNG 3. THIẾT KẾ CSDL QUAN HỆ 3NF, ĐẠI SỐ QUAN HỆ VÀ XML", level=1)
    doc.add_paragraph(
        "Áp dụng ET3260 Chương III & Slide Chương 3b: thiết kế ERD gồm 10 bảng chuẩn 3NF "
        "(categories, products, product_units, customers, invoices, invoice_items, "
        "stock_movements, debt_payments, app_settings, audit_logs) kèm chứng minh "
        "1NF -> 2NF -> 3NF, giải trình ngoại lệ có chủ đích Snapshot Pattern cho "
        "cost_price_at_sale, biểu thức Đại số quan hệ (chọn, chiếu, kết nối) và "
        "mô hình cây XML <BangKeBanRa version='1.0'>."
    )
    _add_figure(
        doc,
        FIGURES_DIR / "fig09_erd_database_3nf.png",
        "Hình 3.1: Sơ đồ thực thể liên kết (ERD 10 bảng quan hệ chuẩn 3NF) ElectroFlowDB",
        15.5,
    )
    _add_figure(
        doc,
        FIGURES_DIR / "fig10_3nf_normalization_xml.png",
        "Hình 3.2: Phép tách chuẩn hóa UNF -> 1NF -> 2NF -> 3NF và cây XML <BangKeBanRa>",
        15.5,
    )

    # Chapter 4
    doc.add_heading("CHƯƠNG 4. THIẾT KẾ HỆ THỐNG: KIẾN TRÚC, MÔ-ĐUN HÓA VÀ GIAO DIỆN", level=1)
    doc.add_paragraph(
        "Áp dụng ET3260 Chương V & Slide Chương 2b (CLO4): kiến trúc phân lớp 4 tầng "
        "(UI PySide6 -> Services & Pure Python Core Zero I/O -> Dual-Repo & Infra -> "
        "Persistence/Templates) và Lược đồ cấu trúc chương trình (Structured Design); đạt "
        "Cố kết thủ tục rõ ràng (Cao), Tương liên dữ liệu qua DTO bất biến (Thấp) và "
        "Che giấu thông tin. Giao diện tuân thủ 3 Quy tắc vàng với QSS >= 14px."
    )
    _add_figure(
        doc,
        FIGURES_DIR / "fig11_system_architecture_4tier.png",
        "Hình 4.1: Kiến trúc phân lớp 4 tầng và ranh giới che giấu thông tin",
        15.5,
    )
    _add_figure(
        doc,
        FIGURES_DIR / "fig12_structured_design_chart.png",
        "Hình 4.2: Lược đồ cấu trúc chương trình (Structured Design chuyển từ DFD)",
        15.5,
    )
    _add_figure(
        doc,
        SCREENSHOT_DIR / "01_pos_ban_hang.png",
        "Hình 4.3: Giao diện Bán hàng [F1] với tìm kiếm không dấu [F2] và phím tắt",
        15.0,
    )
    _add_figure(
        doc,
        SCREENSHOT_DIR / "02_pos_gia_von_ctrl_h.png",
        "Hình 4.4: Màn hình Bán hàng khi bật [Ctrl+H] hiển thị Giá vốn & Lãi",
        15.0,
    )

    # Chapter 5
    doc.add_heading("CHƯƠNG 5. HIỆN THỰC HÓA SQL (DDL/DML/DCL) VÀ CÁC PHÂN HỆ CHỨC NĂNG", level=1)
    doc.add_paragraph(
        "Áp dụng ET3260 Chương VI (CLO4, CLO5): cài đặt đầy đủ DDL (10 bảng + 7 chỉ mục "
        "IX_*), DML (ACID Transaction qua IUnitOfWork với 100% Parameterized Queries ?) và "
        "DCL (DENY DELETE trên 4 bảng lịch sử tài chính ở SQL Server và 4 Trigger "
        "DELETE_FORBIDDEN trên SQLite WAL)."
    )
    _add_figure(
        doc,
        FIGURES_DIR / "fig13_security_efbak_ed25519_dcl.png",
        "Hình 5.1: Bảo vệ bất biến DCL/Trigger, mã hóa .efbak AES-256-GCM và bản quyền Ed25519",
        15.5,
    )
    _add_figure(
        doc,
        SCREENSHOT_DIR / "03_kho_hang_vat_tu.png",
        "Hình 5.2: Màn hình Kho hàng (F4) cảnh báo đỏ tồn kho thấp VAN-MH-27",
        15.0,
    )
    _add_figure(
        doc,
        SCREENSHOT_DIR / "04_lich_su_hoa_don_r1.png",
        "Hình 5.3: Màn hình Hóa đơn cũ (F5) với bản REPLACED và bản sửa -R1 ACTIVE",
        15.0,
    )
    _add_figure(
        doc,
        SCREENSHOT_DIR / "05_thue_loi_nhuan_cong_no.png",
        "Hình 5.4: Màn hình Thuế, Lợi nhuận gộp và Gạch nợ FIFO (F3)",
        15.0,
    )
    _add_figure(
        doc,
        SCREENSHOT_DIR / "06_sao_luu_ban_quyen.png",
        "Hình 5.5: Màn hình Sao lưu .efbak AES-256-GCM và Bản quyền Ed25519",
        15.0,
    )
    _add_figure(
        doc,
        SCREENSHOT_DIR / "07_che_do_chi_doc.png",
        "Hình 5.6: Giao diện chuyển Chế độ Chỉ đọc khi khóa Ed25519 bị chỉnh sửa 1 byte",
        15.0,
    )
    _add_figure(
        doc,
        SCREENSHOT_DIR / "08_mau_hoa_don_vietqr.png",
        "Hình 5.7: Mẫu Phiếu bán hàng / Hóa đơn bán lẻ tích hợp VietQR Offline EMVCo",
        13.5,
    )

    # Chapter 6
    doc.add_heading("CHƯƠNG 6. LẬP TRÌNH PHÒNG NGỪA, KIỂM THỬ 4 CẤP ĐỘ VÀ ĐÓNG GÓI", level=1)
    _add_table(
        doc,
        ["Cấp độ kiểm thử", "Tệp kiểm thử", "Kết quả", "Phạm vi kiểm chứng"],
        [
            [
                "1. Unit (White-box)",
                "test_core_logic.py, test_dual_repositories.py",
                "25 PASS",
                "Zero I/O, 5.000 mã <50ms, Decimal, Undo 50 bước, ROLLBACK, Trigger DELETE",
            ],
            [
                "2. Integration",
                "test_db_and_export.py",
                "6 PASS",
                "F1-F5 ACID, -R1, Word/Excel + VietQR + PermissionError, "
                "Thuế 2 Sheet, XML, FIFO, .efbak",
            ],
            [
                "3. System (Black-box UI)",
                "test_ui_screens.py, test_e2e_security_ui.py",
                "17 PASS",
                "QSS >=14px, phím tắt F1..F9, double-submit guard, "
                "ERR_DEBT_NO_CUSTOMER, Read-Only",
            ],
            [
                "4. Field Testing",
                "Kế hoạch thực địa tại cửa hàng",
                "Sẵn sàng",
                "Đóng gói ElectroFlowPOS.exe (188,73 MB, 0 keygen, smoke EXIT=0)",
            ],
        ],
    )
    _add_figure(
        doc,
        FIGURES_DIR / "fig14_testing_4levels_git_8steps.png",
        "Hình 6.1: Kiểm thử 4 cấp độ, chu trình gỡ rối và quy trình Git 8 bước",
        15.5,
    )

    # Chapter 7
    doc.add_heading("CHƯƠNG 7. KẾT LUẬN, ĐỐI CHIẾU CLO1--CLO5 VÀ HƯỚNG PHÁT TRIỂN", level=1)
    _add_table(
        doc,
        ["Chuẩn đầu ra", "Nội dung Đề cương ET3260", "Minh chứng đạt được"],
        [
            [
                "CLO1",
                "Giai đoạn, mô hình tiến trình & quản trị dự án",
                "Tăng dần 4 Milestone (M1-M4), 4P/CD, Git 8 bước",
            ],
            [
                "CLO2",
                "Thu thập, phân tích yêu cầu chức năng, dữ liệu, hành vi",
                "Khảo sát N=22 (Nghệ An), MoSCoW, 5 nguyên tắc bất biến, F1-F5",
            ],
            [
                "CLO3",
                "Phân tích mô hình chức năng, dữ liệu, hành vi",
                "BPC 3 mức, DFD 0/1, PSpec, 2 Bảng quyết định, Từ điển DL, Trạng thái",
            ],
            [
                "CLO4",
                "Thiết kế CSDL 3NF, kiến trúc chương trình & UI",
                "ERD 10 bảng 3NF + Snapshot, Đại số QH, XML, Kiến trúc 4 tầng, 3 Quy tắc vàng",
            ],
            [
                "CLO5",
                "Sử dụng SQL & báo cáo, thuyết trình chuyên nghiệp",
                "SQL DDL/DML/DCL (DENY DELETE), 48/48 test xanh, Báo cáo & Slide HUST",
            ],
        ],
    )

    doc.add_heading("Phụ lục: Phân công 6 thành viên & Phiếu phản hồi sau dùng thử v1.0", level=2)
    _add_table(
        doc,
        ["Thành viên", "MSSV", "GitHub", "Nhánh & Phân hệ đảm nhận"],
        [
            [
                "Nguyễn Thị Linh Giang",
                "202414091",
                "liggna59",
                "feature/core-domain-pos-f1: Trưởng nhóm CD, Core Zero-I/O & F1",
            ],
            [
                "Nguyễn Quỳnh Trang",
                "202414405",
                "cien1710",
                "feature/database-3nf-inventory-f4: CSDL 3NF, Dual-Repo & Kho F4",
            ],
            [
                "Phạm Anh Quân",
                "202414325",
                "phamquan-7706",
                "feature/export-office-vietqr-f2: Xuất Word/Excel & VietQR F2",
            ],
            [
                "Hoàng Bá Tín",
                "202414398",
                "hoangbatin12072006-stack",
                "feature/ui-pyside6-pos-inventory: UI PySide6, QSS, POS & Kho",
            ],
            [
                "Nguyễn Gia Phong",
                "202414307",
                "phongnguyen02",
                "feature/revision-f5-tax-fifo-f3: Sửa -R1 (F5), Thuế & FIFO (F3)",
            ],
            [
                "Đặng Minh Tâm",
                "202414361",
                "DMTam27",
                "feature/security-testing-packaging: Bảo mật, 48 Test & Đóng gói",
            ],
        ],
    )
    doc.add_paragraph(
        "Phiếu phản hồi sau thử nghiệm v1.0 (để trống chờ Field Test 2 tuần tại Hoàng Mai – "
        "Quỳnh Lưu, Nghệ An; không điền số liệu giả định):"
    )
    _add_table(
        doc,
        ["STT", "Hạng mục đánh giá sau dùng thử v1.0", "Điểm (1-5)", "Thời gian đo", "Ghi chú"],
        [
            ["1", "Tốc độ lập đơn 10-15 món so với sổ giấy", "", "", ""],
            ["2", "Độ dễ đọc cỡ chữ >= 14px và tổng tiền 30px", "", "", ""],
            ["3", "Tiện dụng phím tắt F1..F9 / Ctrl+Z / Ctrl+H", "", "", ""],
            ["4", "Độ chính xác quy đổi ĐVT, giá vốn, nợ FIFO", "", "", ""],
            ["5", "Đề xuất điều chỉnh ưu tiên cho bản v2.0", "", "", ""],
        ],
    )

    out_docx.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_docx))
    return out_docx


def _ppt_header(slide, title_text: str, page_no: int) -> None:
    navy = PptRGB(0, 51, 141)
    gray = PptRGB(100, 116, 139)
    white = PptRGB(255, 255, 255)

    bar = slide.shapes.add_shape(1, Inches(0), Inches(0), Inches(13.333), Inches(0.85))
    bar.fill.solid()
    bar.fill.fore_color.rgb = navy
    bar.line.fill.background()
    tf = bar.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = title_text
    p.font.name = "Segoe UI"
    p.font.size = PptPt(22)
    p.font.bold = True
    p.font.color.rgb = white

    foot = slide.shapes.add_textbox(Inches(0.4), Inches(7.1), Inches(12.5), Inches(0.35))
    fp = foot.text_frame.paragraphs[0]
    fp.text = (
        f"ElectroFlow POS v1.0  |  ET3260 — Trường Điện - Điện tử, ĐHBK Hà Nội  |  "
        f"Slide {page_no}/30"
    )
    fp.font.size = PptPt(10)
    fp.font.color.rgb = gray


def _ppt_bullets(
    slide,
    left: float,
    top: float,
    w: float,
    h: float,
    heading: str,
    items: list[str],
    color: PptRGB,
) -> None:
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    p0 = tf.paragraphs[0]
    p0.text = heading
    p0.font.size = PptPt(16)
    p0.font.bold = True
    p0.font.color.rgb = color
    for line in items:
        p = tf.add_paragraph()
        p.text = f"• {line}"
        p.font.size = PptPt(13.5)
        p.space_before = PptPt(6)


def build_powerpoint_deck(out_pptx: Path, chart1: Path, chart2: Path) -> Path:
    """Create the 30-slide 16:9 ET3260 PowerPoint presentation matching the Beamer deck."""
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    navy = PptRGB(0, 51, 141)
    red = PptRGB(186, 12, 47)
    white = PptRGB(255, 255, 255)

    # Slide 1: Cover
    s1 = prs.slides.add_slide(blank)
    bg = s1.shapes.add_shape(1, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    bg.fill.solid()
    bg.fill.fore_color.rgb = navy
    bg.line.fill.background()
    if LOGO_HUST.exists():
        s1.shapes.add_picture(str(LOGO_HUST), Inches(0.8), Inches(0.7), width=Inches(1.1))
    tb = s1.shapes.add_textbox(Inches(0.8), Inches(2.0), Inches(11.7), Inches(4.5))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = (
        "ELECTROFLOW POS — HỆ THỐNG QUẢN LÝ BÁN HÀNG, KHO & HÓA ĐƠN NỘI BỘ\n"
        "CHO CỬA HÀNG VẬT TƯ ĐIỆN NƯỚC"
    )
    p.font.size = PptPt(28)
    p.font.bold = True
    p.font.color.rgb = white
    for sub, sz in (
        ("Học phần: Kỹ thuật phần mềm ứng dụng (ET3260) — GVHD: TS. Phạm Doãn Tĩnh", 18),
        (
            "Nhóm SV: Nguyễn Thị Linh Giang (202414091) • Nguyễn Quỳnh Trang (202414405)\n"
            "Phạm Anh Quân (202414325) • Hoàng Bá Tín (202414398) • "
            "Nguyễn Gia Phong (202414307) • Đặng Minh Tâm (202414361)",
            14,
        ),
        ("Trường Điện - Điện tử, Đại học Bách khoa Hà Nội — Hà Nội, 12-2026", 14),
    ):
        sp = tf.add_paragraph()
        sp.text = sub
        sp.font.size = PptPt(sz)
        sp.font.color.rgb = white
        sp.space_before = PptPt(16)

    # Helper for text/table/image slides (Slides 2..22)
    def text_slide(
        no: int,
        title: str,
        left_h: str,
        left_i: list[str],
        right_h: str,
        right_i: list[str],
    ) -> None:
        sl = prs.slides.add_slide(blank)
        _ppt_header(sl, title, no)
        _ppt_bullets(sl, 0.5, 1.15, 5.9, 5.6, left_h, left_i, navy)
        _ppt_bullets(sl, 6.8, 1.15, 5.9, 5.6, right_h, right_i, red)

    text_slide(
        2,
        "Nội Dung Trình Bày (Bám Sát Đề Cương ET3260)",
        "Phần 1 — Đặt vấn đề & Phân tích",
        [
            "1. Thực trạng, Khảo sát N=22 (Nghệ An) & Tiến trình Tăng dần (Ch.I-II)",
            "2. Phân tích: BPC, Use Case, DFD 0/1, Activity, Trạng thái, PSpec (Ch.IV)",
            "3. Thiết kế CSDL 10 bảng 3NF, Đại số QH & XML (Ch.III)",
        ],
        "Phần 2 — Kiến trúc, Hiện thực & Kiểm thử",
        [
            "4. Kiến trúc 4 tầng, Cố kết/Tương liên & 3 Quy tắc vàng UI (Ch.V)",
            "5. Hiện thực SQL (DDL/DML/DCL) & 4 Demo giao diện thực tế (Ch.VI)",
            "6. Phòng ngừa, Kiểm thử 4 cấp độ (48/48 PASS) & Đóng gói .exe",
        ],
    )
    text_slide(
        3,
        "Thực Trạng Vận Hành & 5 Nguyên Tắc Bất Biến",
        "Hạn chế của quản lý truyền thống",
        [
            "Danh mục đa ĐVT & biến động giá: nhập cuộn/hộp, bán lẻ mét/cái; "
            "giá đồng/nhựa đổi liên tục gây sai lệch lãi thực.",
            "Sai sót khi lập đơn dài: đơn thợ thầu 10–15 món ghi tay dễ cộng nhầm tiền "
            "hoặc nhập trùng mặt hàng.",
            "Khó tra cứu & sửa đơn cũ: mất nhiều thời gian lục sổ giấy khi thợ đổi trả "
            "vật tư hoặc đối chiếu công nợ.",
            "Rào cản phần mềm SaaS: mạng tại quầy không ổn định; chủ hộ ngại phí "
            "thuê bao tháng và lộ doanh thu Cloud.",
        ],
        "5 Nguyên tắc bất biến ElectroFlow POS",
        [
            "1. Local-First: Dữ liệu nội bộ; Cloud chỉ tải .efbak AES-256-GCM.",
            "2. Không RBAC UI v1.0; chặn xóa ở DB (DENY DELETE / Trigger).",
            "3. Snapshot Pattern: Chụp cứng cost_price_at_sale lúc bán.",
            "4. Tiêu đề PHIẾU BÁN HÀNG / HÓA ĐƠN BÁN LẺ; thuế xuất 2 Sheet & XML.",
            "5. Decimal + ACID + xuất file sau COMMIT (bắt PermissionError).",
        ],
    )
    text_slide(
        4,
        "Chân Dung Người Dùng & Biện Luận Phạm Vi v1.0",
        "Đối tượng sử dụng & BPE",
        [
            "Chủ hộ gia đình trực tiếp đứng quầy: độ tuổi trung niên tại Hoàng Mai – "
            "Quỳnh Lưu (Nghệ An), thao tác máy tính cơ bản.",
            "Ưu tiên nhìn rõ & phím tắt nhanh: PySide6 cổ điển cỡ chữ >= 14px, "
            "tổng tiền 30px tách dấu chấm, phím tắt F1–F9 cố định.",
            "Vận hành độc lập 100% Offline: không phụ thuộc Internet hay máy quét "
            "mã vạch tại quầy.",
        ],
        "Biện luận bỏ RBAC UI & Tách v2.0",
        [
            "Tối giản cho mô hình 1 máy quầy: bỏ màn hình đăng nhập phân quyền trên UI "
            "để mở máy bán hàng tức thì.",
            "Bảo vệ bất biến ở tầng CSDL: dùng DCL DENY DELETE và SQLite Trigger "
            "chặn tuyệt đối lệnh xóa lịch sử tài chính.",
            "Mở sẵn cổng nối v2.0: chuẩn hóa nhập kho Excel 7 cột để sẵn sàng tích hợp "
            "AI OCR đọc ảnh báo giá Zalo.",
        ],
    )

    # Slide 5: Chart 1
    s5 = prs.slides.add_slide(blank)
    _ppt_header(s5, "Khảo Sát Thực Địa Nghệ An (N=22): Thực Trạng & Mô Hình Ưu Tiên", 5)
    s5.shapes.add_picture(str(chart1), Inches(0.6), Inches(1.2), width=Inches(12.1))
    _ppt_bullets(
        s5,
        0.6,
        5.9,
        12.1,
        1.1,
        "Kết luận",
        [
            "Dữ liệu thực địa định hình kiến trúc Desktop Local-First 100% Offline và bản quyền "
            "mua đứt (phản hồi sau dùng thử v1.0 để trống chờ Field Test).",
        ],
        navy,
    )

    # Slide 6: Chart 2
    s6 = prs.slides.add_slide(blank)
    _ppt_header(s6, "Chọn Lọc Yêu Cầu Cốt Lõi Theo MoSCoW (N=22)", 6)
    s6.shapes.add_picture(str(chart2), Inches(1.0), Inches(1.05), width=Inches(11.3))

    def fig_slide(no: int, title: str, fname: str) -> None:
        sl = prs.slides.add_slide(blank)
        _ppt_header(sl, title, no)
        # 16:9 figure fitted between header (1.0in) and footer (7.05in), centred horizontally
        pic_h = 5.95
        pic_w = pic_h * 16 / 9
        sl.shapes.add_picture(
            str(FIGURES_DIR / fname),
            Inches((13.333 - pic_w) / 2),
            Inches(1.0),
            height=Inches(pic_h),
        )

    fig_slide(
        7,
        "Kỹ Thuật Hệ Thống, Tiến Trình Tăng Dần (M1–M4) & Quản Trị 4P",
        "fig01_incremental_4p_process.png",
    )
    for no, title, fname in (
        (8, "Biểu Đồ Phân Cấp Chức Năng (BPC 3 Mức — Khớp 5 Menu)", "fig02_bpc_hierarchy.png"),
        (9, "Sơ Đồ Use Case Tổng Quát Hệ Thống ElectroFlow POS", "fig03_usecase_overview.png"),
        (10, "Biểu Đồ Luồng Dữ Liệu Mức 0 (Context Diagram)", "fig04_dfd_level0_context.png"),
        (11, "Biểu Đồ Luồng Dữ Liệu Mức 1 (Tách Giao Tác / Biến Đổi)", "fig05_dfd_level1_top.png"),
        (
            12,
            "Luồng Hoạt Động Lập Hóa Đơn ACID, Snapshot & Chống Khóa Tệp",
            "fig06_activity_pos_acid_export.png",
        ),
        (
            13,
            "Luồng Hoạt Động Sửa/Hủy HĐ Cũ (-R1 / Lưu Đè) & Gạch Nợ FIFO",
            "fig07_activity_revision_fifo.png",
        ),
        (
            14,
            "Biểu Đồ Chuyển Trạng Thái (Hóa Đơn, Công Nợ, Bản Quyền)",
            "fig08_state_transitions.png",
        ),
    ):
        fig_slide(no, title, fname)
    text_slide(
        15,
        "Đặc Tả Tiến Trình (PSpec) & Hai Bảng Quyết Định",
        "Bảng quyết định 1 (Trùng hàng POS)",
        [
            "Khóa trùng: (product_id, unit_name). Khác ĐVT -> thêm dòng hợp lệ.",
            "Trùng ĐVT -> bật DuplicateItemDialog: [Enter] Cộng gộp SL (lưu Undo) / [Esc] Bỏ qua.",
        ],
        "Bảng quyết định 2 (Sửa / Hủy HĐ F5)",
        [
            "Lưu đè: không cho xóa bớt dòng hàng; cập nhật tồn kho theo delta.",
            "Tạo bản mới (-R1, mặc định): chuyển cũ -> REPLACED, hoàn 100%, "
            "giữ cost_price_at_sale.",
            "Hủy đơn: chuyển CANCELLED (cấm DELETE), hoàn 100% kho & nợ.",
        ],
    )
    fig_slide(
        16,
        "Sơ Đồ Thiết Kế CSDL Vật Lý 10 Bảng Chuẩn 3NF (ERD)",
        "fig09_erd_database_3nf.png",
    )
    fig_slide(
        17,
        "Phép Tách Chuẩn Hóa UNF -> 1NF -> 2NF -> 3NF & Cây XML Thuế",
        "fig10_3nf_normalization_xml.png",
    )
    text_slide(
        18,
        "Chứng Minh Chuẩn Hóa 3NF & Ngoại Lệ Snapshot Pattern",
        "Chứng minh 1NF -> 2NF -> 3NF",
        [
            "1NF: Thuộc tính nguyên tố; tách dòng hàng & ĐVT quy đổi sang bảng riêng.",
            "2NF: Toàn bộ dùng khóa chính đơn (Surrogate PK) -> không phụ thuộc bộ phận.",
            "3NF: Tách categories, customers -> loại bỏ phụ thuộc bắc cầu & 4 dị thường.",
        ],
        "Giải trình ngoại lệ Snapshot Pattern",
        [
            "cost_price_at_sale lưu giá vốn tại thời điểm bán (point-in-time).",
            "Độc lập ngữ nghĩa với products.current_cost thay đổi về sau.",
            "Đảm bảo báo cáo lãi gộp các tháng trước không bị sai lệch.",
        ],
    )
    text_slide(
        19,
        "Đại Số Quan Hệ & Mô Hình Dữ Liệu XML (Ch.III)",
        "Biểu thức Đại số quan hệ cốt lõi",
        [
            "Hàng sắp hết: pi_{sku,name,stock}(sigma_{status='ACTIVE' & stock<=min}(products)).",
            "Dòng bán hiệu lực: sigma_{record_status='ACTIVE'}(invoices) |><| invoice_items.",
            "Gạch nợ FIFO: sigma_{customer_id=c & status='ACTIVE' & UNPAID/PARTIAL}(invoices).",
        ],
        "Mô hình XML Thuế (<BangKeBanRa>)",
        [
            "Xuất UTF-8 chuẩn <BangKeBanRa version='1.0' kyKeKhai='YYYY-MM'> bằng lxml.",
            "Gồm <ThongTinCuaHang>, <TongHop> và <DanhSachChungTu> (chỉ HĐ ACTIVE).",
            "Tuyệt đối không chứa cost_price_at_sale hay lợi nhuận nội bộ.",
        ],
    )
    fig_slide(
        20,
        "Kiến Trúc Hệ Thống Phân Lớp 4 Tầng & Che Giấu Thông Tin",
        "fig11_system_architecture_4tier.png",
    )
    fig_slide(
        21,
        "Lược Đồ Cấu Trúc Chương Trình (Structured Design từ DFD)",
        "fig12_structured_design_chart.png",
    )
    text_slide(
        22,
        "Giao Diện PySide6 Theo 3 Quy Tắc Vàng (Slide Ch.2b)",
        "1. Điều khiển & 2. Giảm gánh nặng ghi nhớ",
        [
            "CartHistory Undo/Redo 50 bước (Ctrl+Z / Ctrl+Y).",
            "Phím [Ctrl+H] ẩn/hiện cột Giá vốn & Lãi (mặc định ẨN).",
            "Tìm không dấu [F2] <50ms, xổ 15 gợi ý + giá + tồn + kệ; QStatusBar cố định phím tắt.",
        ],
        "3. Nhất quán toàn cục cho người trung niên",
        [
            "Sidebar trái cố định 5 nút lớn (17px), 100% tiếng Việt thuần túy.",
            "Tệp QSS theme.qss ép toàn bộ font-size >= 14px (nền 15px).",
            "Tổng tiền #totalLabel cỡ 30px màu đỏ sẫm #8b0000, phân cách dấu chấm (136.000 đ).",
        ],
    )
    text_slide(
        23,
        "Hiện Thực Hóa SQL (DDL, DML, DCL) & Dual-Repository",
        "SQL Server DCL & SQLite WAL Triggers",
        [
            "DDL: 10 bảng 3NF + CHECK + UNIQUE + FOREIGN KEY + 7 chỉ mục IX_*.",
            "SQL Server DCL: DENY DELETE trên invoices, invoice_items, "
            "stock_movements, audit_logs.",
            "SQLite WAL: PRAGMA foreign_keys=ON, journal_mode=WAL + 4 Trigger DELETE_FORBIDDEN.",
        ],
        "DML ACID & 100% Parameterized Queries (?)",
        [
            "Cả pyodbc và sqlite3 dùng chung placeholder ? (chống SQL Injection 100%).",
            "Bọc toàn bộ ghi/sửa trong with uow: (COMMIT khi sạch, ROLLBACK khi lỗi).",
            "SQLite lưu Decimal dạng TEXT, lọc số qua CAST(col AS REAL).",
        ],
    )
    fig_slide(
        24,
        "An Toàn Dữ Liệu: DCL Chống Xóa, Mã Hóa .efbak & Bản Quyền Ed25519",
        "fig13_security_efbak_ed25519_dcl.png",
    )

    def demo_slide(no: int, title: str, img1: Path, cap1: str, img2: Path, cap2: str) -> None:
        sl = prs.slides.add_slide(blank)
        _ppt_header(sl, title, no)
        sl.shapes.add_picture(str(img1), Inches(0.45), Inches(1.15), width=Inches(6.05))
        sl.shapes.add_picture(str(img2), Inches(6.8), Inches(1.15), width=Inches(6.05))
        for x, cap in ((0.45, cap1), (6.8, cap2)):
            tb = sl.shapes.add_textbox(Inches(x), Inches(6.45), Inches(6.05), Inches(0.5))
            p = tb.text_frame.paragraphs[0]
            p.text = cap
            p.font.size = PptPt(12)
            p.font.bold = True

    demo_slide(
        25,
        "Demo 1: Bán Hàng Tại Quầy (F1) & Bật/Tắt Giá Vốn [Ctrl+H]",
        SCREENSHOT_DIR / "01_pos_ban_hang.png",
        "Tìm không dấu '27 pvc' [F2], tổng tiền 30px đỏ sẫm, nút F8/F9",
        SCREENSHOT_DIR / "02_pos_gia_von_ctrl_h.png",
        "Bấm [Ctrl+H] mở cột Giá vốn & Lãi gộp tức thì trên giỏ hàng",
    )
    demo_slide(
        26,
        "Demo 2: Kho Hàng Cảnh Báo Tồn Thấp (F4) & Sửa Hóa Đơn -R1 (F5)",
        SCREENSHOT_DIR / "03_kho_hang_vat_tu.png",
        "Màn hình Kho (F4): highlight đỏ mặt hàng sắp hết VAN-MH-27",
        SCREENSHOT_DIR / "04_lich_su_hoa_don_r1.png",
        "Màn hình Hóa đơn cũ (F5): bản REPLACED, bản sửa -R1 & chi tiết Snapshot",
    )

    # Slide 27 (different aspect ratios for report & portrait invoice preview)
    s23 = prs.slides.add_slide(blank)
    _ppt_header(s23, "Demo 3: Thuế, Lãi Gộp, FIFO (F3) & Hóa Đơn VietQR (F2)", 27)
    s23.shapes.add_picture(
        str(SCREENSHOT_DIR / "05_thue_loi_nhuan_cong_no.png"),
        Inches(0.4),
        Inches(1.2),
        width=Inches(7.4),
    )
    s23.shapes.add_picture(
        str(SCREENSHOT_DIR / "08_mau_hoa_don_vietqr.png"),
        Inches(8.1),
        Inches(1.05),
        height=Inches(5.7),
    )

    demo_slide(
        28,
        "Demo 4: Sao Lưu Mã Hóa (.efbak) & Bản Quyền Ed25519",
        SCREENSHOT_DIR / "06_sao_luu_ban_quyen.png",
        "Cấu hình VietQR, Sao lưu AES-256-GCM & Khóa hợp lệ theo MachineID",
        SCREENSHOT_DIR / "07_che_do_chi_doc.png",
        "Sửa 1 byte license.key -> Banner đỏ Read-Only, khóa nút ghi dữ liệu",
    )

    fig_slide(
        29,
        "Chiến Lược Kiểm Thử 4 Cấp Độ, Gỡ Rối & Quy Trình Git 8 Bước",
        "fig14_testing_4levels_git_8steps.png",
    )
    text_slide(
        30,
        "Phòng Ngừa, Kiểm Thử 4 Cấp Độ (48/48 PASS) & Đóng Gói .EXE",
        "Kết quả Kiểm thử 4 cấp độ & Ruff",
        [
            "Mức 1 (Unit White-box): 25 PASS (Zero I/O, 5.000 mã <50ms, Decimal, Trigger DELETE).",
            "Mức 2 (Integration): 6 PASS (ACID ROLLBACK, -R1, Word/Excel + PermissionError, FIFO).",
            "Mức 3 (System E2E UI): 17 PASS (pytest-qt F1..F9, ERR_DEBT_NO_CUSTOMER, Read-Only).",
            "Mức 4 (Field Testing): Chạy song song sổ giấy 2 tuần bằng bản .exe; ruff 0 lỗi.",
        ],
        "Đóng gói phát hành & Đáp ứng CLO1–CLO5",
        [
            "PyInstaller xuất ElectroFlowPOS.exe (188,73 MB); AST & dist audit = 0 file keygen.",
            "Smoke-test ElectroFlowPOS.exe --smoke-test: EXIT=0, khởi tạo DB SQLite thành công.",
            "Hoàn thành 100% CLO1–CLO5; sẵn sàng mở rộng AI OCR & HĐĐT ở v2.0.",
            "Xin chân thành cảm ơn Thầy và các bạn đã lắng nghe!",
        ],
    )

    out_pptx.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_pptx))
    return out_pptx


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="ef_charts_") as tmp_str:
        c1, c2 = _generate_survey_charts(Path(tmp_str))
        docx_p = build_word_report(REPORT_DOCX, c1, c2)
        pptx_p = build_powerpoint_deck(SLIDES_PPTX, c1, c2)

    rz = pack_overleaf_zip(REPORT_LATEX_DIR, REPORT_ZIP)
    sz = pack_overleaf_zip(SLIDES_LATEX_DIR, SLIDES_ZIP)
    print(f"OFFICE_AND_ZIPS_OK:\n  {docx_p}\n  {pptx_p}\n  {rz}\n  {sz}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
