"""Immutable Pydantic v2 DTOs and strict boundary validators."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from src.core.pricing import (
    InvoiceTotals,
    calc_invoice_totals,
    calc_line_total,
    convert_to_base_qty,
    ensure_decimal,
)
from src.core.text_normalizer import normalize_vi_search

InvoiceExportFormat = Literal["docx", "xlsx", "both", "none"]
ProductStatus = Literal["ACTIVE", "OUT_OF_STOCK", "DISCONTINUED"]
CustomerType = Literal["RETAIL", "CONTRACTOR"]
PaymentStatus = Literal["PAID", "PARTIAL", "UNPAID"]
RecordStatus = Literal["ACTIVE", "REPLACED", "CANCELLED"]
MovementType = Literal["IMPORT", "SALE", "ADJUST", "INVOICE_EDIT", "INVOICE_CANCEL"]


def _parse_strict_decimal(value: object) -> Decimal:
    """Reject float/bool explicitly at Pydantic boundaries before converting to Decimal."""
    if isinstance(value, bool):
        raise ValueError("Không chấp nhận kiểu bool cho trường số Decimal.")
    if isinstance(value, float):
        raise ValueError("Cấm dùng kiểu float cho tiền tệ/số lượng; hãy truyền Decimal hoặc str.")
    if isinstance(value, (Decimal, int, str)):
        return ensure_decimal(value)
    raise ValueError(f"Kiểu dữ liệu số không hợp lệ: {type(value).__name__}")


StrictDecimal = Annotated[Decimal, BeforeValidator(_parse_strict_decimal)]


class CategoryDTO(BaseModel):
    """Product category DTO mapped to ``categories``."""

    model_config = ConfigDict(frozen=True)

    category_id: int | None = None
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=255)


class ProductUnitDTO(BaseModel):
    """Alternative selling/import unit conversion DTO mapped to ``product_units``."""

    model_config = ConfigDict(frozen=True)

    unit_id: int | None = None
    product_id: int | None = None
    unit_name: str = Field(min_length=1, max_length=30)
    conversion_rate: StrictDecimal = Field(gt=Decimal("0"))
    unit_price: StrictDecimal = Field(ge=Decimal("0"))


class ProductDTO(BaseModel):
    """Product master DTO mapped to ``products``."""

    model_config = ConfigDict(frozen=True)

    product_id: int | None = None
    sku: str = Field(min_length=1, max_length=50)
    category_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=200)
    search_text: str = Field(default="", max_length=255)
    base_unit: str = Field(min_length=1, max_length=30)
    current_cost: StrictDecimal = Field(ge=Decimal("0"))
    selling_price: StrictDecimal = Field(ge=Decimal("0"))
    stock_qty: StrictDecimal = Field(default=Decimal("0"))
    min_stock_alert: StrictDecimal = Field(default=Decimal("5"), ge=Decimal("0"))
    location_note: str | None = Field(default=None, max_length=100)
    status: ProductStatus = "ACTIVE"
    updated_at: datetime | None = None
    units: tuple[ProductUnitDTO, ...] = ()

    @model_validator(mode="after")
    def ensure_search_text(self) -> ProductDTO:
        """Auto-populate accent-free ``search_text`` when omitted."""
        if not self.search_text.strip():
            computed = normalize_vi_search(f"{self.sku} {self.name}")
            object.__setattr__(self, "search_text", computed[:255])
        return self


class CustomerDTO(BaseModel):
    """Customer / contractor DTO mapped to ``customers``."""

    model_config = ConfigDict(frozen=True)

    customer_id: int | None = None
    full_name: str = Field(min_length=1, max_length=150)
    search_name: str = Field(default="", max_length=150)
    phone: str | None = Field(default=None, max_length=20)
    customer_type: CustomerType = "RETAIL"
    tax_code: str | None = Field(default=None, max_length=30)
    total_debt: StrictDecimal = Field(default=Decimal("0"), ge=Decimal("0"))
    note: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def ensure_search_name(self) -> CustomerDTO:
        """Auto-populate accent-free ``search_name`` when omitted."""
        if not self.search_name.strip():
            computed = normalize_vi_search(self.full_name)
            object.__setattr__(self, "search_name", computed[:150])
        return self


class CartItemDTO(BaseModel):
    """Immutable cart item snapshot for POS operations and Undo/Redo stack."""

    model_config = ConfigDict(frozen=True)

    product_id: int = Field(gt=0)
    sku: str = Field(min_length=1, max_length=50)
    product_name: str = Field(min_length=1, max_length=200)
    unit_name: str = Field(min_length=1, max_length=30)
    conversion_rate: StrictDecimal = Field(default=Decimal("1"), gt=Decimal("0"))
    quantity: StrictDecimal = Field(gt=Decimal("0"))
    unit_price: StrictDecimal = Field(ge=Decimal("0"))
    ref_cost_base: StrictDecimal = Field(default=Decimal("0"), ge=Decimal("0"))

    @property
    def duplicate_key(self) -> tuple[int, str]:
        """Composite key ``(product_id, unit_name)`` for duplicate-item detection."""
        return (self.product_id, self.unit_name.strip().lower())

    @property
    def base_qty(self) -> Decimal:
        """Quantity converted to the product's base unit."""
        return convert_to_base_qty(self.quantity, self.conversion_rate)

    @property
    def line_total(self) -> Decimal:
        """Line total rounded to whole VND."""
        return calc_line_total(self.quantity, self.unit_price)


