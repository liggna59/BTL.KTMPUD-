"""White-box unit & repository tests for Dual-Repository (SQLite WAL & SQL Server)."""

from __future__ import annotations

import sqlite3
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from src.core.errors import DELETE_FORBIDDEN_TOKEN, AppError, ErrorCode
from src.core.models import (
    AuditLogDTO,
    CustomerDTO,
    DebtPaymentDTO,
    InvoiceItemRecordDTO,
    InvoiceRecordDTO,
    ProductDTO,
    ProductUnitDTO,
    StockMovementDTO,
)
from src.repositories.sqlite_repo import SqliteUnitOfWork, create_sqlite_connection, init_sqlite_db
from src.repositories.uow import create_uow


def test_sqlite_pragmas_schema_seed_and_decimal_precision(tmp_path: Path) -> None:
    db_path = tmp_path / "quanlybanhang_test.db"
    init_sqlite_db(db_path, apply_seed=True)

    conn = create_sqlite_connection(db_path)
    try:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        fk = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        timeout = conn.execute("PRAGMA busy_timeout;").fetchone()[0]
        assert str(mode).lower() == "wal"
        assert int(fk) == 1
        assert int(timeout) == 5000

        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }
        assert tables == {
            "categories",
            "products",
            "product_units",
            "customers",
            "invoices",
            "invoice_items",
            "stock_movements",
            "debt_payments",
            "suppliers",
            "purchase_receipts",
            "purchase_receipt_items",
            "supplier_payments",
            "app_settings",
            "audit_logs",
        }

        indexes = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'IX_%'"
            ).fetchall()
        }
        assert indexes == {
            "IX_Products_SearchText",
            "IX_Products_StatusStock",
            "IX_Customers_Search",
            "IX_Invoices_DateStatus",
            "IX_Invoices_Customer",
            "IX_InvoiceItems_Invoice",
            "IX_StockMovements_ProductDate",
            "IX_Suppliers_Search",
            "IX_PurchaseReceipts_DateStatus",
            "IX_PurchaseReceipts_Supplier",
            "IX_PurchaseReceiptItems_Receipt",
        }
    finally:
        conn.close()

    with create_uow("sqlite", sqlite_path=db_path) as uow:
        assert isinstance(uow, SqliteUnitOfWork)
        cats = uow.categories.list_all()
        assert len(cats) == 9
        cat_names = {c.name for c in cats}
        assert "Tủ lạnh & Điện lạnh" in cat_names
        assert "Máy giặt & Gia dụng điện tử" in cat_names
        assert "Bếp từ & Thiết bị nhà bếp" in cat_names
        assert "Máy lọc nước & Máy bơm" in cat_names

        hits = uow.products.search("27 pvc")
        assert any(p.sku == "ONG-PVC-27BM" for p in hits)

        # Relational algebra low stock: product 10 has stock_qty=3.00 <= min_stock_alert=5.00
        # Ensure stock_qty=12.00 > 5.00 is NOT returned (guards against TEXT compare bug)
        uow.products.upsert(
            ProductDTO(
                sku="TEST-12",
                category_id=1,
                name="Sản phẩm tồn 12",
                base_unit="cái",
                current_cost=Decimal("1000"),
                selling_price=Decimal("2000"),
                stock_qty=Decimal("12.00"),
                min_stock_alert=Decimal("5.00"),
            )
        )
        low_skus = {p.sku for p in uow.products.list_low_stock()}
        assert "VAN-MH-27" in low_skus
        assert "TEST-12" not in low_skus


