"""Strict Decimal monetary, unit-conversion, and weighted-average-cost calculations."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Literal

from src.core.errors import ElectroFlowError, ErrorCode

PaymentStatus = Literal["PAID", "PARTIAL", "UNPAID"]

_ONE = Decimal("1")
_ZERO = Decimal("0")
_TWO_DP = Decimal("0.01")
_HUNDRED = Decimal("100")


def ensure_decimal(val: Decimal | int | str) -> Decimal:
    """Convert int/str/Decimal to Decimal while strictly forbidding float and bool."""
    if isinstance(val, bool):
        raise TypeError("Boolean value is not allowed in Decimal business logic.")
    if isinstance(val, float):
        raise TypeError("Float value is strictly forbidden in business logic; use Decimal.")
    if isinstance(val, Decimal):
        if not val.is_finite():
            raise ElectroFlowError(
                ErrorCode.ERR_INVALID_INPUT,
                "Giá trị số phải hữu hạn (không chấp nhận NaN hoặc Infinity).",
            )
        return val
    if isinstance(val, int):
        return Decimal(val)
    if isinstance(val, str):
        cleaned = val.strip()
        if not cleaned:
            raise ElectroFlowError(ErrorCode.ERR_INVALID_INPUT, "Chuỗi số không được rỗng.")
        try:
            parsed = Decimal(cleaned)
        except InvalidOperation as exc:
            raise ElectroFlowError(
                ErrorCode.ERR_INVALID_INPUT,
                f"Giá trị số không hợp lệ: {val!r}",
            ) from exc
        if not parsed.is_finite():
            raise ElectroFlowError(
                ErrorCode.ERR_INVALID_INPUT,
                "Giá trị số phải hữu hạn.",
            )
        return parsed
    raise TypeError(f"Unsupported numeric type for Decimal conversion: {type(val).__name__}")


def round_vnd(amount: Decimal) -> Decimal:
    """Round a monetary amount to whole VND using ROUND_HALF_UP."""
    dec = ensure_decimal(amount)
    return dec.quantize(_ONE, rounding=ROUND_HALF_UP)


def round_money_2dp(amount: Decimal) -> Decimal:
    """Round a unit cost or intermediate amount to 2 decimal places using ROUND_HALF_UP."""
    dec = ensure_decimal(amount)
    return dec.quantize(_TWO_DP, rounding=ROUND_HALF_UP)


def round_qty(qty: Decimal) -> Decimal:
    """Round a quantity or conversion rate to 2 decimal places using ROUND_HALF_UP."""
    dec = ensure_decimal(qty)
    return dec.quantize(_TWO_DP, rounding=ROUND_HALF_UP)


def convert_to_base_qty(quantity: Decimal, conversion_rate: Decimal) -> Decimal:
    """Convert a sale/import quantity into the product's base unit quantity."""
    qty_dec = ensure_decimal(quantity)
    rate_dec = ensure_decimal(conversion_rate)
    if qty_dec <= _ZERO or rate_dec <= _ZERO:
        raise ElectroFlowError(
            ErrorCode.ERR_INVALID_INPUT,
            "Số lượng và tỷ lệ quy đổi phải lớn hơn 0.",
        )
    base_qty = (qty_dec * rate_dec).quantize(_TWO_DP, rounding=ROUND_HALF_UP)
    assert base_qty > _ZERO
    return base_qty


def calc_weighted_average_cost(
    current_stock_qty: Decimal,
    current_cost: Decimal,
    import_base_qty: Decimal,
    import_base_unit_cost: Decimal,
) -> Decimal:
    """Compute moving weighted-average base unit cost upon batch stock import."""
    stock_dec = ensure_decimal(current_stock_qty)
    curr_cost_dec = ensure_decimal(current_cost)
    imp_qty_dec = ensure_decimal(import_base_qty)
    imp_cost_dec = ensure_decimal(import_base_unit_cost)

    if curr_cost_dec < _ZERO or imp_cost_dec < _ZERO:
        raise ElectroFlowError(ErrorCode.ERR_INVALID_INPUT, "Giá vốn không được âm.")
    if imp_qty_dec <= _ZERO:
        raise ElectroFlowError(ErrorCode.ERR_INVALID_INPUT, "Số lượng nhập kho phải lớn hơn 0.")

    if stock_dec > _ZERO:
        total_value = (stock_dec * curr_cost_dec) + (imp_qty_dec * imp_cost_dec)
        total_qty = stock_dec + imp_qty_dec
        new_cost = (total_value / total_qty).quantize(_TWO_DP, rounding=ROUND_HALF_UP)
    else:
        new_cost = imp_cost_dec.quantize(_TWO_DP, rounding=ROUND_HALF_UP)

    assert new_cost >= _ZERO
    return new_cost


