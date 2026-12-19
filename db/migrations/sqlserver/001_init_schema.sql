-- =========================================================================
-- ElectroFlow POS — SQL Server Express LocalDB DDL (10 Bảng 3NF + 7 Indexes)
-- Chuẩn ET3260 Chương III & Chương VI
-- =========================================================================
IF DB_ID('ElectroFlowDB') IS NULL
BEGIN
    CREATE DATABASE ElectroFlowDB;
END
GO
USE ElectroFlowDB;
GO

CREATE TABLE dbo.categories (
    category_id   INT IDENTITY(1,1) PRIMARY KEY,
    name          NVARCHAR(100) NOT NULL UNIQUE,
    description   NVARCHAR(255) NULL
);

CREATE TABLE dbo.products (
    product_id      INT IDENTITY(1,1) PRIMARY KEY,
    sku             VARCHAR(50) NOT NULL UNIQUE,
    category_id     INT NOT NULL FOREIGN KEY REFERENCES dbo.categories(category_id),
    name            NVARCHAR(200) NOT NULL,
    search_text     VARCHAR(255) NOT NULL,
    base_unit       NVARCHAR(30) NOT NULL,
    current_cost    DECIMAL(15,2) NOT NULL CHECK (current_cost >= 0),
    selling_price   DECIMAL(15,2) NOT NULL CHECK (selling_price >= 0),
    stock_qty       DECIMAL(12,2) NOT NULL DEFAULT 0,
    min_stock_alert DECIMAL(12,2) NOT NULL DEFAULT 5 CHECK (min_stock_alert >= 0),
    location_note   NVARCHAR(100) NULL,
    status          VARCHAR(20) NOT NULL DEFAULT 'ACTIVE'
                    CHECK (status IN ('ACTIVE', 'OUT_OF_STOCK', 'DISCONTINUED')),
    updated_at      DATETIME2 NOT NULL DEFAULT SYSDATETIME()
);
CREATE INDEX IX_Products_SearchText  ON dbo.products(search_text);
CREATE INDEX IX_Products_StatusStock ON dbo.products(status, stock_qty);

CREATE TABLE dbo.product_units (
    unit_id         INT IDENTITY(1,1) PRIMARY KEY,
    product_id      INT NOT NULL FOREIGN KEY REFERENCES dbo.products(product_id),
    unit_name       NVARCHAR(30) NOT NULL,
    conversion_rate DECIMAL(12,2) NOT NULL CHECK (conversion_rate > 0),
    unit_price      DECIMAL(15,2) NOT NULL CHECK (unit_price >= 0),
    CONSTRAINT UQ_Product_Unit UNIQUE (product_id, unit_name)
);

CREATE TABLE dbo.customers (
    customer_id   INT IDENTITY(1,1) PRIMARY KEY,
    full_name     NVARCHAR(150) NOT NULL,
    search_name   VARCHAR(150) NOT NULL,
    phone         VARCHAR(20) NULL,
    customer_type VARCHAR(20) NOT NULL DEFAULT 'RETAIL'
                  CHECK (customer_type IN ('RETAIL', 'CONTRACTOR')),
    tax_code      VARCHAR(30) NULL,
    total_debt    DECIMAL(15,2) NOT NULL DEFAULT 0 CHECK (total_debt >= 0),
    note          NVARCHAR(255) NULL
);
CREATE INDEX IX_Customers_Search ON dbo.customers(search_name, phone);

