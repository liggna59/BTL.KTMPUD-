"""F3 Customer/Contractor debt management and FIFO payment allocation service."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from src.core.errors import ElectroFlowError, ErrorCode
from src.core.models import (
    AuditLogDTO,
    CustomerDTO,
    DebtPaymentDTO,
    InvoiceRecordDTO,
    PaymentStatus,
    StrictDecimal,
)
from src.core.pricing import ensure_decimal, round_vnd
from src.infra.tax_exporter import export_debt_statement as infra_export_debt_statement
from src.infra.template_builder import DEFAULT_DEBT_DOCX_TEMPLATE
from src.repositories.interfaces import IUnitOfWork


class DebtAllocationDTO(BaseModel):
    """Per-invoice FIFO allocation trace for a single debt installment."""

    model_config = ConfigDict(frozen=True)

    invoice_id: int
    invoice_code: str
    applied_amount: StrictDecimal
    new_paid_amount: StrictDecimal
    new_payment_status: PaymentStatus


class DebtPaymentResultDTO(BaseModel):
    """Result returned after committing a FIFO debt installment payment."""

    model_config = ConfigDict(frozen=True)

    payment: DebtPaymentDTO
    customer: CustomerDTO
    allocations: tuple[DebtAllocationDTO, ...] = ()


class CustomerDebtDetailDTO(BaseModel):
    """Customer debt summary including unpaid FIFO invoices and payment history."""

    model_config = ConfigDict(frozen=True)

    customer: CustomerDTO
    unpaid_invoices: tuple[InvoiceRecordDTO, ...] = ()
    payments: tuple[DebtPaymentDTO, ...] = ()


class DebtService:
    """Service layer managing customer/contractor credit and FIFO debt installments."""

    def __init__(self, uow_factory: Callable[[], IUnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def list_customers_with_debt(self) -> list[CustomerDTO]:
        """Return customers/contractors with outstanding ``total_debt > 0``."""
        with self._uow_factory() as uow:
            customers = uow.customers.search("", limit=5000)
            return [c for c in customers if c.total_debt > Decimal("0")]

    def search_customers(self, query: str, limit: int = 20) -> list[CustomerDTO]:
        """Search retail customers and contractors by accent-free name or phone."""
        with self._uow_factory() as uow:
            return uow.customers.search(query=query, limit=limit)

    def upsert_customer(self, customer: CustomerDTO) -> CustomerDTO:
        """Create or update a customer/contractor profile."""
        with self._uow_factory() as uow:
            return uow.customers.upsert(customer)

    def get_customer_debt_detail(self, customer_id: int) -> CustomerDebtDetailDTO:
        """Fetch customer profile, oldest-first unpaid invoices, and payment ledger."""
        with self._uow_factory() as uow:
            customer = uow.customers.get_by_id(customer_id)
            if customer is None:
                raise ElectroFlowError(
                    ErrorCode.ERR_INVALID_INPUT,
                    f"Không tìm thấy khách hàng ID={customer_id}.",
                )
            unpaid = uow.invoices.list_unpaid_by_customer_fifo(customer_id)
            payments = uow.debt_payments.list_by_customer(customer_id, limit=200)
            return CustomerDebtDetailDTO(
                customer=customer,
                unpaid_invoices=tuple(unpaid),
                payments=tuple(payments),
            )

    def pay_debt_fifo(
        self,
        customer_id: int,
        amount: Decimal,
        *,
        note: str = "",
        paid_at: datetime | None = None,
    ) -> DebtPaymentResultDTO:
        """Apply an installment payment against unpaid invoices oldest-first (FIFO)."""
        pay_dec = round_vnd(ensure_decimal(amount))
        if pay_dec <= Decimal("0"):
            raise ElectroFlowError(
                ErrorCode.ERR_INVALID_INPUT,
                "Số tiền trả nợ phải lớn hơn 0.",
            )

        with self._uow_factory() as uow:
            customer = uow.customers.get_by_id(customer_id)
            if customer is None:
                raise ElectroFlowError(
                    ErrorCode.ERR_INVALID_INPUT,
                    f"Không tìm thấy khách hàng ID={customer_id}.",
                )
            if pay_dec > customer.total_debt:
                raise ElectroFlowError(
                    ErrorCode.ERR_DEBT_OVERPAY,
                    f"Số tiền trả ({pay_dec:,} đ) lớn hơn tổng dư nợ hiện tại "
                    f"({customer.total_debt:,} đ).",
                )

            unpaid_invoices = uow.invoices.list_unpaid_by_customer_fifo(customer_id)
            remaining = pay_dec
            allocations: list[DebtAllocationDTO] = []

            for inv in unpaid_invoices:
                if remaining <= Decimal("0"):
                    break
                assert inv.invoice_id is not None
                still_owed = inv.total_amount - inv.paid_amount
                if still_owed <= Decimal("0"):
                    continue
                applied = min(remaining, still_owed)
                new_paid = inv.paid_amount + applied
                new_status: PaymentStatus = (
                    "PAID" if new_paid >= inv.total_amount else "PARTIAL"
                )
                uow.invoices.update_header_status(
                    inv.invoice_id,
                    "ACTIVE",
                    new_status,
                    new_paid,
                )
                allocations.append(
                    DebtAllocationDTO(
                        invoice_id=inv.invoice_id,
                        invoice_code=inv.invoice_code,
                        applied_amount=applied,
                        new_paid_amount=new_paid,
                        new_payment_status=new_status,
                    )
                )
                remaining -= applied

            new_total_debt = max(Decimal("0"), customer.total_debt - pay_dec)
            uow.customers.update_debt(customer_id, new_total_debt)
            payment = uow.debt_payments.add(
                DebtPaymentDTO(
                    customer_id=customer_id,
                    amount=pay_dec,
                    paid_at=paid_at or datetime.now(),
                    note=note or "Thanh toán công nợ FIFO",
                )
            )
            uow.audit_logs.add(
                AuditLogDTO(
                    action_type="DEBT_PAYMENT_FIFO",
                    ref_code=f"CUST-{customer_id}",
                    detail_json=json.dumps(
                        {
                            "allocated_invoices": [
                                {"code": a.invoice_code, "status": a.new_payment_status}
                                for a in allocations
                            ]
                        },
                        ensure_ascii=False,
                    ),
                )
            )
            updated_customer = uow.customers.get_by_id(customer_id)
            assert updated_customer is not None

        return DebtPaymentResultDTO(
            payment=payment,
            customer=updated_customer,
            allocations=tuple(allocations),
        )

    def export_debt_statement(
        self,
        customer_id: int,
        output_dir: Path,
        fmt: Literal["docx", "xlsx"] = "docx",
        docx_tpl_path: Path = DEFAULT_DEBT_DOCX_TEMPLATE,
    ) -> tuple[Path, str | None]:
        """Export debt reconciliation statement to Word (.docx) or Excel (.xlsx)."""
        with self._uow_factory() as uow:
            customer = uow.customers.get_by_id(customer_id)
            if customer is None:
                raise ElectroFlowError(
                    ErrorCode.ERR_INVALID_INPUT,
                    f"Không tìm thấy khách hàng ID={customer_id}.",
                )
            unpaid = uow.invoices.list_unpaid_by_customer_fifo(customer_id)
            store_info = uow.app_settings.get_all()

        return infra_export_debt_statement(
            customer=customer,
            unpaid_invoices=unpaid,
            store_info=store_info,
            output_dir=output_dir,
            fmt=fmt,
            docx_tpl_path=docx_tpl_path,
        )
