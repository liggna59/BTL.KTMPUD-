"""SQLite 3 WAL repository implementation (100% Parameterized Queries + Decimal-as-TEXT)."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from types import TracebackType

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

_DEFAULT_MIGRATION_PATH = Path("db/migrations/sqlite/001_init_schema.sql")
_DEFAULT_SEED_PATH = Path("db/seeds/001_sample_electrical_goods.sql")


def _dec_to_text(value: Decimal) -> str:
    """Serialize Decimal strictly to plain decimal string without float."""
    dec = ensure_decimal(value)
    return format(dec, "f")


def _text_to_dec(raw: object) -> Decimal:
    """Deserialize SQLite TEXT numeric value back to Decimal."""
    if raw is None:
        return Decimal("0")
    return Decimal(str(raw))


def _parse_dt(raw: object) -> datetime | None:
    """Parse SQLite ISO-8601 timestamp string."""
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw
    return datetime.fromisoformat(str(raw).replace(" ", "T"))


def _format_dt(value: datetime | None) -> str | None:
    """Format datetime to SQLite ISO-8601 string."""
    if value is None:
        return None
    return value.strftime("%Y-%m-%dT%H:%M:%S")


def create_sqlite_connection(db_path: str | Path) -> sqlite3.Connection:
    """Open a SQLite 3 connection with WAL, foreign keys, and busy_timeout enforced."""
    path_str = str(db_path)
    if path_str != ":memory:":
        Path(path_str).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path_str, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


def init_sqlite_db(
    db_path: str | Path,
    *,
    apply_seed: bool = False,
    migration_path: Path = _DEFAULT_MIGRATION_PATH,
    seed_path: Path = _DEFAULT_SEED_PATH,
) -> None:
    """Initialize SQLite schema (10 tables + 4 DELETE triggers) and optional sample seed."""
    conn = create_sqlite_connection(db_path)
    try:
        schema_sql = migration_path.read_text(encoding="utf-8")
        conn.executescript(schema_sql)
        if apply_seed and seed_path.exists():
            count_row = conn.execute("SELECT COUNT(*) AS cnt FROM categories").fetchone()
            if count_row is not None and int(count_row["cnt"]) == 0:
                seed_sql = seed_path.read_text(encoding="utf-8")
                conn.executescript(seed_sql)
    finally:
        conn.close()


class SqliteCategoryRepository(ICategoryRepository):
    """SQLite implementation of ICategoryRepository."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def list_all(self) -> list[CategoryDTO]:
        rows = self._conn.execute(
            "SELECT category_id, name, description FROM categories ORDER BY name ASC"
        ).fetchall()
        return [
            CategoryDTO(
                category_id=int(r["category_id"]),
                name=str(r["name"]),
                description=r["description"],
            )
            for r in rows
        ]

    def get_by_id(self, category_id: int) -> CategoryDTO | None:
        row = self._conn.execute(
            "SELECT category_id, name, description FROM categories WHERE category_id = ?",
            (category_id,),
        ).fetchone()
        if row is None:
            return None
        return CategoryDTO(
            category_id=int(row["category_id"]),
            name=str(row["name"]),
            description=row["description"],
        )

    def create(self, category: CategoryDTO) -> CategoryDTO:
        cur = self._conn.execute(
            "INSERT INTO categories (name, description) VALUES (?, ?)",
            (category.name, category.description),
        )
        return category.model_copy(update={"category_id": int(cur.lastrowid)})


