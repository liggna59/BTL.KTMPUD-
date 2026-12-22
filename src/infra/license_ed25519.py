"""Offline Ed25519 license signature verification and MachineID binding."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import platform
import subprocess
import uuid
from datetime import date
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.core.errors import AppError, ErrorCode

# 32-byte Ed25519 verification key (Public Key only — Private Key never ships in src/)
EMBEDDED_PUBLIC_KEY_BYTES = bytes.fromhex(
    "e424b9a05541d4893373279c3231615b46cc25ca210059fd41f05fc0c0aaba09"
)

# Signed portable evaluation license constants (Ed25519 signature & expiry still enforced)
PORTABLE_EVAL_MACHINE_ID = "ANY-MACHINE-DEMO"
PORTABLE_EVAL_EDITION = "EVAL_DEMO"


class LicensePayload(BaseModel):
    """Canonical payload signed inside ``license.key``."""

    model_config = ConfigDict(frozen=True)

    machine_id: str = Field(min_length=16, max_length=16)
    store_name: str = Field(min_length=1, max_length=200)
    issued_at: str = Field(min_length=10, max_length=20)
    expires_at: str | None = Field(default=None, max_length=20)
    edition: str = Field(default="PRO_V1", min_length=1, max_length=40)


def compute_machine_id(cpu_id: str, baseboard_serial: str, system_uuid: str) -> str:
    """Compute deterministic 16-char uppercase MachineID from hardware identifiers."""
    raw = f"{cpu_id.strip()}|{baseboard_serial.strip()}|{system_uuid.strip()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16].upper()


def _query_powershell_cim(command: str) -> str:
    """Run a quick Windows CIM query, returning empty string on failure."""
    if os.name != "nt":
        return ""
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        return res.stdout.strip() if res.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def get_current_machine_id() -> str:
    """Return 16-char uppercase MachineID with safe fallback outside hardware WMI."""
    cpu_id = _query_powershell_cim(
        "(Get-CimInstance Win32_Processor | Select-Object -First 1 -ExpandProperty ProcessorId)"
    )
    board_serial = _query_powershell_cim(
        "(Get-CimInstance Win32_BaseBoard | Select-Object -First 1 -ExpandProperty SerialNumber)"
    )
    sys_uuid = _query_powershell_cim(
        "(Get-CimInstance Win32_ComputerSystemProduct "
        "| Select-Object -First 1 -ExpandProperty UUID)"
    )
    if cpu_id or board_serial or sys_uuid:
        return compute_machine_id(cpu_id, board_serial, sys_uuid)
    return compute_machine_id(platform.node(), platform.machine(), str(uuid.getnode()))


def canonical_payload_bytes(payload: LicensePayload) -> bytes:
    """Serialize ``LicensePayload`` deterministically for Ed25519 signing/verification."""
    data = payload.model_dump(mode="json")
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def verify_license_bytes(
    raw_bytes: bytes,
    *,
    expected_machine_id: str,
    public_key_bytes: bytes = EMBEDDED_PUBLIC_KEY_BYTES,
    today: date | None = None,
) -> LicensePayload:
    """Verify Ed25519 signature, MachineID match, and optional expiry for ``license.key``."""
    try:
        envelope = json.loads(raw_bytes.decode("utf-8"))
        if not isinstance(envelope, dict):
            raise ValueError("License envelope must be JSON object")
        payload_dict = envelope["payload"]
        sig_b64 = str(envelope["signature"])
        payload = LicensePayload.model_validate(payload_dict)
        signature = base64.b64decode(sig_b64, validate=True)
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValidationError,
        ValueError,
    ) as exc:
        raise AppError(ErrorCode.ERR_LICENSE_INVALID) from exc

    try:
        pub_key = Ed25519PublicKey.from_public_bytes(public_key_bytes)
        pub_key.verify(signature, canonical_payload_bytes(payload))
    except (ValueError, InvalidSignature) as exc:
        raise AppError(ErrorCode.ERR_LICENSE_INVALID) from exc

    is_portable_eval = (
        payload.machine_id.upper() == PORTABLE_EVAL_MACHINE_ID
        and payload.edition.upper() == PORTABLE_EVAL_EDITION
    )
    if not is_portable_eval and payload.machine_id.upper() != expected_machine_id.strip().upper():
        raise AppError(ErrorCode.ERR_LICENSE_INVALID)

    if payload.expires_at:
        try:
            expiry = date.fromisoformat(payload.expires_at)
        except ValueError as exc:
            raise AppError(ErrorCode.ERR_LICENSE_INVALID) from exc
        ref_day = today or date.today()
        if ref_day > expiry:
            raise AppError(
                ErrorCode.ERR_LICENSE_INVALID,
                "Giấy phép sử dụng phần mềm đã hết hạn.",
            )

    return payload


def verify_license_file(
    license_path: Path,
    *,
    expected_machine_id: str,
    public_key_bytes: bytes = EMBEDDED_PUBLIC_KEY_BYTES,
    today: date | None = None,
) -> LicensePayload:
    """Load and verify an offline ``license.key`` file."""
    if not license_path.exists():
        raise AppError(ErrorCode.ERR_LICENSE_INVALID)
    return verify_license_bytes(
        license_path.read_bytes(),
        expected_machine_id=expected_machine_id,
        public_key_bytes=public_key_bytes,
        today=today,
    )
