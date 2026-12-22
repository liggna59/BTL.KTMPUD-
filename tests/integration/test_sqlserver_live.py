"""Live SQL Server 2022 Express LocalDB integration and concurrency tests.

Runs automatically whenever SQL Server LocalDB (or ``SQLSERVER_TEST_CONN_STR``)
is reachable with ``pyodbc``. Set ``REQUIRE_SQLSERVER=1`` (as in CI) to fail
instead of skip when SQL Server is unavailable.
"""

from __future__ import annotations

import os
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from threading import Barrier

import pytest

from src.core.errors import AppError, ErrorCode
from src.core.models import (
    CartItemDTO,
    CategoryDTO,
    CreateInvoiceRequest,
    CustomerDTO,
    ProductDTO,
    ProductUnitDTO,
)
from src.repositories.sqlserver_repo import SqlServerUnitOfWork
from src.repositories.uow import create_uow
from src.services.debt_service import DebtService
from src.services.invoice_service import InvoiceService
from src.services.product_service import ProductService
from src.services.report_tax_service import ReportTaxService

try:
    import pyodbc  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - optional on SQLite-only machines
    pyodbc = None

_DDL_PATH = Path("db/migrations/sqlserver/001_init_schema.sql")
_DCL_PATH = Path("db/migrations/sqlserver/002_dcl_roles.sql")
_DEFAULT_MASTER_CONN = (
    r"Driver={ODBC Driver 17 for SQL Server};"
    r"Server=(localdb)\MSSQLLocalDB;"
    r"Database=master;"
    r"Trusted_Connection=yes;"
)


def _split_batches(sql_text: str) -> list[str]:
    parts = re.split(r"^\s*GO\s*$", sql_text, flags=re.MULTILINE | re.IGNORECASE)
    return [p.strip() for p in parts if p.strip()]


def _master_conn_str() -> str:
    return os.getenv("SQLSERVER_TEST_MASTER_CONN_STR", _DEFAULT_MASTER_CONN)


def _check_sqlserver_available() -> str | None:
    if pyodbc is None:
        return "pyodbc is not installed"
    drivers = pyodbc.drivers()
    if not any("SQL Server" in d for d in drivers):
        return f"No SQL Server ODBC driver installed (found: {drivers})"
    try:
        conn = pyodbc.connect(_master_conn_str(), timeout=3, autocommit=True)
        conn.close()
    except Exception as exc:  # pragma: no cover - depends on host SQL Server state
        return f"SQL Server not reachable: {exc}"
    return None


@pytest.fixture(scope="module")
def sqlserver_db_conn_str() -> str:
    """Create an isolated SQL Server test DB, apply DDL+DCL, and drop on teardown."""
    reason = _check_sqlserver_available()
    if reason is not None:
        if os.getenv("REQUIRE_SQLSERVER") == "1":
            pytest.fail(f"REQUIRE_SQLSERVER=1 but SQL Server unavailable: {reason}")
        pytest.skip(reason)

    assert pyodbc is not None
    db_name = f"QuanLyBanHang_CI_{uuid.uuid4().hex[:8]}"
    master_conn = _master_conn_str()
    test_conn = re.sub(r"Database=[^;]+", f"Database={db_name}", master_conn, flags=re.IGNORECASE)

    master = pyodbc.connect(master_conn, autocommit=True)
    try:
        cur = master.cursor()
        for sql_file in (_DDL_PATH, _DCL_PATH):
            sql = sql_file.read_text(encoding="utf-8").replace("QuanLyBanHangDB", db_name)
            for batch in _split_batches(sql):
                cur.execute(batch)
                while cur.nextset():
                    pass
    finally:
        master.close()

    try:
        yield test_conn
    finally:
        cleanup = pyodbc.connect(master_conn, autocommit=True)
        try:
            ccur = cleanup.cursor()
            ccur.execute(
                f"IF DB_ID('{db_name}') IS NOT NULL BEGIN "
                f"ALTER DATABASE [{db_name}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; "
                f"DROP DATABASE [{db_name}]; END"
            )
        finally:
            cleanup.close()


