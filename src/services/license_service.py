"""Offline Ed25519 license verification and Read-Only mode enforcement service."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from src.core.errors import AppError, ErrorCode
from src.infra.license_ed25519 import (
    EMBEDDED_PUBLIC_KEY_BYTES,
    PORTABLE_EVAL_EDITION,
    LicensePayload,
    get_current_machine_id,
    verify_license_bytes,
    verify_license_file,
)


class LicenseStatusDTO(BaseModel):
    """Runtime license check result dictating Read-Only fallback behavior."""

    model_config = ConfigDict(frozen=True)

    is_valid: bool
    read_only: bool
    machine_id: str
    payload: LicensePayload | None = None
    error_code: ErrorCode | None = None
    message: str


class LicenseService:
    """Service layer managing offline ``license.key`` validation & installation."""

    def __init__(
        self,
        *,
        public_key_bytes: bytes = EMBEDDED_PUBLIC_KEY_BYTES,
        machine_id: str | None = None,
    ) -> None:
        self._public_key_bytes = public_key_bytes
        self._machine_id = machine_id or get_current_machine_id()

    @property
    def machine_id(self) -> str:
        """Return target MachineID for this workstation."""
        return self._machine_id

    def check_license(
        self,
        license_path: Path,
        *,
        today: date | None = None,
    ) -> LicenseStatusDTO:
        """Validate ``license.key`` offline; return Read-Only status on any invalidity."""
        try:
            payload = verify_license_file(
                license_path,
                expected_machine_id=self._machine_id,
                public_key_bytes=self._public_key_bytes,
                today=today,
            )
            if payload.edition.upper() == PORTABLE_EVAL_EDITION:
                exp_note = f", HSD: {payload.expires_at}" if payload.expires_at else ""
                msg = f"Bản quyền đánh giá/dùng thử hợp lệ cho {payload.store_name}{exp_note}."
            else:
                msg = f"Bản quyền hợp lệ cho {payload.store_name} ({payload.edition})."
            return LicenseStatusDTO(
                is_valid=True,
                read_only=False,
                machine_id=self._machine_id,
                payload=payload,
                error_code=None,
                message=msg,
            )
        except AppError as exc:
            return LicenseStatusDTO(
                is_valid=False,
                read_only=True,
                machine_id=self._machine_id,
                payload=None,
                error_code=exc.code,
                message=exc.message,
            )

    def install_license(
        self,
        raw_bytes: bytes,
        dest_path: Path,
        *,
        today: date | None = None,
    ) -> LicenseStatusDTO:
        """Verify signature & MachineID first, then persist ``license.key`` atomically."""
        payload = verify_license_bytes(
            raw_bytes,
            expected_machine_id=self._machine_id,
            public_key_bytes=self._public_key_bytes,
            today=today,
        )
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = dest_path.with_suffix(dest_path.suffix + ".tmp")
        tmp_path.write_bytes(raw_bytes)
        os.replace(tmp_path, dest_path)

        return LicenseStatusDTO(
            is_valid=True,
            read_only=False,
            machine_id=self._machine_id,
            payload=payload,
            error_code=None,
            message=f"Đã kích hoạt bản quyền thành công cho {payload.store_name}.",
        )
