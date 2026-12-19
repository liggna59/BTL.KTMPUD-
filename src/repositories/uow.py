"""Dual-Repository Unit of Work factory switched via DB_PROVIDER."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.core.errors import ElectroFlowError, ErrorCode
from src.repositories.interfaces import IUnitOfWork
from src.repositories.sqlite_repo import SqliteUnitOfWork
from src.repositories.sqlserver_repo import SqlServerUnitOfWork

DEFAULT_SQLITE_PATH = "data/electroflow.db"
DEFAULT_SQLSERVER_CONN_STR = (
    r"Driver={ODBC Driver 17 for SQL Server};"
    r"Server=(localdb)\MSSQLLocalDB;"
    r"Database=ElectroFlowDB;"
    r"Trusted_Connection=yes;"
)


def create_uow(
    provider: str | None = None,
    *,
    sqlite_path: str | Path | None = None,
    sqlserver_conn_str: str | None = None,
    sqlserver_connection_factory: Callable[[], Any] | None = None,
) -> IUnitOfWork:
    """Create an ``IUnitOfWork`` instance for ``sqlite`` or ``sqlserver``."""
    selected = (provider or os.getenv("DB_PROVIDER", "sqlite")).strip().lower()
    if selected == "sqlite":
        target = sqlite_path or os.getenv("SQLITE_PATH", DEFAULT_SQLITE_PATH)
        return SqliteUnitOfWork(db_path=target)
    if selected == "sqlserver":
        conn_str = sqlserver_conn_str or os.getenv(
            "SQLSERVER_CONN_STR", DEFAULT_SQLSERVER_CONN_STR
        )
        return SqlServerUnitOfWork(
            conn_str=conn_str,
            connection_factory=sqlserver_connection_factory,
        )
    raise ElectroFlowError(
        ErrorCode.ERR_INVALID_INPUT,
        f"DB_PROVIDER không hợp lệ: {selected!r}. Chỉ hỗ trợ 'sqlserver' hoặc 'sqlite'.",
    )
