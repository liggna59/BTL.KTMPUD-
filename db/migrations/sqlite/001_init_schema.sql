-- =========================================================================
-- SQLite 3 WAL Schema (10 Bảng 3NF + 7 Indexes + 4 Triggers)
-- Lưu Decimal dưới dạng TEXT chuẩn hóa để bảo toàn độ chính xác tuyệt đối.
-- =========================================================================

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS categories (
    category_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    description TEXT NULL
);

CREATE TABLE IF NOT EXISTS products (
    product_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    sku             TEXT NOT NULL UNIQUE,
    category_id     INTEGER NOT NULL REFERENCES categories(category_id),
    name            TEXT NOT NULL,
    search_text     TEXT NOT NULL,
    base_unit       TEXT NOT NULL,
    current_cost    TEXT NOT NULL CHECK (CAST(current_cost AS REAL) >= 0),
    selling_price   TEXT NOT NULL CHECK (CAST(selling_price AS REAL) >= 0),
    stock_qty       TEXT NOT NULL DEFAULT '0',
    min_stock_alert TEXT NOT NULL DEFAULT '5' CHECK (CAST(min_stock_alert AS REAL) >= 0),
    location_note   TEXT NULL,
    status          TEXT NOT NULL DEFAULT 'ACTIVE'
                    CHECK (status IN ('ACTIVE', 'OUT_OF_STOCK', 'DISCONTINUED')),
    updated_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS IX_Products_SearchText  ON products(search_text);
CREATE INDEX IF NOT EXISTS IX_Products_StatusStock ON products(status, stock_qty);

CREATE TABLE IF NOT EXISTS product_units (
    unit_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id      INTEGER NOT NULL REFERENCES products(product_id),
    unit_name       TEXT NOT NULL,
    conversion_rate TEXT NOT NULL CHECK (CAST(conversion_rate AS REAL) > 0),
    unit_price      TEXT NOT NULL CHECK (CAST(unit_price AS REAL) >= 0),
    CONSTRAINT UQ_Product_Unit UNIQUE (product_id, unit_name)
);

CREATE TABLE IF NOT EXISTS customers (
    customer_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name     TEXT NOT NULL,
    search_name   TEXT NOT NULL,
    phone         TEXT NULL,
    customer_type TEXT NOT NULL DEFAULT 'RETAIL'
                  CHECK (customer_type IN ('RETAIL', 'CONTRACTOR')),
    tax_code      TEXT NULL,
    total_debt    TEXT NOT NULL DEFAULT '0' CHECK (CAST(total_debt AS REAL) >= 0),
    note          TEXT NULL
);

CREATE INDEX IF NOT EXISTS IX_Customers_Search ON customers(search_name, phone);

CREATE TABLE IF NOT EXISTS invoices (
    invoice_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_code      TEXT NOT NULL UNIQUE,
    parent_invoice_id INTEGER NULL REFERENCES invoices(invoice_id),
    version_no        INTEGER NOT NULL DEFAULT 1 CHECK (version_no >= 1),
    customer_id       INTEGER NULL REFERENCES customers(customer_id),
    created_at        TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    subtotal_amount   TEXT NOT NULL CHECK (CAST(subtotal_amount AS REAL) >= 0),
    discount_amount   TEXT NOT NULL DEFAULT '0' CHECK (CAST(discount_amount AS REAL) >= 0),
    vat_rate          TEXT NOT NULL DEFAULT '0'
                      CHECK (CAST(vat_rate AS REAL) >= 0 AND CAST(vat_rate AS REAL) <= 100),
    vat_amount        TEXT NOT NULL DEFAULT '0' CHECK (CAST(vat_amount AS REAL) >= 0),
    total_amount      TEXT NOT NULL CHECK (CAST(total_amount AS REAL) >= 0),
    paid_amount       TEXT NOT NULL DEFAULT '0' CHECK (CAST(paid_amount AS REAL) >= 0),
    payment_status    TEXT NOT NULL DEFAULT 'PAID'
                      CHECK (payment_status IN ('PAID', 'PARTIAL', 'UNPAID')),
    record_status     TEXT NOT NULL DEFAULT 'ACTIVE'
                      CHECK (record_status IN ('ACTIVE', 'REPLACED', 'CANCELLED')),
    note              TEXT NULL
);

CREATE INDEX IF NOT EXISTS IX_Invoices_DateStatus ON invoices(created_at, record_status);
CREATE INDEX IF NOT EXISTS IX_Invoices_Customer   ON invoices(customer_id, payment_status);

CREATE TABLE IF NOT EXISTS invoice_items (
    item_id               INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id            INTEGER NOT NULL REFERENCES invoices(invoice_id),
    product_id            INTEGER NOT NULL REFERENCES products(product_id),
    product_name_snapshot TEXT NOT NULL,
    unit_name_snapshot    TEXT NOT NULL,
    conversion_rate       TEXT NOT NULL DEFAULT '1' CHECK (CAST(conversion_rate AS REAL) > 0),
    quantity              TEXT NOT NULL CHECK (CAST(quantity AS REAL) > 0),
    unit_price            TEXT NOT NULL CHECK (CAST(unit_price AS REAL) >= 0),
    cost_price_at_sale    TEXT NOT NULL CHECK (CAST(cost_price_at_sale AS REAL) >= 0),
    line_total            TEXT NOT NULL CHECK (CAST(line_total AS REAL) >= 0)
);

CREATE INDEX IF NOT EXISTS IX_InvoiceItems_Invoice ON invoice_items(invoice_id);

CREATE TABLE IF NOT EXISTS stock_movements (
    movement_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id    INTEGER NOT NULL REFERENCES products(product_id),
    movement_type TEXT NOT NULL
                  CHECK (movement_type IN ('IMPORT', 'SALE', 'ADJUST', 'INVOICE_EDIT', 'INVOICE_CANCEL')),
    qty_delta     TEXT NOT NULL,
    unit_cost     TEXT NULL CHECK (unit_cost IS NULL OR CAST(unit_cost AS REAL) >= 0),
    ref_code      TEXT NULL,
    created_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    note          TEXT NULL
);

CREATE INDEX IF NOT EXISTS IX_StockMovements_ProductDate ON stock_movements(product_id, created_at);

CREATE TABLE IF NOT EXISTS debt_payments (
    payment_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
    amount      TEXT NOT NULL CHECK (CAST(amount AS REAL) > 0),
    paid_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    note        TEXT NULL
);

CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    search_name   TEXT NOT NULL,
    phone         TEXT NULL,
    address       TEXT NULL,
    tax_code      TEXT NULL,
    total_payable TEXT NOT NULL DEFAULT '0' CHECK (CAST(total_payable AS REAL) >= 0),
    note          TEXT NULL
);

