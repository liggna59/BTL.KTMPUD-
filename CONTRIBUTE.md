# Hướng dẫn Đóng góp & Phân công Dự án (`CONTRIBUTE.md`)

**Dự án:** Hệ thống Quản lý Bán hàng, Kho & Hóa đơn Nội bộ (`QuanLyBanHang v1.0`)  
**Học phần:** ET3260 – Kỹ thuật Phần mềm Ứng dụng (Trường Điện – Điện tử, Đại học Bách khoa Hà Nội)  
**Giảng viên hướng dẫn:** TS. Phạm Doãn Tĩnh  
**Kho mã nguồn:** <https://github.com/liggna59/BTL.KTMPUD->  
**Nhánh phát hành kiểm chứng mới nhất:** `SP-final`

---

## 1. Phân công Phụ trách 6 Thành viên (Mỗi người 1 chức năng chính)

Nhóm làm việc theo mô hình **phi tập trung có kiểm soát (CD)**. Mỗi thành viên chịu trách nhiệm xuyên suốt cho **01 chức năng/phân hệ độc lập** gồm mã nguồn, kiểm thử tự động và tài liệu kỹ thuật đi kèm, sao cho khối lượng công việc và rủi ro được phân bổ đồng đều giữa 6 người:

| STT | Thành viên (MSSV) | GitHub | Chức năng phụ trách | Thư mục / Tệp chính | Số tệp / LOC / Tỷ trọng | Nhiệm vụ kỹ thuật & Kiểm thử chịu trách nhiệm |
| :-: | :--- | :--- | :--- | :--- | :-: | :--- |
| 1 | **Nguyễn Thị Linh Giang** (`202414091`) | `@liggna59` | **F1 — Bán hàng POS & Lõi nghiệp vụ thuần Python** *(+ Điều phối tích hợp)* | `src/core/`, `src/services/invoice_service.py`, `tests/unit/test_core_logic.py`, `README.md`, `CONTRIBUTE.md` | 12 / 2.341 / **14,4%** | Thiết kế mô hình `Decimal`/Pydantic DTO (`Zero I/O`), tìm kiếm không dấu `< 50ms`, đọc tiền chữ, đặt mã phiếu/tên tệp xuất `{Khach}_{DD-MM-YYYY}`, luồng `create_invoice` ACID & chụp giá vốn `cost_price_at_sale`; rà soát tích hợp nhánh `SP-final`. |
| 2 | **Nguyễn Quỳnh Trang** (`202414405`) | `@cien1710` | **F4 — Quản lý Kho, Đa đơn vị tính & CSDL 3NF** | `db/`, `src/repositories/`, `src/services/product_service.py`, `tests/unit/test_dual_repositories.py`, `tests/integration/test_sqlserver_live.py` | 12 / 4.118 / **21,1%** | Lược đồ 10 bảng 3NF, SQL Server DCL (`DENY DELETE`), 4 SQLite Trigger, Dual-Repository (`?` tham số), khóa `sp_getapplock` chống trùng mã khi ghi đồng thời, seed 9 nhóm hàng, nhập lô bình quân gia quyền & nhập Excel 7 cột. |
| 3 | **Phạm Anh Quân** (`202414325`) | `@phamquan-7706` | **F2 — Xuất chứng từ Word/Excel & VietQR Offline** *(+ Mẫu biểu & Chuẩn đầu ra)* | `assets/templates/`, `scripts/build_templates.py`, `src/infra/template_builder.py`, `src/infra/invoice_exporter.py`, `src/infra/vietqr.py` | 8 / 873 / **7,0%** | Thiết kế mẫu `invoice_template.docx/.xlsx`, `debt_statement_template.docx`; công thức động Excel (`=ROUND`, `=SUM`); chống khóa tệp Office (`_HHMMSS`); tự mở Word/Excel (`auto_open_exported_file`); đối chiếu & siết chuẩn EMVCo/VietQR (`STK 4–19`, `62/08 ≤ 25`); rà soát chất lượng chứng từ đầu ra và sơ đồ tài liệu. |
| 4 | **Hoàng Bá Tín** (`202414398`) | `@hoangbatin12072006-stack` | **Giao diện Quầy bán hàng & Kho (PySide6 UI/UX)** | `src/main.py`, `src/ui/main_window.py`, `src/ui/app_context.py`, `src/ui/formatting.py`, `src/ui/resources.py`, `src/ui/styles/theme.qss`, `src/ui/state/undo_stack.py`, `src/ui/components/`, `src/ui/screens/pos_screen.py`, `src/ui/screens/inventory_screen.py`, `tests/e2e/test_ui_screens.py` | 23 / 3.910 / **25,5%** | Khung `MainWindow` 5 mục, `theme.qss` chữ lớn (`>= 14px`, tổng `30px`), phím tắt `[F1]–[F9]`, `[Ctrl+S] Chỉ lưu`, `[Ctrl+Z/Y]` (50 bước), `[Ctrl+H]` ẩn/hiện giá vốn, `StoreInfoDialog` (620px), ẩn SKU thủ công (tự sinh `VT-...`), nút `+ Thêm nhóm`, bộ kiểm thử UI `pytest-qt` (14 ca). |
| 5 | **Nguyễn Gia Phong** (`202414307`) | `@phongnguyen02` | **F5 & F3 — Sửa/Hủy hóa đơn (`-R1`), Thuế & Công nợ FIFO** | `src/infra/tax_exporter.py`, `src/services/report_tax_service.py`, `src/services/debt_service.py`, `src/ui/screens/history_screen.py`, `src/ui/screens/report_tax_screen.py`, `tests/integration/test_db_and_export.py` | 6 / 2.531 / **12,4%** | Nghiệp vụ sửa Lưu đè, sửa tạo bản mới `-R1`, hủy mềm `CANCELLED`; tổng hợp lãi gộp trên hóa đơn `ACTIVE`; xuất Excel 2 Sheet (Sheet 1 12 cột sạch không lộ giá vốn) và XML UTF-8 `<BangKeBanRa>`; gạch nợ FIFO & bảng đối chiếu công nợ; bộ kiểm thử tích hợp SQLite (7 ca). |
| 6 | **Đặng Minh Tâm** (`202414361`) | `@DMTam27` | **Bảo mật Local-First, Sao lưu, Kiểm thử E2E & Đóng gói CI** | `src/infra/crypto_aes.py`, `src/infra/license_ed25519.py`, `src/infra/logger.py`, `src/services/backup_service.py`, `src/services/license_service.py`, `src/services/settings_service.py`, `src/ui/screens/settings_screen.py`, `tests/e2e/test_e2e_security_ui.py`, `scripts/build_exe.py`, `QuanLyBanHang.spec`, `.github/workflows/ci.yml`, `pyproject.toml`, `requirements.txt`, `config.env.example` | 25 / 2.098 / **19,6%** | Sao lưu nóng `.efbak` (`PBKDF2` 200.000 vòng + `AES-256-GCM`, xoay vòng 30 bản, `safety_backup`); xác thực chữ ký ngoại tuyến `Ed25519` + `MachineID` & chế độ Read-Only; nhật ký xoay vòng 14 ngày không lộ dữ liệu nhạy cảm; 6 ca E2E bảo mật; CI Windows (`REQUIRE_SQLSERVER=1`) & đóng gói `PyInstaller`. |

