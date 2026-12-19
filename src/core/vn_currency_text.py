"""Vietnamese currency-to-words converter (Pure Python, Decimal-only)."""

from __future__ import annotations

from decimal import Decimal

from src.core.errors import ElectroFlowError, ErrorCode
from src.core.pricing import ensure_decimal, round_vnd

_DIGITS = (
    "không",
    "một",
    "hai",
    "ba",
    "bốn",
    "năm",
    "sáu",
    "bảy",
    "tám",
    "chín",
)

_GROUP_UNITS = (
    "",
    "nghìn",
    "triệu",
    "tỷ",
    "nghìn tỷ",
    "triệu tỷ",
)


def _read_three_digits(group: int, read_zero_hundred: bool) -> str:
    """Read a 3-digit integer (0..999) in standard Vietnamese accounting phrasing."""
    assert 0 <= group <= 999
    hundred = group // 100
    ten = (group % 100) // 10
    unit = group % 10

    parts: list[str] = []

    if hundred > 0 or read_zero_hundred:
        parts.extend((_DIGITS[hundred], "trăm"))

    if ten > 1:
        parts.extend((_DIGITS[ten], "mươi"))
        if unit == 1:
            parts.append("mốt")
        elif unit == 5:
            parts.append("lăm")
        elif unit > 0:
            parts.append(_DIGITS[unit])
    elif ten == 1:
        parts.append("mười")
        if unit == 5:
            parts.append("lăm")
        elif unit > 0:
            parts.append(_DIGITS[unit])
    else:
        if (hundred > 0 or read_zero_hundred) and unit > 0:
            parts.extend(("lẻ", _DIGITS[unit]))
        elif unit > 0:
            parts.append(_DIGITS[unit])

    return " ".join(parts)


def number_to_vn_words(amount: Decimal | int) -> str:
    """Convert a non-negative VND Decimal/int amount into Vietnamese words."""
    dec_amount = ensure_decimal(amount)
    if dec_amount < Decimal("0"):
        raise ElectroFlowError(
            ErrorCode.ERR_INVALID_INPUT,
            "Số tiền chuyển đổi sang chữ không được âm.",
        )

    value = int(round_vnd(dec_amount))
    if value == 0:
        return "Không đồng"

    groups: list[int] = []
    temp = value
    while temp > 0:
        groups.append(temp % 1000)
        temp //= 1000

    parts: list[str] = []
    highest_idx = len(groups) - 1
    for idx in range(highest_idx, -1, -1):
        grp = groups[idx]
        if grp == 0:
            continue
        read_zero_hundred = idx < highest_idx
        group_text = _read_three_digits(grp, read_zero_hundred)
        unit_name = _GROUP_UNITS[idx] if idx < len(_GROUP_UNITS) else ""
        parts.append(f"{group_text} {unit_name}".strip() if unit_name else group_text)

    joined = " ".join(parts).strip()
    if not joined:
        return "Không đồng"

    result = joined[0].upper() + joined[1:] + " đồng chẵn"
    assert result.endswith("đồng chẵn")
    return result
