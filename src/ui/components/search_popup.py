"""Instant POS search suggestion dropdown (max 15 items, accent-free)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QWidget

from src.core.models import ProductDTO
from src.ui.formatting import fmt_qty, fmt_vnd


@dataclass(frozen=True)
class SearchSuggestion:
    """Single selectable unit suggestion in POS search dropdown."""

    product: ProductDTO
    unit_name: str
    conversion_rate: Decimal
    unit_price: Decimal


class SearchPopup(QListWidget):
    """Dropdown list showing up to 15 matched product/unit suggestions."""

    suggestion_chosen = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("searchPopup")
        self.setMaximumHeight(260)
        self.setAlternatingRowColors(True)
        self.hide()
        self.itemDoubleClicked.connect(self._emit_item)

    def set_suggestions(self, suggestions: list[SearchSuggestion]) -> None:
        """Populate at most 15 suggestions and toggle popup visibility."""
        self.clear()
        capped = suggestions[:15]
        for s in capped:
            loc = s.product.location_note or "-"
            label = (
                f"{s.product.name} — {s.unit_name} | "
                f"Giá: {fmt_vnd(s.unit_price)} | "
                f"Tồn: {fmt_qty(s.product.stock_qty)} {s.product.base_unit} | "
                f"Kệ: {loc}"
            )
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, s)
            self.addItem(item)
        if capped:
            row_h = max(34, self.sizeHintForRow(0) + 4)
            target_h = min(260, row_h * len(capped) + 12)
            self.setFixedHeight(target_h)
            self.setCurrentRow(0)
            self.show()
        else:
            self.hide()

    def choose_current(self) -> bool:
        """Emit suggestion_chosen for currently selected row and hide popup."""
        item = self.currentItem()
        if item is None and self.count() > 0:
            item = self.item(0)
        if item is None:
            return False
        self._emit_item(item)
        return True

    def move_selection(self, delta: int) -> None:
        """Move current highlighted row up/down inside the suggestion list."""
        total = self.count()
        if total == 0:
            return
        row = self.currentRow()
        if row < 0:
            row = 0
        else:
            row = max(0, min(total - 1, row + delta))
        self.setCurrentRow(row)

    def _emit_item(self, item: QListWidgetItem) -> None:
        suggestion = item.data(Qt.ItemDataRole.UserRole)
        self.hide()
        if suggestion is not None:
            self.suggestion_chosen.emit(suggestion)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.choose_current()
            event.accept()
            return
        if key == Qt.Key.Key_Escape:
            self.hide()
            event.accept()
            return
        super().keyPressEvent(event)
