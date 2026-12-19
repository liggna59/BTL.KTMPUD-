"""Pure UI display formatting and input parsing helpers (no business math)."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from src.core.errors import ElectroFlowError, ErrorCode

STATUS_VI: dict[str, str] = {
    "ACTIVE": "Hiệu lực",
    "REPLACED": "Đã thay thế",
    "CANCELLED": "Đã hủy",
}

PAYMENT_VI: dict[str, str] = {
    "PAID": "Đã trả đủ",
    "PARTIAL": "Trả một phần",
    "UNPAID": "Chưa trả",
}

_ONE = Decimal("1")


def fmt_vnd(value: Decimal, suffix: str = " đ") -> str:
    """Format monetary Decimal as Vietnamese dot-separated currency (e.g. '1.250.000 đ')."""
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ElectroFlowError(ErrorCode.ERR_INVALID_INPUT, "Giá trị tiền tệ không hợp lệ.")
    rounded = value.quantize(_ONE, rounding=ROUND_HALF_UP)
    formatted = f"{int(rounded):,}".replace(",", ".")
    return f"{formatted}{suffix}"


def fmt_qty(value: Decimal) -> str:
    """Format Decimal quantity without trailing zeroes (e.g. '1.50' -> '1.5', '100.00' -> '100')."""
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ElectroFlowError(ErrorCode.ERR_INVALID_INPUT, "Giá trị số lượng không hợp lệ.")
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def parse_money(text: str) -> Decimal:
    """Parse user-entered money text (supporting '.', spaces, 'đ', and ',') to Decimal."""
    cleaned = text.strip()
    if not cleaned:
        return Decimal("0")
    for token in ("đ", "Đ", "₫", "vnd", "VND", " "):
        cleaned = cleaned.replace(token, "")
    cleaned = cleaned.replace(".", "").replace(",", ".")
    if not cleaned:
        return Decimal("0")
    try:
        dec = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ElectroFlowError(
            ErrorCode.ERR_INVALID_INPUT,
            f"Số tiền không hợp lệ: {text!r}",
        ) from exc
    if not dec.is_finite():
        raise ElectroFlowError(ErrorCode.ERR_INVALID_INPUT, "Số tiền phải là số hữu hạn.")
    return dec


def parse_qty(text: str) -> Decimal:
    """Parse quantity text (supporting '.' or ',' decimal separator), requiring > 0."""
    cleaned = text.strip().replace(" ", "").replace(",", ".")
    if not cleaned:
        raise ElectroFlowError(
            ErrorCode.ERR_INVALID_INPUT,
            "Số lượng không được để trống.",
        )
    try:
        dec = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ElectroFlowError(
            ErrorCode.ERR_INVALID_INPUT,
            f"Số lượng không hợp lệ: {text!r}",
        ) from exc
    if not dec.is_finite() or dec <= Decimal("0"):
        raise ElectroFlowError(
            ErrorCode.ERR_INVALID_INPUT,
            "Số lượng phải là số dương lớn hơn 0.",
        )
    return dec
