"""Invoice code generation, revision numbering (-R1/-R2), and export file naming."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from src.core.errors import ElectroFlowError, ErrorCode
from src.core.text_normalizer import build_safe_customer_slug

_INVOICE_CODE_RE = re.compile(r"^HD-(\d{8})-(\d{4})(?:-R(\d+))?$")


@dataclass(frozen=True)
class ParsedInvoiceCode:
    """Structured components extracted from an invoice code."""

    base_code: str
    date_part: str
    daily_seq: int
    revision_no: int


def format_invoice_code(
    sale_date: date | datetime,
    daily_seq: int,
    revision_no: int = 0,
) -> str:
    """Format canonical invoice code ``HD-YYYYMMDD-XXXX`` or ``HD-YYYYMMDD-XXXX-R{n}``."""
    if daily_seq <= 0 or daily_seq > 9999:
        raise ElectroFlowError(
            ErrorCode.ERR_INVALID_INPUT,
            "Số thứ tự hóa đơn trong ngày phải nằm trong khoảng 1..9999.",
        )
    if revision_no < 0:
        raise ElectroFlowError(
            ErrorCode.ERR_INVALID_INPUT,
            "Số phiên bản sửa hóa đơn không được âm.",
        )
    date_str = sale_date.strftime("%Y%m%d")
    base = f"HD-{date_str}-{daily_seq:04d}"
    return f"{base}-R{revision_no}" if revision_no > 0 else base


def parse_invoice_code(code: str) -> ParsedInvoiceCode | None:
    """Parse an invoice code into base code, date, daily sequence, and revision number."""
    match = _INVOICE_CODE_RE.match(code.strip())
    if not match:
        return None
    date_part, seq_str, rev_str = match.groups()
    daily_seq = int(seq_str)
    revision_no = int(rev_str) if rev_str is not None else 0
    base_code = f"HD-{date_part}-{seq_str}"
    return ParsedInvoiceCode(
        base_code=base_code,
        date_part=date_part,
        daily_seq=daily_seq,
        revision_no=revision_no,
    )


def next_revision_code(current_invoice_code: str) -> tuple[str, int]:
    """Generate the next revision code and version_no from an existing invoice code.

    Examples:
        ``HD-20261215-0014`` -> ``("HD-20261215-0014-R1", 2)``
        ``HD-20261215-0014-R1`` -> ``("HD-20261215-0014-R2", 3)``
    """
    parsed = parse_invoice_code(current_invoice_code)
    if parsed is None:
        raise ElectroFlowError(
            ErrorCode.ERR_INVALID_INPUT,
            f"Mã hóa đơn không đúng định dạng chuẩn HD-YYYYMMDD-XXXX: {current_invoice_code!r}",
        )
    next_rev = parsed.revision_no + 1
    next_code = f"{parsed.base_code}-R{next_rev}"
    version_no = next_rev + 1
    assert version_no >= 2
    return next_code, version_no


def build_invoice_export_filename(
    invoice_code: str,
    customer_name: str | None,
    ext: Literal["docx", "xlsx"],
) -> str:
    """Build standardized export filename ``{invoice_code}_{Customer_Slug}.{ext}``."""
    slug = build_safe_customer_slug(customer_name)
    return f"{invoice_code.strip()}_{slug}.{ext}"
