"""Offline EMVCo VietQR payload builder and PNG generator."""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal
from pathlib import Path

import qrcode

from src.core.errors import AppError, ErrorCode
from src.core.pricing import ensure_decimal, round_vnd


def crc16_ccitt_false(payload: str) -> str:
    """Calculate EMVCo CRC-16/CCITT-FALSE (poly=0x1021, init=0xFFFF) uppercase hex."""
    crc = 0xFFFF
    for byte in payload.encode("ascii"):
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def _tlv(tag: str, value: str) -> str:
    """Format an EMVCo Tag-Length-Value segment."""
    if len(tag) != 2:
        raise ValueError(f"EMVCo tag must be 2 chars, got {tag!r}")
    return f"{tag}{len(value):02d}{value}"


def _sanitize_add_info(raw: str) -> str:
    """Convert Vietnamese text into safe ASCII reference string up to 50 chars."""
    if not raw.strip():
        return ""
    text = raw.strip().replace("đ", "d").replace("Đ", "D")
    no_marks = "".join(
        ch for ch in unicodedata.normalize("NFD", text) if unicodedata.category(ch) != "Mn"
    )
    cleaned = re.sub(r"[^a-zA-Z0-9 \-]", " ", no_marks).strip()
    cleaned = re.sub(r"\s+", " ", cleaned).upper()
    return cleaned[:25]


def build_vietqr_payload(
    bank_bin: str,
    account_no: str,
    amount_vnd: Decimal | int,
    add_info: str = "",
) -> str:
    """Build a 100% offline EMVCo VietQR payload (NAPAS247 v1.5.2, limit < 500M VND)."""
    clean_bin = bank_bin.strip()
    clean_acc = account_no.strip()
    if not re.fullmatch(r"\d{6}", clean_bin):
        raise AppError(
            ErrorCode.ERR_INVALID_INPUT,
            "Mã BIN ngân hàng VietQR phải gồm đúng 6 chữ số.",
        )
    if not clean_acc or not re.fullmatch(r"[A-Za-z0-9]{4,19}", clean_acc):
        raise AppError(
            ErrorCode.ERR_INVALID_INPUT,
            "Số tài khoản ngân hàng VietQR không hợp lệ (4-19 ký tự chữ/số theo chuẩn NAPAS).",
        )

    amt_dec = round_vnd(ensure_decimal(amount_vnd))
    if amt_dec < Decimal("0"):
        raise AppError(
            ErrorCode.ERR_INVALID_INPUT,
            "Số tiền VietQR không được âm.",
        )

    is_dynamic = amt_dec > Decimal("0")
    beneficiary = _tlv("00", clean_bin) + _tlv("01", clean_acc)
    merchant_acct = (
        _tlv("00", "A000000727")
        + _tlv("01", beneficiary)
        + _tlv("02", "QRIBFTTA")
    )

    parts = [
        _tlv("00", "01"),
        _tlv("01", "12" if is_dynamic else "11"),
        _tlv("38", merchant_acct),
        _tlv("53", "704"),
    ]
    if is_dynamic:
        parts.append(_tlv("54", str(int(amt_dec))))
    parts.append(_tlv("58", "VN"))

    safe_note = _sanitize_add_info(add_info)
    if safe_note:
        parts.append(_tlv("62", _tlv("08", safe_note)))

    body_with_crc_prefix = "".join(parts) + "6304"
    checksum = crc16_ccitt_false(body_with_crc_prefix)
    return body_with_crc_prefix + checksum


def generate_vietqr_png(
    bank_bin: str,
    account_no: str,
    amount_vnd: Decimal | int,
    add_info: str,
    output_path: Path,
    *,
    box_size: int = 8,
    border: int = 2,
) -> Path:
    """Render an offline VietQR PNG image from EMVCo payload to ``output_path``."""
    payload = build_vietqr_payload(
        bank_bin=bank_bin,
        account_no=account_no,
        amount_vnd=amount_vnd,
        add_info=add_info,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=border,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    img.save(str(output_path))
    return output_path