def _make_uow_factory(conn_str: str):
    def _factory() -> SqlServerUnitOfWork:
        uow = create_uow("sqlserver", sqlserver_conn_str=conn_str)
        assert isinstance(uow, SqlServerUnitOfWork)
        return uow

    return _factory


def test_sqlserver_schema_and_dcl_deny_delete(sqlserver_db_conn_str: str) -> None:
    """Verify 10 tables, 7 dbo indexes, and DCL DENY DELETE on 4 history tables."""
    assert pyodbc is not None
    conn = pyodbc.connect(sqlserver_db_conn_str, autocommit=True)
    try:
        cur = conn.cursor()
        cur.execute("SELECT name FROM sys.tables ORDER BY name")
        tables = [r[0] for r in cur.fetchall()]
        assert tables == sorted(
            [
                "app_settings",
                "audit_logs",
                "categories",
                "customers",
                "debt_payments",
                "invoice_items",
                "invoices",
                "product_units",
                "products",
                "stock_movements",
            ]
        )

        cur.execute(
            "SELECT name FROM sys.indexes "
            "WHERE name LIKE 'IX_%' AND OBJECT_SCHEMA_NAME(object_id) = 'dbo' ORDER BY name"
        )
        indexes = [r[0] for r in cur.fetchall()]
        assert indexes == [
            "IX_Customers_Search",
            "IX_InvoiceItems_Invoice",
            "IX_Invoices_Customer",
            "IX_Invoices_DateStatus",
            "IX_Products_SearchText",
            "IX_Products_StatusStock",
            "IX_StockMovements_ProductDate",
        ]

        cur.execute(
            "IF DATABASE_PRINCIPAL_ID('ci_pos_runtime') IS NOT NULL DROP USER ci_pos_runtime;"
        )
        cur.execute("CREATE USER ci_pos_runtime WITHOUT LOGIN;")
        cur.execute("ALTER ROLE role_pos_runtime ADD MEMBER ci_pos_runtime;")
        cur.execute("EXECUTE AS USER = 'ci_pos_runtime';")
        try:
            for tbl in ("invoices", "invoice_items", "stock_movements", "audit_logs"):
                with pytest.raises(pyodbc.ProgrammingError, match="DELETE permission was denied"):
                    cur.execute(f"DELETE FROM dbo.{tbl} WHERE 1 = 0;")
        finally:
            cur.execute("REVERT;")
            cur.execute("DROP USER ci_pos_runtime;")
    finally:
        conn.close()


