"""Modal dialog for editing an ACTIVE invoice in Overwrite or Revision (-R1) mode."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from pydantic import ValidationError
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.core.errors import ElectroFlowError
from src.core.models import (
    CartItemDTO,
    CreateInvoiceRequest,
    CustomerDTO,
    InvoiceRecordDTO,
    ProductDTO,
)
from src.ui.app_context import AppServices
from src.ui.components import messages
from src.ui.components.customer_dialog import CustomerPickerDialog
from src.ui.components.search_popup import SearchPopup, SearchSuggestion
from src.ui.formatting import fmt_qty, fmt_vnd, parse_money, parse_qty


@dataclass
class _EditableLine:
    product_id: int
    sku: str
    product_name: str
    unit_name: str
    conversion_rate: Decimal
    quantity: Decimal
    unit_price: Decimal
    ref_cost_base: Decimal


class InvoiceEditDialog(QDialog):
    """Dialog pre-filled from an InvoiceRecordDTO to construct an edited CreateInvoiceRequest."""

    def __init__(
        self,
        services: AppServices,
        invoice: InvoiceRecordDTO,
        mode: Literal["revision", "overwrite"],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._services = services
        self._invoice = invoice
        self._mode = mode
        self._customer_id: int | None = invoice.customer_id
        self._result: CreateInvoiceRequest | None = None
        self.setObjectName("invoiceEditDialog")
        mode_vi = "Tạo bản mới (-R1)" if mode == "revision" else "Lưu đè"
        self.setWindowTitle(f"Sửa hóa đơn {invoice.invoice_code} — {mode_vi}")
        self.resize(840, 560)

        self._lines: list[_EditableLine] = [
            _EditableLine(
                product_id=it.product_id,
                sku=f"SP-{it.product_id}",
                product_name=it.product_name_snapshot,
                unit_name=it.unit_name_snapshot,
                conversion_rate=it.conversion_rate,
                quantity=it.quantity,
                unit_price=it.unit_price,
                ref_cost_base=it.cost_price_at_sale,
            )
            for it in invoice.items
        ]

        layout = QVBoxLayout(self)

        # Add item search bar
        self.search_input = QLineEdit()
        self.search_input.setObjectName("editInvSearch")
        self.search_input.setPlaceholderText("Tìm thêm hàng vào hóa đơn...")
        self.search_input.textChanged.connect(self._on_search_changed)
        layout.addWidget(self.search_input)

        self.search_popup = SearchPopup(self)
        self.search_popup.suggestion_chosen.connect(self._on_add_suggestion)
        layout.addWidget(self.search_popup)

        self.table = QTableWidget(0, 6)
        self.table.setObjectName("editInvTable")
        self.table.setHorizontalHeaderLabels(
            ["STT", "Tên hàng", "ĐVT", "Số lượng", "Đơn giá", "Thành tiền"]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.itemChanged.connect(self._on_table_changed)
        layout.addWidget(self.table)

        row_actions = QHBoxLayout()
        self.btn_remove_line = QPushButton("Xóa dòng đang chọn")
        self.btn_remove_line.setObjectName("btnEditInvRemoveRow")
        self.btn_remove_line.clicked.connect(self._on_remove_line)
        row_actions.addWidget(self.btn_remove_line)
        row_actions.addStretch()
        layout.addLayout(row_actions)

        form = QFormLayout()
        cust_row = QHBoxLayout()
        self.lbl_customer = QLabel(self._resolve_customer_label(self._customer_id))
        self.btn_pick_customer = QPushButton("Đổi khách / thợ")
        self.btn_pick_customer.clicked.connect(self._on_pick_customer)
        cust_row.addWidget(self.lbl_customer)
        cust_row.addWidget(self.btn_pick_customer)

        self.discount_input = QLineEdit(fmt_qty(invoice.discount_amount))
        self.vat_input = QLineEdit(fmt_qty(invoice.vat_rate))
        self.paid_input = QLineEdit(fmt_qty(invoice.paid_amount))
        self.note_input = QLineEdit(invoice.note or "")

        form.addRow("Khách hàng:", cust_row)
        form.addRow("Chiết khấu (đ):", self.discount_input)
        form.addRow("Thuế VAT (%):", self.vat_input)
        form.addRow("Khách đã trả (đ):", self.paid_input)
        form.addRow("Ghi chú:", self.note_input)
        layout.addLayout(form)

        btn_row = QHBoxLayout()
        btn_cancel = QPushButton("Hủy")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Xác nhận lưu sửa")
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(self._on_save)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_ok)
        layout.addLayout(btn_row)

        self._sync_table()

    def _resolve_customer_label(self, customer_id: int | None) -> str:
        if customer_id is None:
            return "Khách lẻ tại quầy"
        matches = self._services.debt.search_customers("", limit=5000)
        for c in matches:
            if c.customer_id == customer_id:
                return f"{c.full_name} ({c.phone or 'Không SĐT'})"
        return f"Khách ID={customer_id}"

    def _on_pick_customer(self) -> None:
        cust: CustomerDTO | None = CustomerPickerDialog.ask(self, self._services)
        if cust is not None:
            self._customer_id = cust.customer_id
            self.lbl_customer.setText(f"{cust.full_name} ({cust.phone or 'Không SĐT'})")

    def _on_search_changed(self, text: str) -> None:
        if not text.strip():
            self.search_popup.hide()
            return
        products: list[ProductDTO] = self._services.invoice.search_products(text, limit=15)
        suggestions: list[SearchSuggestion] = []
        for p in products:
            suggestions.append(
                SearchSuggestion(
                    product=p,
                    unit_name=p.base_unit,
                    conversion_rate=Decimal("1"),
                    unit_price=p.selling_price,
                )
            )
            for u in p.units:
                suggestions.append(
                    SearchSuggestion(
                        product=p,
                        unit_name=u.unit_name,
                        conversion_rate=u.conversion_rate,
                        unit_price=u.unit_price,
                    )
                )
        self.search_popup.set_suggestions(suggestions[:15])

    def _on_add_suggestion(self, suggestion: SearchSuggestion) -> None:
        self._lines.append(
            _EditableLine(
                product_id=suggestion.product.product_id or 0,
                sku=suggestion.product.sku,
                product_name=suggestion.product.name,
                unit_name=suggestion.unit_name,
                conversion_rate=suggestion.conversion_rate,
                quantity=Decimal("1"),
                unit_price=suggestion.unit_price,
                ref_cost_base=suggestion.product.current_cost,
            )
        )
        self.search_input.clear()
        self._sync_table()

    def _on_remove_line(self) -> None:
        if self._mode == "overwrite":
            messages.show_warning(
                self,
                "Không thể xóa dòng khi Lưu đè",
                "Chế độ Lưu đè không cho phép xóa bớt dòng hàng (chống DELETE). "
                "Hãy chọn Tạo bản mới (-R1) nếu cần bỏ mặt hàng.",
            )
            return
        row = self.table.currentRow()
        if row < 0 or row >= len(self._lines):
            return
        if len(self._lines) <= 1:
            messages.show_warning(self, "Không thể xóa", "Hóa đơn phải có ít nhất 1 mặt hàng.")
            return
        del self._lines[row]
        self._sync_table()

    def _sync_table(self) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(len(self._lines))
        for idx, line in enumerate(self._lines):
            ro_flags = Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled
            c0 = QTableWidgetItem(str(idx + 1))
            c0.setFlags(ro_flags)
            c1 = QTableWidgetItem(line.product_name)
            c1.setFlags(ro_flags)
            c2 = QTableWidgetItem(line.unit_name)
            c2.setFlags(ro_flags)
            c3 = QTableWidgetItem(fmt_qty(line.quantity))
            c4 = QTableWidgetItem(fmt_qty(line.unit_price))
            c5 = QTableWidgetItem(fmt_vnd(line.quantity * line.unit_price))
            c5.setFlags(ro_flags)
            for col_i, item in enumerate((c0, c1, c2, c3, c4, c5)):
                self.table.setItem(idx, col_i, item)
        self.table.blockSignals(False)

    def _on_table_changed(self, item: QTableWidgetItem) -> None:
        row = item.row()
        col = item.column()
        if row < 0 or row >= len(self._lines) or col not in (3, 4):
            return
        line = self._lines[row]
        try:
            if col == 3:
                line.quantity = parse_qty(item.text())
            else:
                line.unit_price = parse_money(item.text())
        except ElectroFlowError as exc:
            messages.show_error(self, exc)
        self._sync_table()

    def _on_save(self) -> None:
        try:
            discount = parse_money(self.discount_input.text())
            vat_txt = self.vat_input.text().strip()
            vat = Decimal("0") if not vat_txt or vat_txt == "0" else parse_qty(vat_txt)
            paid = parse_money(self.paid_input.text())
            cart_items = tuple(
                CartItemDTO(
                    product_id=ln.product_id,
                    sku=ln.sku,
                    product_name=ln.product_name,
                    unit_name=ln.unit_name,
                    conversion_rate=ln.conversion_rate,
                    quantity=ln.quantity,
                    unit_price=ln.unit_price,
                    ref_cost_base=ln.ref_cost_base,
                )
                for ln in self._lines
            )
            self._result = CreateInvoiceRequest(
                customer_id=self._customer_id,
                discount_amount=discount,
                vat_rate=vat,
                paid_amount=paid,
                allow_negative_stock=False,
                export_format=self._services.config.default_invoice_format,
                note=self.note_input.text().strip(),
                items=cart_items,
            )
            self.accept()
        except ElectroFlowError as exc:
            messages.show_error(self, exc)
        except (ValidationError, ValueError) as exc:
            messages.show_error(self, f"Dữ liệu hóa đơn chưa hợp lệ: {exc}")

    @staticmethod
    def ask(
        parent: QWidget | None,
        services: AppServices,
        invoice: InvoiceRecordDTO,
        mode: Literal["revision", "overwrite"],
    ) -> CreateInvoiceRequest | None:
        """Open edit dialog and return validated CreateInvoiceRequest or None."""
        dlg = InvoiceEditDialog(services, invoice, mode, parent=parent)
        if dlg.exec() == int(QDialog.DialogCode.Accepted):
            return dlg._result
        return None
