# BÁO CÁO PHÂN TÍCH TỔNG KẾT & ĐÓNG GÓP NHÓM 6 THÀNH VIÊN — ELECTROFLOW POS v1.0

> **Học phần:** ET3260 – Kỹ thuật Phần mềm Ứng dụng (Đề cương bản 21/06/2026)  
> **Giảng viên hướng dẫn:** TS. Phạm Doãn Tĩnh — Trường Điện – Điện tử, Đại học Bách khoa Hà Nội  
> **Kho chứa GitHub:** <https://github.com/liggna59/BTL.KTMPUD->  
> **Ngày tổng hợp:** 19/12/2026

---

## 1. Kết quả Khảo sát Thực địa ($N = 22$, Thị xã Hoàng Mai – Huyện Quỳnh Lưu, Nghệ An)

Nguồn dữ liệu: **33 biểu đồ Google Forms gốc** (`deliverables/assets/survey_nghe_an/q01_age.png` .. `q33_supplier_quotes.png`). **Phần phản hồi sau thử nghiệm phiên bản `v1.0` được giữ trống** theo yêu cầu thực tế (chờ nghiệm thu sau đợt chạy song song sổ giấy 2 tuần).

| Nhóm câu hỏi | Chỉ số thực tế ($N = 22$) | Tác động trực tiếp tới thiết kế ElectroFlow POS v1.0 |
| :--- | :--- | :--- |
| Chân dung người đứng quầy (`Q1, Q2, Q6`) | `81,8%` $\ge 30$ tuổi (`50,0%` 30–45; `27,3%` 45–60; `4,5%` >60); `77,3%` hộ gia đình tự bán; `72,7%` máy tính cơ bản/mới làm quen | Thiết kế PySide6 cổ điển, cỡ chữ toàn cục `>= 14px`, tổng tiền `30px` đỏ sẫm, `100%` tiếng Việt thuần túy |
| Quy mô & hạ tầng (`Q3, Q4, Q5`) | `81,8%` có `300–>3.000` mã; `68,2%` có sẵn PC/Laptop; chỉ `13,6%` có máy quét mã vạch; **`36,4%` mạng yếu / không lắp mạng tại quầy** | Kiến trúc **Local-First 100% offline** (SQLite WAL / SQL Server LocalDB), không phụ thuộc mã vạch hay SaaS |
| Công cụ & nỗi đau hiện tại (`Q7, Q9, Q10, Q11`) | **`72,7%` ghi sổ tay**, `50,0%` Excel tự lập, chỉ `9,1%` dùng phần mềm; `81,8%` mất `>= 2` phút lập đơn 10–15 món; **`72,7%` mất `>= 5` phút / thất lạc đơn cũ**; **`100%` sai lãi thực** & báo nhầm tồn kho | Tìm kiếm không dấu `[F2] < 50ms`, chụp cứng `cost_price_at_sale` (**Snapshot Pattern**), tra cứu lịch sử `< 100ms` |
| Chi phí, bảo mật & RBAC (`Q13–Q17`) | **`95,5%` (`21/22`) chọn mua đứt 1 lần** (`50,0%` mức `1–2 tr`, `36,4%` `< 1 tr`); `77,3%` e dè Cloud hãng; `54,5%` chọn tự khóa mật khẩu riêng lưu Drive cá nhân; **`77,3%` chưa/không cần RBAC ở v1.0** | Khóa bản quyền offline `Ed25519`, sao lưu `.efbak` (`AES-256-GCM`), bỏ màn hình đăng nhập RBAC UI, **cấm `DELETE` ở tầng CSDL** (`DENY DELETE` / 4 SQLite Trigger) |
| Thuế, ĐVT, công nợ & sửa đơn (`Q18–Q27`) | `59,1%` ít khách hỏi HĐĐT CQT; `40,9%` cần xuất Excel thuế cuối quý; **`95,5%` nhập ĐVT lớn – bán ĐVT nhỏ**; **`81,8%` bán nợ thợ** (`83,3%` cần lưu nợ theo tên/SĐT); `54,5%` muốn chọn linh hoạt Lưu đè / Tạo bản mới; `81,8%` tìm đơn theo tên/SĐT | Tách `PHIẾU BÁN HÀNG` khỏi Excel thuế 2 Sheet sạch + XML `<BangKeBanRa>`, bảng `product_units`, gạch nợ **FIFO**, `EditModeDialog` (`-R1` mặc định / Lưu đè) |
| Trải nghiệm POS & hướng `v2.0` (`Q28–Q33`) | `100%` đánh giá 4–5 cho chống nhập trùng; `95,5%` cảnh báo đỏ tồn thấp; `86,4%` tìm không dấu; `77,3%` gợi ý giá+tồn; `68,2%` phím tắt đáy & in giấy+Zalo; `63,6%` ẩn giá vốn `[Ctrl+H]`; `81,8%` số tiền tách dấu chấm; **`77,3%` nhận báo giá ảnh Zalo** | `DuplicateItemDialog`, `UndoRedoStack` 50 bước, `[Ctrl+H]` mặc định ẨN, VietQR offline, **hook Excel 7 cột** sẵn sàng nối AI OCR báo giá ở `v2.0` |

### Mẫu phiếu phản hồi sau dùng thử phiên bản `v1.0` *(để trống chờ Field Test 2 tuần)*

