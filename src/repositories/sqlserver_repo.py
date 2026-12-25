"""SQL Server Express LocalDB repository implementation (pyodbc, 100% ? queries)."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from types import TracebackType
from typing import Any

from src.core.errors import AppError, ErrorCode
from src.core.models import (
    AuditLogDTO,
    CategoryDTO,
    CustomerDTO,
    DebtPaymentDTO,
    InvoiceItemRecordDTO,
    InvoiceRecordDTO,
    PaymentStatus,
    ProductDTO,
    ProductUnitDTO,
    PurchaseReceiptItemRecordDTO,
    PurchaseReceiptRecordDTO,
    RecordStatus,
    StockMovementDTO,
    SupplierDTO,
    SupplierPaymentDTO,
)
from src.core.pricing import ensure_decimal
from src.core.text_normalizer import normalize_vi_search, tokenize_vi_search
from src.repositories.interfaces import (
    IAppSettingRepository,
    IAuditLogRepository,
    ICategoryRepository,
    ICustomerRepository,
    IDebtPaymentRepository,
    IInvoiceRepository,
    IProductRepository,
    IPurchaseReceiptRepository,
    IStockMovementRepository,
    ISupplierPaymentRepository,
    ISupplierRepository,
    IUnitOfWork,
)

try:
    import pyodbc  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - optional when running SQLite-only machines
    pyodbc = None


def _to_dec(raw: object) -> Decimal:
    """Convert SQL Server DECIMAL/NUMERIC/str value into strict Decimal."""
    if raw is None:
        return Decimal("0")
    if isinstance(raw, Decimal):
        return raw
    return ensure_decimal(str(raw))


def _row_to_dict(cursor: Any, row: Any) -> dict[str, Any]:
    """Map a pyodbc Row or tuple using cursor.description column names."""
    columns = [col[0] for col in cursor.description]
    return dict(zip(columns, row, strict=True))


def _fetchall_dicts(cursor: Any) -> list[dict[str, Any]]:
    rows = cursor.fetchall()
    return [_row_to_dict(cursor, r) for r in rows]


def _fetchone_dict(cursor: Any) -> dict[str, Any] | None:
    row = cursor.fetchone()
    if row is None:
        return None
    return _row_to_dict(cursor, row)


def _fetch_scalar_int(cursor: Any) -> int:
    row = cursor.fetchone()
    if row is None or row[0] is None:
        raise RuntimeError("Expected scalar identity value from SQL Server.")
    return int(row[0])


class SqlServerCategoryRepository(ICategoryRepository):
    """T-SQL implementation of ICategoryRepository."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def list_all(self) -> list[CategoryDTO]:
        cur = self._conn.cursor()
        cur.execute("SELECT category_id, name, description FROM dbo.categories ORDER BY name ASC")
        return [
            CategoryDTO(
                category_id=int(r["category_id"]),
                name=str(r["name"]),
                description=r["description"],
            )
            for r in _fetchall_dicts(cur)
        ]

    def get_by_id(self, category_id: int) -> CategoryDTO | None:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT category_id, name, description FROM dbo.categories WHERE category_id = ?",
            (category_id,),
        )
        row = _fetchone_dict(cur)
        if row is None:
            return None
        return CategoryDTO(
            category_id=int(row["category_id"]),
            name=str(row["name"]),
            description=row["description"],
        )

    def create(self, category: CategoryDTO) -> CategoryDTO:
        cur = self._conn.cursor()
        cur.execute(
            "INSERT INTO dbo.categories (name, description) "
            "OUTPUT INSERTED.category_id VALUES (?, ?)",
            (category.name, category.description),
        )
        new_id = _fetch_scalar_int(cur)
        return category.model_copy(update={"category_id": new_id})


