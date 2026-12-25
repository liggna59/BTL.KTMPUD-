-- =========================================================================
-- Seed dữ liệu mẫu vật tư điện nước (Idempotent)
-- =========================================================================

INSERT OR IGNORE INTO categories (category_id, name, description) VALUES
    (1, 'Dây cáp điện', 'Dây điện dân dụng, cáp đồng bọc PVC Cadisun, Trần Phú'),
    (2, 'Ống nước & Phụ kiện PVC', 'Ống nhựa PVC Bình Minh, Tiền Phong, co, tê, nối giảm'),
    (3, 'Thiết bị đóng cắt & Ổ cắm', 'Aptomat MCB, công tắc, ổ cắm Sino, Panasonic'),
    (4, 'Thiết bị chiếu sáng', 'Bóng đèn LED bulb, tuýp LED, đèn pha Rạng Đông'),
    (5, 'Vật tư phụ & Van vòi', 'Băng keo điện, dây rút, van khóa đồng Minh Hòa'),
    (6, 'Tủ lạnh & Điện lạnh', 'Tủ lạnh, điều hòa, tủ đông, bình nóng lạnh'),
    (7, 'Máy giặt & Gia dụng điện tử', 'Máy giặt, máy sấy, tivi, quạt điện, thiết bị điện tử gia dụng'),
    (8, 'Bếp từ & Thiết bị nhà bếp', 'Bếp từ, bếp hồng ngoại, nồi cơm điện, ấm siêu tốc, hút mùi'),
    (9, 'Máy lọc nước & Máy bơm', 'Máy lọc nước RO, lõi lọc, máy bơm tăng áp, bơm dân dụng');

INSERT OR IGNORE INTO products (
    product_id, sku, category_id, name, search_text, base_unit,
    current_cost, selling_price, stock_qty, min_stock_alert, location_note, status
) VALUES
    (1, 'DAY-CAD-2X15', 1, 'Dây điện Cadisun 2x1.5 (Đỏ)', 'day cad 2x15 day dien cadisun 2x1.5 do', 'mét', '8500.00', '11000', '350.00', '50.00', 'Kệ A1', 'ACTIVE'),
    (2, 'DAY-CAD-2X25', 1, 'Dây điện Cadisun 2x2.5 (Trắng)', 'day cad 2x25 day dien cadisun 2x2.5 trang', 'mét', '13200.00', '17000', '220.00', '40.00', 'Kệ A2', 'ACTIVE'),
    (3, 'ONG-PVC-27BM', 2, 'Ống nhựa PVC Bình Minh phi 27 (4m)', 'ong pvc 27bm ong nhua pvc binh minh phi 27 4m', 'cây', '36000.00', '46000', '65.00', '10.00', 'Giá B1', 'ACTIVE'),
    (4, 'CO-PVC-27BM', 2, 'Co nối ống PVC phi 27 Bình Minh', 'co pvc 27bm co noi ong pvc phi 27 binh minh', 'cái', '3200.00', '5000', '180.00', '20.00', 'Hộc B3', 'ACTIVE'),
    (5, 'CB-PANA-20A', 3, 'Aptomat MCB Panasonic 2P 20A', 'cb pana 20a aptomat mcb panasonic 2p 20a', 'cái', '95000.00', '125000', '24.00', '5.00', 'Tủ C1', 'ACTIVE'),
    (6, 'OC-SINO-2LO', 3, 'Ổ cắm đôi 3 chấu Sino S18', 'oc sino 2lo o cam doi 3 chau sino s18', 'cái', '28000.00', '38000', '40.00', '8.00', 'Tủ C2', 'ACTIVE'),
    (7, 'LED-RD-20W', 4, 'Bóng đèn LED Bulb Rạng Đông 20W', 'led rd 20w bong den led bulb rang dong 20w', 'cái', '42000.00', '58000', '32.00', '6.00', 'Kệ D1', 'ACTIVE'),
    (8, 'TUYP-RD-1M2', 4, 'Bộ đèn Tuýp LED 1m2 Rạng Đông 20W', 'tuyp rd 1m2 bo den tuyp led 1m2 rang dong 20w', 'bộ', '82000.00', '110000', '18.00', '5.00', 'Kệ D2', 'ACTIVE'),
    (9, 'KEO-NANO-10Y', 5, 'Băng keo cách điện Nano Tô Yến', 'keo nano 10y bang keo cach dien nano to yen', 'cuộn', '5500.00', '9000', '90.00', '15.00', 'Quầy E1', 'ACTIVE'),
    (10, 'VAN-MH-27', 5, 'Van khóa đồng tay gạt Minh Hòa phi 27', 'van mh 27 van khoa dong tay gat minh hoa phi 27', 'cái', '74000.00', '98000', '3.00', '5.00', 'Kệ E3', 'ACTIVE');

INSERT OR IGNORE INTO product_units (unit_id, product_id, unit_name, conversion_rate, unit_price) VALUES
    (1, 1, 'Cuộn', '100.00', '1050000'),
    (2, 2, 'Cuộn', '100.00', '1650000'),
    (3, 3, 'Bó', '10.00', '450000'),
    (4, 5, 'Hộp', '10.00', '1200000'),
    (5, 9, 'Lốc', '10.00', '85000');

INSERT OR IGNORE INTO customers (customer_id, full_name, search_name, phone, customer_type, tax_code, total_debt, note) VALUES
    (1, 'Khách lẻ tại quầy', 'khach le tai quay', NULL, 'RETAIL', NULL, '0', 'Khách vãng lai thanh toán ngay'),
    (2, 'Anh Hùng Thợ Điện', 'anh hung tho dien', '0912345678', 'CONTRACTOR', NULL, '0', 'Thợ điện dân dụng khu vực Hai Bà Trưng'),
    (3, 'Chú Tuấn Thầu Nước', 'chu tuan thau nuoc', '0987654321', 'CONTRACTOR', '0109998887', '450000', 'Công nợ gối đầu theo công trình');

INSERT OR IGNORE INTO suppliers (supplier_id, name, search_name, phone, address, tax_code, total_payable, note) VALUES
    (1, 'Tổng kho Dây cáp Cadisun Nghệ An', 'tong kho day cap cadisun nghe an', '02383888111', 'KCN Bắc Vinh, TP. Vinh, Nghệ An', '2901234567', '0', 'NPP dây cáp điện dân dụng'),
    (2, 'Đại lý Ống nhựa Bình Minh Miền Trung', 'dai ly ong nhua binh minh mien trung', '02383666222', 'Quốc lộ 1A, Quỳnh Lưu, Nghệ An', '2907654321', '0', 'Ống PVC, co tê phụ kiện nước'),
    (3, 'NPP Thiết bị Điện Panasonic & Sino Vinh', 'npp thiet bi dien panasonic sino vinh', '0904555999', 'Đường Quang Trung, TP. Vinh, Nghệ An', '2909988776', '0', 'Aptomat, ổ cắm, đèn LED Rạng Đông');

INSERT OR IGNORE INTO app_settings (setting_key, setting_value) VALUES
    ('store_name', 'Cửa hàng Tuyên Ninh'),
    ('store_address', '943 Nguyễn Tất Thành, Quỳnh Mai, Nghệ An'),
    ('store_phone', '0986 082 318 - 0977 408 678'),
    ('store_tax_code', ''),
    ('bank_bin', '970418'),
    ('bank_account_no', '5150460396'),
    ('bank_account_name', 'NGUYEN THI NINH'),
    ('store_configured', '0');
