"""Infrastructure adapters for VietQR, Office/XML exports, cryptography, and logging."""

from src.infra.crypto_aes import (
    EFBAK_MAGIC,
    EFBAK_VERSION,
    PBKDF2_ITERATIONS,
    decrypt_efbak_bytes,
    decrypt_efbak_to_file,
    derive_key,
    encrypt_efbak_bytes,
    encrypt_file_to_efbak,
)
from src.infra.invoice_exporter import (
    ExportResultDTO,
    InvoiceExporter,
    build_invoice_export_context,
    export_invoice_docx,
    export_invoice_xlsx,
    save_safe_with_lock_fallback,
)
from src.infra.license_ed25519 import (
    EMBEDDED_PUBLIC_KEY_BYTES,
    LicensePayload,
    canonical_payload_bytes,
    compute_machine_id,
    get_current_machine_id,
    verify_license_bytes,
    verify_license_file,
)
from src.infra.logger import default_log_dir, redact_sensitive, setup_logger
from src.infra.tax_exporter import export_debt_statement, export_tax_excel, export_tax_xml
from src.infra.vietqr import build_vietqr_payload, crc16_ccitt_false, generate_vietqr_png

__all__ = [
    "EFBAK_MAGIC",
    "EFBAK_VERSION",
    "EMBEDDED_PUBLIC_KEY_BYTES",
    "ExportResultDTO",
    "InvoiceExporter",
    "LicensePayload",
    "PBKDF2_ITERATIONS",
    "build_invoice_export_context",
    "build_vietqr_payload",
    "canonical_payload_bytes",
    "compute_machine_id",
    "crc16_ccitt_false",
    "decrypt_efbak_bytes",
    "decrypt_efbak_to_file",
    "default_log_dir",
    "derive_key",
    "encrypt_efbak_bytes",
    "encrypt_file_to_efbak",
    "export_debt_statement",
    "export_invoice_docx",
    "export_invoice_xlsx",
    "export_tax_excel",
    "export_tax_xml",
    "generate_vietqr_png",
    "get_current_machine_id",
    "redact_sensitive",
    "save_safe_with_lock_fallback",
    "setup_logger",
    "verify_license_bytes",
    "verify_license_file",
]
