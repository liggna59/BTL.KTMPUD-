"""Part 3 diagram builders (fig10 through fig14) with LayoutScene zero-crossing checks."""

from __future__ import annotations

from pathlib import Path

from scripts.generate_architecture_figures import (
    AMBER,
    AMBER_BG,
    BLUE_BG,
    CARD_BG,
    DARK,
    F_B,
    F_H2,
    F_SM,
    F_SM_B,
    F_XS,
    F_XS_B,
    GREEN,
    GREEN_BG,
    MUTED,
    NAVY,
    NAVY_DARK,
    PURPLE,
    PURPLE_BG,
    RED,
    RED_BG,
    SLATE_BG,
    TEAL,
    TEAL_BG,
    _arrow,
    _card,
    _draw_wrapped,
    _new_scene,
    _pill,
    _save_scene,
    _sharp_box,
)


# ------------------------------------------------------------------------------
# FIG 10: 1NF -> 2NF -> 3NF NORMALIZATION DECOMPOSITION & XML TREE (<BangKeBanRa>)
# ------------------------------------------------------------------------------
def gen_fig10_norm_xml() -> Path:
    sc = _new_scene(
        "fig10",
        "PHÉP TÁCH CHUẨN HÓA 1NF -> 2NF -> 3NF & CÂY PHÂN CẤP XML THUẾ (CH.III)",
        "Loại bỏ 4 dị thường (dư thừa, cập nhật, bổ sung, xóa), "
        "giải trình Snapshot & ánh xạ XML <BangKeBanRa>",
    )

    # Left side: 1NF -> 2NF -> 3NF Decomposition
    sc.draw.rounded_rectangle([60, 155, 1785, 1700], radius=20, fill=CARD_BG, outline=NAVY, width=4)
    sc.draw.text(
        (922, 200),
        "A. QUÁ TRÌNH CHUẨN HÓA LƯỢC ĐỒ QUAN HỆ (SLIDE CHƯƠNG 3B)",
        font=F_H2,
        fill=NAVY,
        anchor="mm",
    )

    unf = _card(
        sc,
        "unf",
        (110, 245, 1735, 445),
        "UNF — Sổ bán hàng phi chuẩn (F ban đầu & 4 Dị thường)",
        "SoBanHang(invoice_code, created_at, cust_id, cust_name, phone, sku, "
        "cat_name, units_list, qty, unit_price)\n"
        "• Tập PTH F: invoice_code -> created_at, cust_id; cust_id -> cust_name, phone;\n"
        "  sku -> cat_name, units_list; (invoice_code, sku) -> qty, unit_price.\n"
        "• Dị thường: sửa tên khách/nhóm sửa nhiều dòng; xóa đơn mất luôn vật tư.",
        RED,
        RED_BG,
        body_align="left",
        hdr_h=40,
        body_font=F_XS,
    )
    nf1 = _card(
        sc,
        "nf1",
        (110, 515, 1735, 730),
        "Bước 1 -> Đạt 1NF (Tách lặp & đa trị; Khóa K phức hợp)",
        "• Tách danh sách hàng ra invoice_items(item_id, invoice_id, product_id, ...);\n"
        "  tách ĐVT quy đổi ra product_units(unit_id, product_id, unit_name, rate, price).\n"
        "• Mọi miền giá trị trong 10 quan hệ đều nguyên tố (atomic).",
        AMBER,
        AMBER_BG,
        body_align="left",
        hdr_h=40,
        body_font=F_XS,
    )
    nf2 = _card(
        sc,
        "nf2",
        (110, 800, 1735, 1020),
        "Bước 2 -> Đạt 2NF (Loại PTH Bộ phận X' -> A bằng Surrogate PK)",
        "• Nếu dùng khóa ghép (invoice_id, product_id) sẽ tồn tại PTH bộ phận\n"
        "  invoice_id -> total_amount, customer_id.\n"
        "• Dùng Khóa chính đơn K (invoice_id, item_id, product_id, ...) -> triệt tiêu PTH bộ phận.",
        TEAL,
        TEAL_BG,
        body_align="left",
        hdr_h=40,
        body_font=F_XS,
    )
    nf3 = _card(
        sc,
        "nf3",
        (110, 1090, 1735, 1385),
        "Bước 3 -> Đạt 3NF (Phép tách không mất thông tin, xóa bắc cầu A -> B -> C)",
        "• Loại bắc cầu product_id -> category_id -> (name, description): tách bảng categories.\n"
        "• Loại bắc cầu invoice_id -> customer_id -> (full_name, phone, tax_code, total_debt):\n"
        "  tách bảng customers & debt_payments; tách audit_logs, stock_movements, app_settings.",
        GREEN,
        GREEN_BG,
        body_align="left",
        hdr_h=40,
        body_font=F_XS,
    )
    snap = _card(
        sc,
        "snap",
        (110, 1455, 1735, 1665),
        "Ngoại lệ Có chủ đích: Snapshot Pattern trên invoice_items",
        "• Các cột product_name_snapshot, unit_name_snapshot, cost_price_at_sale "
        "KHÔNG phải dư thừa phụ thuộc bắc cầu:\n"
        "  chúng là giá trị lịch sử bất biến tại thời điểm giao dịch "
        "(point-in-time), phụ thuộc trực tiếp vào item_id.",
        PURPLE,
        PURPLE_BG,
        body_align="left",
        hdr_h=42,
        body_font=F_XS,
    )
    _arrow(sc, [(922, unf[3]), (922, nf1[1])], RED, 4, src_node="unf", dst_node="nf1")
    _arrow(sc, [(922, nf1[3]), (922, nf2[1])], AMBER, 4, src_node="nf1", dst_node="nf2")
    _arrow(sc, [(922, nf2[3]), (922, nf3[1])], TEAL, 4, src_node="nf2", dst_node="nf3")
    _arrow(sc, [(922, nf3[3]), (922, snap[1])], PURPLE, 4, src_node="nf3", dst_node="snap")

    # Right side: XML Tree <BangKeBanRa>
    sc.draw.rounded_rectangle(
        [1820, 155, 3140, 1700], radius=20, fill=CARD_BG, outline=GREEN, width=4
    )
    sc.draw.text(
        (2480, 200),
        "B. CÂY PHÂN CẤP DỮ LIỆU XML THUẾ (ET3260 CH.III)",
        font=F_H2,
        fill=GREEN,
        anchor="mm",
    )
    _card(
        sc,
        "x_root",
        (1950, 260, 3010, 390),
        "<BangKeBanRa> (Root Element — UTF-8 via lxml)",
        "Thuộc tính: version='1.0'   kyKeKhai='YYYY-MM'\n"
        "Nguồn lọc: Chỉ hóa đơn ACTIVE (export_tax_xml)",
        NAVY,
        BLUE_BG,
        body_align="center",
        hdr_h=42,
        body_font=F_XS,
    )

    x_shop = _card(
        sc,
        "x_shop",
        (2080, 470, 3080, 675),
        "<ThongTinCuaHang> (Từ app_settings)",
        "<TenCuaHang>, <DiaChi>, <DienThoai>, <MaSoThue>\n"
        "(Định danh người nộp thuế / hộ kinh doanh bán ra)",
        TEAL,
        TEAL_BG,
        body_align="left",
        hdr_h=40,
        body_font=F_XS,
    )
    x_sum = _card(
        sc,
        "x_sum",
        (2080, 745, 3080, 960),
        "<TongHop> (Tổng hợp số liệu sạch kỳ kê khai)",
        "<SoLuongChungTu>, <TongTienHang>, <TongChietKhau>,\n"
        "<TongTienThueVAT>, <TongThanhToan>\n"
        "(Không chứa giá vốn & lợi nhuận gộp nội bộ)",
        GREEN,
        GREEN_BG,
        body_align="left",
        hdr_h=40,
        body_font=F_XS,
    )
    x_list = _card(
        sc,
        "x_list",
        (2080, 1030, 3080, 1205),
        "<DanhSachChungTu> (Danh sách hóa đơn ACTIVE)",
        "Chứa 0..N phần tử con <ChungTu> sắp theo ngày lập",
        AMBER,
        AMBER_BG,
        body_align="left",
        hdr_h=40,
        body_font=F_XS,
    )
    x_inv = _card(
        sc,
        "x_inv",
        (2210, 1275, 3080, 1650),
        "<ChungTu> -> <DanhSachHangHoa> -> <HangHoa>",
        "• <SoHieu> (VD: HD-20261216-0001-R1)\n"
        "• <NgayLap>, <TenKhachHang>, <MaSoThueKH>\n"
        "• <TongTienHang>, <TienThueVAT>, <TongThanhToan>\n"
        "• <HangHoa>: <TenHangHoa> (Snapshot), <DonViTinh>,\n"
        "  <SoLuong>, <DonGia>, <ThanhTien>\n"
        "[CẤM] Tuyệt đối KHÔNG xuất cost_price_at_sale ra XML!",
        RED,
        RED_BG,
        body_align="left",
        hdr_h=42,
        body_font=F_XS,
    )

    # Clean orthogonal tree spine without arrowheads inside XML tree
    _arrow(sc, [(1975, 390), (1975, 1117)], DARK, 4, head_end=False, group_id="xml_tree")
    _arrow(
        sc,
        [(1975, 572), (x_shop[0], 572)],
        TEAL,
        4,
        head_end=False,
        dst_node="x_shop",
        group_id="xml_tree",
    )
    _arrow(
        sc,
        [(1975, 852), (x_sum[0], 852)],
        GREEN,
        4,
        head_end=False,
        dst_node="x_sum",
        group_id="xml_tree",
    )
    _arrow(
        sc,
        [(1975, 1117), (x_list[0], 1117)],
        AMBER,
        4,
        head_end=False,
        dst_node="x_list",
        group_id="xml_tree",
    )
    _arrow(
        sc,
        [(2130, 1205), (2130, 1462), (x_inv[0], 1462)],
        RED,
        4,
        dst_node="x_inv",
        src_node="x_list",
    )

    return _save_scene(sc, "fig10_3nf_normalization_xml.png")