def test_sqlite_snapshot_pattern_and_search_benchmark(tmp_path: Path) -> None:
    db_path = tmp_path / "snapshot_bench.db"
    init_sqlite_db(db_path, apply_seed=True)

    with create_uow("sqlite", sqlite_path=db_path) as uow:
        prod = uow.products.get_by_sku("DAY-CAD-2X15")
        assert prod is not None and prod.product_id is not None
        assert prod.current_cost == Decimal("8500.00")

        uow.products.upsert_unit(
            prod.product_id,
            ProductUnitDTO(
                unit_name="Thùng",
                conversion_rate=Decimal("500.00"),
                unit_price=Decimal("5100000"),
            ),
        )

        inv = uow.invoices.create_with_items(
            InvoiceRecordDTO(
                invoice_code="HD-20261215-0001",
                customer_id=2,
                subtotal_amount=Decimal("220000"),
                total_amount=Decimal("220000"),
                paid_amount=Decimal("220000"),
                payment_status="PAID",
                record_status="ACTIVE",
            ),
            [
                InvoiceItemRecordDTO(
                    product_id=prod.product_id,
                    product_name_snapshot=prod.name,
                    unit_name_snapshot="mét",
                    conversion_rate=Decimal("1"),
                    quantity=Decimal("20"),
                    unit_price=Decimal("11000"),
                    cost_price_at_sale=prod.current_cost,
                    line_total=Decimal("220000"),
                )
            ],
        )
        assert inv.invoice_id is not None

        # Change product cost after sale -> historical snapshot MUST remain unchanged
        uow.products.adjust_stock_and_cost(
            prod.product_id,
            new_stock_qty=Decimal("330.00"),
            new_current_cost=Decimal("9900.00"),
        )

    with create_uow("sqlite", sqlite_path=db_path) as uow:
        fetched = uow.invoices.get_by_code("HD-20261215-0001")
        assert fetched is not None
        assert fetched.items[0].cost_price_at_sale == Decimal("8500.00")
        updated_prod = uow.products.get_by_sku("DAY-CAD-2X15")
        assert updated_prod is not None and updated_prod.current_cost == Decimal("9900.00")

    # Benchmark 5,000 products search < 50ms in SQLite
    with SqliteUnitOfWork(db_path) as uow:
        conn = uow.connection
        bulk_rows = [
            (
                f"BULK-{i:04d}",
                2,
                f"Ống nhựa PVC Bình Minh phi {i % 90 + 16} mã {i}",
                f"bulk {i:04d} ong nhua pvc binh minh phi {i % 90 + 16} ma {i}",
                "cây",
                "30000.00",
                "40000",
                "50.00",
                "5.00",
                "ACTIVE",
            )
            for i in range(5000)
        ]
        conn.executemany(
            "INSERT INTO products (sku, category_id, name, search_text, base_unit, "
            "current_cost, selling_price, stock_qty, min_stock_alert, status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            bulk_rows,
        )

    with create_uow("sqlite", sqlite_path=db_path) as uow:
        start = time.perf_counter()
        results = uow.products.search("27 binh minh", limit=15)
        elapsed_ms = (time.perf_counter() - start) * 1000
        assert len(results) == 15
        assert elapsed_ms < 50.0, f"SQLite search took {elapsed_ms:.2f}ms (>= 50ms)"


def test_sqlite_acid_rollback_on_exception(tmp_path: Path) -> None:
    db_path = tmp_path / "rollback_test.db"
    init_sqlite_db(db_path, apply_seed=True)

    with pytest.raises(RuntimeError, match="Simulated failure"):
        with create_uow("sqlite", sqlite_path=db_path) as uow:
            prod = uow.products.get_by_sku("DAY-CAD-2X15")
            cust = uow.customers.get_by_id(2)
            assert prod is not None and prod.product_id is not None
            assert cust is not None and cust.customer_id is not None

            uow.invoices.create_with_items(
                InvoiceRecordDTO(
                    invoice_code="HD-20261215-0099",
                    customer_id=cust.customer_id,
                    subtotal_amount=Decimal("110000"),
                    total_amount=Decimal("110000"),
                    paid_amount=Decimal("0"),
                    payment_status="UNPAID",
                ),
                [
                    InvoiceItemRecordDTO(
                        product_id=prod.product_id,
                        product_name_snapshot=prod.name,
                        unit_name_snapshot="mét",
                        conversion_rate=Decimal("1"),
                        quantity=Decimal("10"),
                        unit_price=Decimal("11000"),
                        cost_price_at_sale=prod.current_cost,
                        line_total=Decimal("110000"),
                    )
                ],
            )
            uow.products.adjust_stock_and_cost(prod.product_id, Decimal("340.00"))
            uow.customers.update_debt(cust.customer_id, Decimal("110000"))
            uow.stock_movements.add(
                StockMovementDTO(
                    product_id=prod.product_id,
                    movement_type="SALE",
                    qty_delta=Decimal("-10"),
                    ref_code="HD-20261215-0099",
                )
            )
            raise RuntimeError("Simulated failure after writes")

    with create_uow("sqlite", sqlite_path=db_path) as uow:
        assert uow.invoices.get_by_code("HD-20261215-0099") is None
        prod_after = uow.products.get_by_sku("DAY-CAD-2X15")
        cust_after = uow.customers.get_by_id(2)
        assert prod_after is not None and prod_after.stock_qty == Decimal("350.00")
        assert cust_after is not None and cust_after.total_debt == Decimal("0")
        assert uow.stock_movements.list_by_product(prod_after.product_id or 1) == []