class SqlServerProductRepository(IProductRepository):
    """T-SQL implementation of IProductRepository."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def _fetch_units(self, product_id: int) -> tuple[ProductUnitDTO, ...]:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT unit_id, product_id, unit_name, conversion_rate, unit_price "
            "FROM dbo.product_units WHERE product_id = ? ORDER BY unit_id ASC",
            (product_id,),
        )
        return tuple(
            ProductUnitDTO(
                unit_id=int(r["unit_id"]),
                product_id=int(r["product_id"]),
                unit_name=str(r["unit_name"]),
                conversion_rate=_to_dec(r["conversion_rate"]),
                unit_price=_to_dec(r["unit_price"]),
            )
            for r in _fetchall_dicts(cur)
        )

    def _dict_to_dto(self, r: dict[str, Any], include_units: bool = True) -> ProductDTO:
        pid = int(r["product_id"])
        units = self._fetch_units(pid) if include_units else ()
        return ProductDTO(
            product_id=pid,
            sku=str(r["sku"]),
            category_id=int(r["category_id"]),
            name=str(r["name"]),
            search_text=str(r["search_text"]),
            base_unit=str(r["base_unit"]),
            current_cost=_to_dec(r["current_cost"]),
            selling_price=_to_dec(r["selling_price"]),
            stock_qty=_to_dec(r["stock_qty"]),
            min_stock_alert=_to_dec(r["min_stock_alert"]),
            location_note=r["location_note"],
            status=r["status"],
            updated_at=r["updated_at"],
            units=units,
        )

    def get_by_id(self, product_id: int) -> ProductDTO | None:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT product_id, sku, category_id, name, search_text, base_unit, "
            "current_cost, selling_price, stock_qty, min_stock_alert, location_note, "
            "status, updated_at FROM dbo.products WHERE product_id = ?",
            (product_id,),
        )
        row = _fetchone_dict(cur)
        return self._dict_to_dto(row) if row is not None else None

    def get_by_sku(self, sku: str) -> ProductDTO | None:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT product_id, sku, category_id, name, search_text, base_unit, "
            "current_cost, selling_price, stock_qty, min_stock_alert, location_note, "
            "status, updated_at FROM dbo.products WHERE sku = ?",
            (sku,),
        )
        row = _fetchone_dict(cur)
        return self._dict_to_dto(row) if row is not None else None

    def search(self, query: str, limit: int = 15, active_only: bool = True) -> list[ProductDTO]:
        tokens = tokenize_vi_search(query)
        clauses: list[str] = []
        params: list[object] = [limit]

        if active_only:
            clauses.append("status = ?")
            params.append("ACTIVE")
        for token in tokens:
            clauses.append("search_text LIKE ?")
            params.append(f"%{token}%")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = (
            "SELECT TOP (?) product_id, sku, category_id, name, search_text, base_unit, "
            "current_cost, selling_price, stock_qty, min_stock_alert, location_note, "
            f"status, updated_at FROM dbo.products {where_sql} ORDER BY name ASC"
        )
        cur = self._conn.cursor()
        cur.execute(sql, tuple(params))
        return [self._dict_to_dto(r, include_units=True) for r in _fetchall_dicts(cur)]

    def list_low_stock(self) -> list[ProductDTO]:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT product_id, sku, category_id, name, search_text, base_unit, "
            "current_cost, selling_price, stock_qty, min_stock_alert, location_note, "
            "status, updated_at FROM dbo.products "
            "WHERE status = ? AND stock_qty <= min_stock_alert ORDER BY name ASC",
            ("ACTIVE",),
        )
        return [self._dict_to_dto(r, include_units=False) for r in _fetchall_dicts(cur)]

    def upsert(self, product: ProductDTO) -> ProductDTO:
        search_text = product.search_text or normalize_vi_search(f"{product.sku} {product.name}")
        cur = self._conn.cursor()
        if product.product_id is None:
            cur.execute(
                "INSERT INTO dbo.products (sku, category_id, name, search_text, base_unit, "
                "current_cost, selling_price, stock_qty, min_stock_alert, location_note, "
                "status, updated_at) OUTPUT INSERTED.product_id "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, SYSDATETIME())",
                (
                    product.sku,
                    product.category_id,
                    product.name,
                    search_text,
                    product.base_unit,
                    product.current_cost,
                    product.selling_price,
                    product.stock_qty,
                    product.min_stock_alert,
                    product.location_note,
                    product.status,
                ),
            )
            pid = _fetch_scalar_int(cur)
        else:
            pid = product.product_id
            cur.execute(
                "UPDATE dbo.products SET sku = ?, category_id = ?, name = ?, search_text = ?, "
                "base_unit = ?, current_cost = ?, selling_price = ?, stock_qty = ?, "
                "min_stock_alert = ?, location_note = ?, status = ?, updated_at = SYSDATETIME() "
                "WHERE product_id = ?",
                (
                    product.sku,
                    product.category_id,
                    product.name,
                    search_text,
                    product.base_unit,
                    product.current_cost,
                    product.selling_price,
                    product.stock_qty,
                    product.min_stock_alert,
                    product.location_note,
                    product.status,
                    pid,
                ),
            )
        refetched = self.get_by_id(pid)
        assert refetched is not None
        return refetched

    def upsert_unit(self, product_id: int, unit: ProductUnitDTO) -> ProductUnitDTO:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT unit_id FROM dbo.product_units WHERE product_id = ? AND unit_name = ?",
            (product_id, unit.unit_name),
        )
        existing = _fetchone_dict(cur)
        if existing is None:
            cur.execute(
                "INSERT INTO dbo.product_units "
                "(product_id, unit_name, conversion_rate, unit_price) "
                "OUTPUT INSERTED.unit_id VALUES (?, ?, ?, ?)",
                (product_id, unit.unit_name, unit.conversion_rate, unit.unit_price),
            )
            uid = _fetch_scalar_int(cur)
        else:
            uid = int(existing["unit_id"])
            cur.execute(
                "UPDATE dbo.product_units SET conversion_rate = ?, unit_price = ? "
                "WHERE unit_id = ?",
                (unit.conversion_rate, unit.unit_price, uid),
            )
        return unit.model_copy(update={"unit_id": uid, "product_id": product_id})

    def adjust_stock_and_cost(
        self,
        product_id: int,
        new_stock_qty: Decimal,
        new_current_cost: Decimal | None = None,
    ) -> None:
        cur = self._conn.cursor()
        if new_current_cost is None:
            cur.execute(
                "UPDATE dbo.products SET stock_qty = ?, updated_at = SYSDATETIME() "
                "WHERE product_id = ?",
                (new_stock_qty, product_id),
            )
        else:
            cur.execute(
                "UPDATE dbo.products SET stock_qty = ?, current_cost = ?, "
                "updated_at = SYSDATETIME() WHERE product_id = ?",
                (new_stock_qty, new_current_cost, product_id),
            )


class SqlServerCustomerRepository(ICustomerRepository):
    """T-SQL implementation of ICustomerRepository."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    @staticmethod
    def _dict_to_dto(r: dict[str, Any]) -> CustomerDTO:
        return CustomerDTO(
            customer_id=int(r["customer_id"]),
            full_name=str(r["full_name"]),
            search_name=str(r["search_name"]),
            phone=r["phone"],
            customer_type=r["customer_type"],
            tax_code=r["tax_code"],
            total_debt=_to_dec(r["total_debt"]),
            note=r["note"],
        )

    def get_by_id(self, customer_id: int) -> CustomerDTO | None:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT customer_id, full_name, search_name, phone, customer_type, "
            "tax_code, total_debt, note FROM dbo.customers WHERE customer_id = ?",
            (customer_id,),
        )
        row = _fetchone_dict(cur)
        return self._dict_to_dto(row) if row is not None else None

    def search(self, query: str, limit: int = 20) -> list[CustomerDTO]:
        cur = self._conn.cursor()
        norm = normalize_vi_search(query)
        raw_trim = query.strip()
        if not norm and not raw_trim:
            cur.execute(
                "SELECT TOP (?) customer_id, full_name, search_name, phone, customer_type, "
                "tax_code, total_debt, note FROM dbo.customers ORDER BY full_name ASC",
                (limit,),
            )
        else:
            cur.execute(
                "SELECT TOP (?) customer_id, full_name, search_name, phone, customer_type, "
                "tax_code, total_debt, note FROM dbo.customers "
                "WHERE search_name LIKE ? OR ISNULL(phone, '') LIKE ? ORDER BY full_name ASC",
                (limit, f"%{norm}%", f"%{raw_trim}%"),
            )
        return [self._dict_to_dto(r) for r in _fetchall_dicts(cur)]

    def upsert(self, customer: CustomerDTO) -> CustomerDTO:
        search_name = customer.search_name or normalize_vi_search(customer.full_name)
        cur = self._conn.cursor()
        if customer.customer_id is None:
            cur.execute(
                "INSERT INTO dbo.customers (full_name, search_name, phone, customer_type, "
                "tax_code, total_debt, note) OUTPUT INSERTED.customer_id "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    customer.full_name,
                    search_name,
                    customer.phone,
                    customer.customer_type,
                    customer.tax_code,
                    customer.total_debt,
                    customer.note,
                ),
            )
            cid = _fetch_scalar_int(cur)
        else:
            cid = customer.customer_id
            cur.execute(
                "UPDATE dbo.customers SET full_name = ?, search_name = ?, phone = ?, "
                "customer_type = ?, tax_code = ?, total_debt = ?, note = ? "
                "WHERE customer_id = ?",
                (
                    customer.full_name,
                    search_name,
                    customer.phone,
                    customer.customer_type,
                    customer.tax_code,
                    customer.total_debt,
                    customer.note,
                    cid,
                ),
            )
        refetched = self.get_by_id(cid)
        assert refetched is not None
        return refetched

    def update_debt(self, customer_id: int, new_total_debt: Decimal) -> None:
        cur = self._conn.cursor()
        cur.execute(
            "UPDATE dbo.customers SET total_debt = ? WHERE customer_id = ?",
            (new_total_debt, customer_id),
        )