class SqliteProductRepository(IProductRepository):
    """SQLite implementation of IProductRepository."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def _fetch_units(self, product_id: int) -> tuple[ProductUnitDTO, ...]:
        rows = self._conn.execute(
            "SELECT unit_id, product_id, unit_name, conversion_rate, unit_price "
            "FROM product_units WHERE product_id = ? ORDER BY unit_id ASC",
            (product_id,),
        ).fetchall()
        return tuple(
            ProductUnitDTO(
                unit_id=int(r["unit_id"]),
                product_id=int(r["product_id"]),
                unit_name=str(r["unit_name"]),
                conversion_rate=_text_to_dec(r["conversion_rate"]),
                unit_price=_text_to_dec(r["unit_price"]),
            )
            for r in rows
        )

    def _row_to_dto(self, row: sqlite3.Row, include_units: bool = True) -> ProductDTO:
        pid = int(row["product_id"])
        units = self._fetch_units(pid) if include_units else ()
        return ProductDTO(
            product_id=pid,
            sku=str(row["sku"]),
            category_id=int(row["category_id"]),
            name=str(row["name"]),
            search_text=str(row["search_text"]),
            base_unit=str(row["base_unit"]),
            current_cost=_text_to_dec(row["current_cost"]),
            selling_price=_text_to_dec(row["selling_price"]),
            stock_qty=_text_to_dec(row["stock_qty"]),
            min_stock_alert=_text_to_dec(row["min_stock_alert"]),
            location_note=row["location_note"],
            status=row["status"],
            updated_at=_parse_dt(row["updated_at"]),
            units=units,
        )

    def get_by_id(self, product_id: int) -> ProductDTO | None:
        row = self._conn.execute(
            "SELECT product_id, sku, category_id, name, search_text, base_unit, "
            "current_cost, selling_price, stock_qty, min_stock_alert, location_note, "
            "status, updated_at FROM products WHERE product_id = ?",
            (product_id,),
        ).fetchone()
        return self._row_to_dto(row) if row is not None else None

    def get_by_sku(self, sku: str) -> ProductDTO | None:
        row = self._conn.execute(
            "SELECT product_id, sku, category_id, name, search_text, base_unit, "
            "current_cost, selling_price, stock_qty, min_stock_alert, location_note, "
            "status, updated_at FROM products WHERE sku = ?",
            (sku,),
        ).fetchone()
        return self._row_to_dto(row) if row is not None else None

    def search(self, query: str, limit: int = 15, active_only: bool = True) -> list[ProductDTO]:
        tokens = tokenize_vi_search(query)
        clauses: list[str] = []
        params: list[object] = []

        if active_only:
            clauses.append("status = ?")
            params.append("ACTIVE")
        for token in tokens:
            clauses.append("search_text LIKE ?")
            params.append(f"%{token}%")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = (
            "SELECT product_id, sku, category_id, name, search_text, base_unit, "
            "current_cost, selling_price, stock_qty, min_stock_alert, location_note, "
            f"status, updated_at FROM products {where_sql} ORDER BY name ASC LIMIT ?"
        )
        params.append(limit)
        rows = self._conn.execute(sql, tuple(params)).fetchall()
        return [self._row_to_dto(r, include_units=True) for r in rows]

    def list_low_stock(self) -> list[ProductDTO]:
        rows = self._conn.execute(
            "SELECT product_id, sku, category_id, name, search_text, base_unit, "
            "current_cost, selling_price, stock_qty, min_stock_alert, location_note, "
            "status, updated_at FROM products "
            "WHERE status = ? AND CAST(stock_qty AS REAL) <= CAST(min_stock_alert AS REAL) "
            "ORDER BY name ASC",
            ("ACTIVE",),
        ).fetchall()
        result: list[ProductDTO] = []
        for row in rows:
            dto = self._row_to_dto(row, include_units=False)
            if dto.stock_qty <= dto.min_stock_alert:
                result.append(dto)
        return result

    def upsert(self, product: ProductDTO) -> ProductDTO:
        search_text = product.search_text or normalize_vi_search(f"{product.sku} {product.name}")
        now_str = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        if product.product_id is None:
            cur = self._conn.execute(
                "INSERT INTO products (sku, category_id, name, search_text, base_unit, "
                "current_cost, selling_price, stock_qty, min_stock_alert, location_note, "
                "status, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    product.sku,
                    product.category_id,
                    product.name,
                    search_text,
                    product.base_unit,
                    _dec_to_text(product.current_cost),
                    _dec_to_text(product.selling_price),
                    _dec_to_text(product.stock_qty),
                    _dec_to_text(product.min_stock_alert),
                    product.location_note,
                    product.status,
                    now_str,
                ),
            )
            pid = int(cur.lastrowid)
        else:
            pid = product.product_id
            self._conn.execute(
                "UPDATE products SET sku = ?, category_id = ?, name = ?, search_text = ?, "
                "base_unit = ?, current_cost = ?, selling_price = ?, stock_qty = ?, "
                "min_stock_alert = ?, location_note = ?, status = ?, updated_at = ? "
                "WHERE product_id = ?",
                (
                    product.sku,
                    product.category_id,
                    product.name,
                    search_text,
                    product.base_unit,
                    _dec_to_text(product.current_cost),
                    _dec_to_text(product.selling_price),
                    _dec_to_text(product.stock_qty),
                    _dec_to_text(product.min_stock_alert),
                    product.location_note,
                    product.status,
                    now_str,
                    pid,
                ),
            )
        refetched = self.get_by_id(pid)
        assert refetched is not None
        return refetched

    def upsert_unit(self, product_id: int, unit: ProductUnitDTO) -> ProductUnitDTO:
        existing = self._conn.execute(
            "SELECT unit_id FROM product_units WHERE product_id = ? AND unit_name = ?",
            (product_id, unit.unit_name),
        ).fetchone()
        if existing is None:
            cur = self._conn.execute(
                "INSERT INTO product_units (product_id, unit_name, conversion_rate, unit_price) "
                "VALUES (?, ?, ?, ?)",
                (
                    product_id,
                    unit.unit_name,
                    _dec_to_text(unit.conversion_rate),
                    _dec_to_text(unit.unit_price),
                ),
            )
            uid = int(cur.lastrowid)
        else:
            uid = int(existing["unit_id"])
            self._conn.execute(
                "UPDATE product_units SET conversion_rate = ?, unit_price = ? WHERE unit_id = ?",
                (_dec_to_text(unit.conversion_rate), _dec_to_text(unit.unit_price), uid),
            )
        return unit.model_copy(update={"unit_id": uid, "product_id": product_id})

    def adjust_stock_and_cost(
        self,
        product_id: int,
        new_stock_qty: Decimal,
        new_current_cost: Decimal | None = None,
    ) -> None:
        now_str = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        if new_current_cost is None:
            self._conn.execute(
                "UPDATE products SET stock_qty = ?, updated_at = ? WHERE product_id = ?",
                (_dec_to_text(new_stock_qty), now_str, product_id),
            )
        else:
            self._conn.execute(
                "UPDATE products SET stock_qty = ?, current_cost = ?, updated_at = ? "
                "WHERE product_id = ?",
                (_dec_to_text(new_stock_qty), _dec_to_text(new_current_cost), now_str, product_id),
            )


class SqliteCustomerRepository(ICustomerRepository):
    """SQLite implementation of ICustomerRepository."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    @staticmethod
    def _row_to_dto(row: sqlite3.Row) -> CustomerDTO:
        return CustomerDTO(
            customer_id=int(row["customer_id"]),
            full_name=str(row["full_name"]),
            search_name=str(row["search_name"]),
            phone=row["phone"],
            customer_type=row["customer_type"],
            tax_code=row["tax_code"],
            total_debt=_text_to_dec(row["total_debt"]),
            note=row["note"],
        )

    def get_by_id(self, customer_id: int) -> CustomerDTO | None:
        row = self._conn.execute(
            "SELECT customer_id, full_name, search_name, phone, customer_type, "
            "tax_code, total_debt, note FROM customers WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()
        return self._row_to_dto(row) if row is not None else None

    def search(self, query: str, limit: int = 20) -> list[CustomerDTO]:
        norm = normalize_vi_search(query)
        raw_trim = query.strip()
        if not norm and not raw_trim:
            rows = self._conn.execute(
                "SELECT customer_id, full_name, search_name, phone, customer_type, "
                "tax_code, total_debt, note FROM customers ORDER BY full_name ASC LIMIT ?",
                (limit,),
            ).fetchall()
            return [self._row_to_dto(r) for r in rows]

        rows = self._conn.execute(
            "SELECT customer_id, full_name, search_name, phone, customer_type, "
            "tax_code, total_debt, note FROM customers "
            "WHERE search_name LIKE ? OR COALESCE(phone, '') LIKE ? "
            "ORDER BY full_name ASC LIMIT ?",
            (f"%{norm}%", f"%{raw_trim}%", limit),
        ).fetchall()
        return [self._row_to_dto(r) for r in rows]

    def upsert(self, customer: CustomerDTO) -> CustomerDTO:
        search_name = customer.search_name or normalize_vi_search(customer.full_name)
        if customer.customer_id is None:
            cur = self._conn.execute(
                "INSERT INTO customers (full_name, search_name, phone, customer_type, "
                "tax_code, total_debt, note) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    customer.full_name,
                    search_name,
                    customer.phone,
                    customer.customer_type,
                    customer.tax_code,
                    _dec_to_text(customer.total_debt),
                    customer.note,
                ),
            )
            cid = int(cur.lastrowid)
        else:
            cid = customer.customer_id
            self._conn.execute(
                "UPDATE customers SET full_name = ?, search_name = ?, phone = ?, "
                "customer_type = ?, tax_code = ?, total_debt = ?, note = ? "
                "WHERE customer_id = ?",
                (
                    customer.full_name,
                    search_name,
                    customer.phone,
                    customer.customer_type,
                    customer.tax_code,
                    _dec_to_text(customer.total_debt),
                    customer.note,
                    cid,
                ),
            )
        refetched = self.get_by_id(cid)
        assert refetched is not None
        return refetched

    def update_debt(self, customer_id: int, new_total_debt: Decimal) -> None:
        self._conn.execute(
            "UPDATE customers SET total_debt = ? WHERE customer_id = ?",
            (_dec_to_text(new_total_debt), customer_id),
        )