def test_sqlite_triggers_forbid_delete_on_financial_tables(tmp_path: Path) -> None:
    db_path = tmp_path / "trigger_delete_test.db"
    init_sqlite_db(db_path, apply_seed=True)

    with create_uow("sqlite", sqlite_path=db_path) as uow:
        inv = uow.invoices.create_with_items(
            InvoiceRecordDTO(
                invoice_code="HD-20261215-0002",
                customer_id=2,
                subtotal_amount=Decimal("58000"),
                total_amount=Decimal("58000"),
                paid_amount=Decimal("58000"),
            ),
            [
                InvoiceItemRecordDTO(
                    product_id=7,
                    product_name_snapshot="Bóng đèn LED Bulb Rạng Đông 20W",
                    unit_name_snapshot="cái",
                    conversion_rate=Decimal("1"),
                    quantity=Decimal("1"),
                    unit_price=Decimal("58000"),
                    cost_price_at_sale=Decimal("42000"),
                    line_total=Decimal("58000"),
                )
            ],
        )
        uow.stock_movements.add(
            StockMovementDTO(
                product_id=7,
                movement_type="SALE",
                qty_delta=Decimal("-1"),
                ref_code="HD-20261215-0002",
            )
        )
        uow.audit_logs.add(
            AuditLogDTO(
                action_type="CREATE_INVOICE",
                ref_code="HD-20261215-0002",
                detail_json='{"status": "ACTIVE"}',
            )
        )
        uow.debt_payments.add(
            DebtPaymentDTO(customer_id=3, amount=Decimal("50000"), note="Trả đợt 1")
        )
        uow.app_settings.set("invoice_prefix", "HD")
        assert inv.invoice_id is not None

    conn = create_sqlite_connection(db_path)
    try:
        for table in ("invoices", "invoice_items", "stock_movements", "audit_logs"):
            with pytest.raises(sqlite3.DatabaseError) as exc_info:
                conn.execute(f"DELETE FROM {table}")
            assert DELETE_FORBIDDEN_TOKEN in str(exc_info.value)
    finally:
        conn.close()

    # Verify cancellation uses UPDATE record_status = 'CANCELLED', never DELETE
    with create_uow("sqlite", sqlite_path=db_path) as uow:
        inv_before = uow.invoices.get_by_code("HD-20261215-0002")
        assert inv_before is not None and inv_before.invoice_id is not None
        uow.invoices.update_header_status(inv_before.invoice_id, "CANCELLED")
        inv_after = uow.invoices.get_by_id(inv_before.invoice_id)
        assert inv_after is not None and inv_after.record_status == "CANCELLED"


class _FakeCursor:
    """In-memory fake pyodbc cursor tracking parameterized ? queries."""

    def __init__(self, state: dict[str, Any]) -> None:
        self._state = state
        self.description: list[tuple[str]] = []
        self._rows: list[tuple[Any, ...]] = []
        self.rowcount: int = 0

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> _FakeCursor:
        self._state["queries"].append((sql, params))
        placeholder_count = sql.count("?")
        assert placeholder_count == len(params), (
            f"Placeholder mismatch: {placeholder_count} != {len(params)} in {sql}"
        )
        self._rows = []
        self.description = []

        if "OUTPUT INSERTED." in sql:
            self._state["next_id"] += 1
            self._rows = [(self._state["next_id"],)]
            self.description = [("id",)]
            self.rowcount = 1
        elif sql.startswith("DELETE FROM dbo.invoices"):
            raise PermissionError("The DELETE permission was denied on the object 'invoices'")
        elif "FROM dbo.categories WHERE category_id = ?" in sql:
            self.description = [("category_id",), ("name",), ("description",)]
            self._rows = [(1, "Dây cáp điện", "Mô tả")]
        elif "FROM dbo.customers WHERE customer_id = ?" in sql:
            self.description = [
                ("customer_id",),
                ("full_name",),
                ("search_name",),
                ("phone",),
                ("customer_type",),
                ("tax_code",),
                ("total_debt",),
                ("note",),
            ]
            self._rows = [
                (
                    1,
                    "Anh Hùng",
                    "anh hung",
                    "0912345678",
                    "CONTRACTOR",
                    None,
                    Decimal("0"),
                    None,
                )
            ]
        elif "SELECT COUNT(*) FROM dbo.invoices" in sql:
            self._rows = [(3,)]
        elif "FROM dbo.app_settings WHERE setting_key = ?" in sql:
            self._rows = [("value_1",)]
        else:
            self.rowcount = 1
        return self

    def fetchone(self) -> tuple[Any, ...] | None:
        return self._rows[0] if self._rows else None

    def fetchall(self) -> list[tuple[Any, ...]]:
        return list(self._rows)