> **Lưu ý minh bạch về công cụ quản lý khóa và dữ liệu nhóm:**  
> - Tổng trên nhánh `SP-final`: **86 tệp, 15.871 dòng văn bản** (tính theo `git ls-files`, bỏ qua tệp nhị phân `.docx`/`.xlsx`); tỷ trọng = **60% LOC + 40% số tệp**. Tầng mẫu biểu/đặc tả VietQR ít dòng Python hơn tầng giao diện QSS hay Repository SQL kép, nên phân công đã tính kèm khối lượng mẫu biểu, kiểm định định dạng và tài liệu.  
> - Tệp `scripts/keygen_ed25519.py` chỉ phục vụ sinh khóa nội bộ khi kiểm thử cục bộ; **không chứa khóa bí mật** và luôn bị loại khỏi bản đóng gói `PyInstaller` (`QuanLyBanHang.spec` & `scripts/build_exe.py`).

---

## 2. Chạy Dự án Ngay Sau Khi Clone

Yêu cầu môi trường: **Windows 10/11 64-bit**, **Python 3.11+**.

```bash
git clone https://github.com/liggna59/BTL.KTMPUD-.git
cd BTL.KTMPUD-
git checkout SP-final
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m src.main
```

Ứng dụng sẽ tự động:
1. Tạo tệp CSDL cục bộ `data/ban_hang.db` (SQLite WAL), chạy schema 10 bảng + 4 trigger chống xóa và nạp sẵn **9 nhóm hàng**, 10 mặt hàng mẫu, 3 khách hàng mẫu và thông tin cửa hàng mặc định.
2. Kiểm tra và tái tạo 3 tệp mẫu trong `assets/templates/` nếu thiếu.
3. Mở giao diện với đầy đủ quyền ghi nhờ tệp `license.key` ký số `Ed25519` dạng dùng thử/chấm bài đa máy (`EVAL_DEMO`, HSD `31/12/2027`) đính kèm sẵn ở thư mục gốc (chỉ chứa payload công khai + chữ ký số, **không** có khóa bí mật). Để kiểm thử cơ chế **Chỉ đọc (Read-Only)**, chỉ cần đổi 1 byte trong `license.key` hoặc tạm di chuyển tệp này rồi chạy lại ứng dụng; bản triển khai thương mại (`PRO_V1`) vẫn khóa cứng theo `MachineID` từng máy.

