# GEMINI.md — BỘ NHỚ QUY CHUẨN KỸ THUẬT XUYÊN SUỐT DỰ ÁN ELECTROFLOW POS

> **Tài liệu gốc tham chiếu:** `DEV_SPEC.md` (`v1.0` Baseline Official, ngày 15/12/2026)  
> **Khung chuẩn học phần:** **ET3260 – Kỹ thuật Phần mềm Ứng dụng** (Đề cương bản 21/06/2026 — `CLO1..CLO5` & Hệ thống Slide Chương 1 – Chương 6)  
> **Phạm vi áp dụng:** Toàn bộ các Milestone (`M1` – `M4`) khi thiết kế, lập trình, kiểm thử và đóng gói **ElectroFlow POS**.

---

## 1. Thông tin Định danh Dự án & Ngăn xếp Công nghệ Đã Chốt

- **Tên hệ thống:** **ElectroFlow POS v1.0** — Hệ thống Quản lý Bán hàng, Kho & Hóa đơn Nội bộ (Mô hình Local-First cho Cửa hàng Vật tư Điện nước).
- **Đối tượng sử dụng mục tiêu:** Chủ cửa hàng / đại lý vật tư điện nước bán lẻ (độ tuổi 40–60 tự đứng quầy thao tác nhanh bằng bàn phím và chuột).
- **Ngăn xếp công nghệ (100% Python 3.11+ 64-bit, Desktop Native):**
  - **Runtime & Cấu hình:** `Python 3.11+` (64-bit), `venv`, `python-dotenv >= 1.0.1`. Cấu hình runtime đặt tại `%LOCALAPPDATA%\ElectroFlowPOS\config.env`.
  - **Giao diện Desktop (UI):** `PySide6 >= 6.7` (Qt 6 Native), QSS tùy biến, `QShortcut` phím tắt toàn cục.
  - **Mô hình Dữ liệu & Kiểm định:** `pydantic >= 2.8` + `decimal.Decimal` (stdlib).
  - **Xuất Hóa đơn Word & Excel + Thuế:** `docxtpl >= 0.18`, `python-docx >= 1.1.2`, `openpyxl >= 3.1.5`, `lxml >= 5.2.2`.
  - **VietQR Ngoại tuyến:** `qrcode >= 7.4.2`, `pillow >= 10.4.0` (sinh ảnh PNG theo chuẩn EMVCo 100% offline).
  - **Cơ sở dữ liệu (Dual-Repository):** `pyodbc >= 5.1` (SQL Server Express LocalDB `(localdb)\MSSQLLocalDB`) và `sqlite3` (stdlib — SQLite 3 WAL mode), chuyển đổi qua `DB_PROVIDER=sqlserver|sqlite`.
  - **Bảo mật & Sao lưu Ngoài:** `cryptography >= 43.0` (`PBKDF2-HMAC-SHA256` + `AES-256-GCM` & `Ed25519`), `google-api-python-client >= 2.140.0` + `google-auth-oauthlib >= 1.2.1` (tùy chọn đồng bộ Google Drive cá nhân `scope drive.file`).
  - **Kiểm thử & Đóng gói:** `pytest >= 8.3`, `pytest-qt >= 4.4`, `ruff`, `pyinstaller >= 6.10`.
- **Nhật ký hệ thống (Logging):** Log xoay vòng 14 ngày tại `%LOCALAPPDATA%\ElectroFlowPOS\logs\app_YYYYMMDD.log` (cấm log doanh thu, giá vốn, mật khẩu sao lưu hay PII nhạy cảm).

---

## 2. Năm (5) Nguyên tắc Bất biến (Bắt buộc tuân thủ 100%)