CREATE INDEX IF NOT EXISTS IX_Suppliers_Search ON suppliers(search_name, phone);

CREATE TABLE IF NOT EXISTS purchase_receipts (
    receipt_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    receipt_code   TEXT NOT NULL UNIQUE,
    supplier_id    INTEGER NOT NULL REFERENCES suppliers(supplier_id),
    created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    total_amount   TEXT NOT NULL CHECK (CAST(total_amount AS REAL) >= 0),
    paid_amount    TEXT NOT NULL DEFAULT '0' CHECK (CAST(paid_amount AS REAL) >= 0),
    payment_status TEXT NOT NULL DEFAULT 'PAID'
                   CHECK (payment_status IN ('PAID', 'PARTIAL', 'UNPAID')),
    record_status  TEXT NOT NULL DEFAULT 'ACTIVE'
                   CHECK (record_status IN ('ACTIVE', 'CANCELLED')),
    note           TEXT NULL
);

CREATE INDEX IF NOT EXISTS IX_PurchaseReceipts_DateStatus ON purchase_receipts(created_at, record_status);
CREATE INDEX IF NOT EXISTS IX_PurchaseReceipts_Supplier   ON purchase_receipts(supplier_id, payment_status);

CREATE TABLE IF NOT EXISTS purchase_receipt_items (
    receipt_item_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    receipt_id            INTEGER NOT NULL REFERENCES purchase_receipts(receipt_id),
    product_id            INTEGER NOT NULL REFERENCES products(product_id),
    product_name_snapshot TEXT NOT NULL,
    unit_name_snapshot    TEXT NOT NULL,
    conversion_rate       TEXT NOT NULL DEFAULT '1' CHECK (CAST(conversion_rate AS REAL) > 0),
    quantity              TEXT NOT NULL CHECK (CAST(quantity AS REAL) > 0),
    import_unit_cost      TEXT NOT NULL CHECK (CAST(import_unit_cost AS REAL) >= 0),
    line_total            TEXT NOT NULL CHECK (CAST(line_total AS REAL) >= 0)
);