class SqlServerInvoiceRepository(IInvoiceRepository):
    """T-SQL implementation of IInvoiceRepository."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def _fetch_items(self, invoice_id: int) -> tuple[InvoiceItemRecordDTO, ...]:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT item_id, invoice_id, product_id, product_name_snapshot, "
            "unit_name_snapshot, conversion_rate, quantity, unit_price, "
            "cost_price_at_sale, line_total FROM dbo.invoice_items "
            "WHERE invoice_id = ? ORDER BY item_id ASC",
            (invoice_id,),
        )
        return tuple(
            InvoiceItemRecordDTO(
                item_id=int(r["item_id"]),
                invoice_id=int(r["invoice_id"]),
                product_id=int(r["product_id"]),
                product_name_snapshot=str(r["product_name_snapshot"]),
                unit_name_snapshot=str(r["unit_name_snapshot"]),
                conversion_rate=_to_dec(r["conversion_rate"]),
                quantity=_to_dec(r["quantity"]),
                unit_price=_to_dec(r["unit_price"]),
                cost_price_at_sale=_to_dec(r["cost_price_at_sale"]),
                line_total=_to_dec(r["line_total"]),
            )
            for r in _fetchall_dicts(cur)
        )

    @staticmethod
    def _dict_to_dto(
        r: dict[str, Any],
        items: tuple[InvoiceItemRecordDTO, ...] = (),
    ) -> InvoiceRecordDTO:
        return InvoiceRecordDTO(
            invoice_id=int(r["invoice_id"]),
            invoice_code=str(r["invoice_code"]),
            parent_invoice_id=r["parent_invoice_id"],
            version_no=int(r["version_no"]),
            customer_id=r["customer_id"],
            created_at=r["created_at"],
            subtotal_amount=_to_dec(r["subtotal_amount"]),
            discount_amount=_to_dec(r["discount_amount"]),
            vat_rate=_to_dec(r["vat_rate"]),
            vat_amount=_to_dec(r["vat_amount"]),
            total_amount=_to_dec(r["total_amount"]),
            paid_amount=_to_dec(r["paid_amount"]),
            payment_status=r["payment_status"],
            record_status=r["record_status"],
            note=r["note"],
            items=items,
        )

    def get_by_id(self, invoice_id: int) -> InvoiceRecordDTO | None:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT invoice_id, invoice_code, parent_invoice_id, version_no, customer_id, "
            "created_at, subtotal_amount, discount_amount, vat_rate, vat_amount, "
            "total_amount, paid_amount, payment_status, record_status, note "
            "FROM dbo.invoices WHERE invoice_id = ?",
            (invoice_id,),
        )
        row = _fetchone_dict(cur)
        if row is None:
            return None
        return self._dict_to_dto(row, items=self._fetch_items(invoice_id))

    def get_by_code(self, invoice_code: str) -> InvoiceRecordDTO | None:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT invoice_id, invoice_code, parent_invoice_id, version_no, customer_id, "
            "created_at, subtotal_amount, discount_amount, vat_rate, vat_amount, "
            "total_amount, paid_amount, payment_status, record_status, note "
            "FROM dbo.invoices WHERE invoice_code = ?",
            (invoice_code,),
        )
        row = _fetchone_dict(cur)
        if row is None:
            return None
        return self._dict_to_dto(row, items=self._fetch_items(int(row["invoice_id"])))

    def count_for_date_prefix(self, date_yyyymmdd: str) -> int:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT COUNT(*) FROM dbo.invoices "
            "WHERE invoice_code LIKE ? AND parent_invoice_id IS NULL",
            (f"HD-{date_yyyymmdd}-%",),
        )
        row = cur.fetchone()
        return int(row[0]) if row is not None else 0

    def create_with_items(
        self,
        invoice: InvoiceRecordDTO,
        items: list[InvoiceItemRecordDTO],
    ) -> InvoiceRecordDTO:
        cur = self._conn.cursor()
        created_at = invoice.created_at or datetime.now()
        cur.execute(
            "INSERT INTO dbo.invoices (invoice_code, parent_invoice_id, version_no, customer_id, "
            "created_at, subtotal_amount, discount_amount, vat_rate, vat_amount, total_amount, "
            "paid_amount, payment_status, record_status, note) OUTPUT INSERTED.invoice_id "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                invoice.invoice_code,
                invoice.parent_invoice_id,
                invoice.version_no,
                invoice.customer_id,
                created_at,
                invoice.subtotal_amount,
                invoice.discount_amount,
                invoice.vat_rate,
                invoice.vat_amount,
                invoice.total_amount,
                invoice.paid_amount,
                invoice.payment_status,
                invoice.record_status,
                invoice.note,
            ),
        )
        invoice_id = _fetch_scalar_int(cur)

        for item in items:
            cur.execute(
                "INSERT INTO dbo.invoice_items (invoice_id, product_id, product_name_snapshot, "
                "unit_name_snapshot, conversion_rate, quantity, unit_price, cost_price_at_sale, "
                "line_total) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    invoice_id,
                    item.product_id,
                    item.product_name_snapshot,
                    item.unit_name_snapshot,
                    item.conversion_rate,
                    item.quantity,
                    item.unit_price,
                    item.cost_price_at_sale,
                    item.line_total,
                ),
            )

        persisted = self.get_by_id(invoice_id)
        assert persisted is not None
        return persisted

    def update_header_status(
        self,
        invoice_id: int,
        record_status: RecordStatus,
        payment_status: PaymentStatus | None = None,
        paid_amount: Decimal | None = None,
    ) -> None:
        cur = self._conn.cursor()
        if payment_status is not None and paid_amount is not None:
            cur.execute(
                "UPDATE dbo.invoices SET record_status = ?, payment_status = ?, paid_amount = ? "
                "WHERE invoice_id = ?",
                (record_status, payment_status, paid_amount, invoice_id),
            )
        elif payment_status is not None:
            cur.execute(
                "UPDATE dbo.invoices SET record_status = ?, payment_status = ? "
                "WHERE invoice_id = ?",
                (record_status, payment_status, invoice_id),
            )
        else:
            cur.execute(
                "UPDATE dbo.invoices SET record_status = ? WHERE invoice_id = ?",
                (record_status, invoice_id),
            )

    def overwrite_with_items(
        self,
        invoice: InvoiceRecordDTO,
        items: list[InvoiceItemRecordDTO],
    ) -> InvoiceRecordDTO:
        if invoice.invoice_id is None:
            raise AppError(
                ErrorCode.ERR_INVALID_INPUT,
                "Thiếu invoice_id để lưu đè hóa đơn.",
            )
        cur = self._conn.cursor()
        cur.execute(
            "SELECT item_id FROM dbo.invoice_items WHERE invoice_id = ? ORDER BY item_id ASC",
            (invoice.invoice_id,),
        )
        existing_ids = [int(r["item_id"]) for r in _fetchall_dicts(cur)]
        if len(items) < len(existing_ids):
            raise AppError(
                ErrorCode.ERR_INVALID_INPUT,
                "Chế độ Lưu đè không cho phép xóa bớt dòng hàng do ràng buộc chống xóa dữ liệu "
                "(DCL/Trigger). Vui lòng chọn Tạo bản mới (-R1).",
            )

        cur.execute(
            "UPDATE dbo.invoices SET customer_id = ?, subtotal_amount = ?, discount_amount = ?, "
            "vat_rate = ?, vat_amount = ?, total_amount = ?, paid_amount = ?, "
            "payment_status = ?, note = ? WHERE invoice_id = ?",
            (
                invoice.customer_id,
                invoice.subtotal_amount,
                invoice.discount_amount,
                invoice.vat_rate,
                invoice.vat_amount,
                invoice.total_amount,
                invoice.paid_amount,
                invoice.payment_status,
                invoice.note,
                invoice.invoice_id,
            ),
        )

        for item_id, item in zip(existing_ids, items, strict=False):
            cur.execute(
                "UPDATE dbo.invoice_items SET product_id = ?, product_name_snapshot = ?, "
                "unit_name_snapshot = ?, conversion_rate = ?, quantity = ?, unit_price = ?, "
                "cost_price_at_sale = ?, line_total = ? WHERE item_id = ?",
                (
                    item.product_id,
                    item.product_name_snapshot,
                    item.unit_name_snapshot,
                    item.conversion_rate,
                    item.quantity,
                    item.unit_price,
                    item.cost_price_at_sale,
                    item.line_total,
                    item_id,
                ),
            )

        for item in items[len(existing_ids) :]:
            cur.execute(
                "INSERT INTO dbo.invoice_items (invoice_id, product_id, product_name_snapshot, "
                "unit_name_snapshot, conversion_rate, quantity, unit_price, cost_price_at_sale, "
                "line_total) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    invoice.invoice_id,
                    item.product_id,
                    item.product_name_snapshot,
                    item.unit_name_snapshot,
                    item.conversion_rate,
                    item.quantity,
                    item.unit_price,
                    item.cost_price_at_sale,
                    item.line_total,
                ),
            )

        persisted = self.get_by_id(invoice.invoice_id)
        assert persisted is not None
        return persisted

    def list_by_criteria(
        self,
        *,
        code_or_customer: str = "",
        product_query: str = "",
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        record_status: RecordStatus | None = None,
        limit: int = 100,
    ) -> list[InvoiceRecordDTO]:
        clauses: list[str] = []
        params: list[object] = [limit]

        q = code_or_customer.strip()
        if q:
            norm_q = normalize_vi_search(q)
            clauses.append(
                "(i.invoice_code LIKE ? OR ISNULL(c.search_name, '') LIKE ? "
                "OR ISNULL(c.phone, '') LIKE ?)"
            )
            params.extend((f"%{q}%", f"%{norm_q}%", f"%{q}%"))
        pq = product_query.strip()
        if pq:
            norm_pq = normalize_vi_search(pq)
            clauses.append(
                "EXISTS (SELECT 1 FROM dbo.invoice_items ii "
                "INNER JOIN dbo.products p ON p.product_id = ii.product_id "
                "WHERE ii.invoice_id = i.invoice_id "
                "AND (p.search_text LIKE ? OR LOWER(ii.product_name_snapshot) LIKE ?))"
            )
            params.extend((f"%{norm_pq}%", f"%{pq.lower()}%"))
        if date_from is not None:
            clauses.append("i.created_at >= ?")
            params.append(date_from)
        if date_to is not None:
            clauses.append("i.created_at < ?")
            params.append(date_to)
        if record_status is not None:
            clauses.append("i.record_status = ?")
            params.append(record_status)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = (
            "SELECT TOP (?) i.invoice_id, i.invoice_code, i.parent_invoice_id, i.version_no, "
            "i.customer_id, i.created_at, i.subtotal_amount, i.discount_amount, i.vat_rate, "
            "i.vat_amount, i.total_amount, i.paid_amount, i.payment_status, i.record_status, "
            "i.note FROM dbo.invoices i "
            "LEFT JOIN dbo.customers c ON c.customer_id = i.customer_id "
            f"{where_sql} ORDER BY i.created_at DESC, i.invoice_id DESC"
        )
        cur = self._conn.cursor()
        cur.execute(sql, tuple(params))
        return [self._dict_to_dto(r) for r in _fetchall_dicts(cur)]

    def list_active_with_items(
        self,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> list[InvoiceRecordDTO]:
        clauses = ["record_status = ?"]
        params: list[object] = ["ACTIVE"]
        if date_from is not None:
            clauses.append("created_at >= ?")
            params.append(date_from)
        if date_to is not None:
            clauses.append("created_at < ?")
            params.append(date_to)
        sql = (
            "SELECT invoice_id, invoice_code, parent_invoice_id, version_no, customer_id, "
            "created_at, subtotal_amount, discount_amount, vat_rate, vat_amount, "
            "total_amount, paid_amount, payment_status, record_status, note "
            f"FROM dbo.invoices WHERE {' AND '.join(clauses)} "
            "ORDER BY created_at ASC, invoice_id ASC"
        )
        cur = self._conn.cursor()
        cur.execute(sql, tuple(params))
        return [
            self._dict_to_dto(r, items=self._fetch_items(int(r["invoice_id"])))
            for r in _fetchall_dicts(cur)
        ]

    def list_by_customer(
        self,
        customer_id: int,
        *,
        record_status: RecordStatus | None = "ACTIVE",
    ) -> list[InvoiceRecordDTO]:
        clauses = ["customer_id = ?"]
        params: list[object] = [customer_id]
        if record_status is not None:
            clauses.append("record_status = ?")
            params.append(record_status)
        sql = (
            "SELECT invoice_id, invoice_code, parent_invoice_id, version_no, customer_id, "
            "created_at, subtotal_amount, discount_amount, vat_rate, vat_amount, "
            "total_amount, paid_amount, payment_status, record_status, note "
            f"FROM dbo.invoices WHERE {' AND '.join(clauses)} "
            "ORDER BY created_at ASC, invoice_id ASC"
        )
        cur = self._conn.cursor()
        cur.execute(sql, tuple(params))
        return [self._dict_to_dto(r) for r in _fetchall_dicts(cur)]

    def list_unpaid_by_customer_fifo(self, customer_id: int) -> list[InvoiceRecordDTO]:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT invoice_id, invoice_code, parent_invoice_id, version_no, customer_id, "
            "created_at, subtotal_amount, discount_amount, vat_rate, vat_amount, "
            "total_amount, paid_amount, payment_status, record_status, note "
            "FROM dbo.invoices WHERE customer_id = ? AND record_status = ? "
            "AND payment_status IN (?, ?) ORDER BY created_at ASC, invoice_id ASC",
            (customer_id, "ACTIVE", "UNPAID", "PARTIAL"),
        )
        return [self._dict_to_dto(r) for r in _fetchall_dicts(cur)]


class SqlServerStockMovementRepository(IStockMovementRepository):
    """T-SQL implementation of IStockMovementRepository."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def add(self, movement: StockMovementDTO) -> StockMovementDTO:
        cur = self._conn.cursor()
        created_at = movement.created_at or datetime.now()
        cur.execute(
            "INSERT INTO dbo.stock_movements (product_id, movement_type, qty_delta, unit_cost, "
            "ref_code, created_at, note) OUTPUT INSERTED.movement_id "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                movement.product_id,
                movement.movement_type,
                movement.qty_delta,
                movement.unit_cost,
                movement.ref_code,
                created_at,
                movement.note,
            ),
        )
        mid = _fetch_scalar_int(cur)
        return movement.model_copy(update={"movement_id": mid, "created_at": created_at})

    def list_by_product(self, product_id: int, limit: int = 100) -> list[StockMovementDTO]:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT TOP (?) movement_id, product_id, movement_type, qty_delta, unit_cost, "
            "ref_code, created_at, note FROM dbo.stock_movements "
            "WHERE product_id = ? ORDER BY created_at DESC, movement_id DESC",
            (limit, product_id),
        )
        return [
            StockMovementDTO(
                movement_id=int(r["movement_id"]),
                product_id=int(r["product_id"]),
                movement_type=r["movement_type"],
                qty_delta=_to_dec(r["qty_delta"]),
                unit_cost=_to_dec(r["unit_cost"]) if r["unit_cost"] is not None else None,
                ref_code=r["ref_code"],
                created_at=r["created_at"],
                note=r["note"],
            )
            for r in _fetchall_dicts(cur)
        ]