1. **LOCAL-FIRST & BẢO MẬT DOANH THU:**
   - 100% dữ liệu bán hàng, giá vốn, công nợ, khách hàng lưu cục bộ trên máy cửa hàng.
   - Đồng bộ Google Drive tùy chọn (`scope drive.file`) **CHỈ** được phép tải lên tệp `.efbak` đã mã hóa đầu cuối `AES-256-GCM` bằng mật khẩu riêng của chủ cửa hàng.
   - Cấu trúc nhị phân `.efbak`: `[MAGIC 5B "EFBAK"] + [VER 1B 0x01] + [SALT 16B] + [NONCE 12B] + [CIPHERTEXT + 16B GCM TAG]`, khóa 32-byte dẫn xuất bằng `PBKDF2_HMAC_SHA256` (200.000 vòng).
2. **KHÔNG LÀM RBAC TRÊN GIAO DIỆN v1.0 & CHỐNG XÓA Ở TẦNG CSDL:**
   - Bỏ màn hình đăng nhập phân quyền Admin/Staff trên UI để tối giản thao tác quầy thu ngân.
   - Bảo vệ bất biến dữ liệu tài chính ở tầng CSDL bằng **SQL Server DCL (`DENY DELETE`)** cho role `role_pos_runtime` và **SQLite Trigger (`BEFORE DELETE RAISE(ABORT, 'DELETE_FORBIDDEN')`)** trên 4 bảng: `invoices`, `invoice_items`, `stock_movements`, `audit_logs`.
3. **CHỤP CỨNG GIÁ VỐN TẠI THỜI ĐIỂM BÁN (*Snapshot Pattern*):**
   - Bắt buộc đọc `products.current_cost` và **chụp cứng** vào `invoice_items.cost_price_at_sale` (cùng `product_name_snapshot`, `unit_name_snapshot`) ngay lúc chốt đơn trong ACID Transaction để báo cáo lợi nhuận quá khứ không bao giờ bị sai lệch khi giá nhập dây đồng/ống nhựa thay đổi.
4. **TÁCH BẠCH PHÁP LÝ HÓA ĐƠN:**
   - Tiêu đề bắt buộc trên mọi mẫu/tệp xuất Word (`.docx`) và Excel (`.xlsx`) là **`PHIẾU BÁN HÀNG / HÓA ĐƠN BÁN LẺ`** (tuyệt đối không tự xưng "Hóa đơn điện tử" hay hiển thị mã CQT).
   - Nghiệp vụ kê khai thuế tách riêng sang module `ReportTaxService`: xuất Excel 2 Sheet (Sheet 1 `BangKe_BanRa_Thue` đúng 12 cột sạch **không lộ giá vốn**; Sheet 2 `TongHop_LoiNhuan_NoiBo` nội bộ) và XML UTF-8 `<BangKeBanRa version="1.0" kyKeKhai="YYYY-MM">`.
5. **`decimal.Decimal` + ACID TRANSACTION + CHỐNG KHÓA FILE OFFICE:**
   - Sử dụng `decimal.Decimal` (làm tròn `ROUND_HALF_UP`) cho 100% phép tính tiền tệ, chiết khấu, VAT, số lượng, tỷ lệ quy đổi và giá vốn; **CẤM TUYỆT ĐỐI** dùng `float` trong logic nghiệp vụ.
   - Bọc toàn bộ thao tác ghi/sửa DB trong context manager `with uow:` (ACID Transaction).
   - Tách bước xuất tệp Word/Excel chạy **SAU KHI `COMMIT` thành công**; bắt ngoại lệ `PermissionError` khi tệp đích đang mở bởi Word/Excel để tự lưu sang bản dự phòng gắn hậu tố `_HHMMSS` kèm `export_warning` (tuyệt đối không crash và không rollback DB).

---

## 3. Chuẩn mực Học phần ET3260 Áp dụng Xuyên suốt