CREATE INDEX IF NOT EXISTS IX_PurchaseReceiptItems_Receipt ON purchase_receipt_items(receipt_id);

CREATE TABLE IF NOT EXISTS supplier_payments (
    supplier_payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id         INTEGER NOT NULL REFERENCES suppliers(supplier_id),
    amount              TEXT NOT NULL CHECK (CAST(amount AS REAL) > 0),
    paid_at             TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    note                TEXT NULL
);

CREATE TABLE IF NOT EXISTS app_settings (
    setting_key   TEXT PRIMARY KEY,
    setting_value TEXT NOT NULL,
    updated_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS audit_logs (
    log_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    action_type TEXT NOT NULL,
    ref_code    TEXT NULL,
    detail_json TEXT NULL,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
);

-- =========================================================================
-- 7 Trigger chặn xóa cứng (tương đương DCL DENY DELETE trên SQL Server)
-- =========================================================================
CREATE TRIGGER IF NOT EXISTS trg_forbid_delete_invoices
BEFORE DELETE ON invoices
BEGIN
    SELECT RAISE(ABORT, 'DELETE_FORBIDDEN: Khong duoc xoa hoa don; chi duoc doi record_status = CANCELLED');
END;

CREATE TRIGGER IF NOT EXISTS trg_forbid_delete_invoice_items
BEFORE DELETE ON invoice_items
BEGIN
    SELECT RAISE(ABORT, 'DELETE_FORBIDDEN: Khong duoc xoa chi tiet hoa don');
END;

CREATE TRIGGER IF NOT EXISTS trg_forbid_delete_stock_movements
BEFORE DELETE ON stock_movements
BEGIN
    SELECT RAISE(ABORT, 'DELETE_FORBIDDEN: Khong duoc xoa lich su nhap xuat kho');
END;

CREATE TRIGGER IF NOT EXISTS trg_forbid_delete_purchase_receipts
BEFORE DELETE ON purchase_receipts
BEGIN
    SELECT RAISE(ABORT, 'DELETE_FORBIDDEN: Khong duoc xoa phieu nhap kho');
END;

CREATE TRIGGER IF NOT EXISTS trg_forbid_delete_purchase_receipt_items
BEFORE DELETE ON purchase_receipt_items
BEGIN
    SELECT RAISE(ABORT, 'DELETE_FORBIDDEN: Khong duoc xoa chi tiet phieu nhap kho');
END;

CREATE TRIGGER IF NOT EXISTS trg_forbid_delete_supplier_payments
BEFORE DELETE ON supplier_payments
BEGIN
    SELECT RAISE(ABORT, 'DELETE_FORBIDDEN: Khong duoc xoa lich su tra no nha cung cap');
END;

CREATE TRIGGER IF NOT EXISTS trg_forbid_delete_audit_logs
BEFORE DELETE ON audit_logs
BEGIN
    SELECT RAISE(ABORT, 'DELETE_FORBIDDEN: Khong duoc xoa nhat ky kiem toan');
END;