# ------------------------------------------------------------------------------
# FIG 11: SYSTEM ARCHITECTURE 4 TIERS + INFORMATION HIDING (VERIFIED AGAINST CODE)
# ------------------------------------------------------------------------------
def gen_fig11_architecture() -> Path:
    sc = _new_scene(
        "fig11",
        "KIẾN TRÚC HỆ THỐNG PHÂN LỚP 4 TẦNG & CHE GIẤU THÔNG TIN (CH.V)",
        "Khớp 100% mã nguồn thực tế: 5 Màn hình UI | 7 Services | "
        "7 Core Zero-I/O | Dual-Repo & 7 Infra",
    )

    # Left Dependency Rule Pillar
    sc.draw.rounded_rectangle([65, 165, 390, 1690], radius=18, fill=CARD_BG, outline=NAVY, width=4)
    sc.draw.text((227, 225), "QUY TẮC PHỤ THUỘC", font=F_SM_B, fill=NAVY, anchor="mm")
    sc.draw.text((227, 260), "(Dependency Rule)", font=F_XS, fill=MUTED, anchor="mm")
    _arrow(sc, [(227, 320), (227, 1500)], NAVY, 6, group_id="dep")
    _pill(sc, 227, 560, "1. UI -> Services", BLUE_BG, NAVY, NAVY, F_XS, register=False)
    _pill(sc, 227, 890, "2. Services -> Core", PURPLE_BG, PURPLE, PURPLE, F_XS, register=False)
    _pill(sc, 227, 1220, "3. Services -> Repo/Infra", GREEN_BG, GREEN, GREEN, F_XS, register=False)
    _card(
        sc,
        "inv_rule",
        (90, 1530, 365, 1665),
        "BẤT BIẾN KIẾN TRÚC",
        "Core: Zero I/O\nUI: Zero SQL / No Cost Calc",
        RED,
        RED_BG,
        body_align="center",
        hdr_h=36,
        body_font=F_XS,
    )

    # Layer 1
    sc.draw.rounded_rectangle([430, 165, 3135, 455], radius=18, fill=BLUE_BG, outline=NAVY, width=4)
    sc.draw.text(
        (460, 195),
        "TẦNG 1: GIAO DIỆN NGƯỜI DÙNG — src/ui/ "
        "(PySide6 / Qt 6, theme.qss >= 14px, #totalLabel 30px)",
        font=F_B,
        fill=NAVY,
    )
    ui_cards = [
        (
            "MainWindow & AppContext",
            "main_window.py (Sidebar 5 nút,\nQStatusBar phím tắt), app_context.py",
        ),
        (
            "PosScreen & Dialogs",
            "pos_screen.py [F1..F9, Ctrl+H],\nduplicate_dialog, customer_dialog, search_popup",
        ),
        (
            "4 Màn hình Nghiệp vụ",
            "inventory_screen, history_screen,\nreport_tax_screen, settings_screen",
        ),
        (
            "UI State & Formatting",
            "state/undo_stack.py (CartHistory 50),\nformatting.py (1.250.000 đ), resources.py",
        ),
    ]
    for idx, (t, b) in enumerate(ui_cards):
        x1 = 460 + idx * 665
        _card(
            sc,
            f"ui_{idx}",
            (x1, 240, x1 + 635, 430),
            t,
            b,
            NAVY,
            CARD_BG,
            body_align="center",
            hdr_h=40,
            body_font=F_XS,
        )

    # Boundary 1 -> 2
    _arrow(sc, [(1780, 455), (1780, 565)], NAVY, 5)
    _pill(
        sc,
        1780,
        510,
        "Information Hiding: CHỈ truyền Pydantic DTO (frozen=True) qua AppServices | "
        "CẤM UI viết SQL / import Repo",
        AMBER_BG,
        AMBER,
        AMBER,
        F_SM_B,
    )

    # Layer 2
    sc.draw.rounded_rectangle(
        [430, 565, 3135, 945], radius=18, fill=PURPLE_BG, outline=PURPLE, width=4
    )
    sc.draw.text(
        (460, 595),
        "TẦNG 2: DỊCH VỤ NGHIỆP VỤ (7 Services) & LÕI MIỀN THUẦN PYTHON (7 Core Zero-I/O Modules)",
        font=F_B,
        fill=PURPLE,
    )
    _card(
        sc,
        "svc",
        (460, 640, 1765, 915),
        "2A. src/services/ (7 Services điều phối ACID with uow:)",
        "• InvoiceService: create_invoice, edit_overwrite, edit_revision, cancel_invoice\n"
        "• ProductService: upsert_product, import_stock, adjust_stock, *_excel_import_7col\n"
        "• ReportTaxService & DebtService: get_profit_summary, export_tax_*, pay_debt_fifo\n"
        "• BackupService, LicenseService & SettingsService: .efbak, Ed25519, cấu hình VietQR",
        PURPLE,
        CARD_BG,
        body_align="left",
        hdr_h=42,
        body_font=F_XS,
    )
    _card(
        sc,
        "core",
        (1815, 640, 3105, 915),
        "2B. src/core/ (7 Modules Pure Python Zero I/O — Không Qt, SQL, File)",
        "• models.py: Pydantic v2 DTOs (StrictDecimal, ConfigDict(frozen=True), cấm float)\n"
        "• pricing.py: calc_weighted_average_cost, round_vnd (ROUND_HALF_UP), assert bất biến\n"
        "• text_normalizer.py, vn_currency_text.py, invoice_naming.py\n"
        "• undo_stack.py (UndoRedoStack 50 bước) & errors.py (9 ErrorCode chuẩn)",
        AMBER,
        CARD_BG,
        body_align="left",
        hdr_h=42,
        body_font=F_XS,
    )

    # Boundary 2 -> 3
    _arrow(sc, [(1110, 945), (1110, 1030)], PURPLE, 5, src_node="svc", dst_node="repo")
    _arrow(sc, [(2460, 945), (2460, 1030)], PURPLE, 5, src_node="core", dst_node="infra")
    _pill(
        sc,
        1780,
        987,
        "Dependency Inversion: Services gọi IUnitOfWork & Hạ tầng qua giao diện trừu tượng",
        TEAL_BG,
        TEAL,
        TEAL,
        F_SM_B,
    )

    # Layer 3
    sc.draw.rounded_rectangle(
        [430, 1030, 3135, 1365], radius=18, fill=GREEN_BG, outline=GREEN, width=4
    )
    sc.draw.text(
        (460, 1060),
        "TẦNG 3: KHO DỮ LIỆU KÉP (Dual-Repository) & HẠ TẦNG (7 Infrastructure Modules)",
        font=F_B,
        fill=GREEN,
    )
    repo_b = _card(
        sc,
        "repo",
        (460, 1105, 1765, 1335),
        "3A. src/repositories/ (4 Modules — 100% Parameterized Queries ?)",
        "• interfaces.py & uow.py: IUnitOfWork, create_uow(DB_PROVIDER=sqlserver|sqlite)\n"
        "• sqlserver_repo.py: pyodbc kết nối (localdb)\\MSSQLLocalDB, DECIMAL(15,2)\n"
        "• sqlite_repo.py: sqlite3 WAL mode, foreign_keys=ON, Decimal lưu TEXT chuẩn",
        TEAL,
        CARD_BG,
        body_align="left",
        hdr_h=42,
        body_font=F_XS,
    )
    infra_b = _card(
        sc,
        "infra",
        (1815, 1105, 3105, 1335),
        "3B. src/infra/ (7 Modules I/O Chứng từ, Thuế, VietQR, Bảo mật & Log)",
        "• invoice_exporter.py, template_builder.py, vietqr.py (docxtpl, openpyxl, qrcode)\n"
        "• tax_exporter.py (Excel 2 Sheet sạch, XML lxml, đối chiếu công nợ)\n"
        "• crypto_aes.py (AES-256-GCM), license_ed25519.py, logger.py (xoay vòng 14 ngày)",
        GREEN,
        CARD_BG,
        body_align="left",
        hdr_h=42,
        body_font=F_XS,
    )

    # Boundary 3 -> 4
    _arrow(sc, [(1110, repo_b[3]), (1110, 1485)], GREEN, 5, src_node="repo", dst_node="db4")
    _arrow(sc, [(2460, infra_b[3]), (2460, 1485)], GREEN, 5, src_node="infra", dst_node="fs4")

    # Layer 4
    sc.draw.rounded_rectangle([430, 1415, 3135, 1690], radius=18, fill=RED_BG, outline=RED, width=4)
    sc.draw.text(
        (460, 1445),
        "TẦNG 4: LƯU TRỮ BỀN VỮNG & TÀI NGUYÊN CỤC BỘ (100% Local-First Persistence)",
        font=F_B,
        fill=RED,
    )
    _card(
        sc,
        "db4",
        (460, 1485, 1765, 1665),
        "CSDL Quan hệ 10 Bảng 3NF (db/migrations/ & db/seeds/)",
        "SQL Server Express LocalDB (role_pos_runtime: DENY DELETE)\n"
        "hoặc SQLite 3 WAL (.db + 4 Trigger DELETE_FORBIDDEN)",
        RED,
        CARD_BG,
        body_align="center",
        hdr_h=40,
        body_font=F_XS,
    )
    _card(
        sc,
        "fs4",
        (1815, 1485, 3105, 1665),
        "Hệ thống Tệp Cục bộ (%LOCALAPPDATA% & Thư mục Cửa hàng)",
        "assets/templates/*.docx|.xlsx • HoaDon/YYYY-MM/ • license.key\n"
        "*.efbak (tùy chọn upload Google Drive drive.file) • logs/app_YYYYMMDD.log",
        MUTED,
        CARD_BG,
        body_align="center",
        hdr_h=40,
        body_font=F_XS,
    )

    return _save_scene(sc, "fig11_system_architecture_4tier.png")