CREATE TABLE dbo.invoices (
    invoice_id        INT IDENTITY(1,1) PRIMARY KEY,
    invoice_code      VARCHAR(40) NOT NULL UNIQUE,
    parent_invoice_id INT NULL FOREIGN KEY REFERENCES dbo.invoices(invoice_id),
    version_no        INT NOT NULL DEFAULT 1 CHECK (version_no >= 1),
    customer_id       INT NULL FOREIGN KEY REFERENCES dbo.customers(customer_id),
    created_at        DATETIME2 NOT NULL DEFAULT SYSDATETIME(),
    subtotal_amount   DECIMAL(15,2) NOT NULL CHECK (subtotal_amount >= 0),
    discount_amount   DECIMAL(15,2) NOT NULL DEFAULT 0 CHECK (discount_amount >= 0),
    vat_rate          DECIMAL(5,2) NOT NULL DEFAULT 0 CHECK (vat_rate BETWEEN 0 AND 100),
    vat_amount        DECIMAL(15,2) NOT NULL DEFAULT 0 CHECK (vat_amount >= 0),
    total_amount      DECIMAL(15,2) NOT NULL CHECK (total_amount >= 0),
    paid_amount       DECIMAL(15,2) NOT NULL DEFAULT 0 CHECK (paid_amount >= 0),
    payment_status    VARCHAR(20) NOT NULL DEFAULT 'PAID'
                      CHECK (payment_status IN ('PAID', 'PARTIAL', 'UNPAID')),
    record_status     VARCHAR(20) NOT NULL DEFAULT 'ACTIVE'
                      CHECK (record_status IN ('ACTIVE', 'REPLACED', 'CANCELLED')),
    note              NVARCHAR(255) NULL
);
CREATE INDEX IX_Invoices_DateStatus ON dbo.invoices(created_at, record_status);
CREATE INDEX IX_Invoices_Customer   ON dbo.invoices(customer_id, payment_status);

CREATE TABLE dbo.invoice_items (
    item_id               INT IDENTITY(1,1) PRIMARY KEY,
    invoice_id            INT NOT NULL FOREIGN KEY REFERENCES dbo.invoices(invoice_id),
    product_id            INT NOT NULL FOREIGN KEY REFERENCES dbo.products(product_id),
    product_name_snapshot NVARCHAR(200) NOT NULL,
    unit_name_snapshot    NVARCHAR(30) NOT NULL,
    conversion_rate       DECIMAL(12,2) NOT NULL DEFAULT 1 CHECK (conversion_rate > 0),
    quantity              DECIMAL(12,2) NOT NULL CHECK (quantity > 0),
    unit_price            DECIMAL(15,2) NOT NULL CHECK (unit_price >= 0),
    cost_price_at_sale    DECIMAL(15,2) NOT NULL CHECK (cost_price_at_sale >= 0),
    line_total            DECIMAL(15,2) NOT NULL CHECK (line_total >= 0)
);
CREATE INDEX IX_InvoiceItems_Invoice ON dbo.invoice_items(invoice_id);

CREATE TABLE dbo.stock_movements (
    movement_id   INT IDENTITY(1,1) PRIMARY KEY,
    product_id    INT NOT NULL FOREIGN KEY REFERENCES dbo.products(product_id),
    movement_type VARCHAR(20) NOT NULL
                  CHECK (movement_type IN ('IMPORT', 'SALE', 'ADJUST', 'INVOICE_EDIT', 'INVOICE_CANCEL')),
    qty_delta     DECIMAL(12,2) NOT NULL,
    unit_cost     DECIMAL(15,2) NULL CHECK (unit_cost IS NULL OR unit_cost >= 0),
    ref_code      VARCHAR(40) NULL,
    created_at    DATETIME2 NOT NULL DEFAULT SYSDATETIME(),
    note          NVARCHAR(255) NULL
);
CREATE INDEX IX_StockMovements_ProductDate ON dbo.stock_movements(product_id, created_at);

CREATE TABLE dbo.debt_payments (
    payment_id  INT IDENTITY(1,1) PRIMARY KEY,
    customer_id INT NOT NULL FOREIGN KEY REFERENCES dbo.customers(customer_id),
    amount      DECIMAL(15,2) NOT NULL CHECK (amount > 0),
    paid_at     DATETIME2 NOT NULL DEFAULT SYSDATETIME(),
    note        NVARCHAR(255) NULL
);

CREATE TABLE dbo.app_settings (
    setting_key   VARCHAR(60) PRIMARY KEY,
    setting_value NVARCHAR(MAX) NOT NULL,
    updated_at    DATETIME2 NOT NULL DEFAULT SYSDATETIME()
);

CREATE TABLE dbo.audit_logs (
    log_id      INT IDENTITY(1,1) PRIMARY KEY,
    action_type VARCHAR(40) NOT NULL,
    ref_code    VARCHAR(50) NULL,
    detail_json NVARCHAR(MAX) NULL,
    created_at  DATETIME2 NOT NULL DEFAULT SYSDATETIME()
);
GO
