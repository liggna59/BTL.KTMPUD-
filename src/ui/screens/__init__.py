"""Application UI screens package (POS, Inventory, History, Report/Tax, Settings)."""

from src.ui.screens.history_screen import HistoryScreen
from src.ui.screens.inventory_screen import InventoryScreen
from src.ui.screens.pos_screen import PosScreen
from src.ui.screens.report_tax_screen import ReportTaxScreen
from src.ui.screens.settings_screen import SettingsScreen

__all__ = [
    "HistoryScreen",
    "InventoryScreen",
    "PosScreen",
    "ReportTaxScreen",
    "SettingsScreen",
]