class _FakeOdbcConnection:
    """Fake pyodbc connection recording commit/rollback/close lifecycle."""

    def __init__(self, state: dict[str, Any]) -> None:
        self._state = state

    def cursor(self) -> _FakeCursor:
        return _FakeCursor(self._state)

    def commit(self) -> None:
        self._state["commits"] += 1

    def rollback(self) -> None:
        self._state["rollbacks"] += 1

    def close(self) -> None:
        self._state["closed"] += 1


def test_sqlserver_migrations_and_mocked_uow_acid() -> None:
    ddl_sql = Path("db/migrations/sqlserver/001_init_schema.sql").read_text(encoding="utf-8")
    dcl_sql = Path("db/migrations/sqlserver/002_dcl_roles.sql").read_text(encoding="utf-8")

    for table in (
        "dbo.categories",
        "dbo.products",
        "dbo.product_units",
        "dbo.customers",
        "dbo.invoices",
        "dbo.invoice_items",
        "dbo.stock_movements",
        "dbo.debt_payments",
        "dbo.app_settings",
        "dbo.audit_logs",
    ):
        assert f"CREATE TABLE {table}" in ddl_sql

    for idx in (
        "IX_Products_SearchText",
        "IX_Products_StatusStock",
        "IX_Customers_Search",
        "IX_Invoices_DateStatus",
        "IX_Invoices_Customer",
        "IX_InvoiceItems_Invoice",
        "IX_StockMovements_ProductDate",
    ):
        assert idx in ddl_sql

    normalized_dcl = " ".join(dcl_sql.split())
    assert "CREATE ROLE role_pos_runtime" in normalized_dcl
    assert "CREATE ROLE role_backup_operator" in normalized_dcl
    for protected in (
        "dbo.invoices",
        "dbo.invoice_items",
        "dbo.stock_movements",
        "dbo.audit_logs",
    ):
        assert f"DENY DELETE ON OBJECT::{protected} TO role_pos_runtime" in normalized_dcl

    state: dict[str, Any] = {"queries": [], "commits": 0, "rollbacks": 0, "closed": 0, "next_id": 0}
    with create_uow(
        "sqlserver",
        sqlserver_connection_factory=lambda: _FakeOdbcConnection(state),
    ) as uow:
        cust = uow.customers.upsert(CustomerDTO(full_name="Anh Hùng"))
        assert cust.customer_id == 1
        assert uow.invoices.count_for_date_prefix("20261215") == 3
        uow.app_settings.set("store_name", "Minh Đức")

    assert state["commits"] == 1
    assert state["rollbacks"] == 0
    assert state["closed"] == 1

    with pytest.raises(RuntimeError, match="Abort T-SQL"):
        with create_uow(
            "sqlserver",
            sqlserver_connection_factory=lambda: _FakeOdbcConnection(state),
        ) as uow:
            uow.customers.update_debt(1, Decimal("50000"))
            raise RuntimeError("Abort T-SQL")

    assert state["rollbacks"] == 1
    assert state["closed"] == 2

    with pytest.raises(AppError) as exc_info:
        create_uow("postgres")
    assert exc_info.value.code == ErrorCode.ERR_INVALID_INPUT


def test_repositories_use_parameterized_queries_only() -> None:
    """Ensure SQL statements inside src/repositories never interpolate data directly."""
    for repo_file in (
        Path("src/repositories/sqlite_repo.py"),
        Path("src/repositories/sqlserver_repo.py"),
    ):
        content = repo_file.read_text(encoding="utf-8")
        assert "f\"DELETE" not in content
        assert "f\"INSERT" not in content
        assert "f\"UPDATE" not in content