### 3.1. Chương I & II — Tiến trình Phát triển, 4P & Mô-đun hóa
- **Mô hình tiến trình:** Áp dụng **Phát triển Tăng dần (Incremental)** kết hợp **Bản mẫu (Prototyping)** qua 4 Milestone (`M1` -> `M2` -> `M3` -> `M4`), chốt phạm vi MVP (5 khối chức năng `F1`–`F5`), tách riêng hướng mở rộng v2.0 (AI Agent OCR, Barcode).
- **Quản trị theo 4P & CD:** Tổ chức công việc theo mô hình **Phi tập trung có kiểm soát (Controlled Decentralized - CD)**.
- **Thiết kế Top-Down & Tinh chỉnh từng bước (*Stepwise Refinement*):** Triển khai từ đỉnh `src/main.py` -> `MainWindow` -> `Services` -> `Core` / `Repositories` / `Infra`.
- **Tiêu chuẩn Mô-đun hóa & Độc lập Chức năng:**
  - **Cố kết thủ tục rõ ràng (Cao — Functional / Clear Procedural Cohesion):** Mỗi hàm, lớp, module đảm nhiệm một trách nhiệm đơn nhất, rõ ràng.
  - **Tương liên dữ liệu (Thấp — Data Coupling):** Chỉ truyền Pydantic DTO tường minh (`ConfigDict(frozen=True)` cho `CartItemDTO`/`CartState`) hoặc tham số nguyên thủy; **CẤM** biến toàn cục chia sẻ trạng thái (*Common Coupling*) và **CẤM** truy cập nội bộ module khác (*Content Coupling*).
  - **Che giấu thông tin (*Information Hiding*):**
    - Tầng `src/ui/` **CHỈ** giao tiếp với `src/services/` qua Pydantic DTO; **TUYỆT ĐỐI KHÔNG** viết câu lệnh SQL, không gọi `src/repositories/`, không tự tính giá vốn bình quân hay lợi nhuận gộp.
    - Tầng `src/core/` là **Pure Python (Zero I/O)**, không import Qt, `pyodbc`, `sqlite3`, `docxtpl`, `openpyxl` hay thao tác hệ thống tệp.

### 3.2. Chương III & VI — Thiết kế CSDL Quan hệ 3NF, Đại số Quan hệ, XML & SQL
- **Lược đồ 10 bảng chuẩn 3NF:**
  1. `categories` (`category_id`, `name`, `description`)
  2. `products` (`product_id`, `sku`, `category_id`, `name`, `search_text`, `base_unit`, `current_cost`, `selling_price`, `stock_qty`, `min_stock_alert`, `location_note`, `status`, `updated_at`)
  3. `product_units` (`unit_id`, `product_id`, `unit_name`, `conversion_rate`, `unit_price`)
  4. `customers` (`customer_id`, `full_name`, `search_name`, `phone`, `customer_type`, `tax_code`, `total_debt`, `note`)
  5. `invoices` (`invoice_id`, `invoice_code`, `parent_invoice_id` tự tham chiếu cho `-R1`/`-R2`, `version_no`, `customer_id`, `created_at`, `subtotal_amount`, `discount_amount`, `vat_rate`, `vat_amount`, `total_amount`, `paid_amount`, `payment_status`, `record_status`, `note`)
  6. `invoice_items` (`item_id`, `invoice_id`, `product_id`, `product_name_snapshot`, `unit_name_snapshot`, `conversion_rate`, `quantity`, `unit_price`, `cost_price_at_sale`, `line_total`)
  7. `stock_movements` (`movement_id`, `product_id`, `movement_type`, `qty_delta`, `unit_cost`, `ref_code`, `created_at`, `note`)
  8. `debt_payments` (`payment_id`, `customer_id`, `amount`, `paid_at`, `note`)
  9. `app_settings` (`setting_key`, `setting_value`, `updated_at`)
  10. `audit_logs` (`log_id`, `action_type`, `ref_code`, `detail_json`, `created_at`)