| STT | Hạng mục đánh giá sau dùng thử `v1.0` | Điểm (1–5) | Thời gian đo thực tế | Ghi chú / Đề xuất |
| :-: | :--- | :-: | :-: | :--- |
| 1 | Tốc độ lập đơn 10–15 món so với sổ giấy |  |  |  |
| 2 | Độ dễ đọc cỡ chữ `>= 14px` & tổng tiền `30px` |  | — |  |
| 3 | Tiện dụng phím tắt `F1..F9`, `Ctrl+Z/Y`, `Ctrl+H` |  | — |  |
| 4 | Độ chính xác quy đổi ĐVT, chụp giá vốn & nợ FIFO |  | — |  |
| 5 | Đề xuất tính năng ưu tiên cho phiên bản `v2.0` |  | — |  |

---

## 2. Truy xuất Lịch sử GitHub `v0.1` (`https://github.com/liggna59/BTL.KTMPUD-`)

Trước khi hợp nhất `ElectroFlow POS v1.0`, kho chứa có **8 commit lịch sử** trên nhánh `main` (`01b70ab`) và `feature/quan-ly-ban-hang` (`7bb18da`) của bản nguyên mẫu web Go (`v0.1-prototype-web`):

| Tài khoản GitHub | Họ và tên | Số commit `v0.1` | Nội dung chính bản `v0.1` |
| :--- | :--- | --: | :--- |
| `DMTam27` | Đặng Minh Tâm | 4 | Khởi tạo app web Go, sửa tìm `data/`, script `build.bat`, hướng dẫn PDF |
| `phongnguyen02` | Nguyễn Gia Phong | 3 | Bản desktop bán hàng VN, cải tiến tìm kiếm/nhập HĐ, đóng gói Windows |
| `liggna59` | Nguyễn Thị Linh Giang | 1 | Tải mã nguồn `Hệ thống Quản lý bán hàng và hóa đơn` lên nhánh `main` |
| `cien1710` | Nguyễn Quỳnh Trang | 0 | Tham gia phân hệ CSDL 3NF & Kho `F4` từ bản `v1.0` |
| `phamquan-7706` | Phạm Anh Quân | 0 | Tham gia phân hệ Xuất chứng từ/VietQR `F2` & Sơ đồ từ bản `v1.0` |
| `hoangbatin12072006-stack` | Hoàng Bá Tín | 0 | Tham gia phân hệ Giao diện PySide6 từ bản `v1.0` |

> Toàn bộ lịch sử `v0.1` được bảo toàn nguyên vẹn qua thẻ **`v0.1-prototype-web`** (không force-push).

---

## 3. Phân chia Công việc & Bảng Tính Đóng góp (`Contribution`) 6 Thành viên

Công thức trọng số minh bạch từ `scripts/compute_team_contributions.py`:
**`60%` khối lượng dòng mã/tài liệu `v1.0` (`LOC`) + `30%` số tệp phụ trách + `10%` commit lịch sử `v0.1`**.

| STT | Thành viên (MSSV) | GitHub | Nhánh `feature/*` | File | LOC v1.0 | Commit v0.1 | Tác giả / Co-author (Git) | Đóng góp (%) |
| :-: | :--- | :--- | :--- | --: | --: | --: | --: | --: |
| 1 | **Nguyễn Thị Linh Giang** (`202414091`) | `liggna59` | `feature/core-domain-pos-f1` | 54 | 2716 | 1 | *(cập nhật sau push)* | **16.2%** |
| 2 | **Nguyễn Quỳnh Trang** (`202414405`) | `cien1710` | `feature/database-3nf-inventory-f4` | 16 | 4296 | 0 | *(cập nhật sau push)* | **13.7%** |
| 3 | **Phạm Anh Quân** (`202414325`) | `phamquan-7706` | `feature/export-office-vietqr-f2` | 19 | 4768 | 0 | *(cập nhật sau push)* | **15.4%** |
| 4 | **Hoàng Bá Tín** (`202414398`) | `hoangbatin12072006-stack` | `feature/ui-pyside6-pos-inventory` | 33 | 3806 | 0 | *(cập nhật sau push)* | **14.9%** |
| 5 | **Nguyễn Gia Phong** (`202414307`) | `phongnguyen02` | `feature/revision-f5-tax-fifo-f3` | 34 | 3142 | 3 | *(cập nhật sau push)* | **17.0%** |
| 6 | **Đặng Minh Tâm** (`202414361`) | `DMTam27` | `feature/security-testing-packaging` | 53 | 3836 | 4 | *(cập nhật sau push)* | **22.8%** |

**Tổng cộng:** `209` tệp phân quyền độc lập (0 trùng lặp), `22.564` LOC, **`100.0%`**.

---

## 4. Kết quả Kiểm định & Đóng gói Sản phẩm (`v1.0.0`)

- **Kiểm tra tĩnh `ruff`:** `python -m ruff check src tests scripts` -> **0 lỗi (`All checks passed!`)**.
- **Kiểm thử tự động `pytest`:** **48/48 PASS** (Unit 25, Integration 6, System E2E & UI `pytest-qt` 17).
- **14 Sơ đồ Kỹ thuật ET3260 (`fig01`–`fig14`):** `0` đường cắt/chồng lấn, bám sát ví dụ slide `Ch.1`–`Ch.6a`, bỏ `<<include>>`/`<<extend>>` ở `fig03`, kèm bản ERD `.drawio`.
- **Hồ sơ nộp môn:**
  - `deliverables/Bao_Cao_BTL_ET3260_ElectroFlowPOS.docx` & `Bao_Cao_BTL_ET3260_ElectroFlowPOS_Overleaf.zip`
  - `deliverables/Slide_Thuyet_Trinh_ET3260_ElectroFlowPOS.pptx` (30 slide) & `Slide_Thuyet_Trinh_ET3260_ElectroFlowPOS_Overleaf.zip` (30 frame Beamer)
  - Bản đóng gói độc lập Windows: `dist/ElectroFlowPOS/ElectroFlowPOS.exe` (`188,73 MB`, `0` tệp keygen, không đẩy lên Git)