class SqlServerDebtPaymentRepository(IDebtPaymentRepository):
    """T-SQL implementation of IDebtPaymentRepository."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def add(self, payment: DebtPaymentDTO) -> DebtPaymentDTO:
        cur = self._conn.cursor()
        paid_at = payment.paid_at or datetime.now()
        cur.execute(
            "INSERT INTO dbo.debt_payments (customer_id, amount, paid_at, note) "
            "OUTPUT INSERTED.payment_id VALUES (?, ?, ?, ?)",
            (payment.customer_id, payment.amount, paid_at, payment.note),
        )
        pid = _fetch_scalar_int(cur)
        return payment.model_copy(update={"payment_id": pid, "paid_at": paid_at})

    def list_by_customer(self, customer_id: int, limit: int = 100) -> list[DebtPaymentDTO]:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT TOP (?) payment_id, customer_id, amount, paid_at, note "
            "FROM dbo.debt_payments WHERE customer_id = ? "
            "ORDER BY paid_at DESC, payment_id DESC",
            (limit, customer_id),
        )
        return [
            DebtPaymentDTO(
                payment_id=int(r["payment_id"]),
                customer_id=int(r["customer_id"]),
                amount=_to_dec(r["amount"]),
                paid_at=r["paid_at"],
                note=r["note"],
            )
            for r in _fetchall_dicts(cur)
        ]


class SqlServerAppSettingRepository(IAppSettingRepository):
    """T-SQL implementation of IAppSettingRepository."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def get(self, key: str) -> str | None:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT setting_value FROM dbo.app_settings WHERE setting_key = ?",
            (key,),
        )
        row = cur.fetchone()
        return str(row[0]) if row is not None else None

    def set(self, key: str, value: str) -> None:
        cur = self._conn.cursor()
        cur.execute(
            "UPDATE dbo.app_settings SET setting_value = ?, updated_at = SYSDATETIME() "
            "WHERE setting_key = ?",
            (value, key),
        )
        if cur.rowcount == 0:
            cur.execute(
                "INSERT INTO dbo.app_settings (setting_key, setting_value, updated_at) "
                "VALUES (?, ?, SYSDATETIME())",
                (key, value),
            )

    def get_all(self) -> dict[str, str]:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT setting_key, setting_value FROM dbo.app_settings ORDER BY setting_key ASC"
        )
        return {str(r["setting_key"]): str(r["setting_value"]) for r in _fetchall_dicts(cur)}