def calc_line_total(quantity: Decimal, unit_price: Decimal) -> Decimal:
    """Calculate line total rounded to whole VND."""
    qty_dec = ensure_decimal(quantity)
    price_dec = ensure_decimal(unit_price)
    if qty_dec <= _ZERO:
        raise ElectroFlowError(ErrorCode.ERR_INVALID_INPUT, "Số lượng phải lớn hơn 0.")
    if price_dec < _ZERO:
        raise ElectroFlowError(ErrorCode.ERR_INVALID_INPUT, "Đơn giá không được âm.")
    line_total = round_vnd(qty_dec * price_dec)
    assert line_total >= _ZERO
    return line_total


@dataclass(frozen=True)
class InvoiceTotals:
    """Immutable result of invoice monetary aggregation."""

    subtotal_amount: Decimal
    discount_amount: Decimal
    vat_rate: Decimal
    vat_amount: Decimal
    total_amount: Decimal
    paid_amount: Decimal
    debt_amount: Decimal
    payment_status: PaymentStatus


def calc_invoice_totals(
    line_totals: Sequence[Decimal],
    discount_amount: Decimal = _ZERO,
    vat_rate: Decimal = _ZERO,
    paid_amount: Decimal | None = None,
) -> InvoiceTotals:
    """Compute subtotal, VAT, grand total, debt, and payment status with invariants."""
    normalized_lines = [round_vnd(ensure_decimal(item)) for item in line_totals]
    if not normalized_lines:
        raise ElectroFlowError(ErrorCode.ERR_CART_EMPTY)

    discount_dec = round_vnd(ensure_decimal(discount_amount))
    vat_rate_dec = ensure_decimal(vat_rate)

    if discount_dec < _ZERO:
        raise ElectroFlowError(ErrorCode.ERR_INVALID_INPUT, "Chiết khấu không được âm.")
    if vat_rate_dec < _ZERO or vat_rate_dec > _HUNDRED:
        raise ElectroFlowError(ErrorCode.ERR_INVALID_INPUT, "Thuế suất VAT phải từ 0% đến 100%.")

    subtotal_amount = sum(normalized_lines, _ZERO)
    if discount_dec > subtotal_amount:
        raise ElectroFlowError(
            ErrorCode.ERR_INVALID_INPUT,
            "Chiết khấu không được lớn hơn tổng tiền hàng.",
        )

    taxable_amount = subtotal_amount - discount_dec
    vat_amount = round_vnd(taxable_amount * vat_rate_dec / _HUNDRED)
    total_amount = taxable_amount + vat_amount

    actual_paid = total_amount if paid_amount is None else round_vnd(ensure_decimal(paid_amount))
    if actual_paid < _ZERO:
        raise ElectroFlowError(ErrorCode.ERR_INVALID_INPUT, "Số tiền khách trả không được âm.")

    if actual_paid >= total_amount:
        debt_amount = _ZERO
        payment_status: PaymentStatus = "PAID"
    elif actual_paid == _ZERO:
        debt_amount = total_amount
        payment_status = "UNPAID"
    else:
        debt_amount = total_amount - actual_paid
        payment_status = "PARTIAL"

    # Defensive invariants (Slide Ch.4)
    assert subtotal_amount == sum(normalized_lines, _ZERO)
    assert total_amount == subtotal_amount - discount_amount_check(discount_dec) + vat_amount
    assert (actual_paid >= total_amount and debt_amount == _ZERO) or (
        actual_paid + debt_amount == total_amount
    )

    return InvoiceTotals(
        subtotal_amount=subtotal_amount,
        discount_amount=discount_dec,
        vat_rate=vat_rate_dec,
        vat_amount=vat_amount,
        total_amount=total_amount,
        paid_amount=actual_paid,
        debt_amount=debt_amount,
        payment_status=payment_status,
    )


def discount_amount_check(discount: Decimal) -> Decimal:
    """Return validated non-negative discount invariant helper."""
    assert discount >= _ZERO
    return discount


def calc_line_cogs_and_profit(
    quantity: Decimal,
    conversion_rate: Decimal,
    cost_price_at_sale: Decimal,
    line_total: Decimal,
) -> tuple[Decimal, Decimal]:
    """Calculate snapshot COGS and gross profit for an invoice line item."""
    qty_dec = ensure_decimal(quantity)
    rate_dec = ensure_decimal(conversion_rate)
    cost_dec = ensure_decimal(cost_price_at_sale)
    total_dec = round_vnd(ensure_decimal(line_total))
    cogs = round_vnd(qty_dec * rate_dec * cost_dec)
    profit = total_dec - cogs
    assert cogs + profit == total_dec
    return cogs, profit


def format_vnd(amount: Decimal | int, suffix: str = " đ") -> str:
    """Format VND amount with dot thousand separators (e.g. ``1.250.000 đ``)."""
    rounded = int(round_vnd(ensure_decimal(amount)))
    formatted = f"{rounded:,}".replace(",", ".")
    return f"{formatted}{suffix}"
