"""Supplier management, multi-item stock purchase receipts, and FIFO supplier payable service."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from pydantic import BaseModel, ConfigDict, Field

from src.core.errors import AppError, ErrorCode
from src.core.invoice_naming import format_purchase_receipt_code
from src.core.models import (
    AuditLogDTO,
    CreatePurchaseReceiptRequest,
    PaymentStatus,
    PurchaseReceiptItemRecordDTO,
    PurchaseReceiptRecordDTO,
    StockMovementDTO,
    StrictDecimal,
    SupplierDTO,
    SupplierPaymentDTO,
)
from src.core.pricing import (
    calc_weighted_average_cost,
    convert_to_base_qty,
    ensure_decimal,
    round_money_2dp,
    round_qty,
    round_vnd,
)
from src.core.text_normalizer import normalize_vi_search
from src.infra.logger import redact_sensitive, setup_logger
from src.repositories.interfaces import IUnitOfWork


class SupplierPaymentAllocationDTO(BaseModel):
    """Allocation detail of a FIFO supplier payment onto a single purchase receipt."""

    model_config = ConfigDict(frozen=True)

    receipt_id: int
    receipt_code: str
    applied_amount: StrictDecimal
    new_paid_amount: StrictDecimal
    new_payment_status: PaymentStatus


class SupplierPaymentResultDTO(BaseModel):
    """Result DTO after applying a FIFO supplier payable installment."""

    model_config = ConfigDict(frozen=True)

    payment: SupplierPaymentDTO
    supplier_id: int
    previous_payable: StrictDecimal
    remaining_payable: StrictDecimal = Field(ge=Decimal("0"))
    allocations: tuple[SupplierPaymentAllocationDTO, ...] = ()


class PurchaseService:
    """Service layer for Supplier CRUD, Purchase Receipts (ACID), and FIFO Supplier Payable."""

    def __init__(self, uow_factory: Callable[[], IUnitOfWork]) -> None:
        self._uow_factory = uow_factory
        self._logger = setup_logger()

    def list_suppliers(self, query: str = "", limit: int = 200) -> list[SupplierDTO]:
        """List or search suppliers by accent-free name or phone."""
        with self._uow_factory() as uow:
            return uow.suppliers.search(query=query, limit=limit)

    def get_supplier(self, supplier_id: int) -> SupplierDTO | None:
        """Fetch a single supplier by primary key."""
        with self._uow_factory() as uow:
            return uow.suppliers.get_by_id(supplier_id)

    def upsert_supplier(self, supplier: SupplierDTO) -> SupplierDTO:
        """Insert or update a supplier while synchronizing ``search_name``."""
        normalized = supplier.model_copy(
            update={"search_name": normalize_vi_search(supplier.name)[:150]}
        )
        with self._uow_factory() as uow:
            saved = uow.suppliers.upsert(normalized)
            self._logger.info(
                "Upsert supplier %s",
                redact_sensitive({"supplier_id": saved.supplier_id}),
            )
            return saved

    def list_suppliers_with_payable(self) -> list[SupplierDTO]:
        """Return suppliers with remaining accounts payable ``total_payable > 0``."""
        with self._uow_factory() as uow:
            all_suppliers = uow.suppliers.search("", limit=500)
        return sorted(
            [s for s in all_suppliers if s.total_payable > Decimal("0")],
            key=lambda s: (-s.total_payable, s.name.lower()),
        )

    def list_purchase_receipts(
        self,
        supplier_id: int | None = None,
        limit: int = 100,
    ) -> list[PurchaseReceiptRecordDTO]:
        """Return recent purchase receipts, optionally filtered by supplier."""
        with self._uow_factory() as uow:
            return uow.purchase_receipts.list_recent(supplier_id=supplier_id, limit=limit)

    def list_unpaid_receipts_fifo(self, supplier_id: int) -> list[PurchaseReceiptRecordDTO]:
        """Return ACTIVE UNPAID/PARTIAL receipts for a supplier ordered oldest-first."""
        with self._uow_factory() as uow:
            return uow.purchase_receipts.list_unpaid_by_supplier_fifo(supplier_id)

    def list_supplier_payments(
        self,
        supplier_id: int,
        limit: int = 100,
    ) -> list[SupplierPaymentDTO]:
        """Return historical payments made to a supplier."""
        with self._uow_factory() as uow:
            return uow.supplier_payments.list_by_supplier(supplier_id, limit=limit)

    def get_purchase_receipt(self, receipt_id: int) -> PurchaseReceiptRecordDTO | None:
        """Fetch a single purchase receipt with its line items."""
        with self._uow_factory() as uow:
            return uow.purchase_receipts.get_by_id(receipt_id)

    def cancel_purchase_receipt(
        self,
        receipt_id: int,
        reason: str = "",
    ) -> PurchaseReceiptRecordDTO:
        """Soft-cancel an ACTIVE purchase receipt in one ACID transaction (never DELETE).

        Reverses imported stock quantities, subtracts unpaid debt from ``suppliers.total_payable``,
        appends stock movements & audit log, and marks ``record_status='CANCELLED'``.
        """
        with self._uow_factory() as uow:
            rc = uow.purchase_receipts.get_by_id(receipt_id)
            if rc is None:
                raise AppError(
                    ErrorCode.ERR_INVALID_INPUT,
                    f"Không tìm thấy phiếu nhập kho ID={receipt_id}.",
                )
            if rc.record_status != "ACTIVE":
                raise AppError(
                    ErrorCode.ERR_INVOICE_NOT_ACTIVE,
                    f"Phiếu nhập {rc.receipt_code} đã bị hủy trước đó.",
                )

            supplier = uow.suppliers.get_by_id(rc.supplier_id)
            if supplier is None:
                raise AppError(
                    ErrorCode.ERR_INVALID_INPUT,
                    f"Không tìm thấy nhà cung cấp ID={rc.supplier_id}.",
                )

            for item in rc.items:
                prod = uow.products.get_by_id(item.product_id)
                if prod is None:
                    continue
                base_qty = convert_to_base_qty(item.quantity, item.conversion_rate)
                new_stock = round_qty(prod.stock_qty - base_qty)
                uow.products.adjust_stock_and_cost(
                    product_id=item.product_id,
                    new_stock_qty=new_stock,
                    new_current_cost=None,
                )
                uow.stock_movements.add(
                    StockMovementDTO(
                        product_id=item.product_id,
                        movement_type="ADJUST",
                        qty_delta=-base_qty,
                        unit_cost=round_money_2dp(item.import_unit_cost / item.conversion_rate),
                        ref_code=rc.receipt_code,
                        note=f"Hủy phiếu nhập {rc.receipt_code}: {reason.strip() or 'Nhập sai'}",
                    )
                )

            unpaid_part = max(Decimal("0"), round_vnd(rc.total_amount - rc.paid_amount))
            if unpaid_part > Decimal("0"):
                new_payable = max(Decimal("0"), round_vnd(supplier.total_payable - unpaid_part))
                uow.suppliers.update_payable(rc.supplier_id, new_payable)

            uow.purchase_receipts.update_record_status(receipt_id, "CANCELLED")
            uow.audit_logs.add(
                AuditLogDTO(
                    action_type="CANCEL_PURCHASE_RECEIPT",
                    ref_code=rc.receipt_code,
                    detail_json=json.dumps(
                        {
                            "receipt_id": receipt_id,
                            "supplier_id": rc.supplier_id,
                            "reason": reason.strip(),
                        },
                        ensure_ascii=False,
                    ),
                )
            )
            cancelled = uow.purchase_receipts.get_by_id(receipt_id)
            assert cancelled is not None

        self._logger.info("Soft-cancelled purchase receipt %s", cancelled.receipt_code)
        return cancelled

    def export_purchase_receipt_excel(
        self,
        receipt_id: int,
        output_path: Path,
    ) -> tuple[Path, str | None]:
        """Export a supplier purchase receipt to Excel with dynamic formulas and lock safety."""
        with self._uow_factory() as uow:
            rc = uow.purchase_receipts.get_by_id(receipt_id)
            if rc is None:
                raise AppError(
                    ErrorCode.ERR_INVALID_INPUT,
                    f"Không tìm thấy phiếu nhập kho ID={receipt_id}.",
                )
            sup = uow.suppliers.get_by_id(rc.supplier_id)
            settings = uow.app_settings.get_all()

        store_name = settings.get("store_name", "Cửa hàng Vật tư Điện nước")
        wb = openpyxl.Workbook()
        ws = wb.active
        assert ws is not None
        ws.title = "PhieuNhapKho"

        ws.merge_cells("A1:G1")
        ws["A1"] = f"PHIẾU NHẬP KHO VẬT TƯ — {store_name.upper()}"
        ws["A1"].font = Font(name="Arial", size=14, bold=True, color="00338D")
        ws["A1"].alignment = Alignment(horizontal="center")

        dt_str = rc.created_at.strftime("%d/%m/%Y %H:%M") if rc.created_at else "-"
        ws["A3"] = f"Mã phiếu nhập: {rc.receipt_code}"
        ws["E3"] = f"Ngày lập: {dt_str}"
        ws["A4"] = f"Nhà cung cấp: {sup.name if sup else rc.supplier_id}"
        ws["E4"] = f"SĐT NCC: {(sup.phone or '-') if sup else '-'}"
        ws["A5"] = f"Trạng thái: {rc.record_status} / {rc.payment_status}"
        ws["E5"] = f"Ghi chú: {rc.note or '-'}"

        headers = [
            "STT",
            "Tên vật tư",
            "ĐVT nhập",
            "Quy đổi",
            "Số lượng",
            "Đơn giá nhập",
            "Thành tiền",
        ]
        hdr_fill = PatternFill("solid", fgColor="D97706")
        hdr_font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
        thin = Side(style="thin", color="CBD5E1")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        for ci, lbl in enumerate(headers, start=1):
            cell = ws.cell(row=7, column=ci, value=lbl)
            cell.fill = hdr_fill
            cell.font = hdr_font
            cell.alignment = Alignment(horizontal="center")
            cell.border = border

        start_row = 8
        for idx, it in enumerate(rc.items, start=1):
            r = start_row + idx - 1
            ws.cell(row=r, column=1, value=idx)
            ws.cell(row=r, column=2, value=it.product_name_snapshot)
            ws.cell(row=r, column=3, value=it.unit_name_snapshot)
            ws.cell(row=r, column=4, value=float(it.conversion_rate))
            ws.cell(row=r, column=5, value=float(it.quantity))
            ws.cell(row=r, column=6, value=float(it.import_unit_cost)).number_format = "#,##0"
            ws.cell(row=r, column=7, value=f"=ROUND(E{r}*F{r},0)").number_format = "#,##0"
            for ci in range(1, 8):
                ws.cell(row=r, column=ci).border = border

        end_row = start_row + len(rc.items) - 1
        tot_r = end_row + 1
        ws.cell(row=tot_r, column=6, value="Tổng tiền nhập:").font = Font(bold=True)
        ws.cell(
            row=tot_r,
            column=7,
            value=f"=SUM(G{start_row}:G{end_row})" if rc.items else 0,
        ).number_format = "#,##0"
        ws.cell(row=tot_r, column=7).font = Font(bold=True, color="B91C1C")
        ws.cell(row=tot_r + 1, column=6, value="Đã trả NCC:")
        ws.cell(row=tot_r + 1, column=7, value=float(rc.paid_amount)).number_format = "#,##0"
        ws.cell(row=tot_r + 2, column=6, value="Còn nợ NCC:").font = Font(bold=True)
        ws.cell(
            row=tot_r + 2, column=7, value=f"=MAX(0,G{tot_r}-G{tot_r + 1})"
        ).number_format = "#,##0"

        for ci, w in ((1, 6), (2, 34), (3, 12), (4, 10), (5, 11), (6, 16), (7, 18)):
            ws.column_dimensions[openpyxl.utils.get_column_letter(ci)].width = w
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0

        output_path.parent.mkdir(parents=True, exist_ok=True)
        warning: str | None = None
        target = output_path
        try:
            wb.save(str(target))
        except PermissionError:
            stamp = datetime.now().strftime("%H%M%S")
            target = output_path.with_name(f"{output_path.stem}_{stamp}{output_path.suffix}")
            wb.save(str(target))
            warning = f"Tệp đích đang mở; đã tự lưu sang {target.name}."
        return target, warning

    def export_supplier_statement_excel(
        self,
        supplier_id: int,
        output_path: Path,
    ) -> tuple[Path, str | None]:
        """Export supplier accounts-payable statement (receipts + FIFO payments) to Excel."""
        with self._uow_factory() as uow:
            sup = uow.suppliers.get_by_id(supplier_id)
            if sup is None:
                raise AppError(
                    ErrorCode.ERR_INVALID_INPUT,
                    f"Không tìm thấy nhà cung cấp ID={supplier_id}.",
                )
            receipts = [
                r
                for r in uow.purchase_receipts.list_recent(supplier_id=supplier_id, limit=500)
                if r.record_status == "ACTIVE"
            ]
            payments = uow.supplier_payments.list_by_supplier(supplier_id, limit=500)
            settings = uow.app_settings.get_all()

        store_name = settings.get("store_name", "Cửa hàng Vật tư Điện nước")
        wb = openpyxl.Workbook()
        ws = wb.active
        assert ws is not None
        ws.title = "DoiChieu_CongNo_NCC"

        ws.merge_cells("A1:F1")
        ws["A1"] = f"BẢNG ĐỐI CHIẾU CÔNG NỢ NHÀ CUNG CẤP — {store_name.upper()}"
        ws["A1"].font = Font(name="Arial", size=14, bold=True, color="00338D")
        ws["A1"].alignment = Alignment(horizontal="center")

        ws["A3"] = f"Nhà cung cấp: {sup.name}"
        ws["D3"] = f"SĐT: {sup.phone or '-'}"
        ws["A4"] = f"Địa chỉ: {sup.address or '-'}"
        ws["D4"] = f"Tổng nợ phải trả hiện tại: {sup.total_payable:,.0f} đ"
        ws["D4"].font = Font(bold=True, color="B91C1C")

        hdr_fill = PatternFill("solid", fgColor="00338D")
        hdr_font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
        thin = Side(style="thin", color="CBD5E1")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        ws["A6"] = "I. DANH SÁCH PHIẾU NHẬP KHO (HIỆU LỰC)"
        ws["A6"].font = Font(bold=True)
        for ci, lbl in enumerate(
            ["Mã phiếu nhập", "Ngày nhập", "Tổng tiền", "Đã trả", "Còn nợ", "Trạng thái"], start=1
        ):
            c = ws.cell(row=7, column=ci, value=lbl)
            c.fill = hdr_fill
            c.font = hdr_font
            c.border = border

        r_cur = 8
        for rc in receipts:
            due = max(Decimal("0"), round_vnd(rc.total_amount - rc.paid_amount))
            ws.cell(row=r_cur, column=1, value=rc.receipt_code)
            ws.cell(
                row=r_cur,
                column=2,
                value=rc.created_at.strftime("%d/%m/%Y %H:%M") if rc.created_at else "-",
            )
            ws.cell(row=r_cur, column=3, value=float(rc.total_amount)).number_format = "#,##0"
            ws.cell(row=r_cur, column=4, value=float(rc.paid_amount)).number_format = "#,##0"
            ws.cell(row=r_cur, column=5, value=float(due)).number_format = "#,##0"
            ws.cell(row=r_cur, column=6, value=rc.payment_status)
            for ci in range(1, 7):
                ws.cell(row=r_cur, column=ci).border = border
            r_cur += 1

        r_cur += 1
        ws.cell(row=r_cur, column=1, value="II. LỊCH SỬ THANH TOÁN CÔNG NỢ NCC (FIFO)").font = Font(
            bold=True
        )
        r_cur += 1
        for ci, lbl in enumerate(["STT", "Ngày trả", "Số tiền trả", "Ghi chú"], start=1):
            c = ws.cell(row=r_cur, column=ci, value=lbl)
            c.fill = hdr_fill
            c.font = hdr_font
            c.border = border
        r_cur += 1
        for idx, pay in enumerate(payments, start=1):
            ws.cell(row=r_cur, column=1, value=idx)
            ws.cell(
                row=r_cur,
                column=2,
                value=pay.paid_at.strftime("%d/%m/%Y %H:%M") if pay.paid_at else "-",
            )
            ws.cell(row=r_cur, column=3, value=float(pay.amount)).number_format = "#,##0"
            ws.cell(row=r_cur, column=4, value=pay.note or "-")
            for ci in range(1, 5):
                ws.cell(row=r_cur, column=ci).border = border
            r_cur += 1

        for ci, w in ((1, 22), (2, 20), (3, 16), (4, 24), (5, 16), (6, 14)):
            ws.column_dimensions[openpyxl.utils.get_column_letter(ci)].width = w
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0

        output_path.parent.mkdir(parents=True, exist_ok=True)
        warning: str | None = None
        target = output_path
        try:
            wb.save(str(target))
        except PermissionError:
            stamp = datetime.now().strftime("%H%M%S")
            target = output_path.with_name(f"{output_path.stem}_{stamp}{output_path.suffix}")
            wb.save(str(target))
            warning = f"Tệp đích đang mở; đã tự lưu sang {target.name}."
        return target, warning

    def create_purchase_receipt(
        self,
        req: CreatePurchaseReceiptRequest,
        *,
        now: datetime | None = None,
    ) -> PurchaseReceiptRecordDTO:
        """Create a multi-item purchase receipt in one ACID transaction.

        Updates product stock (converted to base unit), recomputes moving weighted-average
        cost, appends ``IMPORT`` stock movements, updates ``suppliers.total_payable`` when
        partially paid/unpaid, and appends an audit log entry.
        """
        created_at = now or datetime.now()
        total_amount = req.total_amount
        paid_amount = round_vnd(req.paid_amount)
        if paid_amount > total_amount:
            raise AppError(
                ErrorCode.ERR_INVALID_INPUT,
                "Số tiền thanh toán ngay không được lớn hơn tổng tiền phiếu nhập.",
            )
        if paid_amount == total_amount:
            payment_status: PaymentStatus = "PAID"
        elif paid_amount == Decimal("0"):
            payment_status = "UNPAID"
        else:
            payment_status = "PARTIAL"

        with self._uow_factory() as uow:
            supplier = uow.suppliers.get_by_id(req.supplier_id)
            if supplier is None:
                raise AppError(
                    ErrorCode.ERR_INVALID_INPUT,
                    f"Không tìm thấy nhà cung cấp ID={req.supplier_id}.",
                )

            date_prefix = created_at.strftime("%Y%m%d")
            seq = uow.purchase_receipts.count_for_date_prefix(date_prefix) + 1
            receipt_code = format_purchase_receipt_code(created_at, seq)

            persisted_items: list[PurchaseReceiptItemRecordDTO] = []
            for item in req.items:
                product = uow.products.get_by_id(item.product_id)
                if product is None:
                    raise AppError(
                        ErrorCode.ERR_INVALID_INPUT,
                        f"Không tìm thấy mặt hàng ID={item.product_id}.",
                    )

                base_qty = convert_to_base_qty(item.quantity, item.conversion_rate)
                base_unit_cost = round_money_2dp(item.import_unit_cost / item.conversion_rate)
                new_avg_cost = calc_weighted_average_cost(
                    current_stock_qty=product.stock_qty,
                    current_cost=product.current_cost,
                    import_base_qty=base_qty,
                    import_base_unit_cost=base_unit_cost,
                )
                new_stock = round_qty(product.stock_qty + base_qty)
                if product.status == "OUT_OF_STOCK" and new_stock > Decimal("0"):
                    uow.products.upsert(
                        product.model_copy(
                            update={
                                "stock_qty": new_stock,
                                "current_cost": new_avg_cost,
                                "status": "ACTIVE",
                            }
                        )
                    )
                else:
                    uow.products.adjust_stock_and_cost(
                        product_id=item.product_id,
                        new_stock_qty=new_stock,
                        new_current_cost=new_avg_cost,
                    )

                uow.stock_movements.add(
                    StockMovementDTO(
                        product_id=item.product_id,
                        movement_type="IMPORT",
                        qty_delta=base_qty,
                        unit_cost=base_unit_cost,
                        ref_code=receipt_code,
                        created_at=created_at,
                        note=f"Nhập kho từ {supplier.name} ({item.quantity} {item.unit_name})",
                    )
                )

                persisted_items.append(
                    PurchaseReceiptItemRecordDTO(
                        product_id=item.product_id,
                        product_name_snapshot=product.name,
                        unit_name_snapshot=item.unit_name,
                        conversion_rate=item.conversion_rate,
                        quantity=item.quantity,
                        import_unit_cost=item.import_unit_cost,
                        line_total=item.line_total,
                    )
                )

            header = PurchaseReceiptRecordDTO(
                receipt_code=receipt_code,
                supplier_id=req.supplier_id,
                created_at=created_at,
                total_amount=total_amount,
                paid_amount=paid_amount,
                payment_status=payment_status,
                record_status="ACTIVE",
                note=req.note.strip() or None,
            )
            saved = uow.purchase_receipts.create_with_items(header, persisted_items)

            unpaid_delta = round_vnd(total_amount - paid_amount)
            if unpaid_delta > Decimal("0"):
                uow.suppliers.update_payable(
                    req.supplier_id,
                    round_vnd(supplier.total_payable + unpaid_delta),
                )

            uow.audit_logs.add(
                AuditLogDTO(
                    action_type="CREATE_PURCHASE_RECEIPT",
                    ref_code=saved.receipt_code,
                    detail_json=json.dumps(
                        {
                            "supplier_id": req.supplier_id,
                            "item_count": len(persisted_items),
                            "payment_status": payment_status,
                        },
                        ensure_ascii=False,
                    ),
                    created_at=created_at,
                )
            )

        self._logger.info("Created purchase receipt %s", saved.receipt_code)
        return saved

    def record_supplier_payment(
        self,
        supplier_id: int,
        amount: Decimal,
        note: str = "",
        *,
        paid_at: datetime | None = None,
    ) -> SupplierPaymentResultDTO:
        """Apply a supplier payment in FIFO order across oldest unpaid purchase receipts."""
        pay_dec = round_vnd(ensure_decimal(amount))
        if pay_dec <= Decimal("0"):
            raise AppError(
                ErrorCode.ERR_INVALID_INPUT,
                "Số tiền trả nhà cung cấp phải lớn hơn 0.",
            )

        tx_time = paid_at or datetime.now()
        with self._uow_factory() as uow:
            supplier = uow.suppliers.get_by_id(supplier_id)
            if supplier is None:
                raise AppError(
                    ErrorCode.ERR_INVALID_INPUT,
                    f"Không tìm thấy nhà cung cấp ID={supplier_id}.",
                )
            if pay_dec > supplier.total_payable:
                raise AppError(
                    ErrorCode.ERR_DEBT_OVERPAY,
                    "Số tiền trả vượt quá công nợ phải trả hiện tại "
                    f"({supplier.total_payable:,.0f} đ).",
                )

            unpaid_receipts = uow.purchase_receipts.list_unpaid_by_supplier_fifo(supplier_id)
            remaining_to_apply = pay_dec
            allocations: list[SupplierPaymentAllocationDTO] = []

            for rc in unpaid_receipts:
                if remaining_to_apply <= Decimal("0"):
                    break
                assert rc.receipt_id is not None
                rc_due = round_vnd(rc.total_amount - rc.paid_amount)
                if rc_due <= Decimal("0"):
                    continue
                applied = min(rc_due, remaining_to_apply)
                new_paid = round_vnd(rc.paid_amount + applied)
                new_status: PaymentStatus = "PAID" if new_paid >= rc.total_amount else "PARTIAL"
                uow.purchase_receipts.update_payment(
                    receipt_id=rc.receipt_id,
                    paid_amount=new_paid,
                    payment_status=new_status,
                )
                allocations.append(
                    SupplierPaymentAllocationDTO(
                        receipt_id=rc.receipt_id,
                        receipt_code=rc.receipt_code,
                        applied_amount=applied,
                        new_paid_amount=new_paid,
                        new_payment_status=new_status,
                    )
                )
                remaining_to_apply = round_vnd(remaining_to_apply - applied)

            new_payable = round_vnd(supplier.total_payable - pay_dec)
            assert new_payable >= Decimal("0")
            uow.suppliers.update_payable(supplier_id, new_payable)

            saved_payment = uow.supplier_payments.add(
                SupplierPaymentDTO(
                    supplier_id=supplier_id,
                    amount=pay_dec,
                    paid_at=tx_time,
                    note=note.strip() or None,
                )
            )
            uow.audit_logs.add(
                AuditLogDTO(
                    action_type="SUPPLIER_PAYMENT_FIFO",
                    ref_code=f"SUP-{supplier_id}",
                    detail_json=json.dumps(
                        {
                            "supplier_id": supplier_id,
                            "allocated_receipts": [a.receipt_code for a in allocations],
                        },
                        ensure_ascii=False,
                    ),
                    created_at=tx_time,
                )
            )

        self._logger.info("Recorded FIFO supplier payment for supplier_id=%s", supplier_id)
        return SupplierPaymentResultDTO(
            payment=saved_payment,
            supplier_id=supplier_id,
            previous_payable=supplier.total_payable,
            remaining_payable=new_payable,
            allocations=tuple(allocations),
        )