class SqlServerSupplierRepository(ISupplierRepository):
    """T-SQL implementation of ISupplierRepository."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    @staticmethod
    def _row_to_dto(r: dict[str, Any]) -> SupplierDTO:
        return SupplierDTO(
            supplier_id=int(r["supplier_id"]),
            name=str(r["name"]),
            search_name=str(r["search_name"]),
            phone=r["phone"],
            address=r["address"],
            tax_code=r["tax_code"],
            total_payable=_to_dec(r["total_payable"]),
            note=r["note"],
        )

    def get_by_id(self, supplier_id: int) -> SupplierDTO | None:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT supplier_id, name, search_name, phone, address, tax_code, "
            "total_payable, note FROM dbo.suppliers WHERE supplier_id = ?",
            (supplier_id,),
        )
        row = _fetchone_dict(cur)
        return self._row_to_dto(row) if row is not None else None

    def search(self, query: str = "", limit: int = 100) -> list[SupplierDTO]:
        tokens = tokenize_vi_search(query)
        clauses: list[str] = []
        params: list[object] = []
        for tok in tokens:
            clauses.append("(search_name LIKE ? OR ISNULL(phone, '') LIKE ?)")
            like_val = f"%{tok}%"
            params.extend([like_val, like_val])
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        cur = self._conn.cursor()
        cur.execute(
            f"SELECT TOP (?) supplier_id, name, search_name, phone, address, tax_code, "
            f"total_payable, note FROM dbo.suppliers {where_sql} ORDER BY name ASC",
            (limit, *params),
        )
        return [self._row_to_dto(r) for r in _fetchall_dicts(cur)]

    def upsert(self, supplier: SupplierDTO) -> SupplierDTO:
        cur = self._conn.cursor()
        search_name = normalize_vi_search(supplier.name)[:150]
        if supplier.supplier_id is None:
            cur.execute(
                "INSERT INTO dbo.suppliers "
                "(name, search_name, phone, address, tax_code, total_payable, note) "
                "OUTPUT INSERTED.supplier_id VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    supplier.name,
                    search_name,
                    supplier.phone,
                    supplier.address,
                    supplier.tax_code,
                    supplier.total_payable,
                    supplier.note,
                ),
            )
            sid = _fetch_scalar_int(cur)
            return supplier.model_copy(update={"supplier_id": sid, "search_name": search_name})
        cur.execute(
            "UPDATE dbo.suppliers SET name = ?, search_name = ?, phone = ?, address = ?, "
            "tax_code = ?, note = ? WHERE supplier_id = ?",
            (
                supplier.name,
                search_name,
                supplier.phone,
                supplier.address,
                supplier.tax_code,
                supplier.note,
                supplier.supplier_id,
            ),
        )
        return supplier.model_copy(update={"search_name": search_name})

    def update_payable(self, supplier_id: int, new_total_payable: Decimal) -> None:
        if new_total_payable < Decimal("0"):
            raise AppError(ErrorCode.ERR_INVALID_INPUT, "Công nợ phải trả NCC không được âm.")
        cur = self._conn.cursor()
        cur.execute(
            "UPDATE dbo.suppliers SET total_payable = ? WHERE supplier_id = ?",
            (new_total_payable, supplier_id),
        )


class SqlServerPurchaseReceiptRepository(IPurchaseReceiptRepository):
    """T-SQL implementation of IPurchaseReceiptRepository."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def _load_items(self, receipt_id: int) -> tuple[PurchaseReceiptItemRecordDTO, ...]:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT receipt_item_id, receipt_id, product_id, product_name_snapshot, "
            "unit_name_snapshot, conversion_rate, quantity, import_unit_cost, line_total "
            "FROM dbo.purchase_receipt_items WHERE receipt_id = ? ORDER BY receipt_item_id ASC",
            (receipt_id,),
        )
        return tuple(
            PurchaseReceiptItemRecordDTO(
                receipt_item_id=int(r["receipt_item_id"]),
                receipt_id=int(r["receipt_id"]),
                product_id=int(r["product_id"]),
                product_name_snapshot=str(r["product_name_snapshot"]),
                unit_name_snapshot=str(r["unit_name_snapshot"]),
                conversion_rate=_to_dec(r["conversion_rate"]),
                quantity=_to_dec(r["quantity"]),
                import_unit_cost=_to_dec(r["import_unit_cost"]),
                line_total=_to_dec(r["line_total"]),
            )
            for r in _fetchall_dicts(cur)
        )

    def _row_to_dto(
        self, r: dict[str, Any], *, with_items: bool = False
    ) -> PurchaseReceiptRecordDTO:
        rid = int(r["receipt_id"])
        return PurchaseReceiptRecordDTO(
            receipt_id=rid,
            receipt_code=str(r["receipt_code"]),
            supplier_id=int(r["supplier_id"]),
            created_at=r["created_at"],
            total_amount=_to_dec(r["total_amount"]),
            paid_amount=_to_dec(r["paid_amount"]),
            payment_status=r["payment_status"],
            record_status=r["record_status"],
            note=r["note"],
            items=self._load_items(rid) if with_items else (),
        )

    def get_by_id(self, receipt_id: int) -> PurchaseReceiptRecordDTO | None:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT receipt_id, receipt_code, supplier_id, created_at, total_amount, "
            "paid_amount, payment_status, record_status, note "
            "FROM dbo.purchase_receipts WHERE receipt_id = ?",
            (receipt_id,),
        )
        row = _fetchone_dict(cur)
        return self._row_to_dto(row, with_items=True) if row is not None else None

    def count_for_date_prefix(self, date_yyyymmdd: str) -> int:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT COUNT(*) FROM dbo.purchase_receipts WHERE receipt_code LIKE ?",
            (f"PN-{date_yyyymmdd}-%",),
        )
        return _fetch_scalar_int(cur)

    def create_with_items(
        self,
        receipt: PurchaseReceiptRecordDTO,
        items: list[PurchaseReceiptItemRecordDTO],
    ) -> PurchaseReceiptRecordDTO:
        cur = self._conn.cursor()
        created_at = receipt.created_at or datetime.now()
        cur.execute(
            "INSERT INTO dbo.purchase_receipts "
            "(receipt_code, supplier_id, created_at, total_amount, paid_amount, "
            "payment_status, record_status, note) "
            "OUTPUT INSERTED.receipt_id VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                receipt.receipt_code,
                receipt.supplier_id,
                created_at,
                receipt.total_amount,
                receipt.paid_amount,
                receipt.payment_status,
                receipt.record_status,
                receipt.note,
            ),
        )
        rid = _fetch_scalar_int(cur)
        saved_items: list[PurchaseReceiptItemRecordDTO] = []
        for it in items:
            cur.execute(
                "INSERT INTO dbo.purchase_receipt_items "
                "(receipt_id, product_id, product_name_snapshot, unit_name_snapshot, "
                "conversion_rate, quantity, import_unit_cost, line_total) "
                "OUTPUT INSERTED.receipt_item_id VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    rid,
                    it.product_id,
                    it.product_name_snapshot,
                    it.unit_name_snapshot,
                    it.conversion_rate,
                    it.quantity,
                    it.import_unit_cost,
                    it.line_total,
                ),
            )
            iid = _fetch_scalar_int(cur)
            saved_items.append(it.model_copy(update={"receipt_item_id": iid, "receipt_id": rid}))
        return receipt.model_copy(
            update={"receipt_id": rid, "created_at": created_at, "items": tuple(saved_items)}
        )

    def update_payment(
        self,
        receipt_id: int,
        paid_amount: Decimal,
        payment_status: PaymentStatus,
    ) -> None:
        cur = self._conn.cursor()
        cur.execute(
            "UPDATE dbo.purchase_receipts SET paid_amount = ?, payment_status = ? "
            "WHERE receipt_id = ?",
            (paid_amount, payment_status, receipt_id),
        )

    def update_record_status(
        self,
        receipt_id: int,
        record_status: str,
    ) -> None:
        cur = self._conn.cursor()
        cur.execute(
            "UPDATE dbo.purchase_receipts SET record_status = ? WHERE receipt_id = ?",
            (record_status, receipt_id),
        )

    def list_recent(
        self,
        supplier_id: int | None = None,
        limit: int = 100,
    ) -> list[PurchaseReceiptRecordDTO]:
        cur = self._conn.cursor()
        if supplier_id is not None:
            cur.execute(
                "SELECT TOP (?) receipt_id, receipt_code, supplier_id, created_at, total_amount, "
                "paid_amount, payment_status, record_status, note "
                "FROM dbo.purchase_receipts WHERE supplier_id = ? "
                "ORDER BY created_at DESC, receipt_id DESC",
                (limit, supplier_id),
            )
        else:
            cur.execute(
                "SELECT TOP (?) receipt_id, receipt_code, supplier_id, created_at, total_amount, "
                "paid_amount, payment_status, record_status, note "
                "FROM dbo.purchase_receipts ORDER BY created_at DESC, receipt_id DESC",
                (limit,),
            )
        return [self._row_to_dto(r, with_items=True) for r in _fetchall_dicts(cur)]

    def list_unpaid_by_supplier_fifo(
        self,
        supplier_id: int,
    ) -> list[PurchaseReceiptRecordDTO]:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT receipt_id, receipt_code, supplier_id, created_at, total_amount, "
            "paid_amount, payment_status, record_status, note "
            "FROM dbo.purchase_receipts "
            "WHERE supplier_id = ? AND record_status = 'ACTIVE' "
            "AND payment_status IN ('UNPAID', 'PARTIAL') "
            "ORDER BY created_at ASC, receipt_id ASC",
            (supplier_id,),
        )
        return [self._row_to_dto(r, with_items=False) for r in _fetchall_dicts(cur)]


