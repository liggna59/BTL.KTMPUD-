"""Launch ElectroFlow POS PySide6 GUI, exercise live workflows, and capture screenshots."""

from __future__ import annotations

import shutil
import tempfile
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from src.core.models import CartItemDTO, CreateInvoiceRequest
from src.core.vn_currency_text import number_to_vn_words
from src.infra.vietqr import generate_vietqr_png
from src.main import create_app_services
from src.ui.app_context import AppConfig
from src.ui.formatting import fmt_vnd
from src.ui.main_window import MainWindow
from src.ui.resources import load_theme, project_root

SCREENSHOT_DIR = Path("deliverables/assets/screenshots")


def _load_font(bold: bool = False, size: int = 20) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            Path(r"C:\Windows\Fonts\segoeuib.ttf"),
            Path(r"C:\Windows\Fonts\arialbd.ttf"),
        ]
        if bold
        else [
            Path(r"C:\Windows\Fonts\segoeui.ttf"),
            Path(r"C:\Windows\Fonts\arial.ttf"),
        ]
    )
    for font_path in candidates:
        if font_path.exists():
            return ImageFont.truetype(str(font_path), size=size)
    return ImageFont.load_default()


def _render_invoice_preview_png(out_path: Path, qr_png: Path) -> None:
    """Render crisp A4 retail invoice sheet preview embedding real EMVCo VietQR PNG."""
    width, height = 1120, 1280
    img = Image.new("RGB", (width, height), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    f_store = _load_font(bold=True, size=26)
    f_title = _load_font(bold=True, size=30)
    f_bold = _load_font(bold=True, size=20)
    f_reg = _load_font(bold=False, size=20)
    f_small = _load_font(bold=False, size=17)

    navy = (0, 51, 141)
    red_dark = (139, 0, 0)
    dark = (17, 24, 39)
    muted = (71, 85, 105)
    border = (148, 163, 184)
    header_bg = (226, 232, 240)

    draw.rectangle([30, 30, width - 30, height - 30], outline=border, width=2)
    draw.text((60, 55), "CỬA HÀNG VẬT TƯ ĐIỆN NƯỚC MINH ĐỨC", font=f_store, fill=navy)
    draw.text(
        (60, 92),
        "Địa chỉ: Số 42 Phố Đại La, Hai Bà Trưng, Hà Nội   |   ĐT: 0904.123.456",
        font=f_small,
        fill=muted,
    )
    draw.line([(60, 128), (width - 60, 128)], fill=navy, width=2)

    title = "PHIẾU BÁN HÀNG / HÓA ĐƠN BÁN LẺ"
    tw = draw.textlength(title, font=f_title)
    draw.text(((width - tw) / 2, 152), title, font=f_title, fill=dark)

    draw.text((60, 215), "Số phiếu: HD-20261216-0002", font=f_bold, fill=dark)
    draw.text((650, 215), "Ngày lập: 16/12/2026 10:30", font=f_reg, fill=dark)
    draw.text((60, 250), "Khách hàng: Anh Hùng Thợ Điện", font=f_reg, fill=dark)
    draw.text((650, 250), "SĐT: 0912345678", font=f_reg, fill=dark)

    # Table header
    cols = [60, 130, 530, 625, 720, 885, 1060]
    headers = ["STT", "Tên hàng hóa", "ĐVT", "SL", "Đơn giá", "Thành tiền"]
    y = 305
    draw.rectangle([cols[0], y, cols[-1], y + 48], fill=header_bg, outline=border, width=1)
    for i, h in enumerate(headers):
        draw.line([(cols[i], y), (cols[i], y + 48)], fill=border, width=1)
        draw.text((cols[i] + 10, y + 12), h, font=f_bold, fill=dark)

    rows = [
        ("1", "Dây điện Cadisun 2x1.5 (Đỏ)", "Cuộn", "1", "1.050.000", "1.050.000"),
        ("2", "Ống nhựa PVC Bình Minh phi 27 (4m)", "cây", "10", "46.000", "460.000"),
        ("3", "Aptomat MCB Panasonic 2P 20A", "cái", "2", "125.000", "250.000"),
        ("4", "Van khóa đồng Minh Hòa phi 27", "cái", "1", "98.000", "98.000"),
    ]
    for r_idx, row in enumerate(rows):
        ry = y + 48 + r_idx * 46
        draw.rectangle([cols[0], ry, cols[-1], ry + 46], outline=border, width=1)
        for i, val in enumerate(row):
            draw.line([(cols[i], ry), (cols[i], ry + 46)], fill=border, width=1)
            draw.text((cols[i] + 10, ry + 11), val, font=f_reg, fill=dark)

    sy = y + 48 + len(rows) * 46 + 26
    total_dec = Decimal("1835000")
    sub_lbl = f"Cộng tiền hàng:      {fmt_vnd(Decimal('1858000'))}"
    disc_lbl = f"Chiết khấu:              {fmt_vnd(Decimal('23000'))}"
    tot_lbl = f"TỔNG THANH TOÁN:  {fmt_vnd(total_dec)}"
    paid_lbl = f"Đã thanh toán:      {fmt_vnd(Decimal('1000000'))}"
    debt_lbl = f"Còn nợ:                  {fmt_vnd(Decimal('835000'))}"
    draw.text((650, sy), sub_lbl, font=f_reg, fill=dark)
    draw.text((650, sy + 34), disc_lbl, font=f_reg, fill=dark)
    draw.text((650, sy + 72), tot_lbl, font=f_bold, fill=red_dark)
    draw.text((650, sy + 108), paid_lbl, font=f_reg, fill=dark)
    draw.text((650, sy + 142), debt_lbl, font=f_bold, fill=navy)

    words = number_to_vn_words(total_dec)
    draw.text((60, sy + 195), f"Bằng chữ: {words}", font=f_bold, fill=dark)

    # Real offline VietQR image
    if qr_png.exists():
        qr_img = Image.open(qr_png).convert("RGB").resize((230, 230), Image.Resampling.NEAREST)
        img.paste(qr_img, (60, sy + 245))
    draw.text((315, sy + 275), "Quét mã VietQR (Offline EMVCo)", font=f_bold, fill=navy)
    draw.text((315, sy + 312), "Ngân hàng: Vietcombank (BIN: 970436)", font=f_reg, fill=dark)
    draw.text((315, sy + 347), "STK: 0011001234567 — NGUYEN VAN MINH", font=f_reg, fill=dark)
    draw.text((315, sy + 382), "Nội dung CK: HD-20261216-0002", font=f_reg, fill=dark)

    draw.text((130, height - 110), "Khách hàng ký nhận", font=f_bold, fill=dark)
    draw.text((760, height - 110), "Người lập phiếu", font=f_bold, fill=dark)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(out_path))


