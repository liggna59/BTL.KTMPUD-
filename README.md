# Hệ thống Quản lý Bán hàng, Kho & Hóa đơn Nội bộ v1.0

> **Học phần:** ET3260 – Kỹ thuật Phần mềm Ứng dụng (Trường Điện – Điện tử, Đại học Bách khoa Hà Nội)  
> **Giảng viên hướng dẫn:** TS. Phạm Doãn Tĩnh  
> **Kho chứa GitHub:** <https://github.com/liggna59/BTL.KTMPUD->  
> **Nhóm thực hiện (6 thành viên — mô hình CD):** Nguyễn Thị Linh Giang (`liggna59`), Nguyễn Quỳnh Trang (`cien1710`), Phạm Anh Quân (`phamquan-7706`), Hoàng Bá Tín (`hoangbatin12072006-stack`), Nguyễn Gia Phong (`phongnguyen02`), Đặng Minh Tâm (`DMTam27`).

---

## 1. Tổng quan & Bối cảnh Khảo sát Thực địa ($N = 22$, Nghệ An)

**Hệ thống Quản lý Bán hàng, Kho & Hóa đơn Nội bộ v1.0** là ứng dụng Desktop Native (`Python 3.11+` + `PySide6`) theo mô hình **Local-First (100% offline)** dành cho cửa hàng/đại lý vật tư điện nước bán lẻ, thiết kế dựa trên kết quả khảo sát thực địa **$N = 22$ cửa hàng tại Thị xã Hoàng Mai – Huyện Quỳnh Lưu, tỉnh Nghệ An**:

- **72,7%** còn ghi sổ tay/hóa đơn giấy; **50,0%** dùng thêm Excel tự lập; chỉ **9,1%** dùng phần mềm.
- **100%** (`22/22`) gặp sự cố không tính được lãi thực do giá dây đồng/ống nhựa biến động (**90,9%** biến động theo tuần/tháng).
- **95,5%** (`21/22`) có nghiệp vụ nhập ĐVT lớn – bán lẻ ĐVT nhỏ (`Cuộn 100m -> mét`) và ưu tiên mô hình **mua đứt 1 lần**.
- **36,4%** không có Internet ổn định tại quầy (`22,7%` không lắp mạng + `13,6%` chập chờn).
- **77,3%** chưa cần hoặc không cần phân quyền RBAC trên UI ở `v1.0` -> bảo vệ chống xóa ở tầng CSDL bằng **DCL `DENY DELETE`** & **4 SQLite Trigger**.
- *Lưu ý:* Phần khảo sát phản hồi sau dùng thử bản `v1.0` đang **được để trống**, chờ tổng hợp sau đợt chạy song song sổ giấy 2 tuần (`Field Testing`).

---

## 2. Năm (5) Nguyên tắc Bất biến & Kiến trúc 4 Tầng

1. **Local-First & Mã hóa đầu cuối:** Lưu cục bộ; sao lưu `.efbak` (`PBKDF2-HMAC-SHA256` 200.000 vòng + `AES-256-GCM`).
2. **Không RBAC UI v1.0 & Cấm `DELETE` ở tầng CSDL:** SQL Server `DENY DELETE` (`002_dcl_roles.sql`) và 4 SQLite Trigger `DELETE_FORBIDDEN` trên `invoices`, `invoice_items`, `stock_movements`, `audit_logs`.
3. **Snapshot Pattern:** Chụp cứng `cost_price_at_sale`, `product_name_snapshot`, `unit_name_snapshot` ngay lúc chốt đơn ACID.
4. **Tách bạch pháp lý:** Tiêu đề chứng từ là `PHIẾU BÁN HÀNG / HÓA ĐƠN BÁN LẺ`; thuế tách riêng sang Excel 2 Sheet (Sheet 1 sạch 12 cột không lộ giá vốn) và XML UTF-8 `<BangKeBanRa>`.
5. **`decimal.Decimal` + ACID + Lock-Safe Office:** Cấm `float`; xuất `.docx`/`.xlsx` sau khi `COMMIT` và tự lưu hậu tố `_HHMMSS` nếu tệp bị Word/Excel mở khóa.