Tùy chọn dùng **SQL Server 2022 Express LocalDB**: sao chép `config.env.example` thành `%LOCALAPPDATA%\QuanLyBanHang\config.env`, đặt `DB_PROVIDER=sqlserver` và chạy DDL/DCL trong `db/migrations/sqlserver/`.

---

## 3. Kiểm thử, Kiểm tra tĩnh & Đóng gói Windows `.exe`

```bash
# Kiểm tra tĩnh bằng ruff
python -m ruff check src tests scripts

# Chạy bộ kiểm thử mặc định (SQLite + UI + E2E)
set QT_QPA_PLATFORM=offscreen
python -m pytest -v --tb=short

# Chạy kèm kiểm thử live SQL Server 2022 Express LocalDB (tổng 55 ca)
set REQUIRE_SQLSERVER=1
python -m pytest -v --tb=short

# Kiểm tra khởi động nhanh không cần mở cửa sổ
python -m src.main --smoke-test

# Đóng gói bản Windows standalone (tự loại bỏ scripts/keygen_ed25519.py)
python -m scripts.build_exe --skip-tests
```

Đầu ra đóng gói nằm tại `dist/QuanLyBanHang/QuanLyBanHang.exe`.

---

## 4. Quy trình Làm việc với Git (8 Bước)

Để tránh xung đột và giữ lịch sử sạch trên kho chứa chung, các thành viên tuân thủ 8 bước cơ bản:

1. Cập nhật nhánh tích hợp trước khi bắt đầu (`git checkout develop && git pull origin develop`).
2. Tạo nhánh làm việc tạm từ `develop`: `git branch feature/<chuc-nang>-<mo-ta-ngan>`.
3. Chuyển sang nhánh tạm: `git checkout feature/<chuc-nang>-<mo-ta-ngan>`.
4. Lập trình trong phạm vi phụ trách, chạy `ruff` + `pytest`, tạo commit nhỏ theo **Conventional Commits**:
   - `feat(<scope>): ...` — thêm tính năng mới
   - `fix(<scope>): ...` — sửa lỗi
   - `refactor(<scope>): ...` — tái cấu trúc không đổi hành vi
   - `test(<scope>): ...` — thêm hoặc sửa kiểm thử
   - `docs(<scope>): ...` — cập nhật tài liệu
   - `chore(<scope>): ...` — cấu hình, CI, đóng gói
5. Chuyển về nhánh tích hợp (`git checkout develop`).
6. Kéo cập nhật mới nhất của nhóm (`git pull origin develop`).
7. Gộp nhánh tạm qua Pull Request (tối thiểu 01 thành viên khác rà soát và CI xanh), giải quyết xung đột (nếu có) và chạy lại toàn bộ `pytest`.
8. Xóa nhánh tạm đã gộp xong (`git branch -d feature/<...>`) và đẩy thay đổi lên kho từ xa (`git push origin develop`).

---

## 5. Quy tắc Bảo mật & Dữ liệu Không Được Commit

Tuyệt đối **không** thêm hoặc đẩy các tệp sau lên GitHub:
- Khóa bí mật & thông tin xác thực: `.secrets/`, `*.hex`, `*.pem`, `private*`, `credentials*.json`, `token*.json` (riêng `license.key` dạng `EVAL_DEMO` chỉ chứa chữ ký công khai `Ed25519`, không chứa khóa bí mật).
- Dữ liệu chạy thực tế & cấu hình máy cá nhân: `config.env`, `data/`, `*.db`, `*.db-wal`, `*.db-shm`, `*.efbak`, `HoaDon/`, `logs/`, `*.log`.
- Sản phẩm build & tài liệu nội bộ không thuộc mã nguồn ứng dụng: `build/`, `dist/`, `deliverables/`, `QuanLyBanHang_v1.0_FINAL/`.

Trước khi mở Pull Request, luôn kiểm tra bằng `git status` và `git diff --cached --stat`.

---

## 6. Ranh giới Kiến trúc Cần Giữ

- `src/core/`: thuần Python (**Zero I/O**), cấm import Qt, `sqlite3`, `pyodbc`, `docxtpl`, `openpyxl` hay đọc/ghi tệp.
- `src/ui/`: chỉ gọi `src/services/` qua Pydantic DTO; cấm viết SQL, cấm gọi `src/repositories/`, cấm tự tính giá vốn.
- 100% phép tính tiền tệ, số lượng, tỷ lệ quy đổi và giá vốn dùng `decimal.Decimal` (`ROUND_HALF_UP`), cấm `float`.
- 100% truy vấn SQL dùng placeholder `?`. Không dùng `DELETE` trên 4 bảng `invoices`, `invoice_items`, `stock_movements`, `audit_logs`.
- Mọi bản ghi lỗi/nhật ký tuyệt đối không ghi doanh thu, giá vốn, mật khẩu sao lưu hoặc thông tin cá nhân nhạy cảm.
