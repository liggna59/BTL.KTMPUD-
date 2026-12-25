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
    CreatePurchaseReceiptRequest,
    CustomerDTO,
    ProductDTO,
    ProductUnitDTO,
    PurchaseCartItemDTO,
    SupplierDTO,
)
from src.repositories.sqlserver_repo import SqlServerUnitOfWork
from src.repositories.uow import create_uow
from src.services.debt_service import DebtService
from src.services.invoice_service import InvoiceService
from src.services.product_service import ProductService
from src.services.purchase_service import PurchaseService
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
    """Verify 14 tables, 11 dbo indexes, and DCL DENY DELETE on 7 history tables."""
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
                "purchase_receipt_items",
                "purchase_receipts",
                "stock_movements",
                "supplier_payments",
                "suppliers",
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
            "IX_PurchaseReceiptItems_Receipt",
            "IX_PurchaseReceipts_DateStatus",
            "IX_PurchaseReceipts_Supplier",
            "IX_StockMovements_ProductDate",
            "IX_Suppliers_Search",
        ]

        cur.execute(
            "IF DATABASE_PRINCIPAL_ID('ci_pos_runtime') IS NOT NULL DROP USER ci_pos_runtime;"
        )
        cur.execute("CREATE USER ci_pos_runtime WITHOUT LOGIN;")
        cur.execute("ALTER ROLE role_pos_runtime ADD MEMBER ci_pos_runtime;")
        cur.execute("EXECUTE AS USER = 'ci_pos_runtime';")
        try:
            for tbl in (
                "invoices",
                "invoice_items",
                "stock_movements",
                "purchase_receipts",
                "purchase_receipt_items",
                "supplier_payments",
                "audit_logs",
            ):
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


