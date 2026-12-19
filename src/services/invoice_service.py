"""F1 Retail POS Invoice creation (ACID + cost snapshot) and F5 History/Revision service."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from src.core.errors import ElectroFlowError, ErrorCode
from src.core.invoice_naming import format_invoice_code, next_revision_code
from src.core.models import (
    AuditLogDTO,
    CartItemDTO,
    CartState,
    CreateInvoiceRequest,
    CustomerDTO,
    InvoiceExportFormat,
    InvoiceItemRecordDTO,
    InvoiceRecordDTO,
    PaymentStatus,
    ProductDTO,
    RecordStatus,
    StockMovementDTO,
    StrictDecimal,
)
from src.core.pricing import (
    calc_invoice_totals,
    calc_line_cogs_and_profit,
    convert_to_base_qty,
    round_qty,
)
from src.infra.invoice_exporter import InvoiceExporter
from src.infra.logger import redact_sensitive, setup_logger
from src.repositories.interfaces import IUnitOfWork


class InvoiceOperationResultDTO(BaseModel):
    """Combined DB persistence result + optional post-commit Office export metadata."""

    model_config = ConfigDict(frozen=True)

    invoice: InvoiceRecordDTO
    docx_path: Path | None = None
    xlsx_path: Path | None = None
    export_warning: str | None = None


class CartPreviewDTO(BaseModel):
    """Pure in-memory preview of POS cart totals, debt, snapshot COGS, and gross profit."""

    model_config = ConfigDict(frozen=True)

    subtotal_amount: StrictDecimal
    discount_amount: StrictDecimal
    vat_amount: StrictDecimal
    total_amount: StrictDecimal
    paid_amount: StrictDecimal
    debt_amount: StrictDecimal
    payment_status: PaymentStatus
    line_cogs: tuple[StrictDecimal, ...] = ()
    line_profit: tuple[StrictDecimal, ...] = ()
    total_cogs: StrictDecimal
    gross_profit: StrictDecimal


class InvoiceService:
    """Service layer orchestrating F1 Checkout and F5 Overwrite / Revision / Cancel."""

    def __init__(
        self,
        uow_factory: Callable[[], IUnitOfWork],
        exporter: InvoiceExporter | None = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._exporter = exporter
        self._logger = setup_logger()

    def search_products(self, query: str, limit: int = 15) -> list[ProductDTO]:
        """Instant POS search (< 50ms) returning active products with prices & stock."""
        with self._uow_factory() as uow:
            return uow.products.search(query=query, limit=limit, active_only=True)

    def preview_cart(
        self,
        cart: CartState,
        paid_amount: Decimal | None = None,
    ) -> CartPreviewDTO:
        """Compute canonical POS cart totals, debt, COGS, and profit without touching DB."""
        if not cart.items:
            zero = Decimal("0")
            return CartPreviewDTO(
                subtotal_amount=zero,
                discount_amount=zero,
                vat_amount=zero,
                total_amount=zero,
                paid_amount=zero,
                debt_amount=zero,
                payment_status="PAID",
                line_cogs=(),
                line_profit=(),
                total_cogs=zero,
                gross_profit=zero,
            )

        totals = calc_invoice_totals(
            line_totals=[item.line_total for item in cart.items],
            discount_amount=cart.discount_amount,
            vat_rate=cart.vat_rate,
            paid_amount=paid_amount,
        )
        line_cogs: list[Decimal] = []
        line_profit: list[Decimal] = []
        for item in cart.items:
            cogs, profit = calc_line_cogs_and_profit(
                quantity=item.quantity,
                conversion_rate=item.conversion_rate,
                cost_price_at_sale=item.ref_cost_base,
                line_total=item.line_total,
            )
            line_cogs.append(cogs)
            line_profit.append(profit)
        total_cogs = sum(line_cogs, Decimal("0"))
        gross_profit = totals.subtotal_amount - total_cogs
        return CartPreviewDTO(
            subtotal_amount=totals.subtotal_amount,
            discount_amount=totals.discount_amount,
            vat_amount=totals.vat_amount,
            total_amount=totals.total_amount,
            paid_amount=totals.paid_amount,
            debt_amount=totals.debt_amount,
            payment_status=totals.payment_status,
            line_cogs=tuple(line_cogs),
            line_profit=tuple(line_profit),
            total_cogs=total_cogs,
            gross_profit=gross_profit,
        )

    def search_history(
        self,
        *,
        code_or_customer: str = "",
        product_query: str = "",
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        record_status: RecordStatus | None = None,
        limit: int = 100,
    ) -> list[InvoiceRecordDTO]:
        """Search historical invoices by code, customer, product name, date window, or status."""
        with self._uow_factory() as uow:
            return uow.invoices.list_by_criteria(
                code_or_customer=code_or_customer,
                product_query=product_query,
                date_from=date_from,
                date_to=date_to,
                record_status=record_status,
                limit=limit,
            )

    def get_invoice(self, invoice_id: int) -> InvoiceRecordDTO | None:
        """Fetch full invoice header + snapshot line items."""
        with self._uow_factory() as uow:
            return uow.invoices.get_by_id(invoice_id)

    def reexport_invoice(
        self,
        invoice_id: int,
        export_format: InvoiceExportFormat = "docx",
    ) -> InvoiceOperationResultDTO:
        """Re-export an existing invoice to Word/Excel from immutable DB snapshots."""
        with self._uow_factory() as uow:
            invoice = uow.invoices.get_by_id(invoice_id)
            if invoice is None:
                raise ElectroFlowError(
                    ErrorCode.ERR_INVALID_INPUT,
                    f"Không tìm thấy hóa đơn ID={invoice_id}.",
                )
            customer = (
                uow.customers.get_by_id(invoice.customer_id)
                if invoice.customer_id is not None
                else None
            )
            store_settings = uow.app_settings.get_all()

        return self._post_commit_export(invoice, customer, store_settings, export_format)

    def create_invoice(
        self,
        request: CreateInvoiceRequest,
        *,
        created_at: datetime | None = None,
    ) -> InvoiceOperationResultDTO:
        """Execute F1 checkout in an ACID transaction, then export Office files post-commit."""
        totals = request.compute_totals()
        if totals.debt_amount > Decimal("0") and request.customer_id is None:
            raise ElectroFlowError(ErrorCode.ERR_DEBT_NO_CUSTOMER)

        sale_dt = created_at or datetime.now()
        date_prefix = sale_dt.strftime("%Y%m%d")

        with self._uow_factory() as uow:
            customer: CustomerDTO | None = None
            if request.customer_id is not None:
                customer = uow.customers.get_by_id(request.customer_id)
                if customer is None:
                    raise ElectroFlowError(
                        ErrorCode.ERR_INVALID_INPUT,
                        f"Không tìm thấy khách hàng ID={request.customer_id}.",
                    )

            products_by_id = self._load_products_map(uow, request.items)
            needed_by_pid = self._aggregate_base_qty(request.items)

            if not request.allow_negative_stock:
                for pid, needed_qty in needed_by_pid.items():
                    prod = products_by_id[pid]
                    if prod.stock_qty < needed_qty:
                        raise ElectroFlowError(
                            ErrorCode.ERR_STOCK_INSUFFICIENT,
                            f"Mặt hàng '{prod.name}' chỉ còn {prod.stock_qty} {prod.base_unit}, "
                            f"không đủ xuất {needed_qty} {prod.base_unit}.",
                            details={
                                "product_id": pid,
                                "sku": prod.sku,
                                "available": str(prod.stock_qty),
                                "required": str(needed_qty),
                            },
                        )

            seq = uow.invoices.count_for_date_prefix(date_prefix) + 1
            invoice_code = format_invoice_code(sale_dt, seq)
            while uow.invoices.get_by_code(invoice_code) is not None:
                seq += 1
                invoice_code = format_invoice_code(sale_dt, seq)

            snapshot_items = [
                InvoiceItemRecordDTO(
                    product_id=item.product_id,
                    product_name_snapshot=products_by_id[item.product_id].name,
                    unit_name_snapshot=item.unit_name,
                    conversion_rate=item.conversion_rate,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    cost_price_at_sale=products_by_id[item.product_id].current_cost,
                    line_total=item.line_total,
                )
                for item in request.items
            ]
            assert totals.subtotal_amount == sum(
                (i.line_total for i in snapshot_items),
                Decimal("0"),
            )

            header = InvoiceRecordDTO(
                invoice_code=invoice_code,
                parent_invoice_id=None,
                version_no=1,
                customer_id=request.customer_id,
                created_at=sale_dt,
                subtotal_amount=totals.subtotal_amount,
                discount_amount=totals.discount_amount,
                vat_rate=totals.vat_rate,
                vat_amount=totals.vat_amount,
                total_amount=totals.total_amount,
                paid_amount=totals.paid_amount,
                payment_status=totals.payment_status,
                record_status="ACTIVE",
                note=request.note or None,
            )
            persisted = uow.invoices.create_with_items(header, snapshot_items)

            for pid, needed_qty in needed_by_pid.items():
                prod = products_by_id[pid]
                new_stock = round_qty(prod.stock_qty - needed_qty)
                uow.products.adjust_stock_and_cost(product_id=pid, new_stock_qty=new_stock)
                uow.stock_movements.add(
                    StockMovementDTO(
                        product_id=pid,
                        movement_type="SALE",
                        qty_delta=-needed_qty,
                        unit_cost=prod.current_cost,
                        ref_code=invoice_code,
                        note=f"Xuất bán theo hóa đơn {invoice_code}",
                    )
                )

            if totals.debt_amount > Decimal("0") and customer is not None:
                assert customer.customer_id is not None
                uow.customers.update_debt(
                    customer.customer_id,
                    customer.total_debt + totals.debt_amount,
                )

            store_settings = uow.app_settings.get_all()

        self._logger.info(
            "Created invoice %s",
            redact_sensitive({"invoice_code": persisted.invoice_code}),
        )
        return self._post_commit_export(persisted, customer, store_settings, request.export_format)

    def edit_overwrite(
        self,
        invoice_id: int,
        request: CreateInvoiceRequest,
        *,
        reason: str = "",
    ) -> InvoiceOperationResultDTO:
        """F5 Overwrite mode: update ACTIVE invoice in-place (stock delta + audit log)."""
        totals = request.compute_totals()
        if totals.debt_amount > Decimal("0") and request.customer_id is None:
            raise ElectroFlowError(ErrorCode.ERR_DEBT_NO_CUSTOMER)

        with self._uow_factory() as uow:
            old_inv = uow.invoices.get_by_id(invoice_id)
            if old_inv is None:
                raise ElectroFlowError(
                    ErrorCode.ERR_INVALID_INPUT,
                    f"Không tìm thấy hóa đơn ID={invoice_id}.",
                )
            if old_inv.record_status != "ACTIVE":
                raise ElectroFlowError(ErrorCode.ERR_INVOICE_NOT_ACTIVE)
            if len(request.items) < len(old_inv.items):
                raise ElectroFlowError(
                    ErrorCode.ERR_INVALID_INPUT,
                    "Chế độ Lưu đè không cho phép xóa bớt dòng hàng do ràng buộc chống xóa "
                    "(DCL/Trigger). Vui lòng chọn Tạo bản mới (-R1).",
                )

            products_by_id = self._load_products_map(uow, request.items)
            old_cost_by_pid = {item.product_id: item.cost_price_at_sale for item in old_inv.items}
            old_base_by_pid = self._aggregate_base_qty_from_records(old_inv.items)
            new_base_by_pid = self._aggregate_base_qty(request.items)

            for pid in sorted(set(old_base_by_pid) | set(new_base_by_pid)):
                old_qty = old_base_by_pid.get(pid, Decimal("0"))
                new_qty = new_base_by_pid.get(pid, Decimal("0"))
                delta = old_qty - new_qty
                if delta == Decimal("0"):
                    continue
                prod = products_by_id.get(pid) or uow.products.get_by_id(pid)
                assert prod is not None
                new_stock = round_qty(prod.stock_qty + delta)
                if new_stock < Decimal("0") and not request.allow_negative_stock:
                    raise ElectroFlowError(
                        ErrorCode.ERR_STOCK_INSUFFICIENT,
                        f"Mặt hàng '{prod.name}' không đủ tồn kho để tăng số lượng.",
                    )
                uow.products.adjust_stock_and_cost(product_id=pid, new_stock_qty=new_stock)
                uow.stock_movements.add(
                    StockMovementDTO(
                        product_id=pid,
                        movement_type="INVOICE_EDIT",
                        qty_delta=delta,
                        unit_cost=old_cost_by_pid.get(pid, prod.current_cost),
                        ref_code=old_inv.invoice_code,
                        note=f"Sửa lưu đè {old_inv.invoice_code}",
                    )
                )

            customer = self._reconcile_debt_on_edit(
                uow=uow,
                old_customer_id=old_inv.customer_id,
                old_debt=max(Decimal("0"), old_inv.total_amount - old_inv.paid_amount),
                new_customer_id=request.customer_id,
                new_debt=totals.debt_amount,
            )

            new_items = [
                InvoiceItemRecordDTO(
                    product_id=item.product_id,
                    product_name_snapshot=products_by_id[item.product_id].name,
                    unit_name_snapshot=item.unit_name,
                    conversion_rate=item.conversion_rate,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    cost_price_at_sale=old_cost_by_pid.get(
                        item.product_id,
                        products_by_id[item.product_id].current_cost,
                    ),
                    line_total=item.line_total,
                )
                for item in request.items
            ]

            new_header = InvoiceRecordDTO(
                invoice_id=old_inv.invoice_id,
                invoice_code=old_inv.invoice_code,
                parent_invoice_id=old_inv.parent_invoice_id,
                version_no=old_inv.version_no,
                customer_id=request.customer_id,
                created_at=old_inv.created_at,
                subtotal_amount=totals.subtotal_amount,
                discount_amount=totals.discount_amount,
                vat_rate=totals.vat_rate,
                vat_amount=totals.vat_amount,
                total_amount=totals.total_amount,
                paid_amount=totals.paid_amount,
                payment_status=totals.payment_status,
                record_status="ACTIVE",
                note=request.note or None,
            )
            persisted = uow.invoices.overwrite_with_items(new_header, new_items)

            audit_payload = {
                "reason": reason or "Lưu đè chỉnh sửa trực tiếp",
                "before_item_count": len(old_inv.items),
                "after_item_count": len(persisted.items),
                "before_total_qty": str(sum(i.quantity for i in old_inv.items)),
                "after_total_qty": str(sum(i.quantity for i in persisted.items)),
            }
            uow.audit_logs.add(
                AuditLogDTO(
                    action_type="OVERWRITE_INVOICE",
                    ref_code=old_inv.invoice_code,
                    detail_json=json.dumps(audit_payload, ensure_ascii=False),
                )
            )
            store_settings = uow.app_settings.get_all()

        return self._post_commit_export(persisted, customer, store_settings, request.export_format)

    def edit_revision(
        self,
        invoice_id: int,
        request: CreateInvoiceRequest,
        *,
        reason: str = "",
    ) -> InvoiceOperationResultDTO:
        """F5 Revision mode (-R1/-R2): mark old REPLACED, refund stock/debt, create ACTIVE rev."""
        totals = request.compute_totals()
        if totals.debt_amount > Decimal("0") and request.customer_id is None:
            raise ElectroFlowError(ErrorCode.ERR_DEBT_NO_CUSTOMER)

        with self._uow_factory() as uow:
            old_inv = uow.invoices.get_by_id(invoice_id)
            if old_inv is None:
                raise ElectroFlowError(
                    ErrorCode.ERR_INVALID_INPUT,
                    f"Không tìm thấy hóa đơn ID={invoice_id}.",
                )
            if old_inv.record_status != "ACTIVE":
                raise ElectroFlowError(ErrorCode.ERR_INVOICE_NOT_ACTIVE)

            # 1. Mark old invoice REPLACED
            assert old_inv.invoice_id is not None
            uow.invoices.update_header_status(old_inv.invoice_id, "REPLACED")

            # 2. Refund 100% stock from old invoice
            old_base_by_pid = self._aggregate_base_qty_from_records(old_inv.items)
            old_cost_by_pid = {item.product_id: item.cost_price_at_sale for item in old_inv.items}
            for pid, refund_qty in old_base_by_pid.items():
                prod = uow.products.get_by_id(pid)
                assert prod is not None
                restored_qty = round_qty(prod.stock_qty + refund_qty)
                uow.products.adjust_stock_and_cost(product_id=pid, new_stock_qty=restored_qty)
                uow.stock_movements.add(
                    StockMovementDTO(
                        product_id=pid,
                        movement_type="INVOICE_EDIT",
                        qty_delta=refund_qty,
                        unit_cost=old_cost_by_pid.get(pid, prod.current_cost),
                        ref_code=old_inv.invoice_code,
                        note=f"Hoàn kho từ bản cũ {old_inv.invoice_code}",
                    )
                )

            # 3. Generate -R{n} code
            new_code, new_version = next_revision_code(old_inv.invoice_code)
            while uow.invoices.get_by_code(new_code) is not None:
                new_code, new_version = next_revision_code(new_code)

            # 4. Reload updated products & check sufficiency after refund
            products_by_id = self._load_products_map(uow, request.items)
            new_base_by_pid = self._aggregate_base_qty(request.items)
            if not request.allow_negative_stock:
                for pid, needed_qty in new_base_by_pid.items():
                    prod = products_by_id[pid]
                    if prod.stock_qty < needed_qty:
                        raise ElectroFlowError(
                            ErrorCode.ERR_STOCK_INSUFFICIENT,
                            f"Mặt hàng '{prod.name}' chỉ còn {prod.stock_qty} {prod.base_unit}, "
                            f"không đủ cho phiên bản sửa {new_code}.",
                        )

            # 5. Reconcile customer debt
            customer = self._reconcile_debt_on_edit(
                uow=uow,
                old_customer_id=old_inv.customer_id,
                old_debt=max(Decimal("0"), old_inv.total_amount - old_inv.paid_amount),
                new_customer_id=request.customer_id,
                new_debt=totals.debt_amount,
            )

            # 6. Create new ACTIVE revision preserving historical cost_price_at_sale
            new_items = [
                InvoiceItemRecordDTO(
                    product_id=item.product_id,
                    product_name_snapshot=products_by_id[item.product_id].name,
                    unit_name_snapshot=item.unit_name,
                    conversion_rate=item.conversion_rate,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    cost_price_at_sale=old_cost_by_pid.get(
                        item.product_id,
                        products_by_id[item.product_id].current_cost,
                    ),
                    line_total=item.line_total,
                )
                for item in request.items
            ]
            new_header = InvoiceRecordDTO(
                invoice_code=new_code,
                parent_invoice_id=old_inv.invoice_id,
                version_no=new_version,
                customer_id=request.customer_id,
                created_at=datetime.now(),
                subtotal_amount=totals.subtotal_amount,
                discount_amount=totals.discount_amount,
                vat_rate=totals.vat_rate,
                vat_amount=totals.vat_amount,
                total_amount=totals.total_amount,
                paid_amount=totals.paid_amount,
                payment_status=totals.payment_status,
                record_status="ACTIVE",
                note=request.note or None,
            )
            persisted = uow.invoices.create_with_items(new_header, new_items)

            for pid, needed_qty in new_base_by_pid.items():
                prod = products_by_id[pid]
                new_stock = round_qty(prod.stock_qty - needed_qty)
                uow.products.adjust_stock_and_cost(product_id=pid, new_stock_qty=new_stock)
                uow.stock_movements.add(
                    StockMovementDTO(
                        product_id=pid,
                        movement_type="SALE",
                        qty_delta=-needed_qty,
                        unit_cost=old_cost_by_pid.get(pid, prod.current_cost),
                        ref_code=new_code,
                        note=f"Xuất bán theo bản sửa {new_code}",
                    )
                )

            uow.audit_logs.add(
                AuditLogDTO(
                    action_type="REVISION_INVOICE",
                    ref_code=new_code,
                    detail_json=json.dumps(
                        {
                            "replaced_code": old_inv.invoice_code,
                            "reason": reason or "Tạo phiên bản sửa đổi",
                        },
                        ensure_ascii=False,
                    ),
                )
            )
            store_settings = uow.app_settings.get_all()

        return self._post_commit_export(persisted, customer, store_settings, request.export_format)

    def cancel_invoice(self, invoice_id: int, *, reason: str) -> InvoiceRecordDTO:
        """F5 Cancel: mark CANCELLED (NEVER DELETE), refund 100% stock & unpaid debt."""
        clean_reason = reason.strip()
        if not clean_reason:
            raise ElectroFlowError(
                ErrorCode.ERR_INVALID_INPUT,
                "Vui lòng nhập lý do hủy hóa đơn.",
            )

        with self._uow_factory() as uow:
            inv = uow.invoices.get_by_id(invoice_id)
            if inv is None:
                raise ElectroFlowError(
                    ErrorCode.ERR_INVALID_INPUT,
                    f"Không tìm thấy hóa đơn ID={invoice_id}.",
                )
            if inv.record_status != "ACTIVE":
                raise ElectroFlowError(ErrorCode.ERR_INVOICE_NOT_ACTIVE)

            assert inv.invoice_id is not None
            uow.invoices.update_header_status(inv.invoice_id, "CANCELLED")

            base_by_pid = self._aggregate_base_qty_from_records(inv.items)
            cost_by_pid = {item.product_id: item.cost_price_at_sale for item in inv.items}
            for pid, refund_qty in base_by_pid.items():
                prod = uow.products.get_by_id(pid)
                assert prod is not None
                new_stock = round_qty(prod.stock_qty + refund_qty)
                uow.products.adjust_stock_and_cost(product_id=pid, new_stock_qty=new_stock)
                uow.stock_movements.add(
                    StockMovementDTO(
                        product_id=pid,
                        movement_type="INVOICE_CANCEL",
                        qty_delta=refund_qty,
                        unit_cost=cost_by_pid.get(pid, prod.current_cost),
                        ref_code=inv.invoice_code,
                        note=f"Hủy hóa đơn {inv.invoice_code}: {clean_reason}",
                    )
                )

            unpaid_debt = max(Decimal("0"), inv.total_amount - inv.paid_amount)
            if unpaid_debt > Decimal("0") and inv.customer_id is not None:
                cust = uow.customers.get_by_id(inv.customer_id)
                if cust is not None:
                    assert cust.customer_id is not None
                    uow.customers.update_debt(
                        cust.customer_id,
                        max(Decimal("0"), cust.total_debt - unpaid_debt),
                    )

            uow.audit_logs.add(
                AuditLogDTO(
                    action_type="CANCEL_INVOICE",
                    ref_code=inv.invoice_code,
                    detail_json=json.dumps({"reason": clean_reason}, ensure_ascii=False),
                )
            )
            cancelled = uow.invoices.get_by_id(inv.invoice_id)
            assert cancelled is not None
            return cancelled

    def _post_commit_export(
        self,
        invoice: InvoiceRecordDTO,
        customer: CustomerDTO | None,
        store_settings: dict[str, str],
        export_format: InvoiceExportFormat,
    ) -> InvoiceOperationResultDTO:
        if self._exporter is None or export_format == "none":
            return InvoiceOperationResultDTO(invoice=invoice)
        res = self._exporter.export(invoice, customer, store_settings, export_format)
        return InvoiceOperationResultDTO(
            invoice=invoice,
            docx_path=res.docx_path,
            xlsx_path=res.xlsx_path,
            export_warning=res.export_warning,
        )

    @staticmethod
    def _load_products_map(
        uow: IUnitOfWork,
        items: tuple[CartItemDTO, ...],
    ) -> dict[int, ProductDTO]:
        result: dict[int, ProductDTO] = {}
        for item in items:
            if item.product_id not in result:
                prod = uow.products.get_by_id(item.product_id)
                if prod is None:
                    raise ElectroFlowError(
                        ErrorCode.ERR_INVALID_INPUT,
                        f"Không tìm thấy sản phẩm ID={item.product_id}.",
                    )
                result[item.product_id] = prod
        return result

    @staticmethod
    def _aggregate_base_qty(items: tuple[CartItemDTO, ...]) -> dict[int, Decimal]:
        totals: dict[int, Decimal] = {}
        for item in items:
            base = convert_to_base_qty(item.quantity, item.conversion_rate)
            totals[item.product_id] = totals.get(item.product_id, Decimal("0")) + base
        return totals

    @staticmethod
    def _aggregate_base_qty_from_records(
        items: tuple[InvoiceItemRecordDTO, ...],
    ) -> dict[int, Decimal]:
        totals: dict[int, Decimal] = {}
        for item in items:
            base = convert_to_base_qty(item.quantity, item.conversion_rate)
            totals[item.product_id] = totals.get(item.product_id, Decimal("0")) + base
        return totals

    @staticmethod
    def _reconcile_debt_on_edit(
        *,
        uow: IUnitOfWork,
        old_customer_id: int | None,
        old_debt: Decimal,
        new_customer_id: int | None,
        new_debt: Decimal,
    ) -> CustomerDTO | None:
        if old_customer_id == new_customer_id:
            if new_customer_id is None:
                return None
            cust = uow.customers.get_by_id(new_customer_id)
            if cust is None:
                raise ElectroFlowError(
                    ErrorCode.ERR_INVALID_INPUT,
                    f"Không tìm thấy khách hàng ID={new_customer_id}.",
                )
            assert cust.customer_id is not None
            updated_debt = max(Decimal("0"), cust.total_debt - old_debt + new_debt)
            uow.customers.update_debt(cust.customer_id, updated_debt)
            return cust.model_copy(update={"total_debt": updated_debt})

        if old_customer_id is not None and old_debt > Decimal("0"):
            old_cust = uow.customers.get_by_id(old_customer_id)
            if old_cust is not None:
                assert old_cust.customer_id is not None
                uow.customers.update_debt(
                    old_cust.customer_id,
                    max(Decimal("0"), old_cust.total_debt - old_debt),
                )

        if new_customer_id is None:
            return None
        new_cust = uow.customers.get_by_id(new_customer_id)
        if new_cust is None:
            raise ElectroFlowError(
                ErrorCode.ERR_INVALID_INPUT,
                f"Không tìm thấy khách hàng ID={new_customer_id}.",
            )
        assert new_cust.customer_id is not None
        updated_new_debt = new_cust.total_debt + new_debt
        uow.customers.update_debt(new_cust.customer_id, updated_new_debt)
        return new_cust.model_copy(update={"total_debt": updated_new_debt})
