"""Part 2 diagram builders (fig05 through fig09) with LayoutScene zero-crossing checks."""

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
    F_MONO,
    F_MONO_B,
    F_SM,
    F_SM_B,
    F_XS,
    F_XS_B,
    GREEN,
    GREEN_BG,
    MUTED,
    NAVY,
    PURPLE,
    PURPLE_BG,
    RED,
    RED_BG,
    TEAL,
    TEAL_BG,
    LayoutScene,
    _arrow,
    _card,
    _diamond,
    _draw_wrapped,
    _new_scene,
    _oval,
    _pill,
    _save_scene,
    _sharp_box,
)


def gen_fig05_dfd_level1() -> Path:
    """Build planar DFD Level 1 using Slide Ch.2a S30 primitives (rect/oval/parallel lines)."""
    sc = _new_scene(
        "fig05",
        "BIỂU ĐỒ LUỒNG DỮ LIỆU MỨC 1 (DFD MỨC ĐỈNH — CHUẨN SLIDE CH.2A S30 & S36)",
        "Hình chữ nhật: Tác nhân  •  Hình Oval: Tiến trình (1.0–5.3)  •  "
        "2 vạch song song: Kho dữ liệu (D1–D4)  •  Cân bằng với Mức 0",
    )

    _pill(sc, 215, 165, "TÁC NHÂN (HCN)", NAVY, "#FFFFFF", NAVY, F_SM_B)
    _pill(sc, 780, 165, "TIẾN TRÌNH GIAO TÁC (OVAL)", RED, "#FFFFFF", RED, F_SM_B)
    _pill(sc, 1595, 165, "KHO DỮ LIỆU 3NF (2 VẠCH)", DARK, "#FFFFFF", DARK, F_SM_B)
    _pill(sc, 2425, 165, "TIẾN TRÌNH BIẾN ĐỔI (OVAL)", GREEN, "#FFFFFF", GREEN, F_SM_B)

    ext_o = _sharp_box(
        sc,
        "ext_o",
        (65, 250, 365, 1110),
        "Chủ cửa hàng\n\n(Thu ngân,\nThủ kho &\nQuản trị)",
        BLUE_BG,
        NAVY,
        font=F_SM_B,
        text_fill=NAVY,
        border_w=4,
    )
    ext_c = _sharp_box(
        sc,
        "ext_c",
        (65, 1235, 365, 1465),
        "Khách / Thợ thầu\n\n(Mua hàng &\nTrả nợ FIFO)",
        TEAL_BG,
        TEAL,
        font=F_SM_B,
        text_fill=TEAL,
        border_w=4,
    )

    # Left Transaction Processes as true OVALS (Slide Ch.2a S30)
    p2 = _oval(
        sc,
        "p2",
        780,
        360,
        265,
        125,
        "2.0 Quản lý Kho (F4)\nQuy đổi ĐVT, BQ gia quyền,\nImport Excel 7 cột",
        PURPLE_BG,
        PURPLE,
        F_XS_B,
    )
    p1 = _oval(
        sc,
        "p1",
        780,
        685,
        265,
        125,
        "1.0 Lập hóa đơn POS (F1)\nTìm <50ms, Snapshot giá vốn,\ntrừ kho & ghi nợ ACID",
        BLUE_BG,
        NAVY,
        F_XS_B,
    )
    p3 = _oval(
        sc,
        "p3",
        780,
        1010,
        265,
        125,
        "3.0 Sửa / Hủy HĐ (F5)\nBản -R1 / Lưu đè / Hủy mềm,\nghi audit_logs (cấm DELETE)",
        RED_BG,
        RED,
        F_XS_B,
    )
    p4 = _oval(
        sc,
        "p4",
        780,
        1345,
        265,
        125,
        "4.0 Thu nợ FIFO & Cài đặt\nGạch nợ FIFO, cập nhật dư nợ\n& cấu hình VietQR",
        TEAL_BG,
        TEAL,
        F_XS_B,
    )

    # Data Stores as classic 2 horizontal parallel lines open on both sides
    stores = [
        ("d1", 250, 475, "D1 | categories, products,\n     product_units, stock_movements"),
        ("d2", 575, 800, "D2 | invoices,\n     invoice_items (Snapshot)"),
        ("d3", 900, 1125, "D3 | customers, debt_payments,\n     audit_logs"),
        ("d4", 1225, 1465, "D4 | app_settings\n     (Cấu hình VietQR & Cửa hàng)"),
    ]
    dbox: dict[str, tuple[int, int, int, int]] = {}
    for sid, y1, y2, name in stores:
        box = (1300, y1, 1890, y2)
        sc.register_node(sid, box)
        dbox[sid] = box
        sc.draw.rectangle([box[0], box[1] + 2, box[2], box[3] - 2], fill="#F1F5F9")
        sc.draw.line([(box[0], box[1]), (box[2], box[1])], fill=DARK, width=5)
        sc.draw.line([(box[0], box[3]), (box[2], box[3])], fill=DARK, width=5)
        _draw_wrapped(sc.draw, box, name, F_MONO_B, DARK, align="left", pad=16)

    # Right Transform Processes as true OVALS (Slide Ch.2a S30)
    p51 = _oval(
        sc,
        "p51",
        2425,
        680,
        295,
        145,
        "5.1 Xuất Phiếu & VietQR (F2)\nChạy SAU COMMIT ACID;\n.docx/.xlsx + _HHMMSS nếu khóa",
        GREEN_BG,
        GREEN,
        F_XS_B,
    )
    p52 = _oval(
        sc,
        "p52",
        2425,
        1040,
        295,
        140,
        "5.2 Báo cáo Lãi & Thuế (F3)\nLọc HĐ ACTIVE + Snapshot,\nExcel 2 Sheet, XML & Đối chiếu nợ",
        GREEN_BG,
        GREEN,
        F_XS_B,
    )
    p53 = _oval(
        sc,
        "p53",
        2425,
        1380,
        295,
        135,
        "5.3 Sao lưu & Bản quyền\nHot-copy SQLite -> .efbak\nAES-256-GCM & Ed25519",
        PURPLE_BG,
        PURPLE,
        F_XS_B,
    )

    out_off = _sharp_box(
        sc,
        "out_off",
        (2850, 595, 3145, 765),
        "Khách / Máy in\n\n(Phiếu .docx/.xlsx\n& VietQR)",
        TEAL_BG,
        TEAL,
        F_XS_B,
        TEAL,
        border_w=4,
    )
    out_tax = _sharp_box(
        sc,
        "out_tax",
        (2850, 955, 3145, 1125),
        "Cơ quan Thuế\n\n(Excel 2 Sheet\n& XML UTF-8)",
        GREEN_BG,
        GREEN,
        F_XS_B,
        GREEN,
        border_w=4,
    )
    out_bak = _sharp_box(
        sc,
        "out_bak",
        (2850, 1295, 3145, 1465),
        "Lưu trữ ngoài\n\n(Tệp .efbak &\nlicense.key)",
        PURPLE_BG,
        PURPLE,
        F_XS_B,
        PURPLE,
        border_w=4,
    )

    # Left -> Tx Processes (matching flows (1), (3) of Level 0)
    _arrow(sc, [(ext_o[2], 360), (p2[0], 360)], PURPLE, 4, src_node="ext_o", dst_node="p2")
    _arrow(sc, [(ext_o[2], 685), (p1[0], 685)], NAVY, 4, src_node="ext_o", dst_node="p1")
    _arrow(sc, [(ext_o[2], 1010), (p3[0], 1010)], RED, 4, src_node="ext_o", dst_node="p3")
    _arrow(sc, [(ext_c[2], 1345), (p4[0], 1345)], TEAL, 4, src_node="ext_c", dst_node="p4")

    # Tx Processes -> Data Stores (monotone planar order, 0 crossings)
    _arrow(sc, [(p2[2], 360), (dbox["d1"][0], 360)], PURPLE, 4, src_node="p2", dst_node="d1")
    _arrow(
        sc,
        [(1006, 620), (1165, 620), (1165, 440), (dbox["d1"][0], 440)],
        NAVY,
        4,
        src_node="p1",
        dst_node="d1",
    )
    _arrow(sc, [(p1[2], 690), (dbox["d2"][0], 690)], NAVY, 4, src_node="p1", dst_node="d2")
    _arrow(
        sc,
        [(1012, 950), (1165, 950), (1165, 765), (dbox["d2"][0], 765)],
        RED,
        4,
        src_node="p3",
        dst_node="d2",
    )
    _arrow(sc, [(p3[2], 1015), (dbox["d3"][0], 1015)], RED, 4, src_node="p3", dst_node="d3")
    _arrow(
        sc,
        [(1006, 1280), (1165, 1280), (1165, 1090), (dbox["d3"][0], 1090)],
        TEAL,
        4,
        src_node="p4",
        dst_node="d3",
    )
    _arrow(sc, [(p4[2], 1355), (dbox["d4"][0], 1355)], TEAL, 4, src_node="p4", dst_node="d4")

    # Data Stores -> Transform Processes -> Right Outputs (matching (4), (5), (6), (7))
    _arrow(sc, [(dbox["d2"][2], 675), (p51[0], 675)], GREEN, 4, src_node="d2", dst_node="p51")
    _pill(sc, 2010, 625, "DTO sau COMMIT", GREEN_BG, GREEN, GREEN)
    _arrow(
        sc,
        [(dbox["d2"][2], 770), (2010, 770), (2010, 955), (2191, 955)],
        GREEN,
        4,
        src_node="d2",
        dst_node="p52",
    )
    _arrow(sc, [(dbox["d3"][2], 1030), (p52[0], 1030)], GREEN, 4, src_node="d3", dst_node="p52")
    _arrow(sc, [(dbox["d4"][2], 1370), (p53[0], 1370)], PURPLE, 4, src_node="d4", dst_node="p53")

    _arrow(sc, [(p51[2], 680), (out_off[0], 680)], TEAL, 4, src_node="p51", dst_node="out_off")
    _arrow(sc, [(p52[2], 1040), (out_tax[0], 1040)], GREEN, 4, src_node="p52", dst_node="out_tax")
    _arrow(sc, [(p53[2], 1380), (out_bak[0], 1380)], PURPLE, 4, src_node="p53", dst_node="out_bak")

    _pill(
        sc,
        1600,
        1635,
        "Cân bằng DFD Mức 0: Luồng biên (1)..(7) bảo toàn; "
        "1.0–4.0 ghi ACID qua with uow:; 5.1 chỉ chạy sau COMMIT",
        AMBER_BG,
        AMBER,
        AMBER,
        F_SM_B,
    )

    return _save_scene(sc, "fig05_dfd_level1_top.png")