class SqliteInvoiceRepository(IInvoiceRepository):
    """SQLite implementation of IInvoiceRepository."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def _fetch_items(self, invoice_id: int) -> tuple[InvoiceItemRecordDTO, ...]:
        rows = self._conn.execute(
            "SELECT item_id, invoice_id, product_id, product_name_snapshot, "
            "unit_name_snapshot, conversion_rate, quantity, unit_price, "
            "cost_price_at_sale, line_total FROM invoice_items "
            "WHERE invoice_id = ? ORDER BY item_id ASC",
            (invoice_id,),
        ).fetchall()
        return tuple(
            InvoiceItemRecordDTO(
                item_id=int(r["item_id"]),
                invoice_id=int(r["invoice_id"]),
                product_id=int(r["product_id"]),
                product_name_snapshot=str(r["product_name_snapshot"]),
                unit_name_snapshot=str(r["unit_name_snapshot"]),
                conversion_rate=_text_to_dec(r["conversion_rate"]),
                quantity=_text_to_dec(r["quantity"]),
                unit_price=_text_to_dec(r["unit_price"]),
                cost_price_at_sale=_text_to_dec(r["cost_price_at_sale"]),
                line_total=_text_to_dec(r["line_total"]),
            )
            for r in rows
        )

    def _row_to_dto(
        self,
        row: sqlite3.Row,
        items: tuple[InvoiceItemRecordDTO, ...] = (),
    ) -> InvoiceRecordDTO:
        return InvoiceRecordDTO(
            invoice_id=int(row["invoice_id"]),
            invoice_code=str(row["invoice_code"]),
            parent_invoice_id=row["parent_invoice_id"],
            version_no=int(row["version_no"]),
            customer_id=row["customer_id"],
            created_at=_parse_dt(row["created_at"]),
            subtotal_amount=_text_to_dec(row["subtotal_amount"]),
            discount_amount=_text_to_dec(row["discount_amount"]),
            vat_rate=_text_to_dec(row["vat_rate"]),
            vat_amount=_text_to_dec(row["vat_amount"]),
            total_amount=_text_to_dec(row["total_amount"]),
            paid_amount=_text_to_dec(row["paid_amount"]),
            payment_status=row["payment_status"],
            record_status=row["record_status"],
            note=row["note"],
            items=items,
        )

    def get_by_id(self, invoice_id: int) -> InvoiceRecordDTO | None:
        row = self._conn.execute(
            "SELECT invoice_id, invoice_code, parent_invoice_id, version_no, customer_id, "
            "created_at, subtotal_amount, discount_amount, vat_rate, vat_amount, "
            "total_amount, paid_amount, payment_status, record_status, note "
            "FROM invoices WHERE invoice_id = ?",
            (invoice_id,),
        ).fetchone()
        if row is None:
            return None
        items = self._fetch_items(invoice_id)
        return self._row_to_dto(row, items=items)

    def get_by_code(self, invoice_code: str) -> InvoiceRecordDTO | None:
        row = self._conn.execute(
            "SELECT invoice_id, invoice_code, parent_invoice_id, version_no, customer_id, "
            "created_at, subtotal_amount, discount_amount, vat_rate, vat_amount, "
            "total_amount, paid_amount, payment_status, record_status, note "
            "FROM invoices WHERE invoice_code = ?",
            (invoice_code,),
        ).fetchone()
        if row is None:
            return None
        items = self._fetch_items(int(row["invoice_id"]))
        return self._row_to_dto(row, items=items)

    def count_for_date_prefix(self, date_yyyymmdd: str) -> int:
        row = self._conn.execute(
            "SELECT COUNT(*) AS cnt FROM invoices "
            "WHERE invoice_code LIKE ? AND parent_invoice_id IS NULL",
            (f"HD-{date_yyyymmdd}-%",),
        ).fetchone()
        return int(row["cnt"]) if row is not None else 0

    def create_with_items(
        self,
        invoice: InvoiceRecordDTO,
        items: list[InvoiceItemRecordDTO],
    ) -> InvoiceRecordDTO:
        created_str = _format_dt(invoice.created_at) or datetime.now().strftime(
            "%Y-%m-%dT%H:%M:%S"
        )
        cur = self._conn.execute(
            "INSERT INTO invoices (invoice_code, parent_invoice_id, version_no, customer_id, "
            "created_at, subtotal_amount, discount_amount, vat_rate, vat_amount, total_amount, "
            "paid_amount, payment_status, record_status, note) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                invoice.invoice_code,
                invoice.parent_invoice_id,
                invoice.version_no,
                invoice.customer_id,
                created_str,
                _dec_to_text(invoice.subtotal_amount),
                _dec_to_text(invoice.discount_amount),
                _dec_to_text(invoice.vat_rate),
                _dec_to_text(invoice.vat_amount),
                _dec_to_text(invoice.total_amount),
                _dec_to_text(invoice.paid_amount),
                invoice.payment_status,
                invoice.record_status,
                invoice.note,
            ),
        )
        invoice_id = int(cur.lastrowid)

        for item in items:
            self._conn.execute(
                "INSERT INTO invoice_items (invoice_id, product_id, product_name_snapshot, "
                "unit_name_snapshot, conversion_rate, quantity, unit_price, cost_price_at_sale, "
                "line_total) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    invoice_id,
                    item.product_id,
                    item.product_name_snapshot,
                    item.unit_name_snapshot,
                    _dec_to_text(item.conversion_rate),
                    _dec_to_text(item.quantity),
                    _dec_to_text(item.unit_price),
                    _dec_to_text(item.cost_price_at_sale),
                    _dec_to_text(item.line_total),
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
        if payment_status is not None and paid_amount is not None:
            self._conn.execute(
                "UPDATE invoices SET record_status = ?, payment_status = ?, paid_amount = ? "
                "WHERE invoice_id = ?",
                (record_status, payment_status, _dec_to_text(paid_amount), invoice_id),
            )
        elif payment_status is not None:
            self._conn.execute(
                "UPDATE invoices SET record_status = ?, payment_status = ? WHERE invoice_id = ?",
                (record_status, payment_status, invoice_id),
            )
        else:
            self._conn.execute(
                "UPDATE invoices SET record_status = ? WHERE invoice_id = ?",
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
        existing_rows = self._conn.execute(
            "SELECT item_id FROM invoice_items WHERE invoice_id = ? ORDER BY item_id ASC",
            (invoice.invoice_id,),
        ).fetchall()
        existing_ids = [int(r["item_id"]) for r in existing_rows]
        if len(items) < len(existing_ids):
            raise AppError(
                ErrorCode.ERR_INVALID_INPUT,
                "Chế độ Lưu đè không cho phép xóa bớt dòng hàng do ràng buộc chống xóa dữ liệu "
                "(DCL/Trigger). Vui lòng chọn Tạo bản mới (-R1).",
            )

        self._conn.execute(
            "UPDATE invoices SET customer_id = ?, subtotal_amount = ?, discount_amount = ?, "
            "vat_rate = ?, vat_amount = ?, total_amount = ?, paid_amount = ?, "
            "payment_status = ?, note = ? WHERE invoice_id = ?",
            (
                invoice.customer_id,
                _dec_to_text(invoice.subtotal_amount),
                _dec_to_text(invoice.discount_amount),
                _dec_to_text(invoice.vat_rate),
                _dec_to_text(invoice.vat_amount),
                _dec_to_text(invoice.total_amount),
                _dec_to_text(invoice.paid_amount),
                invoice.payment_status,
                invoice.note,
                invoice.invoice_id,
            ),
        )

        for item_id, item in zip(existing_ids, items, strict=False):
            self._conn.execute(
                "UPDATE invoice_items SET product_id = ?, product_name_snapshot = ?, "
                "unit_name_snapshot = ?, conversion_rate = ?, quantity = ?, unit_price = ?, "
                "cost_price_at_sale = ?, line_total = ? WHERE item_id = ?",
                (
                    item.product_id,
                    item.product_name_snapshot,
                    item.unit_name_snapshot,
                    _dec_to_text(item.conversion_rate),
                    _dec_to_text(item.quantity),
                    _dec_to_text(item.unit_price),
                    _dec_to_text(item.cost_price_at_sale),
                    _dec_to_text(item.line_total),
                    item_id,
                ),
            )

        for item in items[len(existing_ids) :]:
            self._conn.execute(
                "INSERT INTO invoice_items (invoice_id, product_id, product_name_snapshot, "
                "unit_name_snapshot, conversion_rate, quantity, unit_price, cost_price_at_sale, "
                "line_total) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    invoice.invoice_id,
                    item.product_id,
                    item.product_name_snapshot,
                    item.unit_name_snapshot,
                    _dec_to_text(item.conversion_rate),
                    _dec_to_text(item.quantity),
                    _dec_to_text(item.unit_price),
                    _dec_to_text(item.cost_price_at_sale),
                    _dec_to_text(item.line_total),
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
        params: list[object] = []

        q = code_or_customer.strip()
        if q:
            norm_q = normalize_vi_search(q)
            clauses.append(
                "(i.invoice_code LIKE ? OR COALESCE(c.search_name, '') LIKE ? "
                "OR COALESCE(c.phone, '') LIKE ?)"
            )
            params.extend((f"%{q}%", f"%{norm_q}%", f"%{q}%"))
        pq = product_query.strip()
        if pq:
            norm_pq = normalize_vi_search(pq)
            clauses.append(
                "EXISTS (SELECT 1 FROM invoice_items ii "
                "INNER JOIN products p ON p.product_id = ii.product_id "
                "WHERE ii.invoice_id = i.invoice_id "
                "AND (p.search_text LIKE ? OR LOWER(ii.product_name_snapshot) LIKE ?))"
            )
            params.extend((f"%{norm_pq}%", f"%{pq.lower()}%"))
        if date_from is not None:
            clauses.append("i.created_at >= ?")
            params.append(_format_dt(date_from))
        if date_to is not None:
            clauses.append("i.created_at < ?")
            params.append(_format_dt(date_to))
        if record_status is not None:
            clauses.append("i.record_status = ?")
            params.append(record_status)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = (
            "SELECT i.invoice_id, i.invoice_code, i.parent_invoice_id, i.version_no, "
            "i.customer_id, i.created_at, i.subtotal_amount, i.discount_amount, i.vat_rate, "
            "i.vat_amount, i.total_amount, i.paid_amount, i.payment_status, i.record_status, "
            "i.note FROM invoices i "
            "LEFT JOIN customers c ON c.customer_id = i.customer_id "
            f"{where_sql} ORDER BY i.created_at DESC, i.invoice_id DESC LIMIT ?"
        )
        params.append(limit)
        rows = self._conn.execute(sql, tuple(params)).fetchall()
        return [self._row_to_dto(r) for r in rows]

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
            params.append(_format_dt(date_from))
        if date_to is not None:
            clauses.append("created_at < ?")
            params.append(_format_dt(date_to))
        sql = (
            "SELECT invoice_id, invoice_code, parent_invoice_id, version_no, customer_id, "
            "created_at, subtotal_amount, discount_amount, vat_rate, vat_amount, "
            "total_amount, paid_amount, payment_status, record_status, note "
            f"FROM invoices WHERE {' AND '.join(clauses)} "
            "ORDER BY created_at ASC, invoice_id ASC"
        )
        rows = self._conn.execute(sql, tuple(params)).fetchall()
        return [self._row_to_dto(r, items=self._fetch_items(int(r["invoice_id"]))) for r in rows]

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
            f"FROM invoices WHERE {' AND '.join(clauses)} "
            "ORDER BY created_at ASC, invoice_id ASC"
        )
        rows = self._conn.execute(sql, tuple(params)).fetchall()
        return [self._row_to_dto(r) for r in rows]

    def list_unpaid_by_customer_fifo(self, customer_id: int) -> list[InvoiceRecordDTO]:
        rows = self._conn.execute(
            "SELECT invoice_id, invoice_code, parent_invoice_id, version_no, customer_id, "
            "created_at, subtotal_amount, discount_amount, vat_rate, vat_amount, "
            "total_amount, paid_amount, payment_status, record_status, note "
            "FROM invoices WHERE customer_id = ? AND record_status = ? "
            "AND payment_status IN (?, ?) ORDER BY created_at ASC, invoice_id ASC",
            (customer_id, "ACTIVE", "UNPAID", "PARTIAL"),
        ).fetchall()
        return [self._row_to_dto(r) for r in rows]


class SqliteStockMovementRepository(IStockMovementRepository):
    """SQLite implementation of IStockMovementRepository."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def add(self, movement: StockMovementDTO) -> StockMovementDTO:
        created_str = _format_dt(movement.created_at) or datetime.now().strftime(
            "%Y-%m-%dT%H:%M:%S"
        )
        cur = self._conn.execute(
            "INSERT INTO stock_movements (product_id, movement_type, qty_delta, unit_cost, "
            "ref_code, created_at, note) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                movement.product_id,
                movement.movement_type,
                _dec_to_text(movement.qty_delta),
                _dec_to_text(movement.unit_cost) if movement.unit_cost is not None else None,
                movement.ref_code,
                created_str,
                movement.note,
            ),
        )
        return movement.model_copy(
            update={"movement_id": int(cur.lastrowid), "created_at": _parse_dt(created_str)}
        )

    def list_by_product(self, product_id: int, limit: int = 100) -> list[StockMovementDTO]:
        rows = self._conn.execute(
            "SELECT movement_id, product_id, movement_type, qty_delta, unit_cost, "
            "ref_code, created_at, note FROM stock_movements "
            "WHERE product_id = ? ORDER BY created_at DESC, movement_id DESC LIMIT ?",
            (product_id, limit),
        ).fetchall()
        return [
            StockMovementDTO(
                movement_id=int(r["movement_id"]),
                product_id=int(r["product_id"]),
                movement_type=r["movement_type"],
                qty_delta=_text_to_dec(r["qty_delta"]),
                unit_cost=_text_to_dec(r["unit_cost"]) if r["unit_cost"] is not None else None,
                ref_code=r["ref_code"],
                created_at=_parse_dt(r["created_at"]),
                note=r["note"],
            )
            for r in rows
        ]