# ------------------------------------------------------------------------------
# FIG 12: STRUCTURED DESIGN STRUCTURE CHART (SLIDE CH.2B S28, S41-44 STYLE)
# ------------------------------------------------------------------------------
def gen_fig12_structured_design() -> Path:
    sc = _new_scene(
        "fig12",
        "LƯỢC ĐỒ CẤU TRÚC CHƯƠNG TRÌNH (STRUCTURED DESIGN — SLIDE CH.2B S28 & S41–44)",
        "Hộp mô-đun sắc cạnh đổ bóng: Executive -> Controller Giao tác/Biến đổi -> "
        "Mô-đun Lá & High Fan-In (Depth = 4, Width = 5)",
    )

    _sharp_box(
        sc,
        "exec",
        (1020, 165, 2180, 315),
        "ElectroFlow POS Executive\n(src/main.py -> MainWindow / AppServices)\n"
        "Kiểm tra Ed25519 (apply_license_status), nhắc Backup > 24h",
        BLUE_BG,
        NAVY,
        font=F_SM_B,
        text_fill=NAVY,
        shadow=True,
        border_w=4,
    )

    _sharp_box(
        sc,
        "tx_c",
        (250, 445, 1490, 565),
        "Transaction Center (Bộ điều phối Giao tác ACID)\n"
        "Nhận lệnh F1/F4/F5 và thực thi qua IUnitOfWork",
        RED_BG,
        RED,
        font=F_SM_B,
        text_fill=RED,
        shadow=True,
        border_w=4,
    )
    tf_c = _sharp_box(
        sc,
        "tf_c",
        (1710, 445, 2950, 565),
        "Transform Center (Bộ điều phối Biến đổi Dữ liệu)\n"
        "Biến đổi DTO / HĐ ACTIVE -> Word, Excel, XML, FIFO, .efbak",
        GREEN_BG,
        GREEN,
        font=F_SM_B,
        text_fill=GREEN,
        shadow=True,
        border_w=4,
    )

    # Hierarchical call lines (Slide Ch.2b S42/S44 style — no arrowheads)
    _arrow(
        sc,
        [(1370, 315), (1370, 382), (870, 382), (870, 445)],
        NAVY,
        4,
        head_end=False,
        src_node="exec",
        dst_node="tx_c",
        group_id="top_calls",
    )
    _arrow(
        sc,
        [(1830, 315), (1830, 382), (2330, 382), (2330, 445)],
        NAVY,
        4,
        head_end=False,
        src_node="exec",
        dst_node="tf_c",
        group_id="top_calls",
    )
    _pill(sc, 2345, 382, "Fan-out = 2", BLUE_BG, NAVY, NAVY, F_XS_B, register=False)

    # Classic Dispatcher diamond underneath Transaction Center (Slide Ch.2b S41)
    dx, dy = 870, 588
    sc.draw.polygon(
        [(dx, dy - 20), (dx + 24, dy), (dx, dy + 20), (dx - 24, dy)],
        fill=CARD_BG,
        outline=RED,
    )
    sc.draw.line(
        [(dx, dy - 20), (dx + 24, dy), (dx, dy + 20), (dx - 24, dy), (dx, dy - 20)],
        fill=RED,
        width=3,
    )

    tx_mods = [
        (
            "tx1",
            120,
            610,
            "PosScreen -> InvoiceService\n\nsearch_products()\npreview_cart()\n"
            "create_invoice() [Snapshot]",
        ),
        (
            "tx2",
            640,
            1130,
            "Inventory -> ProductService\n\nupsert_product()\nimport_stock() [BQ gia quyền]\n"
            "preview/commit_excel_import_7col()",
        ),
        (
            "tx3",
            1160,
            1655,
            "History -> InvoiceService\n\nedit_overwrite() [Delta]\n"
            "edit_revision() [-R1]\ncancel_invoice() [audit_logs]",
        ),
    ]
    _arrow(sc, [(870, 608), (870, 645)], RED, 4, head_end=False, group_id="tx_bus")
    _arrow(sc, [(365, 645), (1407, 645)], RED, 4, head_end=False, group_id="tx_bus")
    for nid, x1, x2, label in tx_mods:
        cx = (x1 + x2) // 2
        _arrow(sc, [(cx, 645), (cx, 695)], RED, 4, head_end=False, dst_node=nid, group_id="tx_bus")
        _sharp_box(
            sc,
            nid,
            (x1, 695, x2, 925),
            label,
            CARD_BG,
            RED,
            font=F_XS_B,
            text_fill=DARK,
            shadow=True,
        )

    tf_mods = [
        (
            "tf1",
            1735,
            2345,
            "InvoiceExporter + vietqr.py\n\nnumber_to_vn_words()\n"
            "build_vietqr_payload() + generate_vietqr_png()\n"
            "export_invoice_docx() / _xlsx()",
        ),
        (
            "tf2",
            2395,
            3025,
            "ReportTax / Debt / Backup\n\nget_profit_summary(), export_tax_excel/xml()\n"
            "pay_debt_fifo(), export_debt_statement()\ncreate_backup() / restore_backup()",
        ),
    ]
    _arrow(
        sc,
        [(2330, tf_c[3]), (2330, 645)],
        GREEN,
        4,
        head_end=False,
        src_node="tf_c",
        group_id="tf_bus",
    )
    _arrow(sc, [(2040, 645), (2710, 645)], GREEN, 4, head_end=False, group_id="tf_bus")
    for nid, x1, x2, label in tf_mods:
        cx = (x1 + x2) // 2
        _arrow(
            sc, [(cx, 645), (cx, 695)], GREEN, 4, head_end=False, dst_node=nid, group_id="tf_bus"
        )
        _sharp_box(
            sc,
            nid,
            (x1, 695, x2, 925),
            label,
            CARD_BG,
            GREEN,
            font=F_XS_B,
            text_fill=DARK,
            shadow=True,
        )

    # Shared High Fan-In Bus (Slide Ch.2b S28: Depth, Width, Fan-in)
    bus_y = 1075
    _arrow(sc, [(365, bus_y), (2710, bus_y)], NAVY, 5, head_end=False, group_id="hi_bus")
    for nid, cx in (("tx1", 365), ("tx2", 885), ("tx3", 1407), ("tf1", 2040), ("tf2", 2710)):
        _arrow(
            sc, [(cx, 925), (cx, bus_y)], DARK, 3, head_end=False, src_node=nid, group_id="hi_bus"
        )
    _pill(
        sc,
        1540,
        bus_y,
        "HIGH FAN-IN MODULES (Slide Ch.2b S28 — Data Coupling qua DTO & Decimal)",
        BLUE_BG,
        NAVY,
        NAVY,
        F_SM_B,
        register=False,
    )

    hi_mods = [
        ("IUnitOfWork (?)\n\nDual-Repo ACID\nSqlServer / Sqlite", TEAL),
        ("Decimal Pricing\n\nZero float, ROUND_HALF_UP\nassert bất biến tổng tiền", AMBER),
        ("normalize_vi_search()\n\nTìm không dấu\n< 50ms trên 5.000 mã", NAVY),
        ("AES-GCM & Ed25519\n\nMã hóa .efbak 200k vòng\nXác thực MachineID", PURPLE),
        ("Safe Logger\n\nXoay vòng 14 ngày\nredact_sensitive() PII/vốn", MUTED),
    ]
    for i, (label, c) in enumerate(hi_mods):
        x1 = 120 + i * 588
        x2 = x1 + 545
        cx = (x1 + x2) // 2
        hid = f"hi_{i}"
        _arrow(
            sc,
            [(cx, bus_y + 24), (cx, 1185)],
            c,
            4,
            head_end=False,
            dst_node=hid,
            group_id="hi_bus",
        )
        _sharp_box(
            sc,
            hid,
            (x1, 1185, x2, 1395),
            label,
            CARD_BG,
            c,
            font=F_XS_B,
            text_fill=DARK,
            shadow=True,
        )

    # Right-side Depth callout + Bottom Width callout (exact Slide Ch.2b S28)
    sc.draw.line([(3048, 165), (3076, 165), (3076, 1395), (3048, 1395)], fill=NAVY, width=4)
    _draw_wrapped(
        sc.draw, (3082, 730, 3195, 830), "Depth\n(4 mức)", F_XS_B, NAVY, align="center", pad=2
    )
    sc.draw.line([(120, 1435), (120, 1458), (3017, 1458), (3017, 1435)], fill=TEAL, width=4)
    _pill(
        sc,
        1570,
        1458,
        "Width = 5 nhánh dùng chung (Fan-in cao)",
        TEAL_BG,
        TEAL,
        TEAL,
        F_XS_B,
        register=False,
    )

    _card(
        sc,
        "sd_note",
        (120, 1510, 3020, 1685),
        "ĐẶC TÍNH THIẾT KẾ ĐẠT ĐƯỢC (ET3260 CHƯƠNG V — SLIDE CHƯƠNG 2B S12–S29)",
        "• Cố kết thủ tục rõ ràng (Cao): Mỗi mô-đun đảm nhiệm 1 nhiệm vụ đơn nhất, "
        "tách biệt lõi thuần Python Zero I/O.\n"
        "• Tương liên dữ liệu (Thấp): Chỉ truyền Pydantic frozen=True DTO & tham số nguyên thủy; "
        "cấm Common/Content Coupling.",
        NAVY_DARK,
        BLUE_BG,
        body_align="left",
        hdr_h=40,
        body_font=F_SM,
    )

    return _save_scene(sc, "fig12_structured_design_chart.png")