- **Chứng minh chuẩn hóa 3NF & Giải trình Ngoại lệ Snapshot:**
  - **1NF:** Mọi thuộc tính đều nguyên tố (tách dòng hàng sang `invoice_items`, tách đơn vị quy đổi sang `product_units`).
  - **2NF:** Toàn bộ 10 bảng dùng khóa chính đơn tự tăng (Surrogate PK), không tồn tại phụ thuộc hàm bộ phận.
  - **3NF:** Tách riêng `categories`, `customers`, `products`, `invoices` để mọi thuộc tính không khóa phụ thuộc hàm trực tiếp vào khóa chính, triệt tiêu phụ thuộc hàm bắc cầu và 4 dị thường (dư thừa, cập nhật, bổ sung, xóa).
  - **Ngoại lệ có chủ đích (*Snapshot Pattern*):** Các cột `cost_price_at_sale`, `product_name_snapshot`, `unit_name_snapshot` trong `invoice_items` là thuộc tính chụp lịch sử bất biến tại thời điểm bán (*point-in-time snapshot*), độc lập về ngữ nghĩa với giá vốn và tên hàng hiện hành trên `products`, đảm bảo báo cáo lợi nhuận quá khứ và chứng từ cũ luôn trung thực.
- **Đại số quan hệ & Mô hình XML:**
  - Cảnh báo hàng sắp hết tồn kho: $\pi_{\text{sku, name, stock\_qty, min\_stock\_alert}}\big(\sigma_{\text{status='ACTIVE'} \land \text{stock\_qty} \le \text{min\_stock\_alert}}(\text{products})\big)$.
  - Dòng bán hàng hiệu lực: $\pi_{\text{invoice\_code, created\_at, product\_name\_snapshot, quantity, unit\_price, cost\_price\_at\_sale, line\_total}}\big(\sigma_{\text{record\_status='ACTIVE'}}(\text{invoices}) \bowtie \text{invoice\_items}\big)$.
  - Cây XML bảng kê thuế: `<BangKeBanRa version="1.0" kyKeKhai="YYYY-MM">` gồm `<ThongTinCuaHang>` và `<DanhSachChungTu>/<ChungTu>` (chỉ hóa đơn `ACTIVE`).
- **Quy chuẩn SQL (DDL, DML, DCL) & Dual-Repository (`IUnitOfWork`):**
  - **DDL:** `db/migrations/sqlserver/001_init_schema.sql` và `db/migrations/sqlite/001_init_schema.sql` kèm đầy đủ ràng buộc `CHECK`, `UNIQUE`, `FOREIGN KEY` và chỉ mục `IX_Products_SearchText`, `IX_Products_StatusStock`, `IX_Customers_Search`, `IX_Invoices_DateStatus`, `IX_Invoices_Customer`, `IX_InvoiceItems_Invoice`, `IX_StockMovements_ProductDate`.
  - **DML (ACID Transaction):** Mọi ghi/sửa hóa đơn, nhập kho, gạch nợ **FIFO** phải bọc trong `with uow:` (`BEGIN` -> `COMMIT` / `ROLLBACK`). Không dùng `DELETE` để hủy hóa đơn (chỉ cập nhật `record_status = 'CANCELLED'`).
  - **DCL & Trigger bảo vệ:**
    - SQL Server (`db/migrations/sqlserver/002_dcl_roles.sql`): Tạo `role_pos_runtime` và `role_backup_operator`; `GRANT` quyền tối thiểu và **`DENY DELETE`** trên `dbo.invoices`, `dbo.invoice_items`, `dbo.stock_movements`, `dbo.audit_logs`.
    - SQLite WAL: Bắt buộc chạy khi mở kết nối `PRAGMA foreign_keys=ON; PRAGMA journal_mode=WAL; PRAGMA busy_timeout=5000;`; lưu `Decimal` dưới dạng `TEXT` chuẩn hóa `str(val)` và ép ngược `Decimal(row['col'])` ở Repository; cài 4 Trigger `BEFORE DELETE RAISE(ABORT, 'DELETE_FORBIDDEN')` tương đương DCL.
  - **100% Parameterized Query:** Cả `SqlServerRepo` (`pyodbc`) và `SqliteRepo` (`sqlite3`) dùng chung placeholder `?`. Cấm tuyệt đối ghép chuỗi SQL.

