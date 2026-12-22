"""F1 Retail POS checkout screen with [F2] accent-free search, Ctrl+Z/Y undo, and VietQR save."""

from __future__ import annotations

from decimal import Decimal
from typing import cast

from pydantic import ValidationError
from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtGui import QKeyEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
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

from src.core.errors import AppError, ErrorCode
from src.core.models import (
    CartItemDTO,
    CartState,
    CreateInvoiceRequest,
    CustomerDTO,
    InvoiceExportFormat,
    ProductDTO,
)
from src.ui.app_context import AppServices
from src.ui.components import messages
from src.ui.components.customer_dialog import CustomerPickerDialog
from src.ui.components.duplicate_dialog import DuplicateItemDialog
from src.ui.components.search_popup import SearchPopup, SearchSuggestion
from src.ui.formatting import PAYMENT_VI, fmt_qty, fmt_vnd, parse_money, parse_qty
from src.ui.state.undo_stack import CartHistory


class PosScreen(QWidget):
    """F1 Point-of-Sale screen optimized for fast keyboard & mouse operation."""

    invoice_saved = Signal(str)

    def __init__(self, services: AppServices, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._services = services
        self._read_only = False
        self._saving = False
        self.cost_visible = False
        self.history = CartHistory()
        self._customer_names: dict[int, str] = {}

        self.setObjectName("posScreen")
        self._build_ui()
        self._setup_shortcuts()
        self._render()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        header = QLabel("BÁN HÀNG TẠI QUẦY (F1)")
        header.setObjectName("screenTitle")
        root.addWidget(header)

        # Search input + instant dropdown (< 50ms)
        self.pos_search = QLineEdit()
        self.pos_search.setObjectName("posSearch")
        self.pos_search.setPlaceholderText(
            "[F2] Tìm hàng — gõ không dấu, VD: 27 pvc"
        )
        self.pos_search.textChanged.connect(self._on_search_text_changed)
        self.pos_search.installEventFilter(self)
        root.addWidget(self.pos_search)

        self.search_popup = SearchPopup(self)
        self.search_popup.suggestion_chosen.connect(self._on_suggestion_chosen)
        root.addWidget(self.search_popup)

        # Split body: Cart table (left) + Summary/Checkout panel (right)
        body = QHBoxLayout()
        body.setSpacing(14)

        self.cart_table = QTableWidget(0, 8)
        self.cart_table.setObjectName("cartTable")
        self.cart_table.setAlternatingRowColors(True)
        self.cart_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.cart_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.cart_table.verticalHeader().setVisible(False)
        self.cart_table.setHorizontalHeaderLabels(
            ["STT", "Tên hàng", "ĐVT", "SL", "Đơn giá", "Thành tiền", "Giá vốn", "Lãi"]
        )
        hdr = self.cart_table.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col_i, width in ((0, 50), (2, 64), (3, 56), (4, 102), (5, 118), (6, 102), (7, 102)):
            self.cart_table.setColumnWidth(col_i, width)
        self.cart_table.setColumnHidden(6, True)
        self.cart_table.setColumnHidden(7, True)
        self.cart_table.itemChanged.connect(self._on_cart_item_edited)
        body.addWidget(self.cart_table, stretch=5)

        # Right checkout panel
        right_panel = QVBoxLayout()
        right_panel.setSpacing(10)

        cust_row = QHBoxLayout()
        self.customer_label = QLabel("Khách hàng: Khách lẻ tại quầy")
        self.customer_label.setObjectName("customerLabel")
        self.customer_label.setWordWrap(True)
        self.btn_pick_customer = QPushButton("Chọn khách / thợ")
        self.btn_pick_customer.setObjectName("btnPickCustomer")
        self.btn_pick_customer.clicked.connect(self._on_pick_customer)
        cust_row.addWidget(self.customer_label, stretch=1)
        cust_row.addWidget(self.btn_pick_customer)
        right_panel.addLayout(cust_row)

        form = QFormLayout()
        self.discount_input = QLineEdit("0")
        self.discount_input.setObjectName("discountInput")
        self.discount_input.editingFinished.connect(self._on_discount_vat_edited)

        self.vat_input = QLineEdit("0")
        self.vat_input.setObjectName("vatInput")
        self.vat_input.editingFinished.connect(self._on_discount_vat_edited)

        self.paid_input = QLineEdit("")
        self.paid_input.setObjectName("paidInput")
        self.paid_input.setPlaceholderText("Để trống = trả đủ")
        self.paid_input.textChanged.connect(self._render)

        self.note_input = QLineEdit("")
        self.note_input.setObjectName("posNoteInput")
        self.note_input.editingFinished.connect(self._on_note_edited)

        form.addRow("Chiết khấu (đ):", self.discount_input)
        form.addRow("Thuế VAT (%):", self.vat_input)
        form.addRow("Khách đưa / trả (đ):", self.paid_input)
        form.addRow("Ghi chú đơn:", self.note_input)
        right_panel.addLayout(form)

        self.total_label = QLabel("TỔNG: 0 đ")
        self.total_label.setObjectName("totalLabel")
        right_panel.addWidget(self.total_label)

        self.debt_label = QLabel("Còn nợ: 0 đ")
        self.debt_label.setObjectName("debtLabel")
        self.debt_label.setWordWrap(True)
        right_panel.addWidget(self.debt_label)

        right_panel.addStretch()

        self.btn_new_order = QPushButton("[F1] Đơn mới")
        self.btn_new_order.setObjectName("btnNewOrder")
        self.btn_new_order.clicked.connect(self._on_new_order)

        self.btn_save_only = QPushButton("[Ctrl+S] Chỉ lưu (không xuất file)")
        self.btn_save_only.setObjectName("btnSaveOnly")
        self.btn_save_only.clicked.connect(lambda: self._save("none"))

        self.btn_save_xlsx = QPushButton("[F8] Lưu && Xuất Excel")
        self.btn_save_xlsx.setObjectName("btnSaveXlsx")
        self.btn_save_xlsx.clicked.connect(lambda: self._save("xlsx"))

        self.btn_save_docx = QPushButton("[F9] Lưu && Xuất Word")
        self.btn_save_docx.setObjectName("btnSaveDocx")
        self.btn_save_docx.clicked.connect(lambda: self._save("docx"))

        self.btn_save_both = QPushButton("[Ctrl+Shift+S] Xuất cả 2")
        self.btn_save_both.setObjectName("btnSaveBoth")
        self.btn_save_both.clicked.connect(lambda: self._save("both"))

        right_panel.addWidget(self.btn_new_order)
        right_panel.addWidget(self.btn_save_only)
        right_panel.addWidget(self.btn_save_xlsx)
        right_panel.addWidget(self.btn_save_docx)
        right_panel.addWidget(self.btn_save_both)

        body.addLayout(right_panel, stretch=2)
        root.addLayout(body, stretch=1)

    def _setup_shortcuts(self) -> None:
        ctx = Qt.ShortcutContext.WidgetWithChildrenShortcut
        bindings: dict[str, object] = {
            "F1": self._on_new_order,
            "F2": self._focus_search,
            "F4": self._on_edit_selected_qty,
            "Delete": self._on_delete_selected_row,
            "Ctrl+Z": self._on_undo,
            "Ctrl+Y": self._on_redo,
            "Ctrl+H": self._on_toggle_cost,
            "Ctrl+S": lambda: self._save("none"),
            "F8": lambda: self._save("xlsx"),
            "F9": lambda: self._save("docx"),
            "Ctrl+Shift+S": lambda: self._save("both"),
        }
        self.shortcuts: dict[str, QShortcut] = {}
        for key, handler in bindings.items():
            sc = QShortcut(QKeySequence(key), self)
            sc.setContext(ctx)
            sc.activated.connect(handler)  # type: ignore[arg-type]
            self.shortcuts[key] = sc

    def set_read_only(self, flag: bool) -> None:
        """Enable or disable invoice checkout controls based on license validity."""
        self._read_only = flag
        can_write = (not flag) and (not self._saving)
        self.btn_save_only.setEnabled(can_write)
        self.btn_save_xlsx.setEnabled(can_write)
        self.btn_save_docx.setEnabled(can_write)
        self.btn_save_both.setEnabled(can_write)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.pos_search and event.type() == QEvent.Type.KeyPress:
            key_event = cast(QKeyEvent, event)
            key = key_event.key()
            if self.search_popup.isVisible():
                if key == Qt.Key.Key_Down:
                    self.search_popup.move_selection(1)
                    return True
                if key == Qt.Key.Key_Up:
                    self.search_popup.move_selection(-1)
                    return True
                if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    self.search_popup.choose_current()
                    return True
                if key == Qt.Key.Key_Escape:
                    self.search_popup.hide()
                    return True
        return super().eventFilter(watched, event)

    def _focus_search(self) -> None:
        self.pos_search.setFocus()
        self.pos_search.selectAll()

    def _on_search_text_changed(self, text: str) -> None:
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
            for unit in p.units:
                suggestions.append(
                    SearchSuggestion(
                        product=p,
                        unit_name=unit.unit_name,
                        conversion_rate=unit.conversion_rate,
                        unit_price=unit.unit_price,
                    )
                )
        self.search_popup.set_suggestions(suggestions[:15])

    def _on_suggestion_chosen(self, suggestion: SearchSuggestion) -> None:
        product = suggestion.product
        if product.product_id is None:
            return
        new_item = CartItemDTO(
            product_id=product.product_id,
            sku=product.sku,
            product_name=product.name,
            unit_name=suggestion.unit_name,
            conversion_rate=suggestion.conversion_rate,
            quantity=Decimal("1"),
            unit_price=suggestion.unit_price,
            ref_cost_base=product.current_cost,
        )
        curr = self.history.current
        dup_idx = curr.find_duplicate_index(new_item.product_id, new_item.unit_name)
        if dup_idx is not None:
            old_qty = fmt_qty(curr.items[dup_idx].quantity)
            add_qty = fmt_qty(new_item.quantity)
            if DuplicateItemDialog.ask(
                self,
                new_item.product_name,
                new_item.unit_name,
                old_qty,
                add_qty,
            ):
                self.history.apply(curr.add_or_merge_item(new_item, merge_duplicate=True))
                self._render()
            else:
                self.cart_table.selectRow(dup_idx)
        else:
            self.history.apply(curr.add_or_merge_item(new_item, merge_duplicate=True))
            self._render()

        self.pos_search.clear()
        self.pos_search.setFocus()

    def _on_cart_item_edited(self, item: QTableWidgetItem) -> None:
        row = item.row()
        col = item.column()
        curr = self.history.current
        if row < 0 or row >= len(curr.items) or col not in (3, 4):
            return
        target = curr.items[row]
        try:
            if col == 3:
                new_qty = parse_qty(item.text())
                updated_item = target.model_copy(update={"quantity": new_qty})
            else:
                new_price = parse_money(item.text())
                if new_price < Decimal("0"):
                    raise AppError(
                        ErrorCode.ERR_INVALID_INPUT,
                        "Đơn giá không được âm.",
                    )
                updated_item = target.model_copy(update={"unit_price": new_price})
            items_list = list(curr.items)
            items_list[row] = updated_item
            self.history.apply(curr.model_copy(update={"items": tuple(items_list)}))
        except AppError as exc:
            messages.show_error(self, exc)
        self._render()

    def _on_edit_selected_qty(self) -> None:
        curr = self.history.current
        row = self.cart_table.currentRow()
        if row < 0 and curr.items:
            row = 0
        if row < 0 or row >= len(curr.items):
            return
        target = curr.items[row]
        raw = messages.ask_decimal_text(
            self,
            "Sửa số lượng [F4]",
            f"Nhập số lượng mới cho «{target.product_name}» ({target.unit_name}):",
            default=fmt_qty(target.quantity),
        )
        if raw is None:
            return
        try:
            new_qty = parse_qty(raw)
        except AppError as exc:
            messages.show_error(self, exc)
            return
        items_list = list(curr.items)
        items_list[row] = target.model_copy(update={"quantity": new_qty})
        self.history.apply(curr.model_copy(update={"items": tuple(items_list)}))
        self._render()

    def _on_delete_selected_row(self) -> None:
        curr = self.history.current
        row = self.cart_table.currentRow()
        if row < 0 or row >= len(curr.items):
            return
        items_list = list(curr.items)
        del items_list[row]
        self.history.apply(curr.model_copy(update={"items": tuple(items_list)}))
        self._render()

    def _on_undo(self) -> None:
        self.history.undo()
        self._sync_inputs_from_cart()
        self._render()

    def _on_redo(self) -> None:
        self.history.redo()
        self._sync_inputs_from_cart()
        self._render()

    def _on_toggle_cost(self) -> None:
        self.cost_visible = not self.cost_visible
        self.cart_table.setColumnHidden(6, not self.cost_visible)
        self.cart_table.setColumnHidden(7, not self.cost_visible)

    def _on_pick_customer(self) -> None:
        cust: CustomerDTO | None = CustomerPickerDialog.ask(self, self._services)
        if cust is None:
            return
        if cust.customer_id is not None:
            self._customer_names[cust.customer_id] = cust.full_name
        updated_cart = self.history.current.model_copy(
            update={"customer_id": cust.customer_id}
        )
        self.history.apply(updated_cart)
        self._render()

    def _on_discount_vat_edited(self) -> None:
        curr = self.history.current
        try:
            disc = parse_money(self.discount_input.text())
            vat_txt = self.vat_input.text().strip()
            vat = Decimal("0") if not vat_txt or vat_txt == "0" else parse_qty(vat_txt)
            if disc < Decimal("0") or vat < Decimal("0") or vat > Decimal("100"):
                raise AppError(
                    ErrorCode.ERR_INVALID_INPUT,
                    "Chiết khấu không được âm và VAT phải trong khoảng 0% - 100%.",
                )
            self.history.apply(
                curr.model_copy(update={"discount_amount": disc, "vat_rate": vat})
            )
            self._set_invalid(self.discount_input, False)
            self._set_invalid(self.vat_input, False)
        except AppError as exc:
            self._set_invalid(self.discount_input, True)
            self.debt_label.setText(exc.message)
        self._render()

    def _on_note_edited(self) -> None:
        note = self.note_input.text().strip()[:255]
        self.history.apply(self.history.current.model_copy(update={"note": note}))

    def _on_new_order(self) -> None:
        if self.history.current.items:
            ok = messages.confirm(
                self,
                "Tạo đơn mới [F1]",
                "Giỏ hàng hiện tại đang có sản phẩm. Bạn chắc chắn muốn xóa để lập đơn mới?",
            )
            if not ok:
                return
        self._reset_pos_state()

    def _reset_pos_state(self) -> None:
        self.history.reset(CartState())
        self.discount_input.setText("0")
        self.vat_input.setText("0")
        self.paid_input.clear()
        self.note_input.clear()
        self.search_popup.hide()
        self._render()
        self.pos_search.setFocus()

    def _sync_inputs_from_cart(self) -> None:
        curr = self.history.current
        self.discount_input.setText(fmt_qty(curr.discount_amount))
        self.vat_input.setText(fmt_qty(curr.vat_rate))
        self.note_input.setText(curr.note)

    @staticmethod
    def _set_invalid(widget: QLineEdit, invalid: bool) -> None:
        widget.setProperty("invalid", invalid)
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    def _resolve_paid_input(self) -> Decimal | None:
        raw = self.paid_input.text().strip()
        if not raw:
            return None
        return parse_money(raw)

    def _render(self) -> None:
        cart = self.history.current
        if cart.customer_id is None:
            self.customer_label.setText("Khách hàng: Khách lẻ tại quầy")
        else:
            name = self._customer_names.get(cart.customer_id)
            if name is None:
                for cust in self._services.debt.search_customers("", limit=5000):
                    if cust.customer_id is not None:
                        self._customer_names[cust.customer_id] = cust.full_name
                name = self._customer_names.get(cart.customer_id, f"Khách ID={cart.customer_id}")
            self.customer_label.setText(f"Khách hàng: {name}")

        self._set_invalid(self.discount_input, False)
        self._set_invalid(self.paid_input, False)

        self.cart_table.blockSignals(True)
        self.cart_table.setRowCount(len(cart.items))
        ro_flags = Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled
        for idx, item in enumerate(cart.items):
            c0 = QTableWidgetItem(str(idx + 1))
            c0.setFlags(ro_flags)
            c1 = QTableWidgetItem(item.product_name)
            c1.setFlags(ro_flags)
            c2 = QTableWidgetItem(item.unit_name)
            c2.setFlags(ro_flags)
            c3 = QTableWidgetItem(fmt_qty(item.quantity))
            c4 = QTableWidgetItem(fmt_vnd(item.unit_price, suffix=""))
            c5 = QTableWidgetItem(fmt_vnd(item.line_total))
            c5.setFlags(ro_flags)
            for col_i, cell in enumerate((c0, c1, c2, c3, c4, c5)):
                self.cart_table.setItem(idx, col_i, cell)

        try:
            paid_override = self._resolve_paid_input()
            preview = self._services.invoice.preview_cart(cart, paid_override)
            for idx in range(len(cart.items)):
                c6 = QTableWidgetItem(fmt_vnd(preview.line_cogs[idx]))
                c6.setFlags(ro_flags)
                c7 = QTableWidgetItem(fmt_vnd(preview.line_profit[idx]))
                c7.setFlags(ro_flags)
                self.cart_table.setItem(idx, 6, c6)
                self.cart_table.setItem(idx, 7, c7)
            self.total_label.setText(f"TỔNG: {fmt_vnd(preview.total_amount)}")
            status_vi = PAYMENT_VI.get(preview.payment_status, preview.payment_status)
            self.debt_label.setText(f"Còn nợ: {fmt_vnd(preview.debt_amount)} ({status_vi})")
        except AppError as exc:
            self._set_invalid(self.discount_input, True)
            self.debt_label.setText(exc.message)
        finally:
            self.cart_table.blockSignals(False)

    def _save(self, export_format: InvoiceExportFormat) -> None:
        if self._saving:
            return
        if self._read_only:
            messages.show_warning(
                self,
                "Chế độ Chỉ đọc",
                "Khóa bản quyền không hợp lệ — không thể lập hóa đơn mới.",
            )
            return

        cart = self.history.current
        if not cart.items:
            messages.show_error(self, AppError(ErrorCode.ERR_CART_EMPTY))
            self.pos_search.setFocus()
            return

        self._saving = True
        self.btn_save_only.setEnabled(False)
        self.btn_save_xlsx.setEnabled(False)
        self.btn_save_docx.setEnabled(False)
        self.btn_save_both.setEnabled(False)
        QApplication.processEvents()

        try:
            disc = parse_money(self.discount_input.text())
            vat_txt = self.vat_input.text().strip()
            vat = Decimal("0") if not vat_txt or vat_txt == "0" else parse_qty(vat_txt)
            cart = cart.model_copy(
                update={
                    "discount_amount": disc,
                    "vat_rate": vat,
                    "note": self.note_input.text().strip()[:255],
                }
            )
            paid_override = self._resolve_paid_input()
            preview = self._services.invoice.preview_cart(cart, paid_override)
            paid_amount = preview.total_amount if paid_override is None else paid_override

            req = CreateInvoiceRequest(
                customer_id=cart.customer_id,
                discount_amount=cart.discount_amount,
                vat_rate=cart.vat_rate,
                paid_amount=paid_amount,
                allow_negative_stock=False,
                export_format=export_format,
                note=cart.note,
                items=cart.items,
            )

            res = self._try_create_with_interactive_recovery(req)
            if res is None:
                return

            exported_paths = [p for p in (res.docx_path, res.xlsx_path) if p is not None]
            should_auto_open = (
                bool(exported_paths) and self._services.config.auto_open_exported_file
            )
            if should_auto_open:
                for out_p in exported_paths:
                    messages.open_file_external(out_p)
            if res.export_warning:
                messages.show_warning(self, "Cảnh báo xuất file", res.export_warning)
            if not should_auto_open:
                suffix = " (không xuất file Word/Excel)" if export_format == "none" else ""
                messages.show_info(
                    self,
                    "Lưu hóa đơn thành công",
                    f"Đã lập và lưu hóa đơn {res.invoice.invoice_code}{suffix}\n"
                    f"Tổng tiền: {fmt_vnd(res.invoice.total_amount)}",
                )

            self.invoice_saved.emit(res.invoice.invoice_code)
            self._reset_pos_state()
        except AppError as exc:
            self._set_invalid(self.discount_input, True)
            messages.show_error(self, exc)
        except ValidationError as exc:
            self._set_invalid(self.discount_input, True)
            messages.show_error(
                self,
                AppError(ErrorCode.ERR_INVALID_INPUT, str(exc)),
            )
        finally:
            self._saving = False
            can_write = not self._read_only
            self.btn_save_only.setEnabled(can_write)
            self.btn_save_xlsx.setEnabled(can_write)
            self.btn_save_docx.setEnabled(can_write)
            self.btn_save_both.setEnabled(can_write)

    def _try_create_with_interactive_recovery(
        self,
        req: CreateInvoiceRequest,
    ):
        current_req = req
        for _ in range(3):
            try:
                return self._services.invoice.create_invoice(current_req)
            except AppError as exc:
                if exc.code == ErrorCode.ERR_DEBT_NO_CUSTOMER:
                    messages.show_error(self, exc)
                    cust = CustomerPickerDialog.ask(self, self._services)
                    if cust is None or cust.customer_id is None:
                        return None
                    self._customer_names[cust.customer_id] = cust.full_name
                    self.history.apply(
                        self.history.current.model_copy(update={"customer_id": cust.customer_id})
                    )
                    current_req = current_req.model_copy(update={"customer_id": cust.customer_id})
                    continue
                if exc.code == ErrorCode.ERR_STOCK_INSUFFICIENT:
                    ok = messages.confirm(
                        self,
                        "Cảnh báo tồn kho",
                        f"{exc.message}\n\nBạn có muốn cho phép xuất âm kho tạm thời không?",
                    )
                    if not ok:
                        return None
                    current_req = current_req.model_copy(update={"allow_negative_stock": True})
                    continue
                raise
        return None