def test_sqlserver_f1_f5_acid_rollback_and_fifo(sqlserver_db_conn_str: str) -> None:
    """Exercise F4, F1, rollback, F5 (-R1/overwrite/cancel), and F3 FIFO on live SQL Server."""
    uow_factory = _make_uow_factory(sqlserver_db_conn_str)
    with uow_factory() as uow:
        cat = uow.categories.create(CategoryDTO(name="Dây cáp điện", description="Live test"))
        cust = uow.customers.upsert(
            CustomerDTO(
                full_name="Anh Hùng Thợ Điện",
                phone="0912345678",
                customer_type="CONTRACTOR",
            )
        )
        uow.app_settings.set("store_name", "Cửa hàng Tuyên Ninh")
        assert uow.app_settings.get("store_name") == "Cửa hàng Tuyên Ninh"
    assert cat.category_id is not None and cust.customer_id is not None

    prod_svc = ProductService(uow_factory)
    prod = prod_svc.upsert_product(
        ProductDTO(
            sku="SQL-CAD-2X15",
            category_id=cat.category_id,
            name="Dây điện Cadisun 2x1.5 (Đỏ)",
            base_unit="mét",
            current_cost=Decimal("8500.00"),
            selling_price=Decimal("11000.00"),
            stock_qty=Decimal("200.00"),
            min_stock_alert=Decimal("20.00"),
            units=(
                ProductUnitDTO(
                    unit_name="Cuộn",
                    conversion_rate=Decimal("100"),
                    unit_price=Decimal("1050000"),
                ),
            ),
        )
    )
    assert prod.product_id is not None
    assert len(prod_svc.search_products("cadisun 2x15")) == 1

    prod_svc.import_stock(
        prod.product_id,
        Decimal("1"),
        Decimal("900000"),
        unit_name="Cuộn",
        conversion_rate=Decimal("100"),
        note="Lô SQL Server",
    )
    reloaded = prod_svc.get_product(prod.product_id)
    assert reloaded is not None and reloaded.stock_qty == Decimal("300.00")
    expected_cost = (
        (Decimal("200") * Decimal("8500") + Decimal("100") * Decimal("9000")) / Decimal("300")
    ).quantize(Decimal("0.01"))
    assert reloaded.current_cost == expected_cost

    inv_svc = InvoiceService(uow_factory, exporter=None)
    sale_dt = datetime(2026, 12, 22, 10, 0, 0)
    res = inv_svc.create_invoice(
        CreateInvoiceRequest(
            customer_id=cust.customer_id,
            paid_amount=Decimal("500000"),
            export_format="none",
            note="Live SQL Server ACID",
            items=(
                CartItemDTO(
                    product_id=prod.product_id,
                    sku=prod.sku,
                    product_name=prod.name,
                    unit_name="Cuộn",
                    conversion_rate=Decimal("100"),
                    quantity=Decimal("1"),
                    unit_price=Decimal("1050000"),
                ),
            ),
        ),
        created_at=sale_dt,
    )
    assert res.invoice.invoice_code == "HD-20261222-0001"
    assert res.invoice.payment_status == "PARTIAL"
    assert res.invoice.items[0].cost_price_at_sale == expected_cost
    assert res.invoice.invoice_id is not None

    with pytest.raises(AppError) as exc_debt:
        inv_svc.create_invoice(
            CreateInvoiceRequest(
                customer_id=None,
                paid_amount=Decimal("0"),
                export_format="none",
                items=(
                    CartItemDTO(
                        product_id=prod.product_id,
                        sku=prod.sku,
                        product_name=prod.name,
                        unit_name="mét",
                        conversion_rate=Decimal("1"),
                        quantity=Decimal("5"),
                        unit_price=Decimal("11000"),
                    ),
                ),
            ),
            created_at=sale_dt,
        )
    assert exc_debt.value.code == ErrorCode.ERR_DEBT_NO_CUSTOMER

    with pytest.raises(RuntimeError, match="forced rollback"):
        with uow_factory() as uow:
            uow.customers.update_debt(cust.customer_id, Decimal("9999999"))
            raise RuntimeError("forced rollback")
    with uow_factory() as uow:
        after_rb = uow.customers.get_by_id(cust.customer_id)
        assert after_rb is not None and after_rb.total_debt == Decimal("550000.00")

    rev = inv_svc.edit_revision(
        res.invoice.invoice_id,
        CreateInvoiceRequest(
            customer_id=cust.customer_id,
            paid_amount=Decimal("1000000"),
            export_format="none",
            note="Đổi sang 120 mét",
            items=(
                CartItemDTO(
                    product_id=prod.product_id,
                    sku=prod.sku,
                    product_name=prod.name,
                    unit_name="mét",
                    conversion_rate=Decimal("1"),
                    quantity=Decimal("120"),
                    unit_price=Decimal("11000"),
                ),
            ),
        ),
        reason="Sửa số lượng",
    )
    assert rev.invoice.invoice_code == "HD-20261222-0001-R1"
    assert rev.invoice.invoice_id is not None

    debt_svc = DebtService(uow_factory)
    pay = debt_svc.pay_debt_fifo(cust.customer_id, Decimal("200000"), note="Trả đợt 1")
    assert pay.customer.total_debt == Decimal("120000.00")

    tax_svc = ReportTaxService(uow_factory)
    summary = tax_svc.get_profit_summary(datetime(2026, 12, 1), datetime(2027, 1, 1))
    assert summary.active_invoice_count == 1
    assert summary.total_revenue == Decimal("1320000.00")

    ow = inv_svc.edit_overwrite(
        rev.invoice.invoice_id,
        CreateInvoiceRequest(
            customer_id=cust.customer_id,
            paid_amount=Decimal("1200000"),
            export_format="none",
            note="Lưu đè 110 mét",
            items=(
                CartItemDTO(
                    product_id=prod.product_id,
                    sku=prod.sku,
                    product_name=prod.name,
                    unit_name="mét",
                    conversion_rate=Decimal("1"),
                    quantity=Decimal("110"),
                    unit_price=Decimal("11000"),
                ),
            ),
        ),
    )
    assert ow.invoice.total_amount == Decimal("1210000.00")

    cancelled = inv_svc.cancel_invoice(rev.invoice.invoice_id, reason="Kiểm thử hủy mềm")
    assert cancelled.record_status == "CANCELLED"


