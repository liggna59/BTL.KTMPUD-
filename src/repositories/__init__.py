"""Dual-Repository persistence package."""

from src.repositories.interfaces import (
    IAppSettingRepository,
    IAuditLogRepository,
    ICategoryRepository,
    ICustomerRepository,
    IDebtPaymentRepository,
    IInvoiceRepository,
    IProductRepository,
    IStockMovementRepository,
    IUnitOfWork,
)
from src.repositories.sqlite_repo import SqliteUnitOfWork, create_sqlite_connection, init_sqlite_db
from src.repositories.sqlserver_repo import SqlServerUnitOfWork
from src.repositories.uow import create_uow

__all__ = [
    "IAppSettingRepository",
    "IAuditLogRepository",
    "ICategoryRepository",
    "ICustomerRepository",
    "IDebtPaymentRepository",
    "IInvoiceRepository",
    "IProductRepository",
    "IStockMovementRepository",
    "IUnitOfWork",
    "SqliteUnitOfWork",
    "SqlServerUnitOfWork",
    "create_sqlite_connection",
    "create_uow",
    "init_sqlite_db",
]