# ------------------------------------------------------------------------------
# FIG 13: DCL ANTI-DELETE + .EFBAK AES-256-GCM BINARY FORMAT + ED25519 LICENSE
# ------------------------------------------------------------------------------
def gen_fig13_security() -> Path:
    sc = _new_scene(
        "fig13",
        "BẢO VỆ BẤT BIẾN DCL, MÃ HÓA .EFBAK (AES-256-GCM) & BẢN QUYỀN ED25519",
        "An toàn dữ liệu Local-First (ET3260 Chương VI & Common Security Standards): "
        "Chống xóa DB, Backup mã hóa & License",
    )

    # Panel 1 (Top): Binary .efbak structure + PBKDF2 + AES-256-GCM Backup/Restore
    sc.draw.rounded_rectangle([65, 155, 3135, 765], radius=20, fill=CARD_BG, outline=NAVY, width=4)
    sc.draw.text(
        (1600, 198),
        "1. CẤU TRÚC NHỊ PHÂN TỆP SAO LƯU .EFBAK & QUY TRÌNH BACKUP / RESTORE AN TOÀN",
        font=F_H2,
        fill=NAVY,
        anchor="mm",
    )

    # Byte layout blocks side by side cleanly (y=245..410)
    byte_blocks = [
        ("b1", 110, 560, "MAGIC (5 Bytes)", 'b"EFBAK"', NAVY, BLUE_BG),
        ("b2", 590, 950, "VERSION (1 Byte)", "0x01", TEAL, TEAL_BG),
        (
            "b3",
            980,
            1520,
            "SALT (16 Bytes)",
            "os.urandom(16)\nPBKDF2 200.000 vòng",
            PURPLE,
            PURPLE_BG,
        ),
        ("b4", 1550, 2060, "NONCE (12 Bytes)", "os.urandom(12)\nAES-256-GCM IV", AMBER, AMBER_BG),
        (
            "b5",
            2090,
            3090,
            "CIPHERTEXT + GCM AUTH TAG (16 Bytes)",
            "SQLite DB nén/mã hóa đầu cuối + Tag xác thực toàn vẹn",
            RED,
            RED_BG,
        ),
    ]
    for bid, x1, x2, t, b, c, bg in byte_blocks:
        _card(
            sc, bid, (x1, 245, x2, 405), t, b, c, bg, body_align="center", hdr_h=38, body_font=F_XS
        )

    bak_f = _card(
        sc,
        "bak_f",
        (110, 455, 1540, 730),
        "Luồng Sao lưu (BackupService.create_backup)",
        "1. Hot-copy SQLite an toàn qua sqlite3.Connection.backup() + integrity_check().\n"
        "2. Dẫn xuất khóa 32-byte từ mật khẩu chủ cửa hàng (PBKDF2-HMAC-SHA256, 200.000 vòng).\n"
        "3. Mã hóa AES-256-GCM thành tệp *.efbak; xoay vòng lưu tối đa bản mới nhất.\n"
        "4. Tùy chọn đồng bộ Google Drive (scope drive.file) CHỈ tải tệp .efbak đã mã hóa.",
        GREEN,
        GREEN_BG,
        body_align="left",
        hdr_h=40,
        body_font=F_XS,
    )
    res_f = _card(
        sc,
        "res_f",
        (1660, 455, 3090, 730),
        "Luồng Khôi phục (BackupService.restore_backup)",
        "1. Giải mã AES-256-GCM với mật khẩu; nếu sai mật khẩu hoặc sửa 1 byte -> ném InvalidTag\n"
        "   (ERR_BACKUP_AUTH_FAILED), giữ nguyên 100% CSDL hiện tại.\n"
        "2. Kiểm định PRAGMA integrity_check() == 'ok' trên tệp tạm.\n"
        "3. Tự động tạo safety_backup_YYYYMMDD_HHMMSS.db trước khi ghi đè DB hiện hành.",
        AMBER,
        AMBER_BG,
        body_align="left",
        hdr_h=40,
        body_font=F_XS,
    )
    _arrow(
        sc,
        [(bak_f[2], 592), (res_f[0], 592)],
        DARK,
        4,
        dashed=True,
        src_node="bak_f",
        dst_node="res_f",
    )

    # Panel 2 (Bottom Left): DCL Anti-Delete
    sc.draw.rounded_rectangle([65, 805, 1580, 1700], radius=20, fill=CARD_BG, outline=RED, width=4)
    sc.draw.text(
        (822, 848),
        "2. BẢO VỆ BẤT BIẾN TÀI CHÍNH Ở TẦNG CSDL (DCL & TRIGGER)",
        font=F_H2,
        fill=RED,
        anchor="mm",
    )
    dcl_ss = _card(
        sc,
        "dcl_ss",
        (110, 900, 1535, 1265),
        "SQL Server LocalDB (db/migrations/sqlserver/002_dcl_roles.sql)",
        "• Tạo 2 Role: role_pos_runtime (quầy thu ngân) & role_backup_operator.\n"
        "• GRANT SELECT, INSERT, UPDATE tối thiểu trên các bảng nghiệp vụ.\n"
        "• DENY DELETE ON OBJECT::dbo.invoices        TO role_pos_runtime;\n"
        "• DENY DELETE ON OBJECT::dbo.invoice_items   TO role_pos_runtime;\n"
        "• DENY DELETE ON OBJECT::dbo.stock_movements TO role_pos_runtime;\n"
        "• DENY DELETE ON OBJECT::dbo.audit_logs      TO role_pos_runtime;",
        RED,
        RED_BG,
        body_align="left",
        hdr_h=42,
        body_font=F_XS,
    )
    dcl_sq = _card(
        sc,
        "dcl_sq",
        (110, 1305, 1535, 1660),
        "SQLite 3 WAL Mode (db/migrations/sqlite/001_init_schema.sql)",
        "• Bắt buộc mỗi kết nối: PRAGMA foreign_keys=ON; journal_mode=WAL; busy_timeout=5000;\n"
        "• Cài 4 Trigger BEFORE DELETE RAISE(ABORT, 'DELETE_FORBIDDEN: ...') tương đương DCL:\n"
        "  trg_forbid_delete_invoices, trg_forbid_delete_invoice_items,\n"
        "  trg_forbid_delete_stock_movements, trg_forbid_delete_audit_logs.\n"
        "• Hủy hóa đơn chỉ cập nhật record_status = 'CANCELLED' + ghi audit_logs.",
        NAVY,
        BLUE_BG,
        body_align="left",
        hdr_h=42,
        body_font=F_XS,
    )
    _ = (dcl_ss, dcl_sq)

    # Panel 3 (Bottom Right): Ed25519 Offline License
    sc.draw.rounded_rectangle(
        [1620, 805, 3135, 1700], radius=20, fill=CARD_BG, outline=PURPLE, width=4
    )
    sc.draw.text(
        (2377, 848),
        "3. XÁC THỰC BẢN QUYỀN OFFLINE ED25519 + MACHINEID",
        font=F_H2,
        fill=PURPLE,
        anchor="mm",
    )
    ed_gen = _card(
        sc,
        "ed_gen",
        (1665, 900, 3090, 1140),
        "Bước A — Cấp khóa nội bộ (scripts/keygen_ed25519.py — LOẠI TRỪ khỏi .exe)",
        "• Tính MachineID 16 hex từ Windows MachineGuid + System UUID (SHA-256[:16]).\n"
        "• Ký payload chuẩn hóa {customer, machine_id, edition, expires_at} "
        "bằng Private Key Ed25519.\n"
        "• Tuyệt đối KHÔNG đóng gói keygen hoặc Private Key vào src/ hay dist/ElectroFlowPOS/.",
        MUTED,
        SLATE_BG,
        body_align="left",
        hdr_h=40,
        body_font=F_XS,
    )
    ed_ver = _card(
        sc,
        "ed_ver",
        (1665, 1195, 3090, 1435),
        "Bước B — Xác thực ngoại tuyến (src/infra/license_ed25519.py)",
        "• Ứng dụng chỉ nhúng Public Key 32-byte (EMBEDDED_PUBLIC_KEY_BYTES).\n"
        "• Kiểm chứng chữ ký Ed25519, khớp current_machine_id và kiểm tra chưa hết hạn.\n"
        "• Test tự động kiểm chứng sửa 1 byte trong license.key -> chữ ký lập tức vô hiệu.",
        PURPLE,
        PURPLE_BG,
        body_align="left",
        hdr_h=40,
        body_font=F_XS,
    )
    ed_ro = _card(
        sc,
        "ed_ro",
        (1665, 1490, 3090, 1660),
        "Bước C — Chính sách Read-Only Graceful Degradation",
        "• Khóa lỗi/thiếu -> ERR_LICENSE_INVALID: không khóa màn hình trắng, "
        "chuyển sang Read-Only\n"
        "  (vẫn xem lịch sử & xuất lại hóa đơn cũ; khóa lưu mới/kho/FIFO đến khi nạp khóa hợp lệ).",
        AMBER,
        AMBER_BG,
        body_align="left",
        hdr_h=40,
        body_font=F_XS,
    )
    _arrow(
        sc, [(2377, ed_gen[3]), (2377, ed_ver[1])], PURPLE, 4, src_node="ed_gen", dst_node="ed_ver"
    )
    _arrow(sc, [(2377, ed_ver[3]), (2377, ed_ro[1])], RED, 4, src_node="ed_ver", dst_node="ed_ro")

    return _save_scene(sc, "fig13_security_efbak_ed25519_dcl.png")