def test_sqlserver_purchase_receipt_and_supplier_payable_fifo(sqlserver_db_conn_str: str) -> None:
    """Verify multi-item purchase receipt, avg cost, and FIFO supplier payable on SQL Server."""
    uow_factory = _make_uow_factory(sqlserver_db_conn_str)
    prod_svc = ProductService(uow_factory)
    purch_svc = PurchaseService(uow_factory)

    with uow_factory() as uow:
        cat = uow.categories.create(CategoryDTO(name="Vật tư Nhập kho NCC"))
    assert cat.category_id is not None

    prod = prod_svc.upsert_product(
        ProductDTO(
            sku="IMP-CAD-2X25",
            category_id=cat.category_id,
            name="Dây Cadisun 2x2.5 Nhập kho",
            base_unit="mét",
            current_cost=Decimal("10000.00"),
            selling_price=Decimal("15000.00"),
            stock_qty=Decimal("100.00"),
        )
    )
    assert prod.product_id is not None

    sup = purch_svc.upsert_supplier(
        SupplierDTO(
            name="Tổng kho Cadisun Nghệ An",
            phone="02383888111",
            address="TP. Vinh, Nghệ An",
            tax_code="2901234567",
        )
    )
    assert sup.supplier_id is not None

    # Receipt 1: 1 Cuộn (100m) @ 1,300,000 đ (13,000 đ/m), pay 500,000 -> owe 800,000
    r1 = purch_svc.create_purchase_receipt(
        CreatePurchaseReceiptRequest(
            supplier_id=sup.supplier_id,
            paid_amount=Decimal("500000"),
            note="Lô 1",
            items=(
                PurchaseCartItemDTO(
                    product_id=prod.product_id,
                    product_name=prod.name,
                    unit_name="Cuộn",
                    conversion_rate=Decimal("100"),
                    quantity=Decimal("1"),
                    import_unit_cost=Decimal("1300000"),
                ),
            ),
        ),
        now=datetime(2026, 12, 23, 8, 0, 0),
    )
    assert r1.receipt_code.startswith("PN-20261223-")
    assert r1.payment_status == "PARTIAL"

    # Weighted avg: (100*10000 + 100*13000) / 200 = 11500.00
    p_after = prod_svc.get_product(prod.product_id)
    assert p_after is not None
    assert p_after.stock_qty == Decimal("200.00")
    assert p_after.current_cost == Decimal("11500.00")

    # Receipt 2: 50m @ 12,000 đ = 600,000 đ, unpaid -> total payable = 800,000 + 600,000 = 1,400,000
    r2 = purch_svc.create_purchase_receipt(
        CreatePurchaseReceiptRequest(
            supplier_id=sup.supplier_id,
            paid_amount=Decimal("0"),
            note="Lô 2",
            items=(
                PurchaseCartItemDTO(
                    product_id=prod.product_id,
                    product_name=prod.name,
                    unit_name="mét",
                    conversion_rate=Decimal("1"),
                    quantity=Decimal("50"),
                    import_unit_cost=Decimal("12000"),
                ),
            ),
        ),
        now=datetime(2026, 12, 23, 9, 0, 0),
    )
    assert r2.payment_status == "UNPAID"

    sup_mid = purch_svc.get_supplier(sup.supplier_id)
    assert sup_mid is not None
    assert sup_mid.total_payable == Decimal("1400000.00")

    # Overpay rejected with ERR_DEBT_OVERPAY
    with pytest.raises(AppError) as exc_info:
        purch_svc.record_supplier_payment(sup.supplier_id, Decimal("2000000"))
    assert exc_info.value.code == ErrorCode.ERR_DEBT_OVERPAY

    # Pay 1,000,000 FIFO -> r1 (800,000) PAID + r2 (200,000) PARTIAL -> remaining 400,000
    pay_res = purch_svc.record_supplier_payment(sup.supplier_id, Decimal("1000000"), note="CK BIDV")
    assert pay_res.remaining_payable == Decimal("400000")
    assert len(pay_res.allocations) == 2
    assert pay_res.allocations[0].receipt_code == r1.receipt_code
    assert pay_res.allocations[0].new_payment_status == "PAID"
    assert pay_res.allocations[1].receipt_code == r2.receipt_code
    assert pay_res.allocations[1].new_payment_status == "PARTIAL"
    assert pay_res.allocations[1].applied_amount == Decimal("200000")

    # Soft-cancel r2 (no DELETE!) -> stock -50m, supplier payable reduced by remaining 400,000 -> 0
    assert r2.receipt_id is not None
    cancelled = purch_svc.cancel_purchase_receipt(r2.receipt_id, reason="Trả lại lô lỗi")
    assert cancelled.record_status == "CANCELLED"
    p_cancelled = prod_svc.get_product(prod.product_id)
    assert p_cancelled is not None
    assert p_cancelled.stock_qty == Decimal("200.00")
    sup_final = purch_svc.get_supplier(sup.supplier_id)
    assert sup_final is not None
    assert sup_final.total_payable == Decimal("0.00")

    # Warehouse physical count / adjustment (ADJUST) + Stock Card ledger check
    adj = prod_svc.reconcile_stock_count(
        prod.product_id, Decimal("195.00"), reason="Kiểm kê cuối tháng"
    )
    assert adj.qty_delta == Decimal("-5.00")
    assert adj.product.stock_qty == Decimal("195.00")
    card = prod_svc.list_stock_movements(prod.product_id, limit=20)
    assert any(m.movement_type == "ADJUST" and m.qty_delta == Decimal("-5.00") for m in card)
    assert any(m.movement_type == "IMPORT" and m.ref_code == r1.receipt_code for m in card)


def test_warehouse_and_supplier_excel_exports(sqlserver_db_conn_str: str, tmp_path: Path) -> None:
    """Verify inventory valuation, purchase receipt, and supplier statement Excel exports."""
    uow_factory = _make_uow_factory(sqlserver_db_conn_str)
    prod_svc = ProductService(uow_factory)
    purch_svc = PurchaseService(uow_factory)

    inv_xlsx, warn1 = prod_svc.export_inventory_excel(tmp_path / "ton_kho.xlsx", include_cost=True)
    assert warn1 is None and inv_xlsx.exists() and inv_xlsx.stat().st_size > 1000

    receipts = purch_svc.list_purchase_receipts(limit=5)
    assert receipts and receipts[0].receipt_id is not None
    rc_xlsx, warn2 = purch_svc.export_purchase_receipt_excel(
        receipts[0].receipt_id, tmp_path / "phieu_nhap.xlsx"
    )
    assert warn2 is None and rc_xlsx.exists() and rc_xlsx.stat().st_size > 1000

    st_xlsx, warn3 = purch_svc.export_supplier_statement_excel(
        receipts[0].supplier_id, tmp_path / "doi_chieu_ncc.xlsx"
    )
    assert warn3 is None and st_xlsx.exists() and st_xlsx.stat().st_size > 1000