def test_sqlserver_concurrent_checkouts_no_lost_updates(sqlserver_db_conn_str: str) -> None:
    """Five simultaneous sessions selling the same SKU must stay strictly consistent."""
    uow_factory = _make_uow_factory(sqlserver_db_conn_str)
    with uow_factory() as uow:
        cat = uow.categories.create(CategoryDTO(name="Ống nước Concurrency"))
        cust = uow.customers.upsert(
            CustomerDTO(full_name="Thợ Concurrent", phone="0900111222", customer_type="CONTRACTOR")
        )
    assert cat.category_id is not None and cust.customer_id is not None

    prod_svc = ProductService(uow_factory)
    prod = prod_svc.upsert_product(
        ProductDTO(
            sku="CONC-ONG-27",
            category_id=cat.category_id,
            name="Ống nhựa PVC phi 27 (concurrency)",
            base_unit="cây",
            current_cost=Decimal("30000.00"),
            selling_price=Decimal("45000.00"),
            stock_qty=Decimal("100.00"),
            min_stock_alert=Decimal("5.00"),
        )
    )
    assert prod.product_id is not None

    workers = 5
    qty_each = Decimal("2")
    unit_price = Decimal("45000")
    paid_each = Decimal("40000")
    debt_each = qty_each * unit_price - paid_each
    sale_dt = datetime(2026, 12, 23, 9, 0, 0)
    barrier = Barrier(workers)

    def _checkout(_: int) -> str:
        inv_svc = InvoiceService(uow_factory, exporter=None)
        barrier.wait(timeout=10)
        res = inv_svc.create_invoice(
            CreateInvoiceRequest(
                customer_id=cust.customer_id,
                paid_amount=paid_each,
                export_format="none",
                items=(
                    CartItemDTO(
                        product_id=prod.product_id,
                        sku=prod.sku,
                        product_name=prod.name,
                        unit_name="cây",
                        conversion_rate=Decimal("1"),
                        quantity=qty_each,
                        unit_price=unit_price,
                    ),
                ),
            ),
            created_at=sale_dt,
        )
        return res.invoice.invoice_code

    with ThreadPoolExecutor(max_workers=workers) as pool:
        codes = list(pool.map(_checkout, range(workers)))

    assert len(set(codes)) == workers, f"Duplicate invoice codes generated: {codes}"
    reloaded = prod_svc.get_product(prod.product_id)
    assert reloaded is not None
    assert reloaded.stock_qty == Decimal("100.00") - qty_each * workers
    with uow_factory() as uow:
        c_after = uow.customers.get_by_id(cust.customer_id)
        assert c_after is not None
        assert c_after.total_debt == debt_each * workers