class SqliteDebtPaymentRepository(IDebtPaymentRepository):
    """SQLite implementation of IDebtPaymentRepository."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def add(self, payment: DebtPaymentDTO) -> DebtPaymentDTO:
        paid_str = _format_dt(payment.paid_at) or datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        cur = self._conn.execute(
            "INSERT INTO debt_payments (customer_id, amount, paid_at, note) VALUES (?, ?, ?, ?)",
            (payment.customer_id, _dec_to_text(payment.amount), paid_str, payment.note),
        )
        return payment.model_copy(
            update={"payment_id": int(cur.lastrowid), "paid_at": _parse_dt(paid_str)}
        )

    def list_by_customer(self, customer_id: int, limit: int = 100) -> list[DebtPaymentDTO]:
        rows = self._conn.execute(
            "SELECT payment_id, customer_id, amount, paid_at, note FROM debt_payments "
            "WHERE customer_id = ? ORDER BY paid_at DESC, payment_id DESC LIMIT ?",
            (customer_id, limit),
        ).fetchall()
        return [
            DebtPaymentDTO(
                payment_id=int(r["payment_id"]),
                customer_id=int(r["customer_id"]),
                amount=_text_to_dec(r["amount"]),
                paid_at=_parse_dt(r["paid_at"]),
                note=r["note"],
            )
            for r in rows
        ]


class SqliteAppSettingRepository(IAppSettingRepository):
    """SQLite implementation of IAppSettingRepository."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def get(self, key: str) -> str | None:
        row = self._conn.execute(
            "SELECT setting_value FROM app_settings WHERE setting_key = ?",
            (key,),
        ).fetchone()
        return str(row["setting_value"]) if row is not None else None

    def set(self, key: str, value: str) -> None:
        now_str = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        self._conn.execute(
            "INSERT INTO app_settings (setting_key, setting_value, updated_at) "
            "VALUES (?, ?, ?) "
            "ON CONFLICT(setting_key) DO UPDATE SET setting_value = excluded.setting_value, "
            "updated_at = excluded.updated_at",
            (key, value, now_str),
        )

    def get_all(self) -> dict[str, str]:
        rows = self._conn.execute(
            "SELECT setting_key, setting_value FROM app_settings ORDER BY setting_key ASC"
        ).fetchall()
        return {str(r["setting_key"]): str(r["setting_value"]) for r in rows}


