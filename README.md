# Hệ thống Quản lý Bán hàng, Kho & Hóa đơn Nội bộ v1.0

> **Học phần:** ET3260 – Kỹ thuật Phần mềm Ứng dụng (Trường Điện – Điện tử, Đại học Bách khoa Hà Nội)  
> **Giảng viên hướng dẫn:** TS. Phạm Doãn Tĩnh  
> **Kho chứa GitHub:** <https://github.com/liggna59/BTL.KTMPUD->  
> **Nhóm thực hiện (6 thành viên — mô hình CD):** Nguyễn Thị Linh Giang (`liggna59`), Nguyễn Quỳnh Trang (`cien1710`), Phạm Anh Quân (`phamquan-7706`), Hoàng Bá Tín (`hoangbatin12072006-stack`), Nguyễn Gia Phong (`phongnguyen02`), Đặng Minh Tâm (`DMTam27`).

---

## 1. Tổng quan & Bối cảnh Khảo sát Thực địa ($N = 31$, Nghệ An)

**Hệ thống Quản lý Bán hàng, Kho & Hóa đơn Nội bộ v1.0** là ứng dụng Desktop Native (`Python 3.11+` + `PySide6`) theo mô hình **Local-First (100% offline)** dành cho cửa hàng/đại lý vật tư điện nước bán lẻ, thiết kế dựa trên kết quả khảo sát thực địa **$N = 31$ cửa hàng tại Thị xã Hoàng Mai – Huyện Quỳnh Lưu, tỉnh Nghệ An**:

- **74,2%** (`23/31`) còn ghi sổ tay/hóa đơn giấy; **48,4%** (`15/31`) dùng thêm Excel tự lập; chỉ **9,7%** (`3/31`) dùng phần mềm quản lý bán hàng.
- **100%** (`31/31`) gặp sự cố không tính được lãi thực do giá dây đồng/ống nhựa biến động (**93,5%** biến động theo tuần/lô hoặc theo tháng/quý).
- **96,8%** (`30/31`) có nghiệp vụ nhập ĐVT lớn – bán lẻ ĐVT nhỏ (`Cuộn 100m -> mét`) và **96,8%** ưu tiên mô hình **mua đứt 1 lần**.
- **38,7%** (`12/31`) không có Internet ổn định tại quầy (`25,8%` không lắp mạng cố định + `12,9%` chập chờn).
- **77,4%** (`24/31`) chưa cần hoặc không cần phân quyền RBAC trên UI ở `v1.0` -> bảo vệ chống xóa ở tầng CSDL bằng **DCL `DENY DELETE`** trên **7 bảng tài chính** (SQL Server 2022 LocalDB) & 7 SQLite Trigger tương đương.
- *Lưu ý:* Phần khảo sát phản hồi sau dùng thử bản `v1.0` đang **được để trống**, chờ tổng hợp sau đợt chạy song song sổ giấy 2 tuần (`Field Testing`).

---

## 2. Năm (5) Nguyên tắc Bất biến & Kiến trúc 4 Tầng

1. **Local-First & Mã hóa đầu cuối:** Lưu cục bộ; sao lưu `.efbak` (`PBKDF2-HMAC-SHA256` 200.000 vòng + `AES-256-GCM`).
2. **Không RBAC UI v1.0 & Cấm `DELETE` ở tầng CSDL:** SQL Server `DENY DELETE` (`002_dcl_roles.sql`) và 7 SQLite Trigger `DELETE_FORBIDDEN` trên 7 bảng tài chính (`invoices`, `invoice_items`, `stock_movements`, `purchase_receipts`, `purchase_receipt_items`, `supplier_payments`, `audit_logs`).
3. **Snapshot Pattern:** Chụp cứng `cost_price_at_sale`, `product_name_snapshot`, `unit_name_snapshot` ngay lúc chốt đơn ACID.
4. **Tách bạch pháp lý:** Tiêu đề chứng từ là `PHIẾU BÁN HÀNG / HÓA ĐƠN BÁN LẺ`; thuế tách riêng sang Excel 2 Sheet (Sheet 1 sạch 12 cột không lộ giá vốn) và XML UTF-8 `<BangKeBanRa>`.
5. **`decimal.Decimal` + ACID + Lock-Safe Office:** Cấm `float`; xuất `.docx`/`.xlsx` sau khi `COMMIT` và tự lưu hậu tố `_HHMMSS` nếu tệp bị Word/Excel mở khóa.

---

## 3. Phân chia Công việc Nhóm 6 Thành viên (Quy trình Git 8 bước)