### 3.3. Chương V — Kiến trúc Phân lớp 4 Tầng, Structured Design & Giao diện 3 Quy tắc Vàng
- **Kiến trúc Phân lớp 4 Tầng (`Data-Centered` + `Layered Call-and-Return`):**
  - **Tầng 1 — UI (`src/ui/`):** `MainWindow`, `PosScreen`, `InventoryScreen`, `HistoryScreen`, `ReportTaxScreen`, `SettingsScreen`, `components/`, `state/undo_stack.py`, `styles/theme.qss`.
  - **Tầng 2A — Services (`src/services/`):** `InvoiceService`, `ProductService`, `ReportTaxService`, `DebtService`, `BackupService`, `LicenseService`.
  - **Tầng 2B — Core (`src/core/`):** Pure Python Zero I/O (`models.py`, `text_normalizer.py`, `pricing.py`, `vn_currency_text.py`, `invoice_naming.py`, `errors.py`).
  - **Tầng 3A — Repositories (`src/repositories/`):** `interfaces.py`, `uow.py`, `sqlserver_repo.py`, `sqlite_repo.py`.
  - **Tầng 3B — Infrastructure (`src/infra/`):** `invoice_exporter.py`, `tax_exporter.py`, `vietqr.py`, `crypto_aes.py`, `license_ed25519.py`, `logger.py`.
  - **Tầng 4 — Persistence & Templates:** SQL Server LocalDB / SQLite WAL + `assets/templates/*.docx|.xlsx` + `HoaDon/YYYY-MM/` + `license.key` + `*.efbak` + `logs/`.
- **Lược đồ Cấu trúc Chương trình (Structured Design từ DFD):**
  - *Executive:* `MainWindow / AppController` (điều phối 5 phân hệ, kiểm tra License `Ed25519`, nhắc Backup).
  - *Transaction Flow (Luồng giao tác):*
    - **F1 (Lập Hóa đơn):** Tìm kiếm không dấu `< 50ms` (`normalize_vi_search`), kiểm tra trùng `(product_id, unit_name)` qua `DuplicateItemDialog`, `UndoRedoStack` 50 bước, `create_invoice()`.
    - **F4 (Kho hàng):** `upsert_product()`, quy đổi ĐVT (`base_qty = quantity * conversion_rate`), `import_stock()` tính giá vốn bình quân gia quyền tức thời, nhập Excel 7 cột kèm Preview.
    - **F5 (Sửa HĐ cũ):** Tra cứu `< 100ms`, Bảng quyết định 2 với `edit_overwrite()`, `edit_revision()` (`-R{n}`, mặc định), `cancel_invoice()` (hoàn kho, trừ dư nợ, ghi `audit_logs`).
  - *Transform Flow (Luồng biến đổi):*
    - **F2 (Xuất File):** Đọc số tiền thành chữ tiếng Việt, sinh ảnh VietQR offline, `export_invoice_docx()` (`docxtpl` + `InlineImage` 2.8cm) và `export_invoice_xlsx()` (`openpyxl` giữ công thức `=ROUND(D{r}*E{r},0)`, `=SUM(...)`, `fitToPage=True`, `fitToWidth=1`, `fitToHeight=0`).
    - **F3 (Thuế & Lãi):** Tổng hợp trên HĐ `ACTIVE`, xuất Excel 2 Sheet, xuất XML UTF-8, `DebtService` gạch nợ **FIFO** và xuất bảng đối chiếu công nợ.
  - *High Fan-In Modules:* `IUnitOfWork`, `normalize_vi_search()`, `Decimal Pricing`, `AES-256-GCM`, `Logger`.