class SqliteSupplierRepository(ISupplierRepository):
    """SQLite implementation of ISupplierRepository."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    @staticmethod
    def _row_to_dto(r: sqlite3.Row) -> SupplierDTO:
        return SupplierDTO(
            supplier_id=int(r["supplier_id"]),
            name=str(r["name"]),
            search_name=str(r["search_name"]),
            phone=r["phone"],
            address=r["address"],
            tax_code=r["tax_code"],
            total_payable=_text_to_dec(r["total_payable"]),
            note=r["note"],
        )

    def get_by_id(self, supplier_id: int) -> SupplierDTO | None:
        row = self._conn.execute(
            "SELECT supplier_id, name, search_name, phone, address, tax_code, "
            "total_payable, note FROM suppliers WHERE supplier_id = ?",
            (supplier_id,),
        ).fetchone()
        return self._row_to_dto(row) if row is not None else None

    def search(self, query: str = "", limit: int = 100) -> list[SupplierDTO]:
        tokens = tokenize_vi_search(query)
        clauses: list[str] = []
        params: list[object] = []
        for tok in tokens:
            clauses.append("(search_name LIKE ? OR IFNULL(phone, '') LIKE ?)")
            like_val = f"%{tok}%"
            params.extend([like_val, like_val])
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._conn.execute(
            f"SELECT supplier_id, name, search_name, phone, address, tax_code, "
            f"total_payable, note FROM suppliers {where_sql} ORDER BY name ASC LIMIT ?",
            (*params, limit),
        ).fetchall()
        return [self._row_to_dto(r) for r in rows]

    def upsert(self, supplier: SupplierDTO) -> SupplierDTO:
        search_name = normalize_vi_search(supplier.name)[:150]
        if supplier.supplier_id is None:
            cur = self._conn.execute(
                "INSERT INTO suppliers "
                "(name, search_name, phone, address, tax_code, total_payable, note) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    supplier.name,
                    search_name,
                    supplier.phone,
                    supplier.address,
                    supplier.tax_code,
                    _dec_to_text(supplier.total_payable),
                    supplier.note,
                ),
            )
            return supplier.model_copy(
                update={"supplier_id": int(cur.lastrowid), "search_name": search_name}
            )
        self._conn.execute(
            "UPDATE suppliers SET name = ?, search_name = ?, phone = ?, address = ?, "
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
        self._conn.execute(
            "UPDATE suppliers SET total_payable = ? WHERE supplier_id = ?",
            (_dec_to_text(new_total_payable), supplier_id),
        )


class SqlitePurchaseReceiptRepository(IPurchaseReceiptRepository):
    """SQLite implementation of IPurchaseReceiptRepository."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def _load_items(self, receipt_id: int) -> tuple[PurchaseReceiptItemRecordDTO, ...]:
        rows = self._conn.execute(
            "SELECT receipt_item_id, receipt_id, product_id, product_name_snapshot, "
            "unit_name_snapshot, conversion_rate, quantity, import_unit_cost, line_total "
            "FROM purchase_receipt_items WHERE receipt_id = ? ORDER BY receipt_item_id ASC",
            (receipt_id,),
        ).fetchall()
        return tuple(
            PurchaseReceiptItemRecordDTO(
                receipt_item_id=int(r["receipt_item_id"]),
                receipt_id=int(r["receipt_id"]),
                product_id=int(r["product_id"]),
                product_name_snapshot=str(r["product_name_snapshot"]),
                unit_name_snapshot=str(r["unit_name_snapshot"]),
                conversion_rate=_text_to_dec(r["conversion_rate"]),
                quantity=_text_to_dec(r["quantity"]),
                import_unit_cost=_text_to_dec(r["import_unit_cost"]),
                line_total=_text_to_dec(r["line_total"]),
            )
            for r in rows
        )

    def _row_to_dto(
        self, r: sqlite3.Row, *, with_items: bool = False
    ) -> PurchaseReceiptRecordDTO:
        rid = int(r["receipt_id"])
        return PurchaseReceiptRecordDTO(
            receipt_id=rid,
            receipt_code=str(r["receipt_code"]),
            supplier_id=int(r["supplier_id"]),
            created_at=_parse_dt(r["created_at"]),
            total_amount=_text_to_dec(r["total_amount"]),
            paid_amount=_text_to_dec(r["paid_amount"]),
            payment_status=r["payment_status"],
            record_status=r["record_status"],
            note=r["note"],
            items=self._load_items(rid) if with_items else (),
        )

    def get_by_id(self, receipt_id: int) -> PurchaseReceiptRecordDTO | None:
        row = self._conn.execute(
            "SELECT receipt_id, receipt_code, supplier_id, created_at, total_amount, "
            "paid_amount, payment_status, record_status, note "
            "FROM purchase_receipts WHERE receipt_id = ?",
            (receipt_id,),
        ).fetchone()
        return self._row_to_dto(row, with_items=True) if row is not None else None

    def count_for_date_prefix(self, date_yyyymmdd: str) -> int:
        row = self._conn.execute(
            "SELECT COUNT(*) AS cnt FROM purchase_receipts WHERE receipt_code LIKE ?",
            (f"PN-{date_yyyymmdd}-%",),
        ).fetchone()
        return int(row["cnt"]) if row is not None else 0

    def create_with_items(
        self,
        receipt: PurchaseReceiptRecordDTO,
        items: list[PurchaseReceiptItemRecordDTO],
    ) -> PurchaseReceiptRecordDTO:
        created_str = _format_dt(receipt.created_at) or datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        cur = self._conn.execute(
            "INSERT INTO purchase_receipts "
            "(receipt_code, supplier_id, created_at, total_amount, paid_amount, "
            "payment_status, record_status, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                receipt.receipt_code,
                receipt.supplier_id,
                created_str,
                _dec_to_text(receipt.total_amount),
                _dec_to_text(receipt.paid_amount),
                receipt.payment_status,
                receipt.record_status,
                receipt.note,
            ),
        )
        rid = int(cur.lastrowid)
        saved_items: list[PurchaseReceiptItemRecordDTO] = []
        for it in items:
            icur = self._conn.execute(
                "INSERT INTO purchase_receipt_items "
                "(receipt_id, product_id, product_name_snapshot, unit_name_snapshot, "
                "conversion_rate, quantity, import_unit_cost, line_total) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    rid,
                    it.product_id,
                    it.product_name_snapshot,
                    it.unit_name_snapshot,
                    _dec_to_text(it.conversion_rate),
                    _dec_to_text(it.quantity),
                    _dec_to_text(it.import_unit_cost),
                    _dec_to_text(it.line_total),
                ),
            )
            saved_items.append(
                it.model_copy(update={"receipt_item_id": int(icur.lastrowid), "receipt_id": rid})
            )
        return receipt.model_copy(
            update={
                "receipt_id": rid,
                "created_at": _parse_dt(created_str),
                "items": tuple(saved_items),
            }
        )

    def update_payment(
        self,
        receipt_id: int,
        paid_amount: Decimal,
        payment_status: PaymentStatus,
    ) -> None:
        self._conn.execute(
            "UPDATE purchase_receipts SET paid_amount = ?, payment_status = ? "
            "WHERE receipt_id = ?",
            (_dec_to_text(paid_amount), payment_status, receipt_id),
        )

    def update_record_status(
        self,
        receipt_id: int,
        record_status: str,
    ) -> None:
        self._conn.execute(
            "UPDATE purchase_receipts SET record_status = ? WHERE receipt_id = ?",
            (record_status, receipt_id),
        )

    def list_recent(
        self,
        supplier_id: int | None = None,
        limit: int = 100,
    ) -> list[PurchaseReceiptRecordDTO]:
        if supplier_id is not None:
            rows = self._conn.execute(
                "SELECT receipt_id, receipt_code, supplier_id, created_at, total_amount, "
                "paid_amount, payment_status, record_status, note "
                "FROM purchase_receipts WHERE supplier_id = ? "
                "ORDER BY created_at DESC, receipt_id DESC LIMIT ?",
                (supplier_id, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT receipt_id, receipt_code, supplier_id, created_at, total_amount, "
                "paid_amount, payment_status, record_status, note "
                "FROM purchase_receipts ORDER BY created_at DESC, receipt_id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._row_to_dto(r, with_items=True) for r in rows]

    def list_unpaid_by_supplier_fifo(
        self,
        supplier_id: int,
    ) -> list[PurchaseReceiptRecordDTO]:
        rows = self._conn.execute(
            "SELECT receipt_id, receipt_code, supplier_id, created_at, total_amount, "
            "paid_amount, payment_status, record_status, note "
            "FROM purchase_receipts "
            "WHERE supplier_id = ? AND record_status = 'ACTIVE' "
            "AND payment_status IN ('UNPAID', 'PARTIAL') "
            "ORDER BY created_at ASC, receipt_id ASC",
            (supplier_id,),
        ).fetchall()
        return [self._row_to_dto(r, with_items=False) for r in rows]


class SqliteSupplierPaymentRepository(ISupplierPaymentRepository):
    """SQLite implementation of ISupplierPaymentRepository."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def add(self, payment: SupplierPaymentDTO) -> SupplierPaymentDTO:
        paid_str = _format_dt(payment.paid_at) or datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        cur = self._conn.execute(
            "INSERT INTO supplier_payments (supplier_id, amount, paid_at, note) "
            "VALUES (?, ?, ?, ?)",
            (payment.supplier_id, _dec_to_text(payment.amount), paid_str, payment.note),
        )
        return payment.model_copy(
            update={"supplier_payment_id": int(cur.lastrowid), "paid_at": _parse_dt(paid_str)}
        )

    def list_by_supplier(
        self,
        supplier_id: int,
        limit: int = 100,
    ) -> list[SupplierPaymentDTO]:
        rows = self._conn.execute(
            "SELECT supplier_payment_id, supplier_id, amount, paid_at, note "
            "FROM supplier_payments WHERE supplier_id = ? "
            "ORDER BY paid_at DESC, supplier_payment_id DESC LIMIT ?",
            (supplier_id, limit),
        ).fetchall()
        return [
            SupplierPaymentDTO(
                supplier_payment_id=int(r["supplier_payment_id"]),
                supplier_id=int(r["supplier_id"]),
                amount=_text_to_dec(r["amount"]),
                paid_at=_parse_dt(r["paid_at"]),
                note=r["note"],
            )
            for r in rows
        ]


class SqliteAuditLogRepository(IAuditLogRepository):
    """SQLite implementation of IAuditLogRepository."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def add(self, log: AuditLogDTO) -> AuditLogDTO:
        created_str = _format_dt(log.created_at) or datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        cur = self._conn.execute(
            "INSERT INTO audit_logs (action_type, ref_code, detail_json, created_at) "
            "VALUES (?, ?, ?, ?)",
            (log.action_type, log.ref_code, log.detail_json, created_str),
        )
        return log.model_copy(
            update={"log_id": int(cur.lastrowid), "created_at": _parse_dt(created_str)}
        )

    def list_recent(self, limit: int = 100) -> list[AuditLogDTO]:
        rows = self._conn.execute(
            "SELECT log_id, action_type, ref_code, detail_json, created_at "
            "FROM audit_logs ORDER BY created_at DESC, log_id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [
            AuditLogDTO(
                log_id=int(r["log_id"]),
                action_type=str(r["action_type"]),
                ref_code=r["ref_code"],
                detail_json=r["detail_json"],
                created_at=_parse_dt(r["created_at"]),
            )
            for r in rows
        ]


class SqliteUnitOfWork(IUnitOfWork):
    """SQLite WAL Unit of Work managing explicit ACID transactions."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = db_path
        self._conn: sqlite3.Connection | None = None

    @property
    def connection(self) -> sqlite3.Connection:
        """Return active SQLite connection inside the UoW context."""
        if self._conn is None:
            raise RuntimeError("SqliteUnitOfWork must be used inside a 'with' context.")
        return self._conn

    def __enter__(self) -> SqliteUnitOfWork:
        self._conn = create_sqlite_connection(self._db_path)
        self._conn.execute("BEGIN IMMEDIATE")
        self.categories = SqliteCategoryRepository(self._conn)
        self.products = SqliteProductRepository(self._conn)
        self.customers = SqliteCustomerRepository(self._conn)
        self.invoices = SqliteInvoiceRepository(self._conn)
        self.stock_movements = SqliteStockMovementRepository(self._conn)
        self.debt_payments = SqliteDebtPaymentRepository(self._conn)
        self.suppliers = SqliteSupplierRepository(self._conn)
        self.purchase_receipts = SqlitePurchaseReceiptRepository(self._conn)
        self.supplier_payments = SqliteSupplierPaymentRepository(self._conn)
        self.app_settings = SqliteAppSettingRepository(self._conn)
        self.audit_logs = SqliteAuditLogRepository(self._conn)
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
                if self._conn.in_transaction:
                    self._conn.commit()
            else:
                if self._conn.in_transaction:
                    self._conn.rollback()
        finally:
            self._conn.close()
            self._conn = None

    def commit(self) -> None:
        if self._conn is not None and self._conn.in_transaction:
            self._conn.commit()

    def rollback(self) -> None:
        if self._conn is not None and self._conn.in_transaction:
            self._conn.rollback()
