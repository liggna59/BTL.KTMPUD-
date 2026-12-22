"""Store configuration DTO and persistence service."""

from __future__ import annotations

import re
from collections.abc import Callable

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.repositories.interfaces import IUnitOfWork

DEFAULT_STORE_NAME = "Cửa hàng Vật tư Điện nước"
STORE_CONFIGURED_KEY = "store_configured"

STORE_SETTING_KEYS: tuple[str, ...] = (
    "store_name",
    "store_address",
    "store_phone",
    "store_tax_code",
    "bank_bin",
    "bank_account_no",
    "bank_account_name",
)


class StoreSettingsDTO(BaseModel):
    """Store identity and VietQR banking metadata persisted in ``app_settings``."""

    model_config = ConfigDict(frozen=True)

    store_name: str = Field(
        default=DEFAULT_STORE_NAME,
        min_length=1,
        max_length=200,
    )
    store_address: str = Field(default="", max_length=255)
    store_phone: str = Field(default="", max_length=60)
    store_tax_code: str = Field(default="", max_length=30)
    bank_bin: str = Field(default="", max_length=10)
    bank_account_no: str = Field(default="", max_length=40)
    bank_account_name: str = Field(default="", max_length=150)

    @field_validator("store_name", mode="before")
    @classmethod
    def _clean_store_name(cls, v: object) -> str:
        text = str(v or "").strip()
        if not text:
            raise ValueError("Tên cửa hàng không được để trống.")
        return text

    @field_validator("bank_bin", mode="before")
    @classmethod
    def _validate_bank_bin(cls, v: object) -> str:
        text = str(v or "").strip()
        if text and not re.fullmatch(r"\d{6}", text):
            raise ValueError("Mã BIN ngân hàng VietQR phải gồm đúng 6 chữ số (hoặc để trống).")
        return text


class SettingsService:
    """Service reading and saving store settings via ``IUnitOfWork``."""

    def __init__(self, uow_factory: Callable[[], IUnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def get_store_settings(self) -> StoreSettingsDTO:
        """Read store & VietQR banking metadata from ``app_settings``."""
        with self._uow_factory() as uow:
            raw = uow.app_settings.get_all()
        return StoreSettingsDTO(
            store_name=raw.get("store_name") or DEFAULT_STORE_NAME,
            store_address=raw.get("store_address", ""),
            store_phone=raw.get("store_phone", ""),
            store_tax_code=raw.get("store_tax_code", ""),
            bank_bin=raw.get("bank_bin", ""),
            bank_account_no=raw.get("bank_account_no", ""),
            bank_account_name=raw.get("bank_account_name", ""),
        )

    def is_store_configured(self) -> bool:
        """Return True once the store owner has confirmed/saved store info."""
        with self._uow_factory() as uow:
            return (uow.app_settings.get(STORE_CONFIGURED_KEY) or "").strip() == "1"

    def save_store_settings(self, dto: StoreSettingsDTO) -> StoreSettingsDTO:
        """Persist the 7 store settings keys and configured flag in an ACID transaction."""
        with self._uow_factory() as uow:
            uow.app_settings.set("store_name", dto.store_name.strip())
            uow.app_settings.set("store_address", dto.store_address.strip())
            uow.app_settings.set("store_phone", dto.store_phone.strip())
            uow.app_settings.set("store_tax_code", dto.store_tax_code.strip())
            uow.app_settings.set("bank_bin", dto.bank_bin.strip())
            uow.app_settings.set("bank_account_no", dto.bank_account_no.strip())
            uow.app_settings.set("bank_account_name", dto.bank_account_name.strip())
            uow.app_settings.set(STORE_CONFIGURED_KEY, "1")
        return self.get_store_settings()
