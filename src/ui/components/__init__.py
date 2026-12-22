"""Reusable PySide6 dialogs and popup widgets."""

from src.ui.components import messages
from src.ui.components.customer_dialog import CustomerPickerDialog
from src.ui.components.duplicate_dialog import DuplicateItemDialog
from src.ui.components.edit_mode_dialog import EditModeDialog
from src.ui.components.invoice_edit_dialog import InvoiceEditDialog
from src.ui.components.product_dialog import (
    ExcelImportPreviewDialog,
    ProductEditDialog,
    StockImportDialog,
)
from src.ui.components.search_popup import SearchPopup, SearchSuggestion
from src.ui.components.store_info_dialog import StoreInfoDialog

__all__ = [
    "CustomerPickerDialog",
    "DuplicateItemDialog",
    "EditModeDialog",
    "ExcelImportPreviewDialog",
    "InvoiceEditDialog",
    "ProductEditDialog",
    "SearchPopup",
    "SearchSuggestion",
    "StockImportDialog",
    "StoreInfoDialog",
    "messages",
]
