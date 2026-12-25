"""Explicit Dependency Injection containers passed from main.py to PySide6 screens."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from src.services.backup_service import BackupService
from src.services.debt_service import DebtService
from src.services.invoice_service import InvoiceService
from src.services.license_service import LicenseService
from src.services.product_service import ProductService
from src.services.purchase_service import PurchaseService
from src.services.report_tax_service import ReportTaxService
from src.services.settings_service import SettingsService


@dataclass(frozen=True)
class AppConfig:
    """Resolved runtime configuration for the desktop application."""

    db_provider: str
    sqlite_path: Path
    export_dir: Path
    backup_dir: Path
    backup_max_keep: int
    license_path: Path
    default_invoice_format: Literal["docx", "xlsx", "both"]
    auto_open_exported_file: bool
    docx_template_path: Path
    xlsx_template_path: Path
    sqlserver_conn_str: str = ""


@dataclass(frozen=True)
class AppServices:
    """Service registry passed to MainWindow and all 6 UI screens (no globals)."""

    invoice: InvoiceService
    purchase: PurchaseService
    product: ProductService
    report_tax: ReportTaxService
    debt: DebtService
    backup: BackupService
    license: LicenseService
    settings: SettingsService
    config: AppConfig