class SqlServerSupplierPaymentRepository(ISupplierPaymentRepository):
    """T-SQL implementation of ISupplierPaymentRepository."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def add(self, payment: SupplierPaymentDTO) -> SupplierPaymentDTO:
        cur = self._conn.cursor()
        paid_at = payment.paid_at or datetime.now()
        cur.execute(
            "INSERT INTO dbo.supplier_payments (supplier_id, amount, paid_at, note) "
            "OUTPUT INSERTED.supplier_payment_id VALUES (?, ?, ?, ?)",
            (payment.supplier_id, payment.amount, paid_at, payment.note),
        )
        pid = _fetch_scalar_int(cur)
        return payment.model_copy(update={"supplier_payment_id": pid, "paid_at": paid_at})

    def list_by_supplier(
        self,
        supplier_id: int,
        limit: int = 100,
    ) -> list[SupplierPaymentDTO]:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT TOP (?) supplier_payment_id, supplier_id, amount, paid_at, note "
            "FROM dbo.supplier_payments WHERE supplier_id = ? "
            "ORDER BY paid_at DESC, supplier_payment_id DESC",
            (limit, supplier_id),
        )
        return [
            SupplierPaymentDTO(
                supplier_payment_id=int(r["supplier_payment_id"]),
                supplier_id=int(r["supplier_id"]),
                amount=_to_dec(r["amount"]),
                paid_at=r["paid_at"],
                note=r["note"],
            )
            for r in _fetchall_dicts(cur)
        ]


class SqlServerAuditLogRepository(IAuditLogRepository):
    """T-SQL implementation of IAuditLogRepository."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def add(self, log: AuditLogDTO) -> AuditLogDTO:
        cur = self._conn.cursor()
        created_at = log.created_at or datetime.now()
        cur.execute(
            "INSERT INTO dbo.audit_logs (action_type, ref_code, detail_json, created_at) "
            "OUTPUT INSERTED.log_id VALUES (?, ?, ?, ?)",
            (log.action_type, log.ref_code, log.detail_json, created_at),
        )
        lid = _fetch_scalar_int(cur)
        return log.model_copy(update={"log_id": lid, "created_at": created_at})

    def list_recent(self, limit: int = 100) -> list[AuditLogDTO]:
        cur = self._conn.cursor()
        cur.execute(
            "SELECT TOP (?) log_id, action_type, ref_code, detail_json, created_at "
            "FROM dbo.audit_logs ORDER BY created_at DESC, log_id DESC",
            (limit,),
        )
        return [
            AuditLogDTO(
                log_id=int(r["log_id"]),
                action_type=str(r["action_type"]),
                ref_code=r["ref_code"],
                detail_json=r["detail_json"],
                created_at=r["created_at"],
            )
            for r in _fetchall_dicts(cur)
        ]