- **Thiết kế Giao diện PySide6 theo 3 Quy tắc Vàng:**
  1. *Đặt người dùng vào vị trí điều khiển:* `UndoRedoStack` 50 bước (`Ctrl+Z` / `Ctrl+Y`); dialog xác nhận tiếng Việt cho nhập trùng hàng, sửa HĐ cũ, hủy đơn, bán vượt tồn kho; nút ẩn/hiện giá vốn & lãi (`Ctrl+H`, **mặc định ẨN**).
  2. *Giảm thiểu gánh nặng ghi nhớ:* Tìm kiếm `[F2]` hỗ trợ gõ không dấu, tách token `AND` không phụ thuộc thứ tự (VD `'27 pvc'` -> `'Ống nhựa PVC phi 27'`), xổ tối đa 15 gợi ý kèm giá bán + tồn kho + vị trí kệ trong `< 50ms`; `QStatusBar` cố định phím tắt: `[F1] Đơn mới • [F2] Tìm hàng • [F4] Sửa SL • [Ctrl+Z/Y] Hoàn tác • [Ctrl+H] Giá vốn • [F8] Lưu & Xuất Excel • [F9] Lưu & Xuất Word • [Ctrl+Shift+S] Xuất cả 2`.
  3. *Tạo giao diện nhất quán:* Sidebar trái cố định 5 nút lớn; QSS toàn cục cỡ chữ **`>= 14px`**, tổng tiền **`>= 22px`** màu đỏ sẫm; định dạng số dấu chấm hàng nghìn (`1.250.000 đ`); 100% tiếng Việt thuần túy.

### 3.4. Chương IV & VI — Lập trình Phòng ngừa, Kiểm thử 4 Mức & Quy trình Git 8 Bước
- **Lập trình phòng ngừa & Đảm bảo:**
  - 100% dữ liệu vào kiểm định qua Pydantic v2 (`gt=0`, `ge=0`, `check_discount()`).
  - Khóa nút `[F8]`/`[F9]` khi đang xử lý chống double-submit; tự tạo `safety_backup` trước khi Restore `.efbak`.
  - Dùng `assert` lúc dev để kiểm tra bất biến nội bộ (VD: `SUM(line_total) == subtotal_amount`, bất biến `Decimal`), tuyệt đối không đặt logic có side-effect bên trong `assert`.
- **Kiểm thử đủ 4 mức độ:**
  1. **Unit Testing (White-box):** `tests/unit/test_core_logic.py` (`AC-01..04`: `normalize_vi_search()`, benchmark 5.000 mã `< 50ms`, `number_to_vn_words()`, làm tròn `Decimal`, quy đổi ĐVT, giá vốn bình quân, `cost_price_at_sale`, `UndoRedoStack` 50 bước).
  2. **Component / Integration Testing:** `tests/integration/test_db_and_export.py` (`AC-05..08` trên cả SQLite WAL & SQL Server LocalDB: chốt đơn ACID + giả lập lỗi `ROLLBACK`, sửa Lưu đè & `-R1`, kiểm chứng nội dung `.docx`/`.xlsx` + `PermissionError`, trả nợ FIFO, xác minh DCL/Trigger chặn `DELETE`).
  3. **System Testing (Black-box):** `tests/e2e/test_e2e_security_ui.py` (`AC-09`: Backup/Restore `.efbak` + sai mật khẩu + Ed25519 Read-Only khi sửa 1 byte `license.key`; kiểm thử UI phím tắt bằng `pytest-qt` và E2E Windows desktop).
  4. **Field Testing (Thực địa):** Cài bản đóng gói `PyInstaller` `.exe` offline 100% tại cửa hàng gia đình (chạy song song sổ giấy 2 tuần), sau đó mở rộng 3–5 đại lý, đo thời gian lập đơn `< 2 phút / 15 món`.
