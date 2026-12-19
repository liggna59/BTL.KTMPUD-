"""F3 Revenue, snapshot-COGS gross profit, 2-sheet Excel tax book, and XML export service."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from src.core.errors import ElectroFlowError, ErrorCode
from src.core.models import (
    CustomerDTO,
    DailyProfitRowDTO,
    InvoiceRecordDTO,
    ProfitSummaryDTO,
    TaxLineDTO,
)
from src.core.pricing import calc_line_cogs_and_profit, round_vnd
from src.infra.tax_exporter import export_tax_excel as infra_export_tax_excel
from src.infra.tax_exporter import export_tax_xml as infra_export_tax_xml
from src.repositories.interfaces import IUnitOfWork

__all__ = [
    "DailyProfitRowDTO",
    "ProfitSummaryDTO",
    "ReportTaxService",
    "TaxLineDTO",
]


def _month_window(year: int, month: int) -> tuple[datetime, datetime]:
    if year < 2000 or month < 1 or month > 12:
        raise ElectroFlowError(
            ErrorCode.ERR_INVALID_INPUT,
            f"Kỳ kê khai không hợp lệ: {year:04d}-{month:02d}",
        )
    start = datetime(year, month, 1, 0, 0, 0)
    if month == 12:
        end = datetime(year + 1, 1, 1, 0, 0, 0)
    else:
        end = datetime(year, month + 1, 1, 0, 0, 0)
    return start, end


class ReportTaxService:
    """Service layer for F3 gross profit reporting and tax declaration exports."""

    def __init__(self, uow_factory: Callable[[], IUnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def get_profit_summary(
        self,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> ProfitSummaryDTO:
        """Compute revenue, snapshot COGS, and gross profit across ACTIVE invoices."""
        with self._uow_factory() as uow:
            invoices = uow.invoices.list_active_with_items(date_from=date_from, date_to=date_to)
        return self._aggregate_profit(invoices)

    def export_tax_excel(
        self,
        date_from: datetime,
        date_to: datetime,
        output_path: Path,
        *,
        period_label: str = "",
    ) -> tuple[Path, str | None]:
        """Export 2-sheet Excel workbook (clean Sheet 1 + internal COGS Sheet 2)."""
        with self._uow_factory() as uow:
            invoices = uow.invoices.list_active_with_items(date_from=date_from, date_to=date_to)
            store_info = uow.app_settings.get_all()
            customers_by_id = self._load_customers(uow, invoices)
            sku_by_pid: dict[int, str] = {}
            for inv in invoices:
                for item in inv.items:
                    if item.product_id not in sku_by_pid:
                        prod = uow.products.get_by_id(item.product_id)
                        sku_by_pid[item.product_id] = prod.sku if prod is not None else ""

        summary = self._aggregate_profit(invoices)
        tax_rows: list[TaxLineDTO] = []
        stt = 0
        for inv in invoices:
            cust = customers_by_id.get(inv.customer_id) if inv.customer_id is not None else None
            cust_name = cust.full_name if cust is not None else "Khách lẻ"
            cust_tax = (cust.tax_code or "") if cust is not None else ""
            inv_dt = inv.created_at or datetime.now()
            for item in inv.items:
                stt += 1
                tax_rows.append(
                    TaxLineDTO(
                        stt=stt,
                        created_at=inv_dt,
                        invoice_code=inv.invoice_code,
                        customer_name=cust_name,
                        customer_tax_code=cust_tax,
                        sku=sku_by_pid.get(item.product_id, ""),
                        product_name=item.product_name_snapshot,
                        unit_name=item.unit_name_snapshot,
                        quantity=item.quantity,
                        unit_price=item.unit_price,
                        line_revenue=item.line_total,
                        note=inv.note or "",
                    )
                )

        label = period_label or f"{date_from.strftime('%d/%m/%Y')} - {date_to.strftime('%d/%m/%Y')}"
        return infra_export_tax_excel(
            tax_rows=tax_rows,
            summary=summary,
            store_info=store_info,
            period_label=label,
            output_path=output_path,
        )

    def export_tax_xml(
        self,
        year: int,
        month: int,
        output_path: Path,
    ) -> tuple[Path, str | None]:
        """Export UTF-8 ``<BangKeBanRa>`` XML declaration for a specific ``YYYY-MM`` month."""
        date_from, date_to = _month_window(year, month)
        with self._uow_factory() as uow:
            invoices = uow.invoices.list_active_with_items(date_from=date_from, date_to=date_to)
            store_info = uow.app_settings.get_all()
            customers_by_id = self._load_customers(uow, invoices)

        return infra_export_tax_xml(
            invoices=invoices,
            customers_by_id=customers_by_id,
            store_info=store_info,
            period_yyyymm=f"{year:04d}-{month:02d}",
            output_path=output_path,
        )

    @staticmethod
    def _load_customers(
        uow: IUnitOfWork,
        invoices: list[InvoiceRecordDTO],
    ) -> dict[int, CustomerDTO]:
        result: dict[int, CustomerDTO] = {}
        for inv in invoices:
            if inv.customer_id is not None and inv.customer_id not in result:
                cust = uow.customers.get_by_id(inv.customer_id)
                if cust is not None:
                    result[inv.customer_id] = cust
        return result

    @staticmethod
    def _aggregate_profit(invoices: list[InvoiceRecordDTO]) -> ProfitSummaryDTO:
        active = [inv for inv in invoices if inv.record_status == "ACTIVE"]
        total_revenue = Decimal("0")
        total_cogs = Decimal("0")
        daily_stats: dict[str, dict[str, object]] = defaultdict(
            lambda: {"count": 0, "revenue": Decimal("0"), "cogs": Decimal("0")}
        )

        for inv in active:
            day_key = (inv.created_at or datetime.now()).strftime("%Y-%m-%d")
            bucket = daily_stats[day_key]
            bucket["count"] = int(bucket["count"]) + 1
            for item in inv.items:
                line_cogs, _ = calc_line_cogs_and_profit(
                    quantity=item.quantity,
                    conversion_rate=item.conversion_rate,
                    cost_price_at_sale=item.cost_price_at_sale,
                    line_total=item.line_total,
                )
                total_revenue += item.line_total
                total_cogs += line_cogs
                bucket["revenue"] = Decimal(bucket["revenue"]) + item.line_total
                bucket["cogs"] = Decimal(bucket["cogs"]) + line_cogs

        gross_profit = total_revenue - total_cogs
        assert total_cogs + gross_profit == total_revenue

        margin_pct = (
            ((gross_profit * Decimal("100")) / total_revenue).quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP,
            )
            if total_revenue > Decimal("0")
            else Decimal("0")
        )
        est_vat = round_vnd(total_revenue * Decimal("0.01"))
        est_pit = round_vnd(total_revenue * Decimal("0.005"))

        daily_rows = tuple(
            DailyProfitRowDTO(
                sale_date=day,
                invoice_count=int(info["count"]),
                revenue=Decimal(info["revenue"]),
                cogs=Decimal(info["cogs"]),
                gross_profit=Decimal(info["revenue"]) - Decimal(info["cogs"]),
            )
            for day, info in sorted(daily_stats.items(), reverse=True)
        )

        return ProfitSummaryDTO(
            active_invoice_count=len(active),
            total_revenue=total_revenue,
            total_cogs=total_cogs,
            gross_profit=gross_profit,
            gross_margin_pct=margin_pct,
            estimated_vat_1pct=est_vat,
            estimated_pit_05pct=est_pit,
            daily_rows=daily_rows,
        )