---

## 3. Phân chia Công việc Nhóm 6 Thành viên (Quy trình Git 8 bước)

| STT | Thành viên (MSSV) | GitHub | Nhánh `feature/*` | Phân hệ chính |
| :-: | :--- | :--- | :--- | :--- |
| 1 | Nguyễn Thị Linh Giang (`202414091`) | `liggna59` | `feature/core-domain-pos-f1` | Trưởng nhóm CD; `src/core/` (Zero I/O), POS `F1` & Unit test lõi |
| 2 | Nguyễn Quỳnh Trang (`202414405`) | `cien1710` | `feature/database-3nf-inventory-f4` | CSDL 10 bảng 3NF (DDL/DCL/Trigger), Dual-Repo, Kho `F4` & test SQLite/SQL Server |
| 3 | Phạm Anh Quân (`202414325`) | `phamquan-7706` | `feature/export-office-vietqr-f2` | Xuất Word/Excel công thức động, chống khóa file, mẫu biểu & VietQR `F2` |
| 4 | Hoàng Bá Tín (`202414398`) | `hoangbatin12072006-stack` | `feature/ui-pyside6-pos-inventory` | Giao diện PySide6 (QSS, `MainWindow`, `PosScreen`, `InventoryScreen`) & test UI `pytest-qt` |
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

- Khi khởi chạy lần đầu trên máy mới, ứng dụng tự tạo `data/ban_hang.db` (SQLite WAL), khởi tạo 10 bảng + 4 trigger chống xóa, nạp sẵn **9 nhóm hàng** và 10 vật tư mẫu, đồng thời tự kiểm tra/tạo 3 tệp mẫu trong `assets/templates/`.
- Kho mã nguồn và bản đóng gói `.exe` đã kèm sẵn tệp `license.key` ký số `Ed25519` dạng dùng thử/đánh giá đa máy (`edition: EVAL_DEMO`, HSD `31/12/2027`) để giảng viên và người kiểm thử mở lên dùng ngay đầy đủ chức năng ghi/bán hàng trên bất kỳ máy Windows nào (chỉ chứa chữ ký công khai, **không** chứa khóa bí mật `private.key.hex`).
- Cơ chế bảo vệ chữ ký số `Ed25519` vẫn hoạt động đầy đủ: nếu sửa dù chỉ 1 byte trong `license.key` hoặc xóa tệp này, ứng dụng lập tức chuyển sang **chế độ Chỉ đọc (Read-Only)** (vẫn xem lịch sử và xuất lại hóa đơn cũ). Bản triển khai thực tế (`edition: PRO_V1`) khóa cứng theo `MachineID` từng máy và có thể nạp tại màn hình **Sao lưu & Cài đặt**.
- Một số cập nhật mới trên nhánh `SP-final`: ẩn nhập tay `SKU` (tự sinh mã nội bộ `VT-...`), thêm nút **`[Ctrl+S]` Chỉ lưu (không xuất file)**, thêm nút **`+ Thêm nhóm`** (9 nhóm hàng mặc định), đổi tên tệp hóa đơn thành `{Customer_Slug}_{DD-MM-YYYY}[_R{n}][_02].{ext}`, tự mở Word/Excel sau khi xuất (`AUTO_OPEN_EXPORTED_FILE=true`), siết chuẩn VietQR (`STK 4–19`, `62/08 ≤ 25`), và sửa race condition SQL Server bằng `sp_getapplock`.

Kiểm tra tĩnh, chạy toàn bộ 55 ca kiểm thử tự động và đóng gói Windows `.exe`:

```bash
python -m ruff check src tests scripts
python -m pytest -q
# Kèm 3 ca live SQL Server 2022 Express LocalDB:
set REQUIRE_SQLSERVER=1 && python -m pytest -q
python -m scripts.build_exe --skip-tests
```

*(Lưu ý: trên PowerShell Windows dùng `$env:REQUIRE_SQLSERVER="1"; python -m pytest -q`.)*