class CartState(BaseModel):
    """Immutable POS cart state stored on ``UndoRedoStack``."""

    model_config = ConfigDict(frozen=True)

    items: tuple[CartItemDTO, ...] = ()
    customer_id: int | None = None
    discount_amount: StrictDecimal = Field(default=Decimal("0"), ge=Decimal("0"))
    vat_rate: StrictDecimal = Field(default=Decimal("0"), ge=Decimal("0"), le=Decimal("100"))
    note: str = Field(default="", max_length=255)

    @property
    def subtotal_amount(self) -> Decimal:
        """Sum of line totals in the cart."""
        total = sum((item.line_total for item in self.items), Decimal("0"))
        assert total >= Decimal("0")
        return total

    def find_duplicate_index(self, product_id: int, unit_name: str) -> int | None:
        """Return existing row index if ``(product_id, unit_name)`` is already in cart."""
        target_key = (product_id, unit_name.strip().lower())
        for idx, existing in enumerate(self.items):
            if existing.duplicate_key == target_key:
                return idx
        return None

    def add_or_merge_item(self, new_item: CartItemDTO, merge_duplicate: bool = True) -> CartState:
        """Return a new CartState adding or merging an item by ``(product_id, unit_name)``."""
        dup_idx = self.find_duplicate_index(new_item.product_id, new_item.unit_name)
        if dup_idx is None:
            return self.model_copy(update={"items": (*self.items, new_item)})
        if not merge_duplicate:
            return self
        existing = self.items[dup_idx]
        merged = existing.model_copy(update={"quantity": existing.quantity + new_item.quantity})
        updated_items = list(self.items)
        updated_items[dup_idx] = merged
        return self.model_copy(update={"items": tuple(updated_items)})