| STT | Thành viên (MSSV) | GitHub | Nhánh `feature/*` | Phân hệ chính |
| :-: | :--- | :--- | :--- | :--- |
| 1 | Nguyễn Thị Linh Giang (`202414091`) | `liggna59` | `feature/core-domain-pos-f1` | Trưởng nhóm CD; `src/core/` (Zero I/O), POS `F1` & Unit test lõi |
| 2 | Nguyễn Quỳnh Trang (`202414405`) | `cien1710` | `feature/database-3nf-inventory-f4` | CSDL 14 bảng 3NF (SQL Server 2022 mặc định, DCL 7 bảng), Nhập kho NCC, Kiểm kê, Thẻ kho & Công nợ NCC FIFO |
| 3 | Phạm Anh Quân (`202414325`) | `phamquan-7706` | `feature/export-office-vietqr-f2` | Xuất Word/Excel công thức động (Hóa đơn, Phiếu nhập, Đối chiếu NCC, Tồn kho), chống khóa file & VietQR `F2` |
| 4 | Hoàng Bá Tín (`202414398`) | `hoangbatin12072006-stack` | `feature/ui-pyside6-pos-inventory` | Giao diện PySide6 5 màn hình (QSS, `MainWindow`, `PosScreen`, `InventoryScreen` kèm tab Nhập kho NCC, `ReportTaxScreen` kèm tab Công nợ NCC) |
| 5 | Nguyễn Gia Phong (`202414307`) | `phongnguyen02` | `feature/revision-f5-tax-fifo-f3` | Sửa `-R1`/Hủy mềm (`F5`), Thuế 2 Sheet/XML, Gạch nợ FIFO (`F3`) & test tích hợp |
| 6 | Đặng Minh Tâm (`202414361`) | `DMTam27` | `feature/security-testing-packaging` | Bảo mật `.efbak`/`Ed25519`, test E2E bảo mật, `PyInstaller` & CI (`REQUIRE_SQLSERVER=1`) |

Chi tiết phân công cân bằng theo từng chức năng chính và quy trình làm việc nhóm xem tại [CONTRIBUTE.md](CONTRIBUTE.md).

---

## 4. Cài đặt, Chạy ứng dụng & Kiểm thử

```bash
git clone https://github.com/liggna59/BTL.KTMPUD-.git
cd BTL.KTMPUD-
git checkout SP-final
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m src.main
```

- Khi khởi chạy lần đầu trên máy mới, ứng dụng mặc định kết nối **SQL Server 2022 Express LocalDB** (`DB_PROVIDER=sqlserver`), tự tạo cơ sở dữ liệu `QuanLyBanHangDB` gồm **14 bảng chuẩn 3NF + 7 bảng khóa `DENY DELETE`**, nạp sẵn **9 nhóm hàng**, 10 vật tư, 3 khách hàng và 3 nhà cung cấp mẫu, đồng thời tự kiểm tra/tạo 3 tệp mẫu trong `assets/templates/`. (Có thể chuyển sang SQLite WAL qua `DB_PROVIDER=sqlite` trong `config.env`).
- Kho mã nguồn và bản đóng gói `.exe` đã kèm sẵn tệp `license.key` ký số `Ed25519` dạng dùng thử/đánh giá đa máy (`edition: EVAL_DEMO`, **HSD `31/12/2036`**) để giảng viên và người kiểm thử mở lên dùng ngay đầy đủ chức năng ghi/bán hàng/nhập kho trên bất kỳ máy Windows nào (chỉ chứa chữ ký công khai, **không** chứa khóa bí mật `private.key.hex`).
- Cơ chế bảo vệ chữ ký số `Ed25519` vẫn hoạt động đầy đủ: nếu sửa dù chỉ 1 byte trong `license.key` hoặc xóa tệp này, ứng dụng lập tức chuyển sang **chế độ Chỉ đọc (Read-Only)** (vẫn xem lịch sử và xuất lại hóa đơn cũ). Bản triển khai thực tế (`edition: PRO_V1`) khóa cứng theo `MachineID` từng máy và có thể nạp tại màn hình **Sao lưu & Cài đặt**.
- Các tính năng nổi bật trên nhánh `SP-final`: giao diện **5 màn hình chính** gọn gàng — tích hợp chức năng con **Nhập kho từ Nhà cung cấp** (`PN-...`, hủy mềm, xuất phiếu nhập Excel) trực tiếp trong **Kho hàng** (cùng thanh KPI tồn, **Kiểm kê / Điều chỉnh tồn**, **Xem Thẻ kho N-X-T**, **Xuất báo cáo tồn kho Excel**) và chức năng con **Công nợ Nhà cung cấp (FIFO)** trực tiếp trong **Thống kê & Thuế** (song song Công nợ Khách hàng FIFO & xuất bảng đối chiếu công nợ NCC); ẩn nhập tay `SKU` (tự sinh mã `VT-...`), nút **`[Ctrl+S]` Chỉ lưu (không xuất file)**, 9 nhóm hàng + nút `+ Thêm nhóm`, tên tệp `{Customer_Slug}_{DD-MM-YYYY}`, tự mở Word/Excel sau khi xuất, chuẩn VietQR NAPAS 247, và khóa đồng thời `sp_getapplock`.

Kiểm tra tĩnh, chạy bộ kiểm thử tự động (Unit, Integration trên SQL Server 2022 LocalDB/SQLite, UI/E2E) và đóng gói Windows `.exe`:

```bash
python -m ruff check src tests scripts
set REQUIRE_SQLSERVER=1 && python -m pytest -q
python -m scripts.build_exe --skip-tests
```

*(Lưu ý: trên PowerShell Windows dùng `$env:REQUIRE_SQLSERVER="1"; python -m pytest -q`.)*