class SqlServerUnitOfWork(IUnitOfWork):
    """SQL Server LocalDB Unit of Work with explicit ACID transaction control."""

    def __init__(
        self,
        conn_str: str = "",
        connection_factory: Callable[[], Any] | None = None,
    ) -> None:
        if not conn_str and connection_factory is None:
            raise ValueError("Either conn_str or connection_factory must be provided.")
        self._conn_str = conn_str
        self._connection_factory = connection_factory
        self._conn: Any = None

    @property
    def connection(self) -> Any:
        """Return active ODBC connection inside the UoW context."""
        if self._conn is None:
            raise RuntimeError("SqlServerUnitOfWork must be used inside a 'with' context.")
        return self._conn

    def _open_connection(self) -> Any:
        if self._connection_factory is not None:
            return self._connection_factory()
        if pyodbc is None:
            raise RuntimeError("pyodbc is required when DB_PROVIDER=sqlserver.")
        return pyodbc.connect(self._conn_str, autocommit=False)

    def __enter__(self) -> SqlServerUnitOfWork:
        self._conn = self._open_connection()
        if self._connection_factory is None:
            try:
                # Serialize read-modify-write UoW transactions across sessions
                # (equivalent to SQLite BEGIN IMMEDIATE; auto-released on commit/rollback).
                cur = self._conn.cursor()
                cur.execute(
                    "DECLARE @res INT; "
                    "EXEC @res = sp_getapplock "
                    "@Resource = ?, @LockMode = 'Exclusive', "
                    "@LockOwner = 'Transaction', @LockTimeout = 10000; "
                    "IF @res < 0 THROW 50001, 'Could not acquire SQL Server write lock.', 1;",
                    ("QuanLyBanHang_WriteLock",),
                )
            except Exception:
                self._conn.rollback()
                self._conn.close()
                self._conn = None
                raise
        self.categories = SqlServerCategoryRepository(self._conn)
        self.products = SqlServerProductRepository(self._conn)
        self.customers = SqlServerCustomerRepository(self._conn)
        self.invoices = SqlServerInvoiceRepository(self._conn)
        self.stock_movements = SqlServerStockMovementRepository(self._conn)
        self.debt_payments = SqlServerDebtPaymentRepository(self._conn)
        self.suppliers = SqlServerSupplierRepository(self._conn)
        self.purchase_receipts = SqlServerPurchaseReceiptRepository(self._conn)
        self.supplier_payments = SqlServerSupplierPaymentRepository(self._conn)
        self.app_settings = SqlServerAppSettingRepository(self._conn)
        self.audit_logs = SqlServerAuditLogRepository(self._conn)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if self._conn is None:
            return
        try:
            if exc_type is None:
                self._conn.commit()
            else:
                self._conn.rollback()
        finally:
            self._conn.close()
            self._conn = None

    def commit(self) -> None:
        if self._conn is not None:
            self._conn.commit()

    def rollback(self) -> None:
        if self._conn is not None:
            self._conn.rollback()


def _split_tsql_batches(sql_text: str) -> list[str]:
    parts = re.split(r"^\s*GO\s*$", sql_text, flags=re.MULTILINE | re.IGNORECASE)
    return [p.strip() for p in parts if p.strip()]


def _extract_db_name(conn_str: str) -> str:
    m = re.search(r"Database\s*=\s*([^;]+)", conn_str, flags=re.IGNORECASE)
    return m.group(1).strip() if m else "QuanLyBanHangDB"


