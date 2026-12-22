"""Standardized error codes and domain exceptions for the retail management application."""

from __future__ import annotations

from enum import StrEnum
from typing import Any


class ErrorCode(StrEnum):
    """Canonical error codes shared across Core, Services, Repositories, and UI."""

    ERR_CART_EMPTY = "ERR_CART_EMPTY"
    ERR_INVALID_INPUT = "ERR_INVALID_INPUT"
    ERR_DEBT_NO_CUSTOMER = "ERR_DEBT_NO_CUSTOMER"
    ERR_STOCK_INSUFFICIENT = "ERR_STOCK_INSUFFICIENT"
    ERR_INVOICE_NOT_ACTIVE = "ERR_INVOICE_NOT_ACTIVE"
    ERR_DEBT_OVERPAY = "ERR_DEBT_OVERPAY"
    ERR_EXPORT_FILE_LOCKED = "ERR_EXPORT_FILE_LOCKED"
    ERR_BACKUP_AUTH_FAILED = "ERR_BACKUP_AUTH_FAILED"
    ERR_LICENSE_INVALID = "ERR_LICENSE_INVALID"


DEFAULT_ERROR_MESSAGES: dict[ErrorCode, str] = {
    ErrorCode.ERR_CART_EMPTY: "Giỏ hàng đang trống. Vui lòng thêm ít nhất một mặt hàng.",
    ErrorCode.ERR_INVALID_INPUT: "Dữ liệu nhập không hợp lệ. Vui lòng kiểm tra lại.",
    ErrorCode.ERR_DEBT_NO_CUSTOMER: "Đơn ghi nợ bắt buộc phải chọn hoặc tạo khách hàng / thợ thầu.",
    ErrorCode.ERR_STOCK_INSUFFICIENT: "Số lượng bán vượt quá tồn kho hiện tại.",
    ErrorCode.ERR_INVOICE_NOT_ACTIVE: (
        "Chỉ được phép chỉnh sửa hoặc hủy hóa đơn ở trạng thái hiệu lực (ACTIVE)."
    ),
    ErrorCode.ERR_DEBT_OVERPAY: "Số tiền trả nợ không được lớn hơn tổng dư nợ hiện tại.",
    ErrorCode.ERR_EXPORT_FILE_LOCKED: (
        "File Word/Excel đang được mở. Hệ thống đã lưu sang bản dự phòng."
    ),
    ErrorCode.ERR_BACKUP_AUTH_FAILED: (
        "Sai mật khẩu sao lưu hoặc tệp .efbak bị hỏng / không hợp lệ."
    ),
    ErrorCode.ERR_LICENSE_INVALID: "Khóa bản quyền Ed25519 không hợp lệ hoặc không khớp máy.",
}

DELETE_FORBIDDEN_TOKEN = "DELETE_FORBIDDEN"


class AppError(Exception):
    """Domain/application error carrying a standardized ErrorCode and Vietnamese message."""

    def __init__(
        self,
        code: ErrorCode,
        message: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.code = code
        self.message = message or DEFAULT_ERROR_MESSAGES[code]
        self.details: dict[str, Any] = dict(details) if details is not None else {}
        super().__init__(f"[{self.code.value}] {self.message}")