class CreateInvoiceRequest(BaseModel):
    """Validated request DTO for creating a retail invoice inside an ACID transaction."""

    model_config = ConfigDict(frozen=True)

    customer_id: int | None = None
    discount_amount: StrictDecimal = Field(default=Decimal("0"), ge=Decimal("0"))
    vat_rate: StrictDecimal = Field(default=Decimal("0"), ge=Decimal("0"), le=Decimal("100"))
    paid_amount: StrictDecimal = Field(ge=Decimal("0"))
    allow_negative_stock: bool = False
    export_format: InvoiceExportFormat = "docx"
    note: str = Field(default="", max_length=255)
    items: tuple[CartItemDTO, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def check_discount(self) -> CreateInvoiceRequest:
        """Verify discount does not exceed subtotal and check subtotal invariant."""
        subtotal = sum((item.line_total for item in self.items), Decimal("0"))
        if self.discount_amount > subtotal:
            raise ValueError("Chiết khấu không được lớn hơn tổng tiền hàng.")
        expected_subtotal = sum(
            (calc_line_total(i.quantity, i.unit_price) for i in self.items),
            Decimal("0"),
        )
        assert subtotal == expected_subtotal
        return self

    def compute_totals(self) -> InvoiceTotals:
        """Compute canonical totals and payment status for this request."""
        return calc_invoice_totals(
            line_totals=[item.line_total for item in self.items],
            discount_amount=self.discount_amount,
            vat_rate=self.vat_rate,
            paid_amount=self.paid_amount,
        )


class InvoiceItemRecordDTO(BaseModel):
    """Persisted invoice line DTO with point-in-time snapshot fields."""

    model_config = ConfigDict(frozen=True)

    item_id: int | None = None
    invoice_id: int | None = None
    product_id: int = Field(gt=0)
    product_name_snapshot: str = Field(min_length=1, max_length=200)
    unit_name_snapshot: str = Field(min_length=1, max_length=30)
    conversion_rate: StrictDecimal = Field(default=Decimal("1"), gt=Decimal("0"))
    quantity: StrictDecimal = Field(gt=Decimal("0"))
    unit_price: StrictDecimal = Field(ge=Decimal("0"))
    cost_price_at_sale: StrictDecimal = Field(ge=Decimal("0"))
    line_total: StrictDecimal = Field(ge=Decimal("0"))

    @model_validator(mode="after")
    def check_line_total_invariant(self) -> InvoiceItemRecordDTO:
        """Ensure persisted line total matches ``round_vnd(quantity * unit_price)``."""
        expected = calc_line_total(self.quantity, self.unit_price)
        assert self.line_total == expected, (
            f"line_total invariant failed: {self.line_total} != {expected}"
        )
        return self


class InvoiceRecordDTO(BaseModel):
    """Persisted invoice header + optional line items DTO."""

    model_config = ConfigDict(frozen=True)

    invoice_id: int | None = None
    invoice_code: str = Field(min_length=1, max_length=40)
    parent_invoice_id: int | None = None
    version_no: int = Field(default=1, ge=1)
    customer_id: int | None = None
    created_at: datetime | None = None
    subtotal_amount: StrictDecimal = Field(ge=Decimal("0"))
    discount_amount: StrictDecimal = Field(default=Decimal("0"), ge=Decimal("0"))
    vat_rate: StrictDecimal = Field(default=Decimal("0"), ge=Decimal("0"), le=Decimal("100"))
    vat_amount: StrictDecimal = Field(default=Decimal("0"), ge=Decimal("0"))
    total_amount: StrictDecimal = Field(ge=Decimal("0"))
    paid_amount: StrictDecimal = Field(default=Decimal("0"), ge=Decimal("0"))
    payment_status: PaymentStatus = "PAID"
    record_status: RecordStatus = "ACTIVE"
    note: str | None = Field(default=None, max_length=255)
    items: tuple[InvoiceItemRecordDTO, ...] = ()

    @model_validator(mode="after")
    def check_subtotal_invariant(self) -> InvoiceRecordDTO:
        """Verify header subtotal matches sum of attached line items when items are loaded."""
        if self.items:
            sum_lines = sum((item.line_total for item in self.items), Decimal("0"))
            assert sum_lines == self.subtotal_amount, (
                f"subtotal_amount invariant failed: {self.subtotal_amount} != {sum_lines}"
            )
        return self


class StockMovementDTO(BaseModel):
    """Inventory movement log DTO mapped to ``stock_movements``."""

    model_config = ConfigDict(frozen=True)

    movement_id: int | None = None
    product_id: int = Field(gt=0)
    movement_type: MovementType
    qty_delta: StrictDecimal
    unit_cost: StrictDecimal | None = Field(default=None, ge=Decimal("0"))
    ref_code: str | None = Field(default=None, max_length=40)
    created_at: datetime | None = None
    note: str | None = Field(default=None, max_length=255)


class DebtPaymentDTO(BaseModel):
    """Customer debt installment payment DTO mapped to ``debt_payments``."""

    model_config = ConfigDict(frozen=True)

    payment_id: int | None = None
    customer_id: int = Field(gt=0)
    amount: StrictDecimal = Field(gt=Decimal("0"))
    paid_at: datetime | None = None
    note: str | None = Field(default=None, max_length=255)


class AuditLogDTO(BaseModel):
    """Immutable audit log entry DTO mapped to ``audit_logs``."""

    model_config = ConfigDict(frozen=True)

    log_id: int | None = None
    action_type: str = Field(min_length=1, max_length=40)
    ref_code: str | None = Field(default=None, max_length=50)
    detail_json: str | None = None
    created_at: datetime | None = None


class TaxLineDTO(BaseModel):
    """Clean 12-column tax ledger line DTO (strictly excludes COGS/profit)."""

    model_config = ConfigDict(frozen=True)

    stt: int = Field(ge=1)
    created_at: datetime
    invoice_code: str = Field(min_length=1, max_length=40)
    customer_name: str = Field(min_length=1, max_length=150)
    customer_tax_code: str = Field(default="")
    sku: str = Field(default="", max_length=50)
    product_name: str = Field(min_length=1, max_length=200)
    unit_name: str = Field(min_length=1, max_length=30)
    quantity: StrictDecimal = Field(gt=Decimal("0"))
    unit_price: StrictDecimal = Field(ge=Decimal("0"))
    line_revenue: StrictDecimal = Field(ge=Decimal("0"))
    note: str = Field(default="")


class DailyProfitRowDTO(BaseModel):
    """Daily revenue, snapshot COGS, and gross profit breakdown row."""

    model_config = ConfigDict(frozen=True)

    sale_date: str = Field(min_length=10, max_length=10)
    invoice_count: int = Field(ge=0)
    revenue: StrictDecimal = Field(ge=Decimal("0"))
    cogs: StrictDecimal = Field(ge=Decimal("0"))
    gross_profit: StrictDecimal


class ProfitSummaryDTO(BaseModel):
    """Aggregated profit and estimated tax summary over ACTIVE invoices."""

    model_config = ConfigDict(frozen=True)

    active_invoice_count: int = Field(ge=0)
    total_revenue: StrictDecimal = Field(ge=Decimal("0"))
    total_cogs: StrictDecimal = Field(ge=Decimal("0"))
    gross_profit: StrictDecimal
    gross_margin_pct: StrictDecimal = Field(default=Decimal("0"))
    estimated_vat_1pct: StrictDecimal = Field(default=Decimal("0"), ge=Decimal("0"))
    estimated_pit_05pct: StrictDecimal = Field(default=Decimal("0"), ge=Decimal("0"))
    daily_rows: tuple[DailyProfitRowDTO, ...] = ()


class SupplierDTO(BaseModel):
    """Supplier master DTO mapped to ``suppliers``."""

    model_config = ConfigDict(frozen=True)

    supplier_id: int | None = None
    name: str = Field(min_length=1, max_length=150)
    search_name: str = Field(default="", max_length=150)
    phone: str | None = Field(default=None, max_length=20)
    address: str | None = Field(default=None, max_length=255)
    tax_code: str | None = Field(default=None, max_length=30)
    total_payable: StrictDecimal = Field(default=Decimal("0"), ge=Decimal("0"))
    note: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def ensure_search_name(self) -> SupplierDTO:
        """Auto-populate accent-free ``search_name`` when omitted."""
        if not self.search_name.strip():
            computed = normalize_vi_search(self.name)
            object.__setattr__(self, "search_name", computed[:150])
        return self


class PurchaseCartItemDTO(BaseModel):
    """Validated line item for creating a multi-item purchase receipt."""

    model_config = ConfigDict(frozen=True)

    product_id: int = Field(gt=0)
    product_name: str = Field(default="", max_length=200)
    unit_name: str = Field(min_length=1, max_length=30)
    conversion_rate: StrictDecimal = Field(default=Decimal("1"), gt=Decimal("0"))
    quantity: StrictDecimal = Field(gt=Decimal("0"))
    import_unit_cost: StrictDecimal = Field(ge=Decimal("0"))

    @property
    def base_qty(self) -> Decimal:
        """Quantity converted to the product's base unit."""
        return convert_to_base_qty(self.quantity, self.conversion_rate)

    @property
    def line_total(self) -> Decimal:
        """Line total rounded to whole VND."""
        return calc_line_total(self.quantity, self.import_unit_cost)


class CreatePurchaseReceiptRequest(BaseModel):
    """Validated request DTO for creating a supplier purchase receipt in one ACID tx."""

    model_config = ConfigDict(frozen=True)

    supplier_id: int = Field(gt=0)
    paid_amount: StrictDecimal = Field(default=Decimal("0"), ge=Decimal("0"))
    note: str = Field(default="", max_length=255)
    items: tuple[PurchaseCartItemDTO, ...] = Field(min_length=1)

    @property
    def total_amount(self) -> Decimal:
        """Total purchase receipt amount rounded to whole VND."""
        total = sum((item.line_total for item in self.items), Decimal("0"))
        assert total >= Decimal("0")
        return total

    @model_validator(mode="after")
    def check_paid_not_exceeding_total(self) -> CreatePurchaseReceiptRequest:
        """Ensure initial payment does not exceed total receipt amount."""
        if self.paid_amount > self.total_amount:
            raise ValueError("Số tiền trả nhà cung cấp không được lớn hơn tổng tiền phiếu nhập.")
        return self


class PurchaseReceiptItemRecordDTO(BaseModel):
    """Persisted purchase receipt line DTO mapped to ``purchase_receipt_items``."""

    model_config = ConfigDict(frozen=True)

    receipt_item_id: int | None = None
    receipt_id: int | None = None
    product_id: int = Field(gt=0)
    product_name_snapshot: str = Field(min_length=1, max_length=200)
    unit_name_snapshot: str = Field(min_length=1, max_length=30)
    conversion_rate: StrictDecimal = Field(default=Decimal("1"), gt=Decimal("0"))
    quantity: StrictDecimal = Field(gt=Decimal("0"))
    import_unit_cost: StrictDecimal = Field(ge=Decimal("0"))
    line_total: StrictDecimal = Field(ge=Decimal("0"))

    @model_validator(mode="after")
    def check_line_total_invariant(self) -> PurchaseReceiptItemRecordDTO:
        """Verify persisted line total matches ``round_vnd(quantity * import_unit_cost)``."""
        expected = calc_line_total(self.quantity, self.import_unit_cost)
        assert self.line_total == expected
        return self


class PurchaseReceiptRecordDTO(BaseModel):
    """Persisted purchase receipt header DTO mapped to ``purchase_receipts``."""

    model_config = ConfigDict(frozen=True)

    receipt_id: int | None = None
    receipt_code: str = Field(min_length=1, max_length=40)
    supplier_id: int = Field(gt=0)
    created_at: datetime | None = None
    total_amount: StrictDecimal = Field(ge=Decimal("0"))
    paid_amount: StrictDecimal = Field(default=Decimal("0"), ge=Decimal("0"))
    payment_status: PaymentStatus = "PAID"
    record_status: Literal["ACTIVE", "CANCELLED"] = "ACTIVE"
    note: str | None = Field(default=None, max_length=255)
    items: tuple[PurchaseReceiptItemRecordDTO, ...] = ()


class SupplierPaymentDTO(BaseModel):
    """Supplier debt installment payment DTO mapped to ``supplier_payments``."""

    model_config = ConfigDict(frozen=True)

    supplier_payment_id: int | None = None
    supplier_id: int = Field(gt=0)
    amount: StrictDecimal = Field(gt=Decimal("0"))
    paid_at: datetime | None = None
    note: str | None = Field(default=None, max_length=255)