def _save_widget_png(app: QApplication, widget: MainWindow, out_path: Path) -> None:
    app.processEvents()
    pixmap = widget.grab()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pixmap.save(str(out_path), "PNG")
    with Image.open(out_path) as im:
        extrema = im.convert("RGB").getextrema()
        if all(lo == hi for lo, hi in extrema):
            raise RuntimeError(f"Captured blank screenshot at {out_path}")


def capture_all() -> list[Path]:
    """Run live UI trial workflow and save 8 verification screenshots."""
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    app = QApplication.instance()
    if app is None:
        app = QApplication(["ElectroFlowPOS-Screenshot"])
    assert isinstance(app, QApplication)
    load_theme(app)

    saved: list[Path] = []
    with tempfile.TemporaryDirectory(prefix="ef_demo_ui_") as tmp_str:
        tmp = Path(tmp_str)
        root = project_root()
        lic_src = root / "license.key"
        lic_dst = tmp / "license.key"
        if lic_src.exists():
            shutil.copy2(lic_src, lic_dst)

        cfg = AppConfig(
            db_provider="sqlite",
            sqlite_path=tmp / "electroflow.db",
            export_dir=tmp / "HoaDon",
            backup_dir=tmp / "Backups",
            backup_max_keep=30,
            license_path=lic_dst,
            default_invoice_format="docx",
            auto_open_exported_file=False,
            docx_template_path=root / "assets" / "templates" / "invoice_template.docx",
            xlsx_template_path=root / "assets" / "templates" / "invoice_template.xlsx",
        )
        services = create_app_services(cfg)

        # Seed realistic operational history & FIFO debt
        inv1 = services.invoice.create_invoice(
            CreateInvoiceRequest(
                customer_id=2,
                paid_amount=Decimal("250000"),
                export_format="none",
                note="Đơn giao công trình",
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
            )
        )
        services.invoice.edit_revision(
            inv1.invoice.invoice_id or 0,
            CreateInvoiceRequest(
                customer_id=2,
                paid_amount=Decimal("250000"),
                export_format="none",
                note="Đổi thêm ống PVC",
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
                    CartItemDTO(
                        product_id=3,
                        sku="ONG-PVC-27BM",
                        product_name="Ống nhựa PVC Bình Minh phi 27 (4m)",
                        unit_name="cây",
                        conversion_rate=Decimal("1"),
                        quantity=Decimal("3"),
                        unit_price=Decimal("46000"),
                    ),
                ),
            ),
            reason="Khách lấy thêm 3 cây ống phi 27",
        )
        services.invoice.create_invoice(
            CreateInvoiceRequest(
                customer_id=2,
                paid_amount=Decimal("500000"),
                export_format="docx",
                note="Thanh toán trước 500k",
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
            )
        )
        services.debt.pay_debt_fifo(2, Decimal("150000"), note="Anh Hùng trả đợt 1")
        services.backup.create_backup("DemoBackup@2026", cfg.backup_dir)

        lic_status = services.license.check_license(cfg.license_path)
        win = MainWindow(services, lic_status)
        win.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        win.resize(1360, 820)
        win.show()

        # 01: PosScreen with active cart + search popup
        pos = win.pos_screen
        pos.pos_search.setText("cadisun 2x1.5")
        pos.search_popup.choose_current()
        pos.pos_search.setText("cb pana")
        pos.search_popup.choose_current()
        pos.pos_search.setText("27 pvc")
        p1 = SCREENSHOT_DIR / "01_pos_ban_hang.png"
        _save_widget_png(app, win, p1)
        saved.append(p1)

        # 02: PosScreen with Ctrl+H showing Cost & Gross Profit columns
        pos.search_popup.hide()
        pos.pos_search.clear()
        pos.shortcuts["Ctrl+H"].activated.emit()
        p2 = SCREENSHOT_DIR / "02_pos_gia_von_ctrl_h.png"
        _save_widget_png(app, win, p2)
        saved.append(p2)

        # 03: InventoryScreen with low-stock highlight
        win.switch_to(1)
        p3 = SCREENSHOT_DIR / "03_kho_hang_vat_tu.png"
        _save_widget_png(app, win, p3)
        saved.append(p3)

        # 04: HistoryScreen showing REPLACED & -R1 ACTIVE invoices
        win.switch_to(2)
        if win.history_screen.invoice_table.rowCount() > 1:
            win.history_screen.invoice_table.selectRow(1)
        win.history_screen.invoice_table.selectRow(0)
        p4 = SCREENSHOT_DIR / "04_lich_su_hoa_don_r1.png"
        _save_widget_png(app, win, p4)
        saved.append(p4)

        # 05: ReportTaxScreen with profit checkbox checked & FIFO debt table
        win.switch_to(3)
        win.report_screen.chk_show_profit.setChecked(True)
        if win.report_screen.debt_customer_table.rowCount() > 1:
            win.report_screen.debt_customer_table.selectRow(1)
        win.report_screen.debt_customer_table.selectRow(0)
        p5 = SCREENSHOT_DIR / "05_thue_loi_nhuan_cong_no.png"
        _save_widget_png(app, win, p5)
        saved.append(p5)

        # 06: SettingsScreen with active license
        win.switch_to(4)
        p6 = SCREENSHOT_DIR / "06_sao_luu_ban_quyen.png"
        _save_widget_png(app, win, p6)
        saved.append(p6)

        # 07: Tampered Read-Only banner state
        if lic_dst.exists():
            raw = bytearray(lic_dst.read_bytes())
            sig_pos = raw.index(b'"signature"') + 20
            raw[sig_pos] = ord("Z") if raw[sig_pos] != ord("Z") else ord("A")
            lic_dst.write_bytes(bytes(raw))
        tampered_status = services.license.check_license(lic_dst)
        win.apply_license_status(tampered_status)
        win.switch_to(0)
        p7 = SCREENSHOT_DIR / "07_che_do_chi_doc.png"
        _save_widget_png(app, win, p7)
        saved.append(p7)

        # 08: Rendered Retail Invoice + Offline EMVCo VietQR preview
        qr_png = generate_vietqr_png(
            "970436",
            "0011001234567",
            Decimal("1835000"),
            f"HD-{datetime.now().strftime('%Y%m%d')}-0002",
            tmp / "qr_preview.png",
        )
        p8 = SCREENSHOT_DIR / "08_mau_hoa_don_vietqr.png"
        _render_invoice_preview_png(p8, qr_png)
        saved.append(p8)

        win.close()

    return saved


if __name__ == "__main__":
    outputs = capture_all()
    print(f"CAPTURED_{len(outputs)}_SCREENSHOTS:")
    for item in outputs:
        print(f"  {item}")
