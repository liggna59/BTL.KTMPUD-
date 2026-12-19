"""AES-256-GCM + PBKDF2-HMAC-SHA256 authenticated encryption for .efbak backups."""

from __future__ import annotations

import os
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from src.core.errors import ElectroFlowError, ErrorCode

EFBAK_MAGIC = b"EFBAK"
EFBAK_VERSION = b"\x01"
SALT_SIZE = 16
NONCE_SIZE = 12
KEY_SIZE = 32
GCM_TAG_SIZE = 16
PBKDF2_ITERATIONS = 200_000
_HEADER_SIZE = len(EFBAK_MAGIC) + len(EFBAK_VERSION) + SALT_SIZE + NONCE_SIZE
_MIN_BLOB_SIZE = _HEADER_SIZE + GCM_TAG_SIZE
_AAD = EFBAK_MAGIC + EFBAK_VERSION


def derive_key(password: str, salt: bytes) -> bytes:
    """Derive a 32-byte AES-256 key using PBKDF2-HMAC-SHA256 (200,000 iterations)."""
    if len(salt) != SALT_SIZE:
        raise ElectroFlowError(ErrorCode.ERR_BACKUP_AUTH_FAILED)
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=KEY_SIZE,
        salt=salt,
        iterations=PBKDF2_ITERATIONS,
    )
    return kdf.derive(password.encode("utf-8"))


def encrypt_efbak_bytes(plaintext: bytes, password: str) -> bytes:
    """Encrypt raw bytes into ``.efbak`` binary format:
    ``[MAGIC 5B "EFBAK"] + [VER 1B 0x01] + [SALT 16B] + [NONCE 12B] + [CIPHERTEXT + 16B TAG]``.
    """
    if not password:
        raise ElectroFlowError(
            ErrorCode.ERR_INVALID_INPUT,
            "Mật khẩu sao lưu không được để trống.",
        )
    salt = os.urandom(SALT_SIZE)
    nonce = os.urandom(NONCE_SIZE)
    key = derive_key(password, salt)
    ciphertext_with_tag = AESGCM(key).encrypt(nonce, plaintext, _AAD)
    return EFBAK_MAGIC + EFBAK_VERSION + salt + nonce + ciphertext_with_tag


def decrypt_efbak_bytes(blob: bytes, password: str) -> bytes:
    """Verify header, authenticate GCM tag, and decrypt ``.efbak`` bytes."""
    if not password or len(blob) < _MIN_BLOB_SIZE:
        raise ElectroFlowError(ErrorCode.ERR_BACKUP_AUTH_FAILED)

    magic = blob[:5]
    version = blob[5:6]
    if magic != EFBAK_MAGIC or version != EFBAK_VERSION:
        raise ElectroFlowError(ErrorCode.ERR_BACKUP_AUTH_FAILED)

    salt = blob[6 : 6 + SALT_SIZE]
    nonce = blob[6 + SALT_SIZE : _HEADER_SIZE]
    ciphertext_with_tag = blob[_HEADER_SIZE:]

    key = derive_key(password, salt)
    try:
        return AESGCM(key).decrypt(nonce, ciphertext_with_tag, _AAD)
    except InvalidTag as exc:
        raise ElectroFlowError(ErrorCode.ERR_BACKUP_AUTH_FAILED) from exc


def encrypt_file_to_efbak(src_path: Path, dst_path: Path, password: str) -> Path:
    """Encrypt ``src_path`` contents atomically into ``dst_path``."""
    plaintext = src_path.read_bytes()
    encrypted = encrypt_efbak_bytes(plaintext, password)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dst_path.with_suffix(dst_path.suffix + ".tmp")
    tmp_path.write_bytes(encrypted)
    os.replace(tmp_path, dst_path)
    return dst_path


def decrypt_efbak_to_file(efbak_path: Path, dst_path: Path, password: str) -> Path:
    """Decrypt ``efbak_path`` into a verified file at ``dst_path`` atomically."""
    if not efbak_path.exists():
        raise ElectroFlowError(ErrorCode.ERR_BACKUP_AUTH_FAILED)
    blob = efbak_path.read_bytes()
    plaintext = decrypt_efbak_bytes(blob, password)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dst_path.with_suffix(dst_path.suffix + ".tmp")
    tmp_path.write_bytes(plaintext)
    os.replace(tmp_path, dst_path)
    return dst_path
