-- =========================================================================
-- SQL Server DCL Roles & Financial Immutability
-- Phân quyền tối thiểu & chặn xóa lịch sử tài chính
-- =========================================================================
USE QuanLyBanHangDB;
GO

IF DATABASE_PRINCIPAL_ID('role_pos_runtime') IS NULL
    CREATE ROLE role_pos_runtime;
IF DATABASE_PRINCIPAL_ID('role_backup_operator') IS NULL
    CREATE ROLE role_backup_operator;
GO

GRANT SELECT, INSERT, UPDATE ON OBJECT::dbo.categories             TO role_pos_runtime;
GRANT SELECT, INSERT, UPDATE ON OBJECT::dbo.products               TO role_pos_runtime;
GRANT SELECT, INSERT, UPDATE ON OBJECT::dbo.product_units          TO role_pos_runtime;
GRANT SELECT, INSERT, UPDATE ON OBJECT::dbo.customers              TO role_pos_runtime;
GRANT SELECT, INSERT, UPDATE ON OBJECT::dbo.invoices               TO role_pos_runtime;
GRANT SELECT, INSERT, UPDATE ON OBJECT::dbo.invoice_items          TO role_pos_runtime;
GRANT SELECT, INSERT         ON OBJECT::dbo.stock_movements        TO role_pos_runtime;
GRANT SELECT, INSERT         ON OBJECT::dbo.debt_payments          TO role_pos_runtime;
GRANT SELECT, INSERT, UPDATE ON OBJECT::dbo.suppliers              TO role_pos_runtime;
GRANT SELECT, INSERT, UPDATE ON OBJECT::dbo.purchase_receipts      TO role_pos_runtime;
GRANT SELECT, INSERT         ON OBJECT::dbo.purchase_receipt_items TO role_pos_runtime;
GRANT SELECT, INSERT         ON OBJECT::dbo.supplier_payments      TO role_pos_runtime;
GRANT SELECT, INSERT         ON OBJECT::dbo.audit_logs             TO role_pos_runtime;
GRANT SELECT, INSERT, UPDATE ON OBJECT::dbo.app_settings           TO role_pos_runtime;

-- CẤM TUYỆT ĐỐI xóa cứng (DELETE) trên 7 bảng lịch sử hóa đơn / nhập kho / công nợ / kiểm toán
DENY DELETE ON OBJECT::dbo.invoices               TO role_pos_runtime;
DENY DELETE ON OBJECT::dbo.invoice_items          TO role_pos_runtime;
DENY DELETE ON OBJECT::dbo.stock_movements        TO role_pos_runtime;
DENY DELETE ON OBJECT::dbo.purchase_receipts      TO role_pos_runtime;
DENY DELETE ON OBJECT::dbo.purchase_receipt_items TO role_pos_runtime;
DENY DELETE ON OBJECT::dbo.supplier_payments      TO role_pos_runtime;
DENY DELETE ON OBJECT::dbo.audit_logs             TO role_pos_runtime;

GRANT SELECT ON SCHEMA::dbo TO role_backup_operator;
GO