- **Quy trình Git 8 bước (`main`, `develop`, `feature/*`, `hotfix/*`):**
  1. Tạo nhánh tạm local từ `develop` (`git branch feature/<ten-tinh-nang>`)
  2. Chuyển sang nhánh tạm (`git checkout feature/<ten-tinh-nang>`)
  3. Cài đặt mã nguồn, chạy `ruff` + `pytest`, commit nhỏ theo Conventional Commits
  4. Chuyển về nhánh tích hợp (`git checkout develop`)
  5. Cập nhật nhánh tích hợp mới nhất (`git pull`)
  6. Gộp nhánh tạm (`git merge feature/<ten-tinh-nang>`), giải quyết conflict (nếu có) và chạy lại toàn bộ `pytest` xanh 100%
  7. Xóa nhánh tạm (`git branch -d feature/<ten-tinh-nang>`)
  8. Đẩy thay đổi lên kho chứa từ xa (`git push`)
- **Quy tắc đóng gói phát hành:** Dùng `PyInstaller` đóng gói `assets/templates`, `src/ui/styles`, `db/migrations`; **TUYỆT ĐỐI KHÔNG** đóng gói `scripts/keygen_ed25519.py` (Private Key nội bộ) vào bản phát hành.

---

## 4. Bảng Mã lỗi Chuẩn Hệ thống (`ErrorCode` — `src/core/errors.py`)

| ErrorCode | Điều kiện Phát sinh | Hành vi Bắt buộc ở Tầng UI (PySide6) |
| :--- | :--- | :--- |
| `ERR_CART_EMPTY` | Giỏ hàng rỗng khi bấm `[F8]` / `[F9]` / `[Ctrl+Shift+S]`. | Hiện cảnh báo tiếng Việt, tự động focus về ô tìm kiếm `[F2]`. |
| `ERR_INVALID_INPUT` | Vi phạm kiểm định Pydantic (`SL <= 0`, giá âm, chiết khấu `> subtotal`). | Highlight đỏ ô nhập liệu bị lỗi và hiển thị thông báo chi tiết. |
| `ERR_DEBT_NO_CUSTOMER` | Trả thiếu tiền (`paid_amount < total_amount`) nhưng `customer_id is None`. | Bật dialog chọn hoặc tạo nhanh khách hàng / thợ thầu ghi nợ. |
| `ERR_STOCK_INSUFFICIENT` | Bán vượt tồn kho hiện tại khi `allow_negative_stock=False`. | Hiện popup hỏi xác nhận cho phép xuất âm tạm thời; nếu Đồng ý thì gọi lại với `allow_negative_stock=True`. |
| `ERR_INVOICE_NOT_ACTIVE` | Thao tác sửa hoặc hủy lên hóa đơn ở trạng thái `REPLACED` hoặc `CANCELLED`. | Khóa nút sửa/hủy, thông báo chỉ được phép thao tác trên bản hiệu lực mới nhất (`ACTIVE`). |
| `ERR_DEBT_OVERPAY` | Số tiền trả nợ lớn hơn tổng dư nợ hiện tại của khách/thợ. | Chặn lưu giao dịch, hiển thị đúng số dư nợ hiện tại. |
| `ERR_EXPORT_FILE_LOCKED` | File `.docx`/`.xlsx` đích đang bị Word/Excel mở khóa (`PermissionError`). | **KHÔNG** rollback DB; tự lưu bản dự phòng hậu tố `_HHMMSS` và hiển thị cảnh báo `export_warning`. |
| `ERR_BACKUP_AUTH_FAILED` | Sai mật khẩu hoặc tệp `.efbak` bị hỏng / giả mạo (`InvalidTag`). | Giữ nguyên CSDL hiện tại, thông báo sai mật khẩu hoặc hỏng tệp sao lưu. |
| `ERR_LICENSE_INVALID` | Chữ ký số `Ed25519` sai hoặc không khớp `MachineID`. | Chuyển ứng dụng sang chế độ Read-Only (vẫn cho xem lịch sử & xuất lại hóa đơn cũ) và mở hộp thoại nạp `license.key`. |

---

## 5. Danh sách Khóa Cố định 8 Skills & Ánh xạ theo 4 Milestone

*(Đã rà soát toàn bộ 7 bộ Skills trong workspace; loại bỏ 100% Skills về Web Frontend như HTML/CSS/JS/TS/React/Next/Tailwind/Playwright/Web API).*