def init_sqlserver_db(
    conn_str: str,
    *,
    apply_seed: bool = True,
    ddl_path: str | Path = "db/migrations/sqlserver/001_init_schema.sql",
    dcl_path: str | Path = "db/migrations/sqlserver/002_dcl_roles.sql",
) -> None:
    """Ensure SQL Server database, 14-table 3NF schema, DCL roles, and initial seed data exist."""
    if pyodbc is None:
        raise RuntimeError("pyodbc is required when DB_PROVIDER=sqlserver.")

    db_name = _extract_db_name(conn_str)
    master_conn_str = re.sub(
        r"Database\s*=\s*[^;]+",
        "Database=master",
        conn_str,
        flags=re.IGNORECASE,
    )
    if "database=" not in master_conn_str.lower():
        master_conn_str = master_conn_str.rstrip(";") + ";Database=master;"

    master = pyodbc.connect(master_conn_str, autocommit=True, timeout=10)
    try:
        cur = master.cursor()
        for script_path in (Path(ddl_path), Path(dcl_path)):
            if not script_path.exists():
                continue
            sql_text = script_path.read_text(encoding="utf-8").replace("QuanLyBanHangDB", db_name)
            for batch in _split_tsql_batches(sql_text):
                cur.execute(batch)
                while cur.nextset():
                    pass
    finally:
        master.close()

    if not apply_seed:
        return

    with SqlServerUnitOfWork(conn_str=conn_str) as uow:
        existing_cats = {c.name: c for c in uow.categories.list_all()}
        seed_categories = [
            ("Dây cáp điện", "Dây điện dân dụng, cáp đồng bọc PVC Cadisun, Trần Phú"),
            ("Ống nước & Phụ kiện PVC", "Ống nhựa PVC Bình Minh, Tiền Phong, co, tê, nối giảm"),
            ("Thiết bị đóng cắt & Ổ cắm", "Aptomat MCB, công tắc, ổ cắm Sino, Panasonic"),
            ("Thiết bị chiếu sáng", "Bóng đèn LED bulb, tuýp LED, đèn pha Rạng Đông"),
            ("Vật tư phụ & Van vòi", "Băng keo điện, dây rút, van khóa đồng Minh Hòa"),
            ("Tủ lạnh & Điện lạnh", "Tủ lạnh, điều hòa, tủ đông, bình nóng lạnh"),
            (
                "Máy giặt & Gia dụng điện tử",
                "Máy giặt, máy sấy, tivi, quạt điện, thiết bị điện tử gia dụng",
            ),
            (
                "Bếp từ & Thiết bị nhà bếp",
                "Bếp từ, bếp hồng ngoại, nồi cơm điện, ấm siêu tốc, hút mùi",
            ),
            ("Máy lọc nước & Máy bơm", "Máy lọc nước RO, lõi lọc, máy bơm tăng áp, bơm dân dụng"),
        ]
        cat_ids: dict[str, int] = {}
        for cname, cdesc in seed_categories:
            if cname in existing_cats and existing_cats[cname].category_id is not None:
                cat_ids[cname] = int(existing_cats[cname].category_id)
            else:
                created = uow.categories.create(CategoryDTO(name=cname, description=cdesc))
                assert created.category_id is not None
                cat_ids[cname] = created.category_id

        if not uow.products.search("", limit=1, active_only=False):
            seed_products = [
                (
                    "DAY-CAD-2X15",
                    "Dây cáp điện",
                    "Dây điện Cadisun 2x1.5 (Đỏ)",
                    "mét",
                    "8500.00",
                    "11000",
                    "350.00",
                    "50.00",
                    "Kệ A1",
                    [("Cuộn", "100.00", "1050000")],
                ),
                (
                    "DAY-CAD-2X25",
                    "Dây cáp điện",
                    "Dây điện Cadisun 2x2.5 (Trắng)",
                    "mét",
                    "13200.00",
                    "17000",
                    "220.00",
                    "40.00",
                    "Kệ A2",
                    [("Cuộn", "100.00", "1650000")],
                ),
                (
                    "ONG-PVC-27BM",
                    "Ống nước & Phụ kiện PVC",
                    "Ống nhựa PVC Bình Minh phi 27 (4m)",
                    "cây",
                    "36000.00",
                    "46000",
                    "65.00",
                    "10.00",
                    "Giá B1",
                    [("Bó", "10.00", "450000")],
                ),
                (
                    "CO-PVC-27BM",
                    "Ống nước & Phụ kiện PVC",
                    "Co nối ống PVC phi 27 Bình Minh",
                    "cái",
                    "3200.00",
                    "5000",
                    "180.00",
                    "20.00",
                    "Hộc B3",
                    [],
                ),
                (
                    "CB-PANA-20A",
                    "Thiết bị đóng cắt & Ổ cắm",
                    "Aptomat MCB Panasonic 2P 20A",
                    "cái",
                    "95000.00",
                    "125000",
                    "24.00",
                    "5.00",
                    "Tủ C1",
                    [("Hộp", "10.00", "1200000")],
                ),
                (
                    "OC-SINO-2LO",
                    "Thiết bị đóng cắt & Ổ cắm",
                    "Ổ cắm đôi 3 chấu Sino S18",
                    "cái",
                    "28000.00",
                    "38000",
                    "40.00",
                    "8.00",
                    "Tủ C2",
                    [],
                ),
                (
                    "LED-RD-20W",
                    "Thiết bị chiếu sáng",
                    "Bóng đèn LED Bulb Rạng Đông 20W",
                    "cái",
                    "42000.00",
                    "58000",
                    "32.00",
                    "6.00",
                    "Kệ D1",
                    [],
                ),
                (
                    "TUYP-RD-1M2",
                    "Thiết bị chiếu sáng",
                    "Bộ đèn Tuýp LED 1m2 Rạng Đông 20W",
                    "bộ",
                    "82000.00",
                    "110000",
                    "18.00",
                    "5.00",
                    "Kệ D2",
                    [],
                ),
                (
                    "KEO-NANO-10Y",
                    "Vật tư phụ & Van vòi",
                    "Băng keo cách điện Nano Tô Yến",
                    "cuộn",
                    "5500.00",
                    "9000",
                    "90.00",
                    "15.00",
                    "Quầy E1",
                    [("Lốc", "10.00", "85000")],
                ),
                (
                    "VAN-MH-27",
                    "Vật tư phụ & Van vòi",
                    "Van khóa đồng tay gạt Minh Hòa phi 27",
                    "cái",
                    "74000.00",
                    "98000",
                    "3.00",
                    "5.00",
                    "Kệ E3",
                    [],
                ),
            ]
            for sku, cname, pname, bunit, cost, price, qty, min_qty, loc, units in seed_products:
                saved_p = uow.products.upsert(
                    ProductDTO(
                        sku=sku,
                        category_id=cat_ids[cname],
                        name=pname,
                        base_unit=bunit,
                        current_cost=Decimal(cost),
                        selling_price=Decimal(price),
                        stock_qty=Decimal(qty),
                        min_stock_alert=Decimal(min_qty),
                        location_note=loc,
                        status="ACTIVE",
                    )
                )
                assert saved_p.product_id is not None
                for uname, rate, uprice in units:
                    uow.products.upsert_unit(
                        saved_p.product_id,
                        ProductUnitDTO(
                            unit_name=uname,
                            conversion_rate=Decimal(rate),
                            unit_price=Decimal(uprice),
                        ),
                    )

        if not uow.customers.search("", limit=1):
            for cust in (
                CustomerDTO(
                    full_name="Khách lẻ tại quầy",
                    customer_type="RETAIL",
                    note="Khách vãng lai thanh toán ngay",
                ),
                CustomerDTO(
                    full_name="Anh Hùng Thợ Điện",
                    phone="0912345678",
                    customer_type="CONTRACTOR",
                    note="Thợ điện dân dụng khu vực Quỳnh Mai",
                ),
                CustomerDTO(
                    full_name="Chú Tuấn Thầu Nước",
                    phone="0987654321",
                    customer_type="CONTRACTOR",
                    tax_code="0109998887",
                    total_debt=Decimal("0"),
                    note="Khách thợ lấy hàng theo công trình",
                ),
            ):
                uow.customers.upsert(cust)

        if not uow.suppliers.search("", limit=1):
            for sup in (
                SupplierDTO(
                    name="Tổng kho Dây cáp Cadisun Nghệ An",
                    phone="02383888111",
                    address="KCN Bắc Vinh, TP. Vinh, Nghệ An",
                    tax_code="2901234567",
                    note="NPP dây cáp điện dân dụng",
                ),
                SupplierDTO(
                    name="Đại lý Ống nhựa Bình Minh Miền Trung",
                    phone="02383666222",
                    address="Quốc lộ 1A, Quỳnh Lưu, Nghệ An",
                    tax_code="2907654321",
                    note="Ống PVC, co tê phụ kiện nước",
                ),
                SupplierDTO(
                    name="NPP Thiết bị Điện Panasonic & Sino Vinh",
                    phone="0904555999",
                    address="Đường Quang Trung, TP. Vinh, Nghệ An",
                    tax_code="2909988776",
                    note="Aptomat, ổ cắm, đèn LED Rạng Đông",
                ),
            ):
                uow.suppliers.upsert(sup)

        defaults = {
            "store_name": "Cửa hàng Tuyên Ninh",
            "store_address": "943 Nguyễn Tất Thành, Quỳnh Mai, Nghệ An",
            "store_phone": "0986 082 318 - 0977 408 678",
            "store_tax_code": "",
            "bank_bin": "970418",
            "bank_account_no": "5150460396",
            "bank_account_name": "NGUYEN THI NINH",
            "store_configured": "1",
        }
        existing_settings = uow.app_settings.get_all()
        for k, v in defaults.items():
            if k not in existing_settings:
                uow.app_settings.set(k, v)
