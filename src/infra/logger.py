"""Structured rotating file logger with strict PII and financial redaction."""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from datetime import datetime
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
from typing import Any

SENSITIVE_KEYWORDS: tuple[str, ...] = (
    "password",
    "passphrase",
    "secret",
    "private_key",
    "token",
    "cost",
    "current_cost",
    "cost_price_at_sale",
    "profit",
    "revenue",
    "total_amount",
    "subtotal_amount",
    "paid_amount",
    "debt",
    "phone",
    "tax_code",
)

_REDACTED = "[REDACTED]"


def _is_sensitive_key(key: str) -> bool:
    lowered = key.strip().lower()
    return any(tok in lowered for tok in SENSITIVE_KEYWORDS)


def redact_sensitive(data: Mapping[str, Any]) -> dict[str, Any]:
    """Return a shallow/recursive copy with financial & PII fields masked."""
    cleaned: dict[str, Any] = {}
    for key, val in data.items():
        if _is_sensitive_key(str(key)):
            cleaned[str(key)] = _REDACTED
        elif isinstance(val, Mapping):
            cleaned[str(key)] = redact_sensitive(val)
        else:
            cleaned[str(key)] = val
    return cleaned


def default_log_dir() -> Path:
    """Resolve %LOCALAPPDATA%\\ElectroFlowPOS\\logs with local fallback."""
    local_app_data = os.getenv("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "ElectroFlowPOS" / "logs"
    return Path("logs")


def setup_logger(
    log_dir: Path | None = None,
    level: str = "INFO",
    name: str = "electroflow",
) -> logging.Logger:
    """Configure 14-day rotating UTF-8 file logger for ElectroFlow POS."""
    logger = logging.getLogger(name)
    numeric_level = getattr(logging, level.strip().upper(), logging.INFO)
    logger.setLevel(numeric_level)
    logger.propagate = False

    # Close existing file handlers on reconfiguration to avoid file locks on Windows.
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    candidates = [log_dir] if log_dir is not None else [default_log_dir(), Path("logs")]
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    for target_dir in candidates:
        try:
            target_dir.mkdir(parents=True, exist_ok=True)
            log_file = target_dir / f"app_{datetime.now().strftime('%Y%m%d')}.log"
            handler = TimedRotatingFileHandler(
                filename=str(log_file),
                when="midnight",
                interval=1,
                backupCount=14,
                encoding="utf-8",
            )
            handler.setFormatter(formatter)
            logger.addHandler(handler)
            return logger
        except OSError:
            continue

    logger.addHandler(logging.NullHandler())
    return logger