| STT | Tên Skill (Đã Khóa) | Đường dẫn `SKILL.md` trong Workspace | Trọng tâm Áp dụng Kỹ thuật | Ánh xạ Milestone |
| :---: | :--- | :--- | :--- | :--- |
| 1 | `python-pro` | `claude-skills/skills/python-pro/SKILL.md` | Chuẩn Python 3.11+, type hints strict, `Decimal`, Pydantic v2, ruff, cấu trúc package sạch | `M1, M2, M3, M4` |
| 2 | `architecture-patterns` | `agentic-awesome-skills/plugins/aasb-architecture-design/skills/architecture-patterns/SKILL.md` | Kiến trúc phân lớp 4 tầng, tách ranh giới `Core` (Zero I/O) – `Services` – `Repositories` – `UI`, Dependency Inversion | `M1, M2, M3` |
| 3 | `sql-pro` | `claude-skills/skills/sql-pro/SKILL.md` | Thiết kế 10 bảng 3NF, T-SQL DDL/DML/DCL (`DENY DELETE`), SQLite WAL & Triggers, tối ưu index & Parameterized Query `?` | `M1, M2, M3` |
| 4 | `spreadsheet-manual-build` | `agentic-awesome-skills/plugins/agentic-awesome-skills/skills/spreadsheet-manual-build/SKILL.md` | Chuẩn hóa template Excel `.xlsx`, công thức động (`=ROUND`, `=SUM`), nhập Excel 7 cột, xuất Bảng kê thuế 2 Sheet sạch | `M2, M3` |
| 5 | `common-security-standards` | `agent-skills-standard/.agents/skills/common/common-security-standards/SKILL.md` | An toàn dữ liệu Local-First, chống SQL Injection, `AES-256-GCM` `.efbak`, chữ ký `Ed25519`, logging không lộ PII/giá vốn | `M1, M2, M4` |
| 6 | `python-testing` | `ecc/skills/python-testing/SKILL.md` | Kiểm thử `pytest` theo TDD, Unit White-box, Component/Integration Dual-Repo, fixtures & mocking | `M1, M2, M3, M4` |
| 7 | `windows-desktop-e2e` | `ecc/skills/windows-desktop-e2e/SKILL.md` | Kiểm thử E2E & UI Automation cho ứng dụng Qt 6 / PySide6 trên Windows (`pytest-qt`, `pywinauto`, phím tắt POS) | `M3, M4` |
| 8 | `git-workflow` | `ecc/skills/git-workflow/SKILL.md` | Quy trình Git 8 bước (`main`, `develop`, `feature/*`, `hotfix/*`), Conventional Commits, merge an toàn | `M1, M2, M3, M4` |

---

## 6. Lộ trình 4 Milestone (Baseline Thực thi)

- **Milestone 1 (M1):** Nền tảng Kiến trúc, `src/core/` (Pure Python Zero I/O) & Dual-Repository 3NF (`SQL Server LocalDB` & `SQLite WAL`), Unit Tests `AC-01..04`.
- **Milestone 2 (M2):** Quản lý Kho (`F4`), Lập Hóa đơn ACID (`F1`) & Xuất Hóa đơn Word/Excel + VietQR (`F2`), Integration Tests `AC-05, AC-07`.
- **Milestone 3 (M3):** Sửa/Hủy Hóa đơn cũ (`F5`), Thuế & Lợi nhuận / Công nợ FIFO (`F3`) & Giao diện PySide6 hoàn chỉnh theo 3 Quy tắc Vàng (`src/ui/`), Integration & UI Tests `AC-06, AC-08`.
- **Milestone 4 (M4):** Bảo mật Local-First (`AES-256-GCM` `.efbak`, `Ed25519` License, tùy chọn Google Drive `drive.file`), System/E2E Tests `AC-09`, Đóng gói `PyInstaller` `.exe` & Field Testing thực địa.
