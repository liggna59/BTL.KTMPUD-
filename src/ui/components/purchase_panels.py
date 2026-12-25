"""Reusable sub-panels for supplier stock import (in Inventory) and supplier payable (in Report)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.core.errors import AppError
from src.core.models import (
    CreatePurchaseReceiptRequest,
    ProductDTO,
    PurchaseCartItemDTO,
    PurchaseReceiptRecordDTO,
    SupplierDTO,
)
from src.core.pricing import calc_line_total, round_vnd
from src.ui.app_context import AppServices
from src.ui.components import messages
from src.ui.formatting import PAYMENT_VI, fmt_qty, fmt_vnd, parse_money, parse_qty


class SupplierEditDialog(QDialog):
    """Modal dialog for creating or editing a Supplier record."""

    def __init__(
        self,
        supplier: SupplierDTO | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._supplier = supplier
        self.setWindowTitle("Sửa nhà cung cấp" if supplier else "Thêm nhà cung cấp mới")
        self.setMinimumWidth(460)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.name_edit = QLineEdit(supplier.name if supplier else "")
        self.name_edit.setPlaceholderText("VD: Tổng kho Dây cáp Cadisun Nghệ An")
        self.phone_edit = QLineEdit((supplier.phone or "") if supplier else "")
        self.phone_edit.setPlaceholderText("VD: 02383888111")
        self.address_edit = QLineEdit((supplier.address or "") if supplier else "")
        self.tax_edit = QLineEdit((supplier.tax_code or "") if supplier else "")
        self.note_edit = QLineEdit((supplier.note or "") if supplier else "")

        form.addRow("Tên nhà cung cấp (*):", self.name_edit)
        form.addRow("Số điện thoại:", self.phone_edit)
        form.addRow("Địa chỉ:", self.address_edit)
        form.addRow("Mã số thuế:", self.tax_edit)
        form.addRow("Ghi chú:", self.note_edit)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Lưu nhà cung cấp")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Hủy")
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.result_dto: SupplierDTO | None = None

    def _on_accept(self) -> None:
        name = self.name_edit.text().strip()
        if not name:
            messages.show_warning(self, "Thiếu thông tin", "Vui lòng nhập tên nhà cung cấp.")
            self.name_edit.setFocus()
            return
        self.result_dto = SupplierDTO(
            supplier_id=self._supplier.supplier_id if self._supplier else None,
            name=name[:150],
            phone=self.phone_edit.text().strip() or None,
            address=self.address_edit.text().strip() or None,
            tax_code=self.tax_edit.text().strip() or None,
            total_payable=self._supplier.total_payable if self._supplier else Decimal("0"),
            note=self.note_edit.text().strip() or None,
        )
        self.accept()

    @classmethod
    def ask(
        cls,
        parent: QWidget,
        supplier: SupplierDTO | None = None,
    ) -> SupplierDTO | None:
        dlg = cls(supplier=supplier, parent=parent)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            return dlg.result_dto
        return None


class PurchaseReceiptPanel(QWidget):
    """Sub-panel inside InventoryScreen for multi-item supplier stock receipts & receipt history."""

    receipt_saved = Signal(str)
    supplier_changed = Signal()

    def __init__(self, services: AppServices, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._services = services
        self._read_only = False
        self._suppliers: list[SupplierDTO] = []
        self._supplier_map: dict[int, str] = {}
        self._products: list[ProductDTO] = []
        self._cart_items: list[PurchaseCartItemDTO] = []
        self._recent_receipts: list[PurchaseReceiptRecordDTO] = []

        self.setObjectName("purchaseReceiptPanel")
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 8, 6, 6)
        lay.setSpacing(8)

        # Supplier selection bar
        sup_row = QHBoxLayout()
        sup_row.addWidget(QLabel("Nhà cung cấp:"))
        self.supplier_combo = QComboBox()
        self.supplier_combo.setObjectName("purchaseSupplierCombo")
        self.supplier_combo.setMinimumWidth(340)
        sup_row.addWidget(self.supplier_combo, stretch=1)

        self.btn_quick_add_supplier = QPushButton("+ Thêm nhà cung cấp")
        self.btn_quick_add_supplier.setObjectName("btnQuickAddSupplier")
        self.btn_quick_add_supplier.clicked.connect(self._on_add_supplier)
        sup_row.addWidget(self.btn_quick_add_supplier)
        lay.addLayout(sup_row)

        # Item entry box
        add_box = QGroupBox("Thêm mặt hàng nhập (tự quy đổi ĐVT && tính giá vốn bình quân)")
        add_lay = QVBoxLayout(add_box)

        row1 = QHBoxLayout()
        self.prod_filter_edit = QLineEdit()
        self.prod_filter_edit.setObjectName("purchaseProductSearch")
        self.prod_filter_edit.setPlaceholderText("Lọc nhanh tên vật tư không dấu...")
        self.prod_filter_edit.textChanged.connect(self._reload_product_combo)

        self.product_combo = QComboBox()
        self.product_combo.setObjectName("purchaseProductCombo")
        self.product_combo.setMinimumWidth(360)
        self.product_combo.currentIndexChanged.connect(self._on_product_changed)

        row1.addWidget(self.prod_filter_edit, stretch=1)
        row1.addWidget(self.product_combo, stretch=2)
        add_lay.addLayout(row1)

        row2 = QHBoxLayout()
        self.unit_combo = QComboBox()
        self.unit_combo.setObjectName("purchaseUnitCombo")
        self.unit_combo.setMinimumWidth(160)
        self.unit_combo.currentIndexChanged.connect(self._on_unit_changed)

        self.qty_edit = QLineEdit("1")
        self.qty_edit.setObjectName("purchaseQtyEdit")
        self.qty_edit.setMaximumWidth(100)

        self.cost_edit = QLineEdit("0")
        self.cost_edit.setObjectName("purchaseCostEdit")
        self.cost_edit.setMinimumWidth(140)

        self.btn_add_line = QPushButton("Thêm vào phiếu")
        self.btn_add_line.setObjectName("btnAddPurchaseLine")
        self.btn_add_line.clicked.connect(self._on_add_line)

        self.btn_remove_line = QPushButton("Xóa dòng chọn")
        self.btn_remove_line.setObjectName("btnRemovePurchaseLine")
        self.btn_remove_line.clicked.connect(self._on_remove_line)

        row2.addWidget(QLabel("ĐVT nhập:"))
        row2.addWidget(self.unit_combo)
        row2.addWidget(QLabel("SL:"))
        row2.addWidget(self.qty_edit)
        row2.addWidget(QLabel("Đơn giá nhập (đ):"))
        row2.addWidget(self.cost_edit)
        row2.addWidget(self.btn_add_line)
        row2.addWidget(self.btn_remove_line)
        row2.addStretch()
        add_lay.addLayout(row2)
        lay.addWidget(add_box)

        # Receipt cart table
        self.cart_table = QTableWidget(0, 6)
        self.cart_table.setObjectName("purchaseCartTable")
        self.cart_table.setAlternatingRowColors(True)
        self.cart_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.cart_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.cart_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.cart_table.verticalHeader().setVisible(False)
        self.cart_table.setHorizontalHeaderLabels(
            ["Tên vật tư", "ĐVT nhập", "Quy đổi", "Số lượng", "Đơn giá nhập", "Thành tiền"]
        )
        hdr = self.cart_table.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for ci, w in ((1, 105), (2, 95), (3, 95), (4, 140), (5, 145)):
            self.cart_table.setColumnWidth(ci, w)
        lay.addWidget(self.cart_table, stretch=2)

        # Payment & submit footer
        pay_box = QGroupBox("Thanh toán nhà cung cấp && Lưu phiếu nhập")
        pay_lay = QVBoxLayout(pay_box)

        p_row1 = QHBoxLayout()
        self.lbl_receipt_total = QLabel("Tổng tiền nhập: 0 đ")
        self.lbl_receipt_total.setObjectName("totalAmountLabel")
        self.lbl_receipt_debt = QLabel("Còn nợ NCC: 0 đ")
        self.lbl_receipt_debt.setObjectName("purchaseDebtPreview")

        p_row1.addWidget(self.lbl_receipt_total)
        p_row1.addSpacing(24)
        p_row1.addWidget(self.lbl_receipt_debt)
        p_row1.addStretch()
        pay_lay.addLayout(p_row1)

        p_row2 = QHBoxLayout()
        self.paid_edit = QLineEdit("0")
        self.paid_edit.setObjectName("purchasePaidEdit")
        self.paid_edit.setMaximumWidth(165)
        self.paid_edit.textChanged.connect(self._update_totals_preview)

        self.btn_pay_full = QPushButton("Trả đủ")
        self.btn_pay_full.clicked.connect(self._on_fill_paid_full)

        self.btn_pay_zero = QPushButton("Ghi nợ toàn bộ")
        self.btn_pay_zero.clicked.connect(lambda: self.paid_edit.setText("0"))

        self.receipt_note_edit = QLineEdit()
        self.receipt_note_edit.setObjectName("purchaseNoteEdit")
        self.receipt_note_edit.setPlaceholderText("Ghi chú phiếu nhập (số hóa đơn NCC, lô hàng...)")

        self.btn_clear_receipt = QPushButton("Làm mới")
        self.btn_clear_receipt.clicked.connect(self._clear_cart)

        self.btn_save_receipt = QPushButton("Lưu phiếu nhập kho")
        self.btn_save_receipt.setObjectName("btnSavePurchaseReceipt")
        self.btn_save_receipt.clicked.connect(self._on_save_receipt)

        p_row2.addWidget(QLabel("Trả NCC ngay (đ):"))
        p_row2.addWidget(self.paid_edit)
        p_row2.addWidget(self.btn_pay_full)
        p_row2.addWidget(self.btn_pay_zero)
        p_row2.addWidget(self.receipt_note_edit, stretch=1)
        p_row2.addWidget(self.btn_clear_receipt)
        p_row2.addWidget(self.btn_save_receipt)
        pay_lay.addLayout(p_row2)
        lay.addWidget(pay_box)

        # Compact recent purchase receipts history inside Kho hàng
        hist_box = QGroupBox("Phiếu nhập kho gần đây (Xuất Excel / Hủy mềm hoàn kho)")
        hist_lay = QVBoxLayout(hist_box)

        hist_bar = QHBoxLayout()
        self.btn_export_receipt = QPushButton("Xuất phiếu nhập (Excel)")
        self.btn_export_receipt.setObjectName("btnExportPurchaseReceipt")
        self.btn_export_receipt.clicked.connect(self._on_export_receipt)

        self.btn_cancel_receipt = QPushButton("Hủy phiếu nhập (Hoàn kho)")
        self.btn_cancel_receipt.setObjectName("btnCancelPurchaseReceipt")
        self.btn_cancel_receipt.clicked.connect(self._on_cancel_receipt)

        hist_bar.addWidget(self.btn_export_receipt)
        hist_bar.addWidget(self.btn_cancel_receipt)
        hist_bar.addStretch()
        hist_lay.addLayout(hist_bar)

        self.recent_receipts_table = QTableWidget(0, 7)
        self.recent_receipts_table.setObjectName("recentPurchaseTable")
        self.recent_receipts_table.setAlternatingRowColors(True)
        self.recent_receipts_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.recent_receipts_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.recent_receipts_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.recent_receipts_table.verticalHeader().setVisible(False)
        self.recent_receipts_table.setHorizontalHeaderLabels(
            ["Mã phiếu nhập", "Nhà cung cấp", "Ngày nhập", "Tổng tiền", "Đã trả", "Còn nợ", "TT"]
        )
        rhdr = self.recent_receipts_table.horizontalHeader()
        rhdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        rhdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for ci, w in ((0, 165), (2, 145), (3, 120), (4, 115), (5, 115), (6, 95)):
            self.recent_receipts_table.setColumnWidth(ci, w)
        hist_lay.addWidget(self.recent_receipts_table, stretch=1)
        lay.addWidget(hist_box, stretch=2)

    def set_read_only(self, flag: bool) -> None:
        self._read_only = flag
        for btn in (
            self.btn_quick_add_supplier,
            self.btn_add_line,
            self.btn_remove_line,
            self.btn_save_receipt,
            self.btn_cancel_receipt,
        ):
            btn.setEnabled(not flag)

    def refresh(self) -> None:
        self._suppliers = self._services.purchase.list_suppliers("", limit=500)
        self._supplier_map = {
            s.supplier_id: s.name for s in self._suppliers if s.supplier_id is not None
        }
        self._reload_supplier_combo()
        self._reload_product_combo()
        self._reload_recent_receipts()

    def _reload_supplier_combo(self) -> None:
        prev_id = self.supplier_combo.currentData()
        self.supplier_combo.blockSignals(True)
        self.supplier_combo.clear()
        for sup in self._suppliers:
            label = sup.name
            if sup.phone:
                label += f" ({sup.phone})"
            if sup.total_payable > Decimal("0"):
                label += f" — Nợ: {fmt_vnd(sup.total_payable)}"
            self.supplier_combo.addItem(label, sup.supplier_id)
        if prev_id is not None:
            idx = self.supplier_combo.findData(prev_id)
            if idx >= 0:
                self.supplier_combo.setCurrentIndex(idx)
        self.supplier_combo.blockSignals(False)

    def _reload_product_combo(self) -> None:
        query = self.prod_filter_edit.text().strip()
        self._products = self._services.product.list_products(
            query=query, limit=200, active_only=False
        )
        self.product_combo.blockSignals(True)
        self.product_combo.clear()
        for p in self._products:
            label = (
                f"{p.name} | Tồn: {fmt_qty(p.stock_qty)} {p.base_unit} "
                f"| Vốn cũ: {fmt_vnd(p.current_cost)}"
            )
            self.product_combo.addItem(label, p.product_id)
        self.product_combo.blockSignals(False)
        self._on_product_changed()

    def _reload_recent_receipts(self) -> None:
        receipts = self._services.purchase.list_purchase_receipts(supplier_id=None, limit=50)
        self._recent_receipts = receipts
        self.recent_receipts_table.setRowCount(len(receipts))
        for idx, rc in enumerate(receipts):
            due = (
                Decimal("0")
                if rc.record_status != "ACTIVE"
                else max(Decimal("0"), round_vnd(rc.total_amount - rc.paid_amount))
            )
            dt_str = rc.created_at.strftime("%d/%m/%Y %H:%M") if rc.created_at else "-"
            status_txt = "Đã hủy" if rc.record_status != "ACTIVE" else "Hiệu lực"
            cells = [
                QTableWidgetItem(rc.receipt_code),
                QTableWidgetItem(self._supplier_map.get(rc.supplier_id, f"NCC #{rc.supplier_id}")),
                QTableWidgetItem(dt_str),
                QTableWidgetItem(fmt_vnd(rc.total_amount)),
                QTableWidgetItem(fmt_vnd(rc.paid_amount)),
                QTableWidgetItem(fmt_vnd(due)),
                QTableWidgetItem(status_txt),
            ]
            for c_idx, cell in enumerate(cells):
                if due > Decimal("0") and c_idx == 5:
                    cell.setForeground(QColor("#b91c1c"))
                if rc.record_status != "ACTIVE":
                    cell.setForeground(QColor("#6b7280"))
                self.recent_receipts_table.setItem(idx, c_idx, cell)

    def _current_product(self) -> ProductDTO | None:
        idx = self.product_combo.currentIndex()
        if idx < 0 or idx >= len(self._products):
            return None
        return self._products[idx]

    def _on_product_changed(self) -> None:
        prod = self._current_product()
        self.unit_combo.blockSignals(True)
        self.unit_combo.clear()
        if prod is not None:
            self.unit_combo.addItem(prod.base_unit, (prod.base_unit, Decimal("1")))
            for u in prod.units:
                self.unit_combo.addItem(
                    f"{u.unit_name} (= {fmt_qty(u.conversion_rate)} {prod.base_unit})",
                    (u.unit_name, u.conversion_rate),
                )
        self.unit_combo.blockSignals(False)
        self._on_unit_changed()

    def _on_unit_changed(self) -> None:
        prod = self._current_product()
        data = self.unit_combo.currentData()
        if prod is None or data is None:
            return
        _uname, rate = data
        suggested_cost = round_vnd(prod.current_cost * rate)
        self.cost_edit.setText(str(int(suggested_cost)))

    def _on_add_line(self) -> None:
        if self._read_only:
            return
        prod = self._current_product()
        if prod is None or prod.product_id is None:
            messages.show_warning(self, "Chưa chọn hàng", "Vui lòng chọn mặt hàng cần nhập kho.")
            return
        data = self.unit_combo.currentData()
        unit_name, rate = data if data else (prod.base_unit, Decimal("1"))
        try:
            qty = parse_qty(self.qty_edit.text())
            cost = parse_money(self.cost_edit.text())
            if qty <= Decimal("0"):
                raise ValueError("Số lượng phải > 0")
            item = PurchaseCartItemDTO(
                product_id=prod.product_id,
                product_name=prod.name,
                unit_name=unit_name,
                conversion_rate=rate,
                quantity=qty,
                import_unit_cost=cost,
            )
        except Exception:
            messages.show_warning(
                self,
                "Dữ liệu không hợp lệ",
                "Số lượng phải > 0 và đơn giá nhập phải là số không âm.",
            )
            return

        self._cart_items.append(item)
        self._render_cart()
        self.qty_edit.setText("1")

    def _on_remove_line(self) -> None:
        row = self.cart_table.currentRow()
        if 0 <= row < len(self._cart_items):
            self._cart_items.pop(row)
            self._render_cart()

    def _clear_cart(self) -> None:
        self._cart_items.clear()
        self.paid_edit.setText("0")
        self.receipt_note_edit.clear()
        self._render_cart()

    def _cart_total(self) -> Decimal:
        return sum(
            (calc_line_total(it.quantity, it.import_unit_cost) for it in self._cart_items),
            Decimal("0"),
        )

    def _render_cart(self) -> None:
        self.cart_table.setRowCount(len(self._cart_items))
        for idx, it in enumerate(self._cart_items):
            cells = [
                QTableWidgetItem(it.product_name),
                QTableWidgetItem(it.unit_name),
                QTableWidgetItem(f"x{fmt_qty(it.conversion_rate)}"),
                QTableWidgetItem(fmt_qty(it.quantity)),
                QTableWidgetItem(fmt_vnd(it.import_unit_cost)),
                QTableWidgetItem(fmt_vnd(it.line_total)),
            ]
            for c_idx, cell in enumerate(cells):
                self.cart_table.setItem(idx, c_idx, cell)
        self._update_totals_preview()

    def _on_fill_paid_full(self) -> None:
        self.paid_edit.setText(str(int(round_vnd(self._cart_total()))))

    def _update_totals_preview(self) -> None:
        total = self._cart_total()
        self.lbl_receipt_total.setText(f"Tổng tiền nhập: {fmt_vnd(total)}")
        try:
            paid = parse_money(self.paid_edit.text() or "0")
        except Exception:
            paid = Decimal("0")
        debt = max(Decimal("0"), round_vnd(total - paid))
        self.lbl_receipt_debt.setText(f"Còn nợ NCC: {fmt_vnd(debt)}")

    def _on_add_supplier(self) -> None:
        if self._read_only:
            return
        dto = SupplierEditDialog.ask(self, supplier=None)
        if dto is None:
            return
        try:
            saved = self._services.purchase.upsert_supplier(dto)
            messages.show_info(self, "Thành công", f"Đã thêm nhà cung cấp {saved.name}.")
            self.refresh()
            idx = self.supplier_combo.findData(saved.supplier_id)
            if idx >= 0:
                self.supplier_combo.setCurrentIndex(idx)
            self.supplier_changed.emit()
        except AppError as exc:
            messages.show_error(self, exc)

    def _on_save_receipt(self) -> None:
        if self._read_only:
            return
        if not self._cart_items:
            messages.show_warning(self, "Phiếu nhập trống", "Vui lòng thêm ít nhất 1 mặt hàng.")
            return
        supplier_id = self.supplier_combo.currentData()
        if supplier_id is None:
            messages.show_warning(self, "Chưa chọn NCC", "Vui lòng chọn hoặc thêm nhà cung cấp.")
            return
        try:
            paid = parse_money(self.paid_edit.text() or "0")
            req = CreatePurchaseReceiptRequest(
                supplier_id=int(supplier_id),
                paid_amount=paid,
                note=self.receipt_note_edit.text().strip(),
                items=tuple(self._cart_items),
            )
            saved = self._services.purchase.create_purchase_receipt(req)
        except AppError as exc:
            messages.show_error(self, exc)
            return
        except Exception as exc:
            messages.show_warning(self, "Lỗi dữ liệu", str(exc))
            return

        debt_added = round_vnd(saved.total_amount - saved.paid_amount)
        messages.show_info(
            self,
            "Nhập kho thành công",
            f"Đã lưu phiếu nhập {saved.receipt_code} ({len(saved.items)} mặt hàng).\n"
            f"Tổng tiền: {fmt_vnd(saved.total_amount)} | Đã trả: {fmt_vnd(saved.paid_amount)} | "
            f"Ghi nợ NCC: {fmt_vnd(debt_added)}.\n"
            "Tồn kho và giá vốn bình quân gia quyền đã được cập nhật tự động.",
        )
        self._clear_cart()
        self.refresh()
        self.receipt_saved.emit(saved.receipt_code)

    def _selected_recent_receipt(self) -> PurchaseReceiptRecordDTO | None:
        row = self.recent_receipts_table.currentRow()
        if row < 0 or row >= len(self._recent_receipts):
            messages.show_warning(
                self, "Chưa chọn phiếu nhập", "Vui lòng chọn một phiếu nhập kho trong bảng."
            )
            return None
        return self._recent_receipts[row]

    def _on_export_receipt(self) -> None:
        rc = self._selected_recent_receipt()
        if rc is None or rc.receipt_id is None:
            return
        default_path = self._services.config.export_dir / f"{rc.receipt_code}.xlsx"
        out_path = messages.choose_save_file(
            self, "Lưu phiếu nhập kho Excel", str(default_path), "Excel Files (*.xlsx)"
        )
        if out_path is None:
            return
        try:
            saved, warning = self._services.purchase.export_purchase_receipt_excel(
                rc.receipt_id, out_path
            )
            if warning:
                messages.show_warning(self, "Lưu bản dự phòng", warning)
            if self._services.config.auto_open_exported_file:
                messages.open_file_external(saved)
            else:
                messages.show_info(self, "Xuất phiếu nhập", f"Đã lưu tại:\n{saved}")
        except AppError as exc:
            messages.show_error(self, exc)

    def _on_cancel_receipt(self) -> None:
        if self._read_only:
            return
        rc = self._selected_recent_receipt()
        if rc is None or rc.receipt_id is None:
            return
        if not messages.confirm(
            self,
            "Xác nhận hủy phiếu nhập",
            f"Hủy mềm phiếu nhập {rc.receipt_code}?\n"
            "Hệ thống sẽ trừ hoàn lại tồn kho đã nhập và giảm phần nợ chưa trả cho NCC.",
        ):
            return
        reason, ok = QInputDialog.getText(
            self, "Lý do hủy phiếu nhập", "Nhập lý do hủy phiếu nhập kho:"
        )
        if not ok:
            return
        try:
            cancelled = self._services.purchase.cancel_purchase_receipt(
                rc.receipt_id, reason=reason
            )
            messages.show_info(
                self,
                "Đã hủy phiếu nhập",
                f"Đã chuyển phiếu nhập {cancelled.receipt_code} sang Đã hủy và hoàn tồn kho.",
            )
            self.refresh()
            self.receipt_saved.emit(cancelled.receipt_code)
        except AppError as exc:
            messages.show_error(self, exc)


class SupplierPayablePanel(QWidget):
    """Sub-panel inside ReportTaxScreen for supplier catalog, FIFO payable & statements."""

    payable_changed = Signal()

    def __init__(self, services: AppServices, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._services = services
        self._read_only = False
        self._only_payable = False
        self._all_suppliers: list[SupplierDTO] = []
        self._visible_suppliers: list[SupplierDTO] = []
        self._visible_receipts: list[PurchaseReceiptRecordDTO] = []

        self.setObjectName("supplierPayablePanel")
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)

        top_bar = QHBoxLayout()
        self.sup_search_edit = QLineEdit()
        self.sup_search_edit.setObjectName("supplierSearchEdit")
        self.sup_search_edit.setPlaceholderText("Tìm tên hoặc SĐT nhà cung cấp...")
        self.sup_search_edit.textChanged.connect(self._refresh_supplier_table)

        self.chk_only_payable = QCheckBox("Chỉ hiện NCC còn nợ")
        self.chk_only_payable.toggled.connect(self._on_toggle_payable_filter)

        self.btn_add_supplier = QPushButton("Thêm NCC")
        self.btn_add_supplier.setObjectName("btnAddSupplier")
        self.btn_add_supplier.clicked.connect(self._on_add_supplier)

        self.btn_edit_supplier = QPushButton("Sửa NCC")
        self.btn_edit_supplier.setObjectName("btnEditSupplier")
        self.btn_edit_supplier.clicked.connect(self._on_edit_supplier)

        self.btn_export_sup_statement = QPushButton("Xuất đối chiếu NCC")
        self.btn_export_sup_statement.setObjectName("btnExportSupplierStatement")
        self.btn_export_sup_statement.clicked.connect(self._on_export_supplier_statement)

        self.lbl_total_payable = QLabel("Tổng nợ phải trả NCC: 0 đ")
        self.lbl_total_payable.setObjectName("totalPayableLabel")

        top_bar.addWidget(self.sup_search_edit, stretch=1)
        top_bar.addWidget(self.chk_only_payable)
        top_bar.addWidget(self.lbl_total_payable)
        top_bar.addWidget(self.btn_add_supplier)
        top_bar.addWidget(self.btn_edit_supplier)
        top_bar.addWidget(self.btn_export_sup_statement)
        lay.addLayout(top_bar)

        # Split suppliers (left) and selected supplier's receipts + payments (right)
        mid_split = QHBoxLayout()

        self.supplier_table = QTableWidget(0, 4)
        self.supplier_table.setObjectName("supplierTable")
        self.supplier_table.setAlternatingRowColors(True)
        self.supplier_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.supplier_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.supplier_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.supplier_table.verticalHeader().setVisible(False)
        self.supplier_table.setHorizontalHeaderLabels(
            ["Nhà cung cấp", "SĐT", "MST", "Còn phải trả"]
        )
        shdr = self.supplier_table.horizontalHeader()
        shdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        shdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for ci, w in ((1, 108), (2, 98), (3, 120)):
            self.supplier_table.setColumnWidth(ci, w)
        self.supplier_table.itemSelectionChanged.connect(self._refresh_supplier_receipts)
        mid_split.addWidget(self.supplier_table, stretch=9)

        right_col = QVBoxLayout()
        rc_bar = QHBoxLayout()
        rc_bar.addWidget(QLabel("Phiếu nhập & Lịch sử trả nợ NCC:"))
        rc_bar.addStretch()
        self.btn_export_receipt = QPushButton("Xuất phiếu nhập")
        self.btn_export_receipt.setObjectName("btnExportSupplierReceipt")
        self.btn_export_receipt.clicked.connect(self._on_export_receipt)

        self.btn_cancel_receipt = QPushButton("Hủy phiếu nhập")
        self.btn_cancel_receipt.setObjectName("btnCancelSupplierReceipt")
        self.btn_cancel_receipt.clicked.connect(self._on_cancel_receipt)
        rc_bar.addWidget(self.btn_export_receipt)
        rc_bar.addWidget(self.btn_cancel_receipt)
        right_col.addLayout(rc_bar)

        tables_row = QHBoxLayout()
        self.receipt_history_table = QTableWidget(0, 5)
        self.receipt_history_table.setObjectName("purchaseHistoryTable")
        self.receipt_history_table.setAlternatingRowColors(True)
        self.receipt_history_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.receipt_history_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.receipt_history_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.receipt_history_table.verticalHeader().setVisible(False)
        self.receipt_history_table.setHorizontalHeaderLabels(
            ["Mã phiếu nhập", "Tổng tiền", "Đã trả", "Còn nợ", "Trạng thái"]
        )
        rhdr = self.receipt_history_table.horizontalHeader()
        rhdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        rhdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for ci, w in ((1, 96), (2, 90), (3, 92), (4, 108)):
            self.receipt_history_table.setColumnWidth(ci, w)
        tables_row.addWidget(self.receipt_history_table, stretch=3)

        self.payment_history_table = QTableWidget(0, 3)
        self.payment_history_table.setObjectName("supplierPaymentHistoryTable")
        self.payment_history_table.setAlternatingRowColors(True)
        self.payment_history_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.payment_history_table.verticalHeader().setVisible(False)
        self.payment_history_table.setHorizontalHeaderLabels(["Ngày trả", "Số tiền", "Ghi chú"])
        self.payment_history_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        tables_row.addWidget(self.payment_history_table, stretch=2)
        right_col.addLayout(tables_row, stretch=1)

        mid_split.addLayout(right_col, stretch=12)
        lay.addLayout(mid_split, stretch=1)

        # FIFO payment bar
        pay_bar = QHBoxLayout()
        self.sup_pay_amount = QLineEdit()
        self.sup_pay_amount.setObjectName("supplierPayAmountEdit")
        self.sup_pay_amount.setPlaceholderText("Số tiền trả NCC (VNĐ)...")
        self.sup_pay_amount.setMaximumWidth(210)

        self.sup_pay_note = QLineEdit()
        self.sup_pay_note.setObjectName("supplierPayNoteEdit")
        self.sup_pay_note.setPlaceholderText("Ghi chú chuyển khoản / tiền mặt...")

        self.btn_record_sup_payment = QPushButton("Trả nợ NCC (FIFO)")
        self.btn_record_sup_payment.setObjectName("btnRecordSupplierPayment")
        self.btn_record_sup_payment.clicked.connect(self._on_record_supplier_payment)

        pay_bar.addWidget(QLabel("Trả nợ NCC:"))
        pay_bar.addWidget(self.sup_pay_amount)
        pay_bar.addWidget(self.sup_pay_note, stretch=1)
        pay_bar.addWidget(self.btn_record_sup_payment)
        lay.addLayout(pay_bar)

    def set_read_only(self, flag: bool) -> None:
        self._read_only = flag
        for btn in (
            self.btn_add_supplier,
            self.btn_edit_supplier,
            self.btn_record_sup_payment,
            self.btn_cancel_receipt,
        ):
            btn.setEnabled(not flag)

    def refresh(self) -> None:
        self._all_suppliers = self._services.purchase.list_suppliers("", limit=500)
        self._refresh_supplier_table()

    def _on_toggle_payable_filter(self, checked: bool) -> None:
        self._only_payable = checked
        self._refresh_supplier_table()

    def _refresh_supplier_table(self) -> None:
        query = self.sup_search_edit.text().strip()
        suppliers = self._services.purchase.list_suppliers(query=query, limit=500)
        if self._only_payable:
            suppliers = [s for s in suppliers if s.total_payable > Decimal("0")]
        self._visible_suppliers = suppliers
        total_all = sum((s.total_payable for s in self._all_suppliers), Decimal("0"))
        self.lbl_total_payable.setText(f"Tổng nợ phải trả NCC: {fmt_vnd(total_all)}")

        self.supplier_table.setRowCount(len(suppliers))
        for idx, sup in enumerate(suppliers):
            cells = [
                QTableWidgetItem(sup.name),
                QTableWidgetItem(sup.phone or "-"),
                QTableWidgetItem(sup.tax_code or "-"),
                QTableWidgetItem(fmt_vnd(sup.total_payable)),
            ]
            for c_idx, cell in enumerate(cells):
                cell.setData(Qt.ItemDataRole.UserRole, sup.supplier_id)
                if sup.total_payable > Decimal("0") and c_idx == 3:
                    cell.setForeground(QColor("#b91c1c"))
                self.supplier_table.setItem(idx, c_idx, cell)
        if suppliers:
            self.supplier_table.selectRow(0)
        else:
            self._refresh_supplier_receipts()

    def _selected_supplier(self) -> SupplierDTO | None:
        row = self.supplier_table.currentRow()
        if row < 0 or row >= len(self._visible_suppliers):
            return None
        return self._visible_suppliers[row]

    def _refresh_supplier_receipts(self) -> None:
        sup = self._selected_supplier()
        if sup is None or sup.supplier_id is None:
            self._visible_receipts = []
            self.receipt_history_table.setRowCount(0)
            self.payment_history_table.setRowCount(0)
            return
        receipts = self._services.purchase.list_purchase_receipts(
            supplier_id=sup.supplier_id, limit=100
        )
        self._visible_receipts = receipts
        self.receipt_history_table.setRowCount(len(receipts))
        for idx, rc in enumerate(receipts):
            due = (
                Decimal("0")
                if rc.record_status != "ACTIVE"
                else max(Decimal("0"), round_vnd(rc.total_amount - rc.paid_amount))
            )
            status_txt = (
                "Đã hủy"
                if rc.record_status != "ACTIVE"
                else PAYMENT_VI.get(rc.payment_status, rc.payment_status)
            )
            cells = [
                QTableWidgetItem(rc.receipt_code),
                QTableWidgetItem(fmt_vnd(rc.total_amount)),
                QTableWidgetItem(fmt_vnd(rc.paid_amount)),
                QTableWidgetItem(fmt_vnd(due)),
                QTableWidgetItem(status_txt),
            ]
            for c_idx, cell in enumerate(cells):
                if due > Decimal("0") and c_idx == 3:
                    cell.setForeground(QColor("#b91c1c"))
                if rc.record_status != "ACTIVE":
                    cell.setForeground(QColor("#6b7280"))
                self.receipt_history_table.setItem(idx, c_idx, cell)

        payments = self._services.purchase.list_supplier_payments(sup.supplier_id, limit=100)
        self.payment_history_table.setRowCount(len(payments))
        for idx, pay in enumerate(payments):
            dt_str = pay.paid_at.strftime("%d/%m/%Y") if pay.paid_at else "-"
            self.payment_history_table.setItem(idx, 0, QTableWidgetItem(dt_str))
            self.payment_history_table.setItem(idx, 1, QTableWidgetItem(fmt_vnd(pay.amount)))
            self.payment_history_table.setItem(idx, 2, QTableWidgetItem(pay.note or "-"))

    def _selected_receipt(self) -> PurchaseReceiptRecordDTO | None:
        row = self.receipt_history_table.currentRow()
        if row < 0 or row >= len(self._visible_receipts):
            messages.show_warning(
                self, "Chưa chọn phiếu nhập", "Vui lòng chọn một phiếu nhập kho trong bảng."
            )
            return None
        return self._visible_receipts[row]

    def _on_export_receipt(self) -> None:
        rc = self._selected_receipt()
        if rc is None or rc.receipt_id is None:
            return
        default_path = self._services.config.export_dir / f"{rc.receipt_code}.xlsx"
        out_path = messages.choose_save_file(
            self, "Lưu phiếu nhập kho Excel", str(default_path), "Excel Files (*.xlsx)"
        )
        if out_path is None:
            return
        try:
            saved, warning = self._services.purchase.export_purchase_receipt_excel(
                rc.receipt_id, out_path
            )
            if warning:
                messages.show_warning(self, "Lưu bản dự phòng", warning)
            if self._services.config.auto_open_exported_file:
                messages.open_file_external(saved)
            else:
                messages.show_info(self, "Xuất phiếu nhập", f"Đã lưu tại:\n{saved}")
        except AppError as exc:
            messages.show_error(self, exc)

    def _on_cancel_receipt(self) -> None:
        if self._read_only:
            return
        rc = self._selected_receipt()
        if rc is None or rc.receipt_id is None:
            return
        if not messages.confirm(
            self,
            "Xác nhận hủy phiếu nhập",
            f"Hủy mềm phiếu nhập {rc.receipt_code}?\n"
            "Hệ thống sẽ hoàn tồn kho đã nhập và giảm phần nợ chưa trả cho NCC.",
        ):
            return
        reason, ok = QInputDialog.getText(
            self, "Lý do hủy phiếu nhập", "Nhập lý do hủy phiếu nhập kho:"
        )
        if not ok:
            return
        try:
            cancelled = self._services.purchase.cancel_purchase_receipt(
                rc.receipt_id, reason=reason
            )
            messages.show_info(
                self,
                "Đã hủy phiếu nhập",
                f"Đã chuyển phiếu nhập {cancelled.receipt_code} sang Đã hủy và hoàn tồn kho.",
            )
            self.refresh()
            self.payable_changed.emit()
        except AppError as exc:
            messages.show_error(self, exc)

    def _on_export_supplier_statement(self) -> None:
        sup = self._selected_supplier()
        if sup is None or sup.supplier_id is None:
            messages.show_warning(
                self, "Chưa chọn NCC", "Vui lòng chọn nhà cung cấp cần xuất đối chiếu công nợ."
            )
            return
        stamp = datetime.now().strftime("%Y%m%d")
        default_path = (
            self._services.config.export_dir / f"DoiChieu_NCC_{sup.supplier_id}_{stamp}.xlsx"
        )
        out_path = messages.choose_save_file(
            self, "Lưu bảng đối chiếu công nợ NCC", str(default_path), "Excel Files (*.xlsx)"
        )
        if out_path is None:
            return
        try:
            saved, warning = self._services.purchase.export_supplier_statement_excel(
                sup.supplier_id, out_path
            )
            if warning:
                messages.show_warning(self, "Lưu bản dự phòng", warning)
            if self._services.config.auto_open_exported_file:
                messages.open_file_external(saved)
            else:
                messages.show_info(self, "Xuất đối chiếu công nợ NCC", f"Đã lưu tại:\n{saved}")
        except AppError as exc:
            messages.show_error(self, exc)

    def _on_add_supplier(self) -> None:
        if self._read_only:
            return
        dto = SupplierEditDialog.ask(self, supplier=None)
        if dto is None:
            return
        try:
            saved = self._services.purchase.upsert_supplier(dto)
            messages.show_info(self, "Thành công", f"Đã thêm nhà cung cấp {saved.name}.")
            self.refresh()
            self.payable_changed.emit()
        except AppError as exc:
            messages.show_error(self, exc)

    def _on_edit_supplier(self) -> None:
        if self._read_only:
            return
        sup = self._selected_supplier()
        if sup is None:
            messages.show_warning(
                self, "Chưa chọn NCC", "Vui lòng chọn một nhà cung cấp trong bảng."
            )
            return
        dto = SupplierEditDialog.ask(self, supplier=sup)
        if dto is None:
            return
        try:
            saved = self._services.purchase.upsert_supplier(dto)
            messages.show_info(self, "Thành công", f"Đã cập nhật nhà cung cấp {saved.name}.")
            self.refresh()
            self.payable_changed.emit()
        except AppError as exc:
            messages.show_error(self, exc)

    def _on_record_supplier_payment(self) -> None:
        if self._read_only:
            return
        sup = self._selected_supplier()
        if sup is None or sup.supplier_id is None:
            messages.show_warning(
                self, "Chưa chọn NCC", "Vui lòng chọn nhà cung cấp cần thanh toán công nợ."
            )
            return
        try:
            amount = parse_money(self.sup_pay_amount.text())
            res = self._services.purchase.record_supplier_payment(
                supplier_id=sup.supplier_id,
                amount=amount,
                note=self.sup_pay_note.text().strip(),
            )
        except AppError as exc:
            messages.show_error(self, exc)
            return
        except Exception:
            messages.show_warning(self, "Số tiền không hợp lệ", "Vui lòng nhập số tiền > 0.")
            return

        alloc_lines = ", ".join(
            f"{a.receipt_code}: {fmt_vnd(a.applied_amount)}" for a in res.allocations
        )
        messages.show_info(
            self,
            "Đã trả nợ nhà cung cấp",
            f"Đã ghi nhận trả {fmt_vnd(res.payment.amount)} cho {sup.name}.\n"
            f"Còn nợ NCC: {fmt_vnd(res.remaining_payable)}.\n"
            + (f"Phân bổ FIFO: {alloc_lines}" if alloc_lines else ""),
        )
        self.sup_pay_amount.clear()
        self.sup_pay_note.clear()
        self.refresh()
        self.payable_changed.emit()