# ------------------------------------------------------------------------------
# FIG 14: 4-LEVEL TESTING + DEBUGGING CYCLE + 8-STEP GIT WORKFLOW (CH.4 & 6A)
# ------------------------------------------------------------------------------
def gen_fig14_testing_git() -> Path:
    sc = _new_scene(
        "fig14",
        "CHIẾN LƯỢC KIỂM THỬ 4 CẤP ĐỘ, CHU TRÌNH GỠ RỐI & GIT 8 BƯỚC (CH.4 & 6A)",
        "48/48 Tests PASS • Static Ruff 0 lỗi • "
        "PyInstaller 188,73 MB • Quy trình GitHub/GitFlow 8 bước",
    )

    # Top Panel: Internal/External Testing (Slide Ch.4 S39-53) & Debugging Cycle
    sc.draw.rounded_rectangle([65, 155, 3135, 965], radius=20, fill=CARD_BG, outline=NAVY, width=4)
    sc.draw.text(
        (1600, 198),
        "1. KIỂM THỬ TRONG / NGOÀI (4 MỨC — 48/48 PASS) & "
        "CHU TRÌNH TESTING / DEBUGGING (SLIDE CH.4 S22 & S39–53)",
        font=F_H2,
        fill=NAVY,
        anchor="mm",
    )

    t_levels = [
        (
            "t1",
            "Mức 1: Unit (External White-box)",
            "25 PASS",
            NAVY,
            BLUE_BG,
            "• test_core_logic.py (19) &\n  test_dual_repositories.py (6).\n"
            "• Kiểm thử trong (Slide S41): bất biến\n  assert, thuộc tính bảo toàn & giá trị.\n"
            "• 5.000 mã <50ms, Undo 50, Trigger DELETE.",
        ),
        (
            "t2",
            "Mức 2: Integration (Component)",
            "6 PASS",
            TEAL,
            TEAL_BG,
            "• test_db_and_export.py.\n"
            "• Trọn luồng F1–F5 ACID & ROLLBACK,\n  -R1 giữ giá vốn, Word/Excel + VietQR,\n"
            "  PermissionError, XML, FIFO, .efbak.",
        ),
        (
            "t3",
            "Mức 3: System (External Black-box)",
            "17 PASS",
            PURPLE,
            PURPLE_BG,
            "• test_ui_screens.py (11) &\n  test_e2e_security_ui.py (6).\n"
            "• pytest-qt QSS >=14px, F1..F9,\n  double-submit, ERR_DEBT_NO_CUSTOMER,\n"
            "  sửa 1 byte key -> Read-Only.",
        ),
        (
            "t4",
            "Mức 4: Field Test & Đóng gói",
            "Sẵn sàng",
            GREEN,
            GREEN_BG,
            "• ElectroFlowPOS.exe (188,73 MB),\n  0 tệp keygen, smoke EXIT=0.\n"
            "• Chạy song song sổ giấy 2 tuần tại\n  cửa hàng gia đình (đo < 2p / 15 món).",
        ),
    ]
    t_boxes = []
    for i, (tid, title, badge, c, bg, body) in enumerate(t_levels):
        x1 = 105 + i * 770
        box = _card(
            sc,
            tid,
            (x1, 250, x1 + 700, 610),
            f"{title} [{badge}]",
            body,
            c,
            bg,
            body_align="left",
            hdr_h=44,
            body_font=F_XS,
        )
        t_boxes.append((tid, box))
    for i in range(3):
        _arrow(
            sc,
            [(t_boxes[i][1][2], 430), (t_boxes[i + 1][1][0], 430)],
            DARK,
            4,
            src_node=t_boxes[i][0],
            dst_node=t_boxes[i + 1][0],
        )

    # Testing-Debugging Cycle strip (Slide Ch.4 S22 & S39: Build-time vs Run-time)
    cyc1 = _card(
        sc,
        "cyc1",
        (110, 685, 960, 920),
        "Phòng ngừa & Build-time (S7–14, S22)",
        "• Pydantic StrictDecimal chặn float/bool.\n"
        "• Internal Testing (assert bất biến,\n  conservation properties, return value).\n"
        "• Build-time check: ruff check = 0 lỗi.",
        NAVY,
        BLUE_BG,
        body_align="left",
        hdr_h=40,
        body_font=F_XS,
    )
    cyc2 = _card(
        sc,
        "cyc2",
        (1165, 685, 2035, 920),
        "Testing: Phát hiện sai lệch (S39)",
        "• Chạy pytest toàn cục tìm bug:\n  - Lỗi SQLite so sánh TEXT vs REAL.\n"
        "  - Lỗi QPA offscreen font / ngày fixture.\n  - Sai dấu - khi sanitize mã VietQR.",
        AMBER,
        AMBER_BG,
        body_align="left",
        hdr_h=40,
        body_font=F_XS,
    )
    cyc3 = _card(
        sc,
        "cyc3",
        (2240, 685, 3090, 920),
        "Run-time Debug & Regression (S22, S39)",
        "• Divide & Conquer + tự kiểm tra + tập\n  trung thay đổi mới nhất qua Git log.\n"
        "• Sửa dứt điểm + thêm test hồi quy\n  -> lặp vòng tới 48/48 PASS 100%.",
        GREEN,
        GREEN_BG,
        body_align="left",
        hdr_h=40,
        body_font=F_XS,
    )
    _arrow(sc, [(cyc1[2], 802), (cyc2[0], 802)], NAVY, 4, src_node="cyc1", dst_node="cyc2")
    _arrow(sc, [(cyc2[2], 802), (cyc3[0], 802)], GREEN, 4, src_node="cyc2", dst_node="cyc3")

    # Bottom Panel: 8-Step Git Workflow (Slide Ch.6a)
    sc.draw.rounded_rectangle(
        [65, 1005, 3135, 1700], radius=20, fill=CARD_BG, outline=PURPLE, width=4
    )
    sc.draw.text(
        (1600, 1048),
        "2. QUY TRÌNH QUẢN LÝ PHIÊN BẢN GIT 8 BƯỚC (SLIDE CHƯƠNG 6A — MAIN / DEVELOP / FEATURE/*)",
        font=F_H2,
        fill=PURPLE,
        anchor="mm",
    )

    git_steps = [
        ("g1", "B1: Tạo nhánh tạm", "git branch feature/x\ntừ nhánh develop", NAVY),
        ("g2", "B2: Chuyển nhánh", "git checkout feature/x\nLàm việc cô lập", NAVY),
        ("g3", "B3: Code, Test & Commit", "ruff + pytest xanh;\nConventional Commits", TEAL),
        ("g4", "B4: Về nhánh tích hợp", "git checkout develop\nChuẩn bị tích hợp", TEAL),
        ("g5", "B5: Cập nhật mới nhất", "git pull origin develop\nĐồng bộ đồng đội", AMBER),
        ("g6", "B6: Merge & Re-Test", "git merge feature/x\nChạy lại 100% pytest", GREEN),
        ("g7", "B7: Xóa nhánh tạm", "git branch -d feature/x\nGiữ lịch sử sạch gọn", MUTED),
        ("g8", "B8: Đẩy lên Remote", "git push origin develop\nTạo tag/release main", PURPLE),
    ]
    g_boxes = []
    # Top row: B1..B4 (left to right)
    for i in range(4):
        gid, t, b, c = git_steps[i]
        x1 = 115 + i * 765
        box = _card(
            sc,
            gid,
            (x1, 1105, x1 + 670, 1315),
            t,
            b,
            c,
            CARD_BG,
            border=c,
            body_align="center",
            hdr_h=40,
            body_font=F_SM,
        )
        g_boxes.append((gid, box))
    # Bottom row: B5..B8 (left-to-right via clean return lane)
    for i in range(4, 8):
        gid, t, b, c = git_steps[i]
        x1 = 115 + (i - 4) * 765
        box = _card(
            sc,
            gid,
            (x1, 1445, x1 + 670, 1655),
            t,
            b,
            c,
            CARD_BG,
            border=c,
            body_align="center",
            hdr_h=40,
            body_font=F_SM,
        )
        g_boxes.append((gid, box))

    for i in range(3):
        _arrow(
            sc,
            [(g_boxes[i][1][2], 1210), (g_boxes[i + 1][1][0], 1210)],
            NAVY,
            4,
            src_node=g_boxes[i][0],
            dst_node=g_boxes[i + 1][0],
        )
    # Snake transition B4 -> B5 through dedicated horizontal gap y=1380
    _arrow(
        sc,
        [
            (g_boxes[3][1][2], 1210),
            (3100, 1210),
            (3100, 1380),
            (85, 1380),
            (85, 1550),
            (g_boxes[4][1][0], 1550),
        ],
        AMBER,
        4,
        src_node="g4",
        dst_node="g5",
    )
    for i in range(4, 7):
        _arrow(
            sc,
            [(g_boxes[i][1][2], 1550), (g_boxes[i + 1][1][0], 1550)],
            GREEN,
            4,
            src_node=g_boxes[i][0],
            dst_node=g_boxes[i + 1][0],
        )

    return _save_scene(sc, "fig14_testing_4levels_git_8steps.png")
