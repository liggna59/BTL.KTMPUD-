"""Top-down desktop entrypoint (PySide6 + Services + Dual-Repo)."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Literal, cast

from dotenv import load_dotenv
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from src.infra.invoice_exporter import InvoiceExporter
from src.infra.logger import setup_logger
from src.infra.template_builder import (
    ensure_debt_statement_docx_template,
    ensure_invoice_docx_template,
    ensure_invoice_xlsx_template,
)
from src.repositories.sqlite_repo import init_sqlite_db
from src.repositories.sqlserver_repo import init_sqlserver_db
from src.repositories.uow import DEFAULT_SQLSERVER_CONN_STR, create_uow
from src.services.backup_service import BackupService
from src.services.debt_service import DebtService
from src.services.invoice_service import InvoiceService
from src.services.license_service import LicenseService
from src.services.product_service import ProductService
from src.services.purchase_service import PurchaseService
from src.services.report_tax_service import ReportTaxService
from src.services.settings_service import SettingsService
from src.ui.app_context import AppConfig, AppServices
from src.ui.main_window import MainWindow
from src.ui.resources import load_theme, project_root


def load_runtime_env() -> None:
    """Load runtime configuration from %LOCALAPPDATA%\\QuanLyBanHang."""
    local_app_data = os.getenv("LOCALAPPDATA")
    if local_app_data:
        env_path = Path(local_app_data) / "QuanLyBanHang" / "config.env"
        if env_path.exists():
            load_dotenv(env_path)
            return
    fallback_env = project_root() / "config.env"
    if fallback_env.exists():
        load_dotenv(fallback_env)


def _resolve_path(raw: str | None, default_rel: str, root: Path) -> Path:
    val = (raw or default_rel).strip()
    p = Path(val)
    return p if p.is_absolute() else (root / p)


def build_app_config() -> AppConfig:
    """Resolve ``AppConfig`` from environment variables with safe workspace fallbacks."""
    root = project_root()
    provider = os.getenv("DB_PROVIDER", "sqlserver").strip().lower() or "sqlserver"
    sqlserver_conn_str = os.getenv("SQLSERVER_CONN_STR", DEFAULT_SQLSERVER_CONN_STR).strip()

    raw_fmt = os.getenv("DEFAULT_INVOICE_FORMAT", "docx").strip().lower()
    fmt: Literal["docx", "xlsx", "both"] = (
        cast(Literal["docx", "xlsx", "both"], raw_fmt)
        if raw_fmt in ("docx", "xlsx", "both")
        else "docx"
    )

    raw_lic = os.getenv("LICENSE_PATH")
    if raw_lic and raw_lic.strip():
        license_path = _resolve_path(raw_lic, "license.key", root)
    else:
        local_app_data = os.getenv("LOCALAPPDATA")
        candidates: list[Path] = []
        if local_app_data:
            candidates.append(Path(local_app_data) / "QuanLyBanHang" / "license.key")
        candidates.append(Path(sys.executable).resolve().parent / "license.key")
        candidates.append(root / "license.key")
        license_path = next(
            (cand for cand in candidates if cand.is_file()),
            candidates[0],
        )

    try:
        max_keep = max(1, int(os.getenv("BACKUP_MAX_KEEP", "30")))
    except ValueError:
        max_keep = 30

    auto_open = os.getenv("AUTO_OPEN_EXPORTED_FILE", "true").strip().lower() in (
        "1",
        "true",
        "yes",
    )

    return AppConfig(
        db_provider=provider,
        sqlite_path=_resolve_path(os.getenv("SQLITE_PATH"), "data/ban_hang.db", root),
        export_dir=_resolve_path(os.getenv("INVOICE_EXPORT_DIR"), "HoaDon", root),
        backup_dir=_resolve_path(os.getenv("BACKUP_LOCAL_DIR"), "backups", root),
        backup_max_keep=max_keep,
        license_path=license_path,
        default_invoice_format=fmt,
        auto_open_exported_file=auto_open,
        docx_template_path=_resolve_path(
            os.getenv("DOCX_TEMPLATE_PATH"),
            "assets/templates/invoice_template.docx",
            root,
        ),
        xlsx_template_path=_resolve_path(
            os.getenv("XLSX_TEMPLATE_PATH"),
            "assets/templates/invoice_template.xlsx",
            root,
        ),
        sqlserver_conn_str=sqlserver_conn_str,
    )


def create_app_services(config: AppConfig) -> AppServices:
    """Initialize DB, templates, exporter, and all 8 domain services."""
    root = project_root()
    if config.db_provider == "sqlserver":
        init_sqlserver_db(
            config.sqlserver_conn_str or DEFAULT_SQLSERVER_CONN_STR,
            apply_seed=True,
            ddl_path=root / "db" / "migrations" / "sqlserver" / "001_init_schema.sql",
            dcl_path=root / "db" / "migrations" / "sqlserver" / "002_dcl_roles.sql",
        )
    elif config.db_provider == "sqlite":
        init_sqlite_db(
            config.sqlite_path,
            apply_seed=True,
            migration_path=root / "db" / "migrations" / "sqlite" / "001_init_schema.sql",
            seed_path=root / "db" / "seeds" / "001_sample_electrical_goods.sql",
        )

    def uow_factory():
        return create_uow(
            config.db_provider,
            sqlite_path=config.sqlite_path,
            sqlserver_conn_str=config.sqlserver_conn_str or DEFAULT_SQLSERVER_CONN_STR,
        )

    ensure_invoice_docx_template(config.docx_template_path)
    ensure_invoice_xlsx_template(config.xlsx_template_path)
    ensure_debt_statement_docx_template(
        root / "assets" / "templates" / "debt_statement_template.docx"
    )

    exporter = InvoiceExporter(
        export_dir=config.export_dir,
        docx_template_path=config.docx_template_path,
        xlsx_template_path=config.xlsx_template_path,
    )

    return AppServices(
        invoice=InvoiceService(uow_factory, exporter=exporter),
        purchase=PurchaseService(uow_factory),
        product=ProductService(uow_factory),
        report_tax=ReportTaxService(uow_factory),
        debt=DebtService(uow_factory),
        backup=BackupService(
            config.sqlite_path,
            uow_factory=uow_factory,
            db_provider=config.db_provider,
            sqlserver_conn_str=config.sqlserver_conn_str or DEFAULT_SQLSERVER_CONN_STR,
        ),
        license=LicenseService(),
        settings=SettingsService(uow_factory),
        config=config,
    )


def main(argv: list[str] | None = None) -> int:
    """Run desktop GUI (supports ``--smoke-test`` for CI verification)."""
    parser = argparse.ArgumentParser(
        description="Phần mềm quản lý bán hàng, kho và hóa đơn nội bộ"
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Start UI briefly, print SMOKE_OK, and exit cleanly.",
    )
    args, qt_args = parser.parse_known_args(argv)

    load_runtime_env()
    setup_logger(level=os.getenv("LOG_LEVEL", "INFO"))

    app = QApplication(["QuanLyBanHang", *qt_args])
    load_theme(app)

    config = build_app_config()
    services = create_app_services(config)
    license_status = services.license.check_license(config.license_path)

    window = MainWindow(services, license_status)
    window.show()

    if args.smoke_test:
        QTimer.singleShot(1500, app.quit)
        rc = app.exec()
        print("SMOKE_OK")
        return rc

    QTimer.singleShot(0, window.prompt_store_info_if_needed)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