def gen_fig06_activity_pos() -> Path:
    """Build 4-swimlane Activity Diagram for POS ACID checkout and lock-safe Office export."""
    sc = _new_scene(
        "fig06",
        "LUỒNG HOẠT ĐỘNG LẬP HÓA ĐƠN ACID, SNAPSHOT GIÁ VỐN & CHỐNG KHÓA FILE (F1–F2)",
        "Activity Swimlane 4 làn — Khớp create_invoice() & "
        "_post_commit_export() trong InvoiceService",
    )

    lanes = [
        (70, 825, "1. Chủ cửa hàng / PosScreen (UI)", NAVY),
        (825, 1595, "2. InvoiceService (Nghiệp vụ)", PURPLE),
        (1595, 2365, "3. IUnitOfWork (CSDL ACID 3NF)", RED),
        (2365, 3130, "4. InvoiceExporter (Office / VietQR)", GREEN),
    ]
    for x1, x2, title, col in lanes:
        sc.draw.rectangle([x1, 155, x2, 1695], fill=CARD_BG, outline=col, width=3)
        sc.draw.rectangle([x1, 155, x2, 220], fill=col)
        sc.draw.text(((x1 + x2) // 2, 188), title, font=F_B, fill="#FFFFFF", anchor="mm")

    # Start & Lane 1
    start_b = (425, 248, 470, 292)
    sc.register_node("start", start_b)
    sc.draw.ellipse(list(start_b), fill=DARK)

    _card(
        sc,
        "search",
        (140, 325, 755, 440),
        "Tìm không dấu [F2] (< 50ms)",
        "Gõ '27 pvc' -> xổ tối đa 15 gợi ý\nkèm giá bán, tồn kho, vị trí kệ",
        NAVY,
        BLUE_BG,
        body_align="center",
        hdr_h=38,
    )
    _diamond(sc, "d_dup", 447, 565, 240, 82, "Trùng (product_id,\nunit_name) trong giỏ?")
    _card(
        sc,
        "merge",
        (105, 710, 425, 860),
        "Cộng gộp (Enter)",
        "Cộng dồn SL +\nđẩy Undo 50 bước",
        TEAL,
        TEAL_BG,
        body_align="center",
        hdr_h=38,
        body_font=F_XS,
    )
    _card(
        sc,
        "addrow",
        (470, 710, 790, 860),
        "Thêm dòng mới",
        "Đẩy CartState mới\nvào CartHistory",
        NAVY,
        BLUE_BG,
        body_align="center",
        hdr_h=38,
        body_font=F_XS,
    )
    c_submit = _card(
        sc,
        "submit",
        (140, 960, 755, 1110),
        "Chốt đơn [F8] / [F9] / [Ctrl+Shift+S]",
        "Khóa nút chống bấm đúp (_saving=True)\n& truyền CreateInvoiceRequest DTO",
        NAVY,
        BLUE_BG,
        body_align="center",
        hdr_h=40,
    )
    c_toast = _card(
        sc,
        "toast",
        (260, 1465, 765, 1620),
        "Mở khóa nút & Báo kết quả",
        "Nếu có export_warning (lưu _HHMMSS)\nhiện cảnh báo đường dẫn dự phòng",
        GREEN,
        GREEN_BG,
        body_align="center",
        hdr_h=40,
        body_font=F_XS,
    )
    end_b = (125, 1508, 195, 1578)
    sc.register_node("end", end_b)
    sc.draw.ellipse(list(end_b), fill=CARD_BG, outline=DARK, width=5)
    sc.draw.ellipse([139, 1522, 181, 1564], fill=DARK)

    _arrow(sc, [(447, 292), (447, 325)], DARK, 4, src_node="start", dst_node="search")
    _arrow(sc, [(447, 440), (447, 483)], DARK, 4, src_node="search", dst_node="d_dup")
    _arrow(sc, [(295, 610), (265, 610), (265, 710)], TEAL, 4, src_node="d_dup", dst_node="merge")
    _pill(sc, 168, 668, "Có (Popup)", TEAL_BG, TEAL)
    _arrow(sc, [(600, 610), (630, 610), (630, 710)], NAVY, 4, src_node="d_dup", dst_node="addrow")
    _pill(sc, 718, 668, "Không", BLUE_BG, NAVY)
    _arrow(
        sc,
        [(265, 860), (265, 912), (415, 912), (415, 960)],
        DARK,
        4,
        src_node="merge",
        dst_node="submit",
    )
    _arrow(
        sc,
        [(630, 860), (630, 912), (480, 912), (480, 960)],
        DARK,
        4,
        src_node="addrow",
        dst_node="submit",
    )

    # Lane 2
    c_pyd = _card(
        sc,
        "pyd",
        (885, 325, 1535, 470),
        "Kiểm định Pydantic & Decimal",
        "SL > 0, giá >= 0, chiết khấu <= subtotal\nTính tổng tiền (cấm float 100%)",
        PURPLE,
        PURPLE_BG,
        body_align="center",
        hdr_h=40,
    )
    _diamond(sc, "d_cust", 1210, 615, 250, 90, "Trả thiếu tiền mà\nchưa chọn Khách hàng?")
    _card(
        sc,
        "nocust",
        (885, 775, 1475, 895),
        "Chặn: ERR_DEBT_NO_CUSTOMER",
        "Bật CustomerPickerDialog chọn/tạo nhanh KH",
        RED,
        RED_BG,
        body_align="center",
        hdr_h=38,
        body_font=F_XS,
    )
    _diamond(sc, "d_stock", 1210, 1045, 250, 90, "Vượt tồn kho khi\nallow_negative=False?")
    _card(
        sc,
        "neg",
        (885, 1215, 1535, 1350),
        "Hỏi xác nhận xuất âm",
        "ERR_STOCK_INSUFFICIENT ->\nNếu Đồng ý thì gọi lại allow=True",
        AMBER,
        AMBER_BG,
        body_align="center",
        hdr_h=38,
        body_font=F_XS,
    )

    _arrow(
        sc,
        [(c_submit[2], 1035), (848, 1035), (848, 400), (c_pyd[0], 400)],
        PURPLE,
        4,
        src_node="submit",
        dst_node="pyd",
    )
    _arrow(sc, [(1210, 470), (1210, 525)], DARK, 4, src_node="pyd", dst_node="d_cust")
    _arrow(sc, [(1210, 705), (1210, 775)], RED, 4, src_node="d_cust", dst_node="nocust")
    _pill(sc, 1275, 738, "Có", RED_BG, RED)
    _arrow(
        sc,
        [(1460, 615), (1560, 615), (1560, 930), (1210, 930), (1210, 955)],
        DARK,
        4,
        src_node="d_cust",
        dst_node="d_stock",
    )
    _pill(sc, 1525, 770, "Không", GREEN_BG, GREEN)
    _arrow(sc, [(1210, 1135), (1210, 1215)], AMBER, 4, src_node="d_stock", dst_node="neg")
    _pill(sc, 1275, 1172, "Có", AMBER_BG, AMBER)

    # Lane 3
    c_tx1 = _card(
        sc,
        "tx1",
        (1655, 325, 2305, 480),
        "BEGIN ACID (with uow:)",
        "Sinh mã HD-YYYYMMDD-XXXX\nĐọc products.current_cost hiện hành",
        RED,
        RED_BG,
        body_align="center",
        hdr_h=40,
    )
    _card(
        sc,
        "tx2",
        (1655, 535, 2305, 760),
        "Chụp cứng Giá vốn (Snapshot)",
        "INSERT invoices & invoice_items\nGhi cứng cost_price_at_sale,\n"
        "product_name_snapshot; assert SUM == sub",
        RED,
        "#FFF1F2",
        body_align="center",
        hdr_h=40,
    )
    _card(
        sc,
        "tx3",
        (1655, 815, 2305, 1015),
        "Cập nhật Kho, Nợ & Cấu hình",
        "Trừ stock_qty, ghi stock_movements(SALE),\ncộng customers.total_debt & đọc app_settings",
        RED,
        RED_BG,
        body_align="center",
        hdr_h=40,
    )
    _diamond(sc, "d_err", 1980, 1165, 230, 85, "Phát sinh ngoại lệ\ntrong giao dịch DB?")
    _card(
        sc,
        "rb",
        (1625, 1315, 1935, 1465),
        "ROLLBACK 100%",
        "Khôi phục toàn vẹn\nkho, công nợ, hóa đơn",
        RED,
        RED_BG,
        body_align="center",
        hdr_h=38,
        body_font=F_XS,
    )
    c_cm = _card(
        sc,
        "cm",
        (1985, 1315, 2285, 1465),
        "COMMIT THÀNH CÔNG",
        "Dữ liệu tài chính đã\nbất biến trong CSDL",
        GREEN,
        GREEN_BG,
        body_align="center",
        hdr_h=38,
        body_font=F_XS,
    )

    _arrow(
        sc,
        [(1460, 1045), (1620, 1045), (1620, 405), (c_tx1[0], 405)],
        RED,
        4,
        src_node="d_stock",
        dst_node="tx1",
    )
    _pill(sc, 1538, 1012, "Đủ kho", GREEN_BG, GREEN)
    _arrow(sc, [(1980, 480), (1980, 535)], DARK, 4, src_node="tx1", dst_node="tx2")
    _arrow(sc, [(1980, 760), (1980, 815)], DARK, 4, src_node="tx2", dst_node="tx3")
    _arrow(sc, [(1980, 1015), (1980, 1080)], DARK, 4, src_node="tx3", dst_node="d_err")
    _arrow(sc, [(1820, 1215), (1780, 1215), (1780, 1315)], RED, 4, src_node="d_err", dst_node="rb")
    _pill(sc, 1720, 1265, "Có lỗi", RED_BG, RED)
    _arrow(
        sc, [(2140, 1215), (2145, 1215), (2145, 1315)], GREEN, 4, src_node="d_err", dst_node="cm"
    )
    _pill(sc, 2225, 1265, "Sạch", GREEN_BG, GREEN)

    # Lane 4
    c_prep = _card(
        sc,
        "prep",
        (2445, 325, 3075, 505),
        "Chuẩn bị Chứng từ (Sau COMMIT)",
        "Đọc số tiền chữ (number_to_vn_words)\nSinh ảnh PNG VietQR EMVCo offline\n"
        "Tạo thư mục HoaDon/YYYY-MM/",
        GREEN,
        GREEN_BG,
        body_align="center",
        hdr_h=40,
    )
    _card(
        sc,
        "exp",
        (2445, 575, 3075, 750),
        "Xuất Word [F9] / Excel [F8]",
        "docxtpl + InlineImage QR (2.8cm)\nopenpyxl giữ công thức =ROUND, =SUM",
        GREEN,
        GREEN_BG,
        body_align="center",
        hdr_h=40,
    )
    _diamond(sc, "d_lock", 2760, 900, 250, 90, "Tệp đích đang bị\nWord/Excel mở (PermissionError)?")
    _card(
        sc,
        "bak",
        (2435, 1080, 2745, 1290),
        "Lưu bản _HHMMSS",
        "Gắn hậu tố giờ lưu bản\ndự phòng + export_warning\n(KHÔNG rollback DB)",
        AMBER,
        AMBER_BG,
        body_align="center",
        hdr_h=38,
        body_font=F_XS,
    )
    _card(
        sc,
        "ok",
        (2780, 1080, 3095, 1290),
        "Xuất tệp chuẩn",
        "Lưu đúng tên mã\nHD-YYYYMMDD-XXXX\nkhông lỗi khóa tệp",
        GREEN,
        GREEN_BG,
        body_align="center",
        hdr_h=38,
        body_font=F_XS,
    )

    _arrow(
        sc,
        [(c_cm[2], 1390), (2395, 1390), (2395, 415), (c_prep[0], 415)],
        GREEN,
        4,
        src_node="cm",
        dst_node="prep",
    )
    _pill(sc, 2365, 1455, "Sau COMMIT", GREEN_BG, GREEN, GREEN)
    _arrow(sc, [(2760, 505), (2760, 575)], DARK, 4, src_node="prep", dst_node="exp")
    _arrow(sc, [(2760, 750), (2760, 810)], DARK, 4, src_node="exp", dst_node="d_lock")
    _arrow(
        sc, [(2600, 950), (2590, 950), (2590, 1080)], AMBER, 4, src_node="d_lock", dst_node="bak"
    )
    _pill(sc, 2495, 1012, "Có lỗi khóa", AMBER_BG, AMBER)
    _arrow(sc, [(2920, 950), (2937, 950), (2937, 1080)], GREEN, 4, src_node="d_lock", dst_node="ok")
    _pill(sc, 3015, 1012, "Không", GREEN_BG, GREEN)

    _arrow(
        sc,
        [(2590, 1290), (2590, 1525), (c_toast[2], 1525)],
        DARK,
        4,
        src_node="bak",
        dst_node="toast",
    )
    _arrow(
        sc,
        [(2937, 1290), (2937, 1562), (c_toast[2], 1562)],
        GREEN,
        4,
        src_node="ok",
        dst_node="toast",
    )
    _arrow(sc, [(c_toast[0], 1543), (end_b[2], 1543)], DARK, 4, src_node="toast", dst_node="end")

    return _save_scene(sc, "fig06_activity_pos_acid_export.png")


def gen_fig07_activity_revision_fifo() -> Path:
    """Build Activity Diagrams for F5 Invoice Revision/Cancel and F3 FIFO Debt Allocation."""
    sc = _new_scene(
        "fig07",
        "LUỒNG HOẠT ĐỘNG SỬA/HỦY HÓA ĐƠN CŨ (F5) & GẠCH NỢ FIFO (F3)",
        "Khớp InvoiceService (edit_revision / edit_overwrite / cancel_invoice) "
        "& DebtService.pay_debt_fifo()",
    )

    # Left panel: F5 Revision / Overwrite / Cancel
    sc.draw.rounded_rectangle([60, 155, 1810, 1700], radius=20, fill=CARD_BG, outline=NAVY, width=4)
    sc.draw.text(
        (935, 200),
        "A. LUỒNG SỬA / HỦY HÓA ĐƠN CŨ (F5 — BẤT BIẾN CẤM DELETE)",
        font=F_H2,
        fill=NAVY,
        anchor="mm",
    )

    _card(
        sc,
        "f5_s",
        (505, 245, 1365, 360),
        "1. Tra cứu hóa đơn (< 100ms)",
        "search_history(): mã HD-*, SĐT hoặc tên khách không dấu trên HistoryScreen",
        NAVY,
        BLUE_BG,
        body_align="center",
        hdr_h=38,
    )
    _diamond(sc, "d_act", 935, 485, 290, 78, "record_status == 'ACTIVE'?")
    _card(
        sc,
        "f5_blk",
        (1355, 425, 1770, 545),
        "Chặn thao tác",
        "ERR_INVOICE_NOT_ACTIVE\n(Bỏ qua REPLACED/CANCELLED)",
        RED,
        RED_BG,
        body_align="center",
        hdr_h=36,
        body_font=F_XS,
    )
    _diamond(sc, "d_mode", 935, 685, 325, 80, "Chọn nghiệp vụ trên EditModeDialog")

    _card(
        sc,
        "c_rev",
        (95, 845, 620, 1475),
        "Chế độ 1: Tạo bản mới -R1 (Mặc định)",
        "1. Bản cũ -> REPLACED.\n"
        "2. Hoàn 100% kho (INVOICE_EDIT)\n"
        "   & hoàn lại dư nợ cũ của KH.\n"
        "3. Giữ nguyên cost_price_at_sale cho\n"
        "   mặt hàng cũ; lấy current_cost hàng mới.\n"
        "4. Sinh mã -R1/-R2 (parent_invoice_id),\n"
        "   ACTIVE, trừ kho & cộng nợ mới.\n"
        "5. audit_logs (action='REVISION_INVOICE').",
        TEAL,
        TEAL_BG,
        body_align="left",
        hdr_h=44,
        body_font=F_XS,
    )
    _card(
        sc,
        "c_ov",
        (660, 845, 1205, 1475),
        "Chế độ 2: Lưu đè (Overwrite)",
        "1. Cảnh báo đỏ nếu sửa khác ngày.\n"
        "2. CẤM xóa bớt dòng hàng đã bán.\n"
        "3. Tính delta tồn kho theo từng dòng.\n"
        "4. Bù trừ stock_qty & ghi stock_movements\n"
        "   (movement_type='INVOICE_EDIT').\n"
        "5. Bảo toàn cost_price_at_sale.\n"
        "6. audit_logs (action='OVERWRITE_INVOICE').",
        AMBER,
        AMBER_BG,
        body_align="left",
        hdr_h=44,
        body_font=F_XS,
    )
    _card(
        sc,
        "c_can",
        (1245, 845, 1775, 1475),
        "Chế độ 3: Hủy đơn (Cancel)",
        "1. Bắt buộc nhập lý do hủy hóa đơn.\n"
        "2. Đổi record_status -> CANCELLED\n"
        "   (CẤM dùng DELETE ở tầng DB).\n"
        "3. Hoàn 100% tồn kho về products &\n"
        "   stock_movements ('INVOICE_CANCEL').\n"
        "4. Trừ lại dư nợ chưa trả ở customers.\n"
        "5. audit_logs (action='CANCEL_INVOICE').",
        RED,
        RED_BG,
        body_align="left",
        hdr_h=44,
        body_font=F_XS,
    )
    _card(
        sc,
        "f5_end",
        (225, 1545, 1645, 1665),
        "COMMIT ACID + Xuất lại Chứng từ",
        "Nếu bản mới ở trạng thái ACTIVE -> cho phép reexport_invoice() "
        "kèm mã -R1; khóa sửa khi hủy.",
        NAVY,
        BLUE_BG,
        body_align="center",
        hdr_h=38,
    )

    _arrow(sc, [(935, 360), (935, 407)], DARK, 4, src_node="f5_s", dst_node="d_act")
    _arrow(sc, [(1225, 485), (1355, 485)], RED, 4, src_node="d_act", dst_node="f5_blk")
    _pill(sc, 1290, 450, "Không", RED_BG, RED)
    _arrow(sc, [(935, 563), (935, 605)], GREEN, 4, src_node="d_act", dst_node="d_mode")
    _pill(sc, 1000, 584, "ACTIVE", GREEN_BG, GREEN)
    _arrow(sc, [(610, 685), (357, 685), (357, 845)], TEAL, 4, src_node="d_mode", dst_node="c_rev")
    _arrow(sc, [(935, 765), (935, 845)], AMBER, 4, src_node="d_mode", dst_node="c_ov")
    _arrow(sc, [(1260, 685), (1510, 685), (1510, 845)], RED, 4, src_node="d_mode", dst_node="c_can")
    for nid, cx_b in (("c_rev", 357), ("c_ov", 935), ("c_can", 1510)):
        _arrow(sc, [(cx_b, 1475), (cx_b, 1545)], DARK, 4, src_node=nid, dst_node="f5_end")

    # Right panel: F3 FIFO Debt Allocation
    sc.draw.rounded_rectangle(
        [1850, 155, 3140, 1700], radius=20, fill=CARD_BG, outline=GREEN, width=4
    )
    sc.draw.text(
        (2495, 200),
        "B. LUỒNG GẠCH NỢ KHÁCH / THỢ THẦU FIFO (F3)",
        font=F_H2,
        fill=GREEN,
        anchor="mm",
    )

    _card(
        sc,
        "d_inp",
        (1910, 260, 2500, 405),
        "1. Nhập số tiền trả P",
        "Chọn khách hàng trên ReportTaxScreen\nKiểm tra 0 < P <= customers.total_debt",
        GREEN,
        GREEN_BG,
        body_align="center",
        hdr_h=40,
    )
    _diamond(sc, "d_over", 2820, 332, 240, 74, "P > total_debt?")
    _card(
        sc,
        "d_err",
        (2610, 475, 3030, 585),
        "Lỗi vượt dư nợ",
        "ERR_DEBT_OVERPAY",
        RED,
        RED_BG,
        body_align="center",
        hdr_h=36,
        body_font=F_XS,
    )
    _card(
        sc,
        "d_qry",
        (1910, 475, 2520, 675),
        "2. Truy vấn HĐ nợ (FIFO)",
        "list_unpaid_by_customer_fifo():\n"
        "WHERE customer_id=? AND record_status='ACTIVE'\n"
        "AND payment_status IN ('UNPAID','PARTIAL')\n"
        "ORDER BY created_at ASC, invoice_id ASC",
        NAVY,
        BLUE_BG,
        body_align="center",
        hdr_h=40,
        body_font=F_XS,
    )
    _card(
        sc,
        "d_loop",
        (1910, 755, 3080, 1085),
        "3. Vòng lặp phân bổ khấu trừ tuần tự (trong with uow:)",
        "Khởi tạo P_còn_lại = P; duyệt từng hóa đơn từ cũ nhất đến mới nhất:\n"
        "• due = total_amount - paid_amount  (phần còn nợ của hóa đơn)\n"
        "• applied = min(P_còn_lại, due);   P_còn_lại -= applied\n"
        "• new_paid = paid_amount + applied;   "
        "payment_status = 'PAID' nếu new_paid == total else 'PARTIAL'\n"
        "• update_header_status(invoice_id, paid_amount=new_paid, payment_status=...)",
        TEAL,
        TEAL_BG,
        body_align="left",
        hdr_h=44,
        body_font=F_SM,
    )
    _card(
        sc,
        "d_save",
        (1910, 1170, 3080, 1390),
        "4. Ghi nhận Thanh toán, Giảm Dư nợ & Audit Log",
        "• INSERT debt_payments(customer_id, amount=P, paid_at, note)\n"
        "• UPDATE customers SET total_debt = total_debt - P\n"
        "• INSERT audit_logs(action_type='DEBT_PAYMENT_FIFO', detail_json=allocations)",
        GREEN,
        GREEN_BG,
        body_align="left",
        hdr_h=44,
        body_font=F_SM,
    )
    _card(
        sc,
        "d_stmt",
        (1910, 1475, 3080, 1650),
        "5. COMMIT ACID & Xuất Bảng đối chiếu Công nợ",
        "Khách hàng có thể xuất ngay bảng đối chiếu công nợ chi tiết (.docx / .xlsx)\n"
        "qua nút [Xuất đối chiếu Word / Excel] trên ReportTaxScreen",
        NAVY,
        BLUE_BG,
        body_align="center",
        hdr_h=42,
    )

    _arrow(sc, [(2500, 332), (2580, 332)], DARK, 4, src_node="d_inp", dst_node="d_over")
    _arrow(sc, [(2820, 406), (2820, 475)], RED, 4, src_node="d_over", dst_node="d_err")
    _pill(sc, 2890, 435, "Vượt", RED_BG, RED)
    _arrow(sc, [(2215, 405), (2215, 475)], GREEN, 4, src_node="d_inp", dst_node="d_qry")
    _arrow(sc, [(2215, 675), (2215, 755)], DARK, 4, src_node="d_qry", dst_node="d_loop")
    _arrow(sc, [(2495, 1085), (2495, 1170)], GREEN, 4, src_node="d_loop", dst_node="d_save")
    _arrow(sc, [(2495, 1390), (2495, 1475)], NAVY, 4, src_node="d_save", dst_node="d_stmt")

    return _save_scene(sc, "fig07_activity_revision_fifo.png")


# ------------------------------------------------------------------------------
# FIG 08: SYSTEM STATE TRANSITION DIAGRAMS (3 MACHINES)
# ------------------------------------------------------------------------------
def gen_fig08_state_transitions() -> Path:
    sc = _new_scene(
        "fig08",
        "BIỂU ĐỒ CHUYỂN TRẠNG THÁI HỆ THỐNG (STATE TRANSITION DIAGRAMS)",
        "Phân tích hành vi ET3260 Chương IV: Vòng đời Hóa đơn (record_status), "
        "Công nợ (payment_status) & Bản quyền",
    )

    # Machine 1 (Top Left): invoices.record_status
    sc.draw.rounded_rectangle([65, 155, 1655, 955], radius=20, fill=CARD_BG, outline=NAVY, width=4)
    sc.draw.text(
        (860, 200),
        "1. VÒNG ĐỜI HIỆU LỰC HÓA ĐƠN (invoices.record_status — Cấm DELETE)",
        font=F_H2,
        fill=NAVY,
        anchor="mm",
    )
    st_start1 = (115, 535, 160, 580)
    sc.register_node("s1_0", st_start1)
    sc.draw.ellipse(list(st_start1), fill=DARK)

    _card(
        sc,
        "s_act",
        (315, 470, 745, 645),
        "ACTIVE (Hiệu lực)",
        "• Được tính Doanh thu, Giá vốn,\n  Lãi gộp & Bảng kê Thuế.\n• Cho phép sửa hoặc hủy đơn.",
        GREEN,
        GREEN_BG,
        body_align="left",
        hdr_h=42,
        body_font=F_XS,
    )
    _card(
        sc,
        "s_rep",
        (1140, 285, 1595, 480),
        "REPLACED (Đã thay thế)",
        "• Bản cũ sau edit_revision().\n"
        "• Đã hoàn 100% kho & nợ cũ.\n"
        "• Khóa sửa/hủy tiếp (READ-ONLY).",
        AMBER,
        AMBER_BG,
        body_align="left",
        hdr_h=42,
        body_font=F_XS,
    )
    _card(
        sc,
        "s_can",
        (1140, 680, 1595, 875),
        "CANCELLED (Đã hủy)",
        "• Trạng thái sau cancel_invoice().\n"
        "• Hoàn 100% kho (INVOICE_CANCEL).\n"
        "• Lưu vết vĩnh viễn audit_logs.",
        RED,
        RED_BG,
        body_align="left",
        hdr_h=42,
        body_font=F_XS,
    )
    _arrow(sc, [(160, 557), (315, 557)], DARK, 4, src_node="s1_0", dst_node="s_act")
    _pill(sc, 232, 515, "Chốt / Tạo HĐ", BLUE_BG, NAVY)
    _arrow(
        sc,
        [(475, 470), (475, 365), (595, 365), (595, 470)],
        NAVY,
        4,
        src_node="s_act",
        dst_node="s_act",
    )
    _pill(sc, 535, 325, "edit_overwrite [ACTIVE] / Cập nhật Delta", BLUE_BG, NAVY)
    _arrow(
        sc,
        [(745, 520), (935, 520), (935, 382), (1140, 382)],
        AMBER,
        4,
        src_node="s_act",
        dst_node="s_rep",
    )
    _pill(sc, 935, 450, "edit_revision [ACTIVE] / Tạo -R1", AMBER_BG, AMBER)
    _arrow(
        sc,
        [(745, 600), (935, 600), (935, 777), (1140, 777)],
        RED,
        4,
        src_node="s_act",
        dst_node="s_can",
    )
    _pill(sc, 935, 690, "cancel_invoice [có lý do] / Hoàn 100%", RED_BG, RED)

    # Machine 2 (Top Right): invoices.payment_status
    sc.draw.rounded_rectangle(
        [1695, 155, 3135, 955], radius=20, fill=CARD_BG, outline=TEAL, width=4
    )
    sc.draw.text(
        (2415, 200),
        "2. VÒNG ĐỜI THANH TOÁN / NỢ (invoices.payment_status)",
        font=F_H2,
        fill=TEAL,
        anchor="mm",
    )
    st_start2 = (2392, 248, 2438, 294)
    sc.register_node("s2_0", st_start2)
    sc.draw.ellipse(list(st_start2), fill=DARK)

    _card(
        sc,
        "p_unp",
        (1755, 415, 2245, 595),
        "UNPAID (Chưa trả)",
        "paid_amount == 0\n(Toàn bộ tổng tiền ghi nợ KH)",
        RED,
        RED_BG,
        body_align="center",
        hdr_h=40,
        body_font=F_XS,
    )
    _card(
        sc,
        "p_par",
        (1755, 720, 2325, 900),
        "PARTIAL (Trả một phần)",
        "0 < paid_amount < total_amount\nChờ trả thêm theo thứ tự FIFO",
        AMBER,
        AMBER_BG,
        body_align="center",
        hdr_h=40,
        body_font=F_XS,
    )
    _card(
        sc,
        "p_paid",
        (2595, 720, 3075, 900),
        "PAID (Đã thanh toán đủ)",
        "paid_amount >= total_amount\nKhông còn dư nợ trên hóa đơn",
        GREEN,
        GREEN_BG,
        body_align="center",
        hdr_h=40,
        body_font=F_XS,
    )
    _arrow(sc, [(2392, 271), (2000, 271), (2000, 415)], RED, 4, src_node="s2_0", dst_node="p_unp")
    _pill(sc, 2180, 271, "paid == 0", RED_BG, RED)
    _arrow(
        sc, [(2438, 271), (2835, 271), (2835, 720)], GREEN, 4, src_node="s2_0", dst_node="p_paid"
    )
    _pill(sc, 2675, 271, "paid == total", GREEN_BG, GREEN)
    _arrow(
        sc,
        [(2415, 294), (2415, 650), (2135, 650), (2135, 720)],
        AMBER,
        4,
        src_node="s2_0",
        dst_node="p_par",
    )
    _pill(sc, 2415, 455, "0 < paid < total", AMBER_BG, AMBER)
    _arrow(sc, [(2000, 595), (2000, 720)], AMBER, 4, src_node="p_unp", dst_node="p_par")
    _pill(sc, 1920, 658, "Trả FIFO [P < due]", AMBER_BG, AMBER)
    _arrow(sc, [(2325, 810), (2595, 810)], GREEN, 4, src_node="p_par", dst_node="p_paid")
    _pill(sc, 2460, 810, "Trả FIFO [P >= due]", GREEN_BG, GREEN)

    # Machine 3 (Bottom full width): License Read-Only State
    sc.draw.rounded_rectangle(
        [65, 995, 3135, 1700], radius=20, fill=CARD_BG, outline=PURPLE, width=4
    )
    sc.draw.text(
        (1600, 1040),
        "3. TRẠNG THÁI CHẾ ĐỘ BẢN QUYỀN OFFLINE (LicenseStatusDTO.read_only — Ed25519 + MachineID)",
        font=F_H2,
        fill=PURPLE,
        anchor="mm",
    )
    st_start3 = (120, 1345, 166, 1391)
    sc.register_node("s3_0", st_start3)
    sc.draw.ellipse(list(st_start3), fill=DARK)

    _card(
        sc,
        "lic_chk",
        (305, 1275, 885, 1465),
        "KIỂM TRA KHỞI ĐỘNG (check_license)",
        "Đọc %LOCALAPPDATA% / thư mục app / license.key\n"
        "Đối chiếu chữ ký Ed25519 + MachineID 16 hex",
        NAVY,
        BLUE_BG,
        body_align="center",
        hdr_h=42,
        body_font=F_XS,
    )
    _card(
        sc,
        "lic_full",
        (1345, 1115, 2245, 1345),
        "CHẾ ĐỘ ĐẦY ĐỦ (read_only = False)",
        "• Mở khóa toàn bộ 5 màn hình: Bán hàng [F8]/[F9], Kho,\n"
        "  Sửa/Hủy HĐ (F5), Gạch nợ FIFO, Sao lưu & Khôi phục .efbak.",
        GREEN,
        GREEN_BG,
        body_align="left",
        hdr_h=42,
        body_font=F_XS,
    )
    _card(
        sc,
        "lic_ro",
        (1345, 1425, 2245, 1665),
        "CHẾ ĐỘ CHỈ ĐỌC (read_only = True — ERR_LICENSE_INVALID)",
        "• Hiện Banner đỏ toàn cục ở MainWindow.\n"
        "• Khóa nút lưu/chốt/nhập/sửa/hủy/FIFO ở 5 màn hình.\n"
        "• Vẫn cho xem Lịch sử, xuất lại Word/Excel cũ & nạp license.key mới.",
        RED,
        RED_BG,
        body_align="left",
        hdr_h=42,
        body_font=F_XS,
    )
    _card(
        sc,
        "lic_inst",
        (2545, 1270, 3075, 1470),
        "NẠP KHÓA (install_license)",
        "Người dùng chọn license.key hợp lệ\ntrên SettingsScreen -> "
        "phát tín hiệu\nlicense_changed áp dụng ngay",
        PURPLE,
        PURPLE_BG,
        body_align="center",
        hdr_h=42,
        body_font=F_XS,
    )

    _arrow(sc, [(166, 1368), (305, 1368)], DARK, 4, src_node="s3_0", dst_node="lic_chk")
    _arrow(
        sc,
        [(885, 1325), (1095, 1325), (1095, 1230), (1345, 1230)],
        GREEN,
        4,
        src_node="lic_chk",
        dst_node="lic_full",
    )
    _pill(sc, 1095, 1278, "[Ed25519 hợp lệ] / Mở khóa", GREEN_BG, GREEN)
    _arrow(
        sc,
        [(885, 1410), (1095, 1410), (1095, 1545), (1345, 1545)],
        RED,
        4,
        src_node="lic_chk",
        dst_node="lic_ro",
    )
    _pill(sc, 1095, 1480, "[Sai / Thiếu] / Khóa ghi", RED_BG, RED)
    _arrow(
        sc,
        [(2245, 1545), (2810, 1545), (2810, 1470)],
        PURPLE,
        4,
        src_node="lic_ro",
        dst_node="lic_inst",
    )
    _arrow(
        sc,
        [(2810, 1270), (2810, 1230), (2245, 1230)],
        GREEN,
        4,
        src_node="lic_inst",
        dst_node="lic_full",
    )
    _pill(sc, 2530, 1230, "Nạp key [hợp lệ] / Mở khóa", GREEN_BG, GREEN)

    return _save_scene(sc, "fig08_state_transitions.png")


# ------------------------------------------------------------------------------
# FIG 09: PLANAR 10-TABLE 3NF ERD (BRIDGE TABLES BETWEEN HUBS -> ZERO CROSSINGS!)
# ------------------------------------------------------------------------------
def _db_table(
    sc: LayoutScene,
    node_id: str,
    x: int,
    y: int,
    w: int,
    title: str,
    fields: list[tuple[str, str, str]],
    hdr_fill: str,
    bg_fill: str = CARD_BG,
    no_delete: bool = False,
) -> tuple[int, int, int, int]:
    row_h = 33
    hdr_h = 44
    h = hdr_h + len(fields) * row_h + 12
    box = (x, y, x + w, y + h)
    sc.register_node(node_id, box)
    draw = sc.draw
    draw.rounded_rectangle(box, radius=12, fill=bg_fill, outline=hdr_fill, width=4)
    draw.rounded_rectangle([x, y, x + w, y + hdr_h], radius=12, fill=hdr_fill)
    draw.rectangle([x, y + hdr_h - 12, x + w, y + hdr_h], fill=hdr_fill)
    draw.text((x + 14, y + hdr_h // 2), title, font=F_SM_B, fill="#FFFFFF", anchor="lm")
    if no_delete:
        _pill(
            sc,
            x + w - 76,
            y + hdr_h // 2,
            "NO DELETE",
            "#FEF2F2",
            RED,
            RED,
            F_XS,
            8,
            3,
            register=False,
        )

    ry = y + hdr_h + 7
    for tag, col_name, typ in fields:
        if tag == "SNAP":
            draw.rectangle([x + 6, ry - 2, x + w - 6, ry + row_h - 4], fill="#FFE4E6")
        tag_col = RED if tag in ("PK", "SNAP") else (PURPLE if tag == "FK" else TEAL)
        if tag:
            draw.text((x + 14, ry + 4), tag, font=F_MONO_B, fill=tag_col)
        col_font = F_MONO_B if tag == "SNAP" else F_MONO
        draw.text((x + 84, ry + 4), col_name, font=col_font, fill=DARK)
        draw.text((x + w - 12, ry + 4), typ, font=F_XS, fill=MUTED, anchor="ra")
        ry += row_h
    return box


def _crows_foot(draw, pt: tuple[int, int], side: str, col: str) -> None:
    x, y = pt
    if side == "left":
        draw.line([(x - 18, y), (x, y - 10)], fill=col, width=4)
        draw.line([(x - 18, y), (x, y + 10)], fill=col, width=4)
    elif side == "right":
        draw.line([(x + 18, y), (x, y - 10)], fill=col, width=4)
        draw.line([(x + 18, y), (x, y + 10)], fill=col, width=4)
    elif side == "top":
        draw.line([(x, y - 18), (x - 10, y)], fill=col, width=4)
        draw.line([(x, y - 18), (x + 10, y)], fill=col, width=4)
    elif side == "bottom":
        draw.line([(x, y + 18), (x - 10, y)], fill=col, width=4)
        draw.line([(x, y + 18), (x + 10, y)], fill=col, width=4)


def gen_fig09_erd_3nf() -> Path:
    """Build planar 10-table 3NF ERD where bridge tables sit cleanly between hubs (0 crossings)."""
    sc = _new_scene(
        "fig09",
        "THIẾT KẾ CSDL QUAN HỆ 10 BẢNG CHUẨN 3NF (ELECTROFLOWDB — ERD VẬT LÝ)",
        "Bố cục phẳng 0 đường khóa ngoại cắt nhau • Snapshot giá vốn • "
        "DCL DENY DELETE 4 bảng tài chính",
    )

    # Col 1 (x=65..745): Categories -> Products -> Product Units
    t_cat = _db_table(
        sc,
        "cat",
        65,
        165,
        680,
        "1. categories",
        [
            ("PK", "category_id", "INT IDENTITY"),
            ("UQ", "name", "NVARCHAR(100)"),
            ("", "description", "NVARCHAR(255)"),
        ],
        NAVY,
    )
    t_prod = _db_table(
        sc,
        "prod",
        65,
        425,
        680,
        "2. products",
        [
            ("PK", "product_id", "INT IDENTITY"),
            ("UQ", "sku", "VARCHAR(50)"),
            ("FK", "category_id", "-> categories"),
            ("", "name", "NVARCHAR(200)"),
            ("IX", "search_text", "ASCII không dấu"),
            ("", "base_unit", "NVARCHAR(30)"),
            ("", "current_cost", "DECIMAL(15,2)"),
            ("", "selling_price", "DECIMAL(15,2)"),
            ("IX", "stock_qty", "DECIMAL(12,2)"),
            ("", "min_stock_alert", "DECIMAL(12,2)"),
            ("", "location_note", "NVARCHAR(100)"),
            ("", "status", "ACTIVE|OUT_OF_STOCK|DISC"),
            ("", "updated_at", "DATETIME2"),
        ],
        NAVY,
    )
    t_unit = _db_table(
        sc,
        "unit",
        65,
        1085,
        680,
        "3. product_units (Quy đổi ĐVT)",
        [
            ("PK", "unit_id", "INT IDENTITY"),
            ("FK", "product_id", "-> products"),
            ("UQ", "unit_name", "UNIQUE(prod, unit)"),
            ("", "conversion_rate", "DECIMAL(12,2) > 0"),
            ("", "unit_price", "DECIMAL(15,2)"),
        ],
        TEAL,
    )

    # Col 2 (x=860..1560): Bridge tables DIRECTLY between products & invoices -> 0 crossings!
    t_item = _db_table(
        sc,
        "item",
        860,
        225,
        700,
        "6. invoice_items",
        [
            ("PK", "item_id", "INT IDENTITY"),
            ("FK", "invoice_id", "-> invoices"),
            ("FK", "product_id", "-> products"),
            ("SNAP", "product_name_snapshot", "Chụp tên hàng"),
            ("SNAP", "unit_name_snapshot", "Chụp ĐVT bán"),
            ("", "conversion_rate", "DECIMAL(12,2) > 0"),
            ("", "quantity", "DECIMAL(12,2) > 0"),
            ("", "unit_price", "DECIMAL(15,2) >= 0"),
            ("SNAP", "cost_price_at_sale", "CHỤP GIÁ VỐN CỨNG"),
            ("", "line_total", "DECIMAL(15,2) >= 0"),
        ],
        RED,
        no_delete=True,
    )
    t_mov = _db_table(
        sc,
        "mov",
        860,
        735,
        700,
        "7. stock_movements (Thẻ kho)",
        [
            ("PK", "movement_id", "INT IDENTITY"),
            ("FK", "product_id", "-> products"),
            ("", "movement_type", "IMPORT|SALE|ADJ|EDIT|CAN"),
            ("", "qty_delta", "DECIMAL(12,2)"),
            ("", "unit_cost", "DECIMAL(15,2) NULL"),
            ("", "ref_code", "VARCHAR(50)"),
            ("", "created_at, note", "DATETIME2, NVARCHAR"),
        ],
        PURPLE,
        no_delete=True,
    )
    _card(
        sc,
        "legend",
        (860, 1215, 1560, 1675),
        "CHÚ THÍCH KÝ HIỆU & QUAN HỆ ERD",
        "PK : Khóa chính đơn tự tăng (Surrogate Primary Key)\n"
        "FK : Khóa ngoại (FOREIGN KEY tham chiếu khóa chính)\n"
        "UQ : Ràng buộc duy nhất (UNIQUE)  •  IX : Chỉ mục tìm nhanh\n"
        "SNAP : Thuộc tính chụp cứng lịch sử (Snapshot Pattern)\n"
        "1 ---- < : Quan hệ Một – Nhiều (Crow's Foot ngoài viền bảng)\n"
        "NO DELETE : Cấm DELETE ở SQL Server DCL & SQLite Trigger",
        DARK,
        CARD_BG,
        body_align="left",
        hdr_h=42,
        body_font=F_XS,
    )

    # Col 3 (x=1680..2395): Customers -> Invoices (-R1) -> Debt Payments
    t_cust = _db_table(
        sc,
        "cust",
        1680,
        165,
        715,
        "4. customers",
        [
            ("PK", "customer_id", "INT IDENTITY"),
            ("", "full_name", "NVARCHAR(150)"),
            ("IX", "search_name", "ASCII không dấu"),
            ("IX", "phone", "VARCHAR(20)"),
            ("", "customer_type", "RETAIL | CONTRACTOR"),
            ("", "tax_code", "VARCHAR(20)"),
            ("", "total_debt", "DECIMAL(15,2) >= 0"),
            ("", "note", "NVARCHAR(255)"),
        ],
        GREEN,
    )
    t_inv = _db_table(
        sc,
        "inv",
        1680,
        585,
        715,
        "5. invoices",
        [
            ("PK", "invoice_id", "INT IDENTITY"),
            ("UQ", "invoice_code", "HD-YYYYMMDD-XXXX"),
            ("FK", "parent_invoice_id", "-> invoices (-R1)"),
            ("FK", "customer_id", "-> customers (NULL)"),
            ("", "version_no, created_at", "INT, DATETIME2"),
            ("", "subtotal / discount", "DECIMAL(15,2)"),
            ("", "vat_rate / vat_amount", "DECIMAL(5,2 / 15,2)"),
            ("", "total_amount", "DECIMAL(15,2) >= 0"),
            ("", "paid_amount", "DECIMAL(15,2) >= 0"),
            ("IX", "payment_status", "PAID|PARTIAL|UNPAID"),
            ("IX", "record_status", "ACTIVE|REPLACED|CANCEL"),
        ],
        RED,
        no_delete=True,
    )
    t_debt = _db_table(
        sc,
        "debt",
        1680,
        1205,
        715,
        "8. debt_payments (Trả nợ FIFO)",
        [
            ("PK", "payment_id", "INT IDENTITY"),
            ("FK", "customer_id", "-> customers"),
            ("", "amount", "DECIMAL(15,2) > 0"),
            ("", "paid_at, note", "DATETIME2, NVARCHAR"),
        ],
        PURPLE,
    )

    # Col 4 (x=2540..3135): App Settings, Audit Logs & 3NF/DCL Summary
    _db_table(
        sc,
        "set",
        2540,
        165,
        595,
        "9. app_settings",
        [
            ("PK", "setting_key", "VARCHAR(80)"),
            ("", "setting_value", "NVARCHAR(MAX)"),
            ("", "updated_at", "DATETIME2"),
        ],
        MUTED,
    )
    _db_table(
        sc,
        "aud",
        2540,
        420,
        595,
        "10. audit_logs",
        [
            ("PK", "log_id", "INT IDENTITY"),
            ("", "action_type", "OVERWRITE|REV|CAN|FIFO|BAK"),
            ("", "ref_code", "VARCHAR(50)"),
            ("", "detail_json", "NVARCHAR(MAX)"),
            ("", "created_at", "DATETIME2"),
        ],
        RED,
        no_delete=True,
    )
    _card(
        sc,
        "proof",
        (2540, 745, 3135, 1675),
        "CHUẨN 3NF, SNAPSHOT & DUAL-REPO",
        "1. Đạt 1NF:\n"
        "   Không thuộc tính đa trị; dòng hàng\n"
        "   tách sang invoice_items; ĐVT tách\n"
        "   sang product_units.\n"
        "2. Đạt 2NF:\n"
        "   10/10 bảng dùng khóa chính đơn\n"
        "   -> không có phụ thuộc bộ phận.\n"
        "3. Đạt 3NF:\n"
        "   Tách categories, customers, products\n"
        "   -> triệt tiêu phụ thuộc bắc cầu.\n"
        "4. Ngoại lệ Snapshot Pattern:\n"
        "   cost_price_at_sale chụp bất biến\n"
        "   tại thời điểm bán (point-in-time).\n"
        "5. Thực thi Dual-Repository:\n"
        "   • SQL Server: DECIMAL + DENY DELETE\n"
        "   • SQLite WAL: TEXT + 4 Trigger",
        NAVY,
        BLUE_BG,
        body_align="left",
        hdr_h=44,
        body_font=F_XS,
    )

    # Relationships (100% planar, 0 edge crossings!)
    # 1. categories -> products (vertical col 1)
    _arrow(
        sc,
        [(405, t_cat[3]), (405, t_prod[1])],
        NAVY,
        4,
        head_end=False,
        src_node="cat",
        dst_node="prod",
    )
    _crows_foot(sc.draw, (405, t_prod[1]), "top", NAVY)
    # 2. products -> product_units (vertical col 1)
    _arrow(
        sc,
        [(405, t_prod[3]), (405, t_unit[1])],
        TEAL,
        4,
        head_end=False,
        src_node="prod",
        dst_node="unit",
    )
    _crows_foot(sc.draw, (405, t_unit[1]), "top", TEAL)
    # 3. products -> invoice_items (gutter x=805)
    _arrow(
        sc,
        [(t_prod[2], 540), (805, 540), (805, 390), (t_item[0], 390)],
        NAVY,
        4,
        head_end=False,
        src_node="prod",
        dst_node="item",
    )
    _crows_foot(sc.draw, (t_item[0], 390), "left", NAVY)
    # 4. products -> stock_movements (horizontal col 1->2)
    _arrow(
        sc,
        [(t_prod[2], 855), (t_mov[0], 855)],
        PURPLE,
        4,
        head_end=False,
        src_node="prod",
        dst_node="mov",
    )
    _crows_foot(sc.draw, (t_mov[0], 855), "left", PURPLE)
    # 5. invoices -> invoice_items (gutter x=1620 between col 3 & col 2)
    _arrow(
        sc,
        [(t_inv[0], 710), (1620, 710), (1620, 390), (t_item[2], 390)],
        RED,
        4,
        head_end=False,
        src_node="inv",
        dst_node="item",
    )
    _crows_foot(sc.draw, (t_item[2], 390), "right", RED)
    # 6. customers -> invoices (vertical col 3)
    _arrow(
        sc,
        [(2035, t_cust[3]), (2035, t_inv[1])],
        GREEN,
        4,
        head_end=False,
        src_node="cust",
        dst_node="inv",
    )
    _crows_foot(sc.draw, (2035, t_inv[1]), "top", GREEN)
    # 7. customers -> debt_payments (right gutter of col 3 at x=2490)
    _arrow(
        sc,
        [(t_cust[2], 305), (2490, 305), (2490, 1340), (t_debt[2], 1340)],
        PURPLE,
        4,
        head_end=False,
        src_node="cust",
        dst_node="debt",
    )
    _crows_foot(sc.draw, (t_debt[2], 1340), "right", PURPLE)
    # 8. invoices self-reference -R1 (gutter x=2445 inside x=2490)
    _arrow(
        sc,
        [(t_inv[2], 705), (2445, 705), (2445, 865), (t_inv[2], 865)],
        RED,
        4,
        head_end=True,
        src_node="inv",
        dst_node="inv",
    )
    _pill(sc, 2445, 785, "-R1", RED_BG, RED, RED, F_XS, 6, 3, register=False)

    return _save_scene(sc, "fig09_erd_database_3nf.png")
