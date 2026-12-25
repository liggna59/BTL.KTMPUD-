"""Abstract Repository interfaces (Ports) and Unit of Work contract."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from decimal import Decimal
from types import TracebackType
from typing import Literal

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


class ICategoryRepository(ABC):
    """Data access contract for product categories."""

    @abstractmethod
    def list_all(self) -> list[CategoryDTO]:
        """Return all categories ordered by name."""

    @abstractmethod
    def get_by_id(self, category_id: int) -> CategoryDTO | None:
        """Fetch category by primary key."""

    @abstractmethod
    def create(self, category: CategoryDTO) -> CategoryDTO:
        """Insert a new category and return it with assigned category_id."""


class IProductRepository(ABC):
    """Data access contract for products and alternative units."""

    @abstractmethod
    def get_by_id(self, product_id: int) -> ProductDTO | None:
        """Fetch product with its alternative selling/import units."""

    @abstractmethod
    def get_by_sku(self, sku: str) -> ProductDTO | None:
        """Fetch product by unique SKU."""

    @abstractmethod
    def search(self, query: str, limit: int = 15, active_only: bool = True) -> list[ProductDTO]:
        """Search products by accent-free token matching."""

    @abstractmethod
    def list_low_stock(self) -> list[ProductDTO]:
        """Return ACTIVE products where ``stock_qty <= min_stock_alert``."""

    @abstractmethod
    def upsert(self, product: ProductDTO) -> ProductDTO:
        """Insert or update a product and return the persisted record."""

    @abstractmethod
    def upsert_unit(self, product_id: int, unit: ProductUnitDTO) -> ProductUnitDTO:
        """Insert or update an alternative unit conversion for a product."""

    @abstractmethod
    def adjust_stock_and_cost(
        self,
        product_id: int,
        new_stock_qty: Decimal,
        new_current_cost: Decimal | None = None,
    ) -> None:
        """Update stock_qty (and optionally current_cost) in base unit."""


class ICustomerRepository(ABC):
    """Data access contract for retail customers and contractors."""

    @abstractmethod
    def get_by_id(self, customer_id: int) -> CustomerDTO | None:
        """Fetch customer by primary key."""

    @abstractmethod
    def search(self, query: str, limit: int = 20) -> list[CustomerDTO]:
        """Search customers by accent-free name or phone."""

    @abstractmethod
    def upsert(self, customer: CustomerDTO) -> CustomerDTO:
        """Insert or update customer metadata."""

    @abstractmethod
    def update_debt(self, customer_id: int, new_total_debt: Decimal) -> None:
        """Update total_debt for a customer."""


class IInvoiceRepository(ABC):
    """Data access contract for invoices and snapshot line items."""

    @abstractmethod
    def get_by_id(self, invoice_id: int) -> InvoiceRecordDTO | None:
        """Fetch invoice header together with its line items."""

    @abstractmethod
    def get_by_code(self, invoice_code: str) -> InvoiceRecordDTO | None:
        """Fetch invoice header and items by unique invoice_code."""

    @abstractmethod
    def count_for_date_prefix(self, date_yyyymmdd: str) -> int:
        """Count base invoices created for a given ``YYYYMMDD`` date."""

    @abstractmethod
    def create_with_items(
        self,
        invoice: InvoiceRecordDTO,
        items: list[InvoiceItemRecordDTO],
    ) -> InvoiceRecordDTO:
        """Insert invoice header and snapshot line items, returning persisted DTO."""

    @abstractmethod
    def update_header_status(
        self,
        invoice_id: int,
        record_status: RecordStatus,
        payment_status: PaymentStatus | None = None,
        paid_amount: Decimal | None = None,
    ) -> None:
        """Update invoice record_status and optional payment fields (never DELETE)."""

    @abstractmethod
    def overwrite_with_items(
        self,
        invoice: InvoiceRecordDTO,
        items: list[InvoiceItemRecordDTO],
    ) -> InvoiceRecordDTO:
        """Update invoice header and line items in-place without DELETE."""

    @abstractmethod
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
        """Search invoice headers by code, customer, product, date window, or status."""

    @abstractmethod
    def list_active_with_items(
        self,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> list[InvoiceRecordDTO]:
        """Return ACTIVE invoices with line items populated, ordered oldest-first."""

    @abstractmethod
    def list_by_customer(
        self,
        customer_id: int,
        *,
        record_status: RecordStatus | None = "ACTIVE",
    ) -> list[InvoiceRecordDTO]:
        """Return invoices for a customer, optionally filtered by record_status."""

    @abstractmethod
    def list_unpaid_by_customer_fifo(self, customer_id: int) -> list[InvoiceRecordDTO]:
        """Return ACTIVE UNPAID/PARTIAL invoices for a customer ordered oldest-first (FIFO)."""


class IStockMovementRepository(ABC):
    """Data access contract for append-only stock movement ledger."""

    @abstractmethod
    def add(self, movement: StockMovementDTO) -> StockMovementDTO:
        """Append a stock movement entry."""

    @abstractmethod
    def list_by_product(self, product_id: int, limit: int = 100) -> list[StockMovementDTO]:
        """Return recent movements for a product."""


class IDebtPaymentRepository(ABC):
    """Data access contract for customer debt installment payments."""

    @abstractmethod
    def add(self, payment: DebtPaymentDTO) -> DebtPaymentDTO:
        """Record a debt installment payment."""

    @abstractmethod
    def list_by_customer(self, customer_id: int, limit: int = 100) -> list[DebtPaymentDTO]:
        """Return debt payment history for a customer."""


class IAppSettingRepository(ABC):
    """Data access contract for key-value application settings."""

    @abstractmethod
    def get(self, key: str) -> str | None:
        """Fetch setting value by key."""

    @abstractmethod
    def set(self, key: str, value: str) -> None:
        """Insert or update a setting value."""

    @abstractmethod
    def get_all(self) -> dict[str, str]:
        """Return all persisted settings as a dictionary."""


class IAuditLogRepository(ABC):
    """Data access contract for append-only audit logs."""

    @abstractmethod
    def add(self, log: AuditLogDTO) -> AuditLogDTO:
        """Append an audit log entry."""

    @abstractmethod
    def list_recent(self, limit: int = 100) -> list[AuditLogDTO]:
        """Return recent audit log entries."""


class ISupplierRepository(ABC):
    """Data access contract for suppliers and accounts payable."""

    @abstractmethod
    def get_by_id(self, supplier_id: int) -> SupplierDTO | None:
        """Fetch supplier by primary key."""

    @abstractmethod
    def search(self, query: str = "", limit: int = 100) -> list[SupplierDTO]:
        """Search suppliers by accent-free name or phone."""

    @abstractmethod
    def upsert(self, supplier: SupplierDTO) -> SupplierDTO:
        """Insert or update supplier metadata."""

    @abstractmethod
    def update_payable(self, supplier_id: int, new_total_payable: Decimal) -> None:
        """Update total_payable for a supplier."""


class IPurchaseReceiptRepository(ABC):
    """Data access contract for supplier purchase receipts and line items."""

    @abstractmethod
    def get_by_id(self, receipt_id: int) -> PurchaseReceiptRecordDTO | None:
        """Fetch purchase receipt header with line items."""

    @abstractmethod
    def count_for_date_prefix(self, date_yyyymmdd: str) -> int:
        """Count purchase receipts created on ``YYYYMMDD``."""

    @abstractmethod
    def create_with_items(
        self,
        receipt: PurchaseReceiptRecordDTO,
        items: list[PurchaseReceiptItemRecordDTO],
    ) -> PurchaseReceiptRecordDTO:
        """Insert purchase receipt header and line items."""

    @abstractmethod
    def update_payment(
        self,
        receipt_id: int,
        paid_amount: Decimal,
        payment_status: PaymentStatus,
    ) -> None:
        """Update paid_amount and payment_status after FIFO supplier payment."""

    @abstractmethod
    def update_record_status(
        self,
        receipt_id: int,
        record_status: Literal["ACTIVE", "CANCELLED"],
    ) -> None:
        """Update purchase receipt record_status without physical DELETE."""

    @abstractmethod
    def list_recent(
        self,
        supplier_id: int | None = None,
        limit: int = 100,
    ) -> list[PurchaseReceiptRecordDTO]:
        """Return recent purchase receipts, optionally filtered by supplier."""

    @abstractmethod
    def list_unpaid_by_supplier_fifo(
        self,
        supplier_id: int,
    ) -> list[PurchaseReceiptRecordDTO]:
        """Return ACTIVE UNPAID/PARTIAL purchase receipts oldest-first (FIFO)."""


class ISupplierPaymentRepository(ABC):
    """Data access contract for supplier debt installment payments."""

    @abstractmethod
    def add(self, payment: SupplierPaymentDTO) -> SupplierPaymentDTO:
        """Record a supplier payment installment."""

    @abstractmethod
    def list_by_supplier(
        self,
        supplier_id: int,
        limit: int = 100,
    ) -> list[SupplierPaymentDTO]:
        """Return payment history for a supplier."""


class IUnitOfWork(ABC):
    """ACID Unit of Work abstracting SQL Server LocalDB and SQLite WAL transactions."""

    categories: ICategoryRepository
    products: IProductRepository
    customers: ICustomerRepository
    invoices: IInvoiceRepository
    stock_movements: IStockMovementRepository
    debt_payments: IDebtPaymentRepository
    suppliers: ISupplierRepository
    purchase_receipts: IPurchaseReceiptRepository
    supplier_payments: ISupplierPaymentRepository
    app_settings: IAppSettingRepository
    audit_logs: IAuditLogRepository

    @abstractmethod
    def __enter__(self) -> IUnitOfWork:
        """Open connection/session and start ACID transaction."""

    @abstractmethod
    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Commit on clean exit or rollback on exception, then release resources."""

    @abstractmethod
    def commit(self) -> None:
        """Explicitly commit current transaction."""

    @abstractmethod
    def rollback(self) -> None:
        """Explicitly roll back current transaction."""
