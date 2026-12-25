"""Dialogs for F4 Inventory: Product edit, Stock lot import, and Excel 7-col preview."""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable
from decimal import Decimal

from pydantic import ValidationError
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.core.errors import AppError
from src.core.models import CategoryDTO, ProductDTO, StockMovementDTO
from src.core.text_normalizer import normalize_vi_search
from src.services.product_service import ExcelImportPreviewDTO
from src.ui.components import messages
from src.ui.formatting import fmt_qty, fmt_vnd


class ProductEditDialog(QDialog):
    """Modal dialog for creating or editing a catalog product."""

    def __init__(
        self,
        categories: list[CategoryDTO],
        product: ProductDTO | None = None,
        parent: QWidget | None = None,
        *,
        on_add_category: Callable[[str], CategoryDTO] | None = None,
    ) -> None:
        super().__init__(parent)
        self._existing = product
        self._result: ProductDTO | None = None
        self._on_add_category = on_add_category
        self.setObjectName("productEditDialog")
        self.setWindowTitle("Sửa vật tư" if product else "Thêm vật tư mới")
        self.resize(480, 460)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.sku_input = QLineEdit(product.sku if product else "")
        self.sku_input.setObjectName("prodSkuInput")
        self.name_input = QLineEdit(product.name if product else "")
        self.name_input.setObjectName("prodNameInput")

        self.cat_combo = QComboBox()
        self.cat_combo.setObjectName("prodCategoryCombo")
        for cat in categories:
            self.cat_combo.addItem(cat.name, cat.category_id)
        if product is not None:
            idx = self.cat_combo.findData(product.category_id)
            if idx >= 0:
                self.cat_combo.setCurrentIndex(idx)

        self.base_unit_input = QLineEdit(product.base_unit if product else "cái")
        self.base_unit_input.setObjectName("prodBaseUnitInput")
        self.cost_input = QLineEdit(fmt_qty(product.current_cost) if product else "0")
        self.cost_input.setObjectName("prodCostInput")
        self.price_input = QLineEdit(fmt_qty(product.selling_price) if product else "0")
        self.price_input.setObjectName("prodPriceInput")
        self.min_stock_input = QLineEdit(fmt_qty(product.min_stock_alert) if product else "5")
        self.min_stock_input.setObjectName("prodMinStockInput")
        self.location_input = QLineEdit((product.location_note or "") if product else "")
        self.location_input.setObjectName("prodLocationInput")

        self.status_combo = QComboBox()
        self.status_combo.setObjectName("prodStatusCombo")
        self.status_combo.addItem("Đang bán (ACTIVE)", "ACTIVE")
        self.status_combo.addItem("Hết hàng (OUT_OF_STOCK)", "OUT_OF_STOCK")
        self.status_combo.addItem("Ngừng kinh doanh (DISCONTINUED)", "DISCONTINUED")
        if product is not None:
            s_idx = self.status_combo.findData(product.status)
            if s_idx >= 0:
                self.status_combo.setCurrentIndex(s_idx)

        cat_row = QHBoxLayout()
        cat_row.addWidget(self.cat_combo, stretch=1)
        self.btn_add_category = QPushButton("+ Thêm nhóm")
        self.btn_add_category.setObjectName("btnAddCategory")
        self.btn_add_category.setVisible(on_add_category is not None)
        self.btn_add_category.clicked.connect(self._on_create_category)
        cat_row.addWidget(self.btn_add_category)

        form.addRow("Tên vật tư (*):", self.name_input)
        form.addRow("Nhóm hàng:", cat_row)
        form.addRow("ĐVT cơ sở (*):", self.base_unit_input)
        form.addRow("Giá vốn (đ):", self.cost_input)
        form.addRow("Giá bán (đ):", self.price_input)
        form.addRow("Cảnh báo tồn thấp:", self.min_stock_input)
        form.addRow("Vị trí kệ:", self.location_input)
        form.addRow("Trạng thái:", self.status_combo)
        layout.addLayout(form)
        self.name_input.setFocus()

        btn_row = QHBoxLayout()
        self.btn_cancel = QPushButton("Hủy")
        self.btn_cancel.setObjectName("btnProdCancel")
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_save = QPushButton("Lưu vật tư")
        self.btn_save.setObjectName("btnProdSave")
        self.btn_save.setDefault(True)
        self.btn_save.clicked.connect(self._on_save)
        btn_row.addWidget(self.btn_cancel)
        btn_row.addWidget(self.btn_save)
        layout.addLayout(btn_row)

    def _on_create_category(self) -> None:
        if self._on_add_category is None:
            return
        raw = messages.ask_text(
            self,
            "Thêm nhóm hàng mới",
            "Nhập tên nhóm hàng (VD: Tủ lạnh, Máy giặt, Bếp từ, Điều hòa...):",
        )
        if raw is None or not raw.strip():
            return
        try:
            created = self._on_add_category(raw.strip())
        except AppError as exc:
            messages.show_error(self, exc)
            return
        idx = self.cat_combo.findData(created.category_id)
        if idx < 0:
            self.cat_combo.addItem(created.name, created.category_id)
            idx = self.cat_combo.count() - 1
        self.cat_combo.setCurrentIndex(idx)

    def _on_save(self) -> None:
        from src.ui.formatting import parse_money, parse_qty

        for w in (self.cost_input, self.price_input, self.min_stock_input):
            w.setProperty("invalid", False)
            w.style().unpolish(w)
            w.style().polish(w)
        try:
            cat_id = self.cat_combo.currentData()
            if cat_id is None:
                raise ValueError("Chưa có nhóm vật tư hợp lệ.")
            cost = parse_money(self.cost_input.text())
            price = parse_money(self.price_input.text())
            min_txt = self.min_stock_input.text().strip()
            min_alert = Decimal("0") if min_txt == "0" else parse_qty(min_txt)
            name = self.name_input.text().strip()
            raw_sku = self.sku_input.text().strip()
            if not raw_sku:
                slug = re.sub(r"[^A-Z0-9]+", "", normalize_vi_search(name).upper())[:12] or "VT"
                raw_sku = f"VT-{slug}-{uuid.uuid4().hex[:4].upper()}"
            self._result = ProductDTO(
                product_id=self._existing.product_id if self._existing else None,
                sku=raw_sku,
                category_id=int(cat_id),
                name=name,
                base_unit=self.base_unit_input.text().strip(),
                current_cost=cost,
                selling_price=price,
                stock_qty=self._existing.stock_qty if self._existing else Decimal("0"),
                min_stock_alert=min_alert,
                location_note=self.location_input.text().strip() or None,
                status=str(self.status_combo.currentData() or "ACTIVE"),  # type: ignore[arg-type]
                units=self._existing.units if self._existing else (),
            )
            self.accept()
        except AppError as exc:
            messages.show_error(self, exc)
        except (ValidationError, ValueError) as exc:
            messages.show_error(self, f"Dữ liệu vật tư chưa hợp lệ: {exc}")

    @staticmethod
    def ask(
        parent: QWidget | None,
        categories: list[CategoryDTO],
        product: ProductDTO | None = None,
        *,
        on_add_category: Callable[[str], CategoryDTO] | None = None,
    ) -> ProductDTO | None:
        dlg = ProductEditDialog(
            categories,
            product=product,
            parent=parent,
            on_add_category=on_add_category,
        )
        if dlg.exec() == int(QDialog.DialogCode.Accepted):
            return dlg._result
        return None


class StockImportDialog(QDialog):
    """Modal dialog for importing stock lots with unit selection."""

    def __init__(self, product: ProductDTO, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._product = product
        self._result: tuple[str, Decimal, Decimal, str] | None = None
        self.setObjectName("stockImportDialog")
        self.setWindowTitle(f"Nhập kho: {product.name}")
        self.resize(420, 260)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.unit_combo = QComboBox()
        self.unit_combo.setObjectName("impUnitCombo")
        self.unit_combo.addItem(f"{product.base_unit} (x1)", product.base_unit)
        for u in product.units:
            self.unit_combo.addItem(
                f"{u.unit_name} (x{fmt_qty(u.conversion_rate)} {product.base_unit})",
                u.unit_name,
            )

        self.qty_input = QLineEdit("1")
        self.qty_input.setObjectName("impQtyInput")
        self.cost_input = QLineEdit(fmt_qty(product.current_cost))
        self.cost_input.setObjectName("impCostInput")
        self.ref_input = QLineEdit("")
        self.ref_input.setObjectName("impRefInput")
        self.ref_input.setPlaceholderText("VD: PNK-20261215-01")

        form.addRow("Đơn vị nhập:", self.unit_combo)
        form.addRow("Số lượng nhập (*):", self.qty_input)
        form.addRow("Đơn giá nhập theo ĐVT (đ):", self.cost_input)
        form.addRow("Số chứng từ:", self.ref_input)
        layout.addLayout(form)

        btn_row = QHBoxLayout()
        self.btn_cancel = QPushButton("Hủy")
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_ok = QPushButton("Xác nhận nhập kho")
        self.btn_ok.setDefault(True)
        self.btn_ok.clicked.connect(self._on_accept)
        btn_row.addWidget(self.btn_cancel)
        btn_row.addWidget(self.btn_ok)
        layout.addLayout(btn_row)

    def _on_accept(self) -> None:
        from src.ui.formatting import parse_money, parse_qty

        try:
            unit_name = str(self.unit_combo.currentData() or self._product.base_unit)
            qty = parse_qty(self.qty_input.text())
            cost = parse_money(self.cost_input.text())
            ref = self.ref_input.text().strip()
            self._result = (unit_name, qty, cost, ref)
            self.accept()
        except AppError as exc:
            messages.show_error(self, exc)

    @staticmethod
    def ask(
        parent: QWidget | None,
        product: ProductDTO,
    ) -> tuple[str, Decimal, Decimal, str] | None:
        dlg = StockImportDialog(product, parent=parent)
        if dlg.exec() == int(QDialog.DialogCode.Accepted):
            return dlg._result
        return None


class ExcelImportPreviewDialog(QDialog):
    """Preview dialog displaying parsed 7-column Excel import rows & row errors."""

    def __init__(
        self,
        preview: ExcelImportPreviewDTO,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("excelImportPreviewDialog")
        self.setWindowTitle("Xem trước nhập kho từ Excel 7 cột")
        self.resize(820, 500)

        layout = QVBoxLayout(self)
        summary = QLabel(
            f"Số dòng hợp lệ: {len(preview.valid_rows)}   •   Số dòng lỗi: {len(preview.errors)}"
        )
        layout.addWidget(summary)

        table = QTableWidget(len(preview.valid_rows), 7)
        table.setObjectName("excelPreviewTable")
        table.setHorizontalHeaderLabels(
            ["SKU", "Tên hàng", "Nhóm hàng", "ĐVT", "Tỷ lệ QĐ", "SL nhập", "Đơn giá nhập"]
        )
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for idx, row in enumerate(preview.valid_rows):
            vals = (
                row.sku,
                row.product_name,
                row.category_name,
                row.unit_name,
                fmt_qty(row.conversion_rate),
                fmt_qty(row.import_qty),
                fmt_qty(row.import_unit_cost),
            )
            for c_idx, txt in enumerate(vals):
                table.setItem(idx, c_idx, QTableWidgetItem(txt))
        layout.addWidget(table)

        if preview.errors:
            err_label = QLabel("Danh sách dòng lỗi (sẽ được bỏ qua):")
            err_label.setStyleSheet("color: #b91c1c; font-weight: bold;")
            layout.addWidget(err_label)
            err_list = QListWidget()
            err_list.setMaximumHeight(120)
            for err in preview.errors:
                err_list.addItem(f"Dòng {err.row_number}: {err.message}")
            layout.addWidget(err_list)

        btn_row = QHBoxLayout()
        btn_cancel = QPushButton("Hủy")
        btn_cancel.clicked.connect(self.reject)
        btn_commit = QPushButton("Ghi vào kho")
        btn_commit.setObjectName("btnCommitExcelImport")
        btn_commit.setEnabled(len(preview.valid_rows) > 0)
        btn_commit.setDefault(True)
        btn_commit.clicked.connect(self.accept)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_commit)
        layout.addLayout(btn_row)

    @staticmethod
    def ask(parent: QWidget | None, preview: ExcelImportPreviewDTO) -> bool:
        """Show Excel 7-col preview dialog; return True to commit valid rows."""
        dlg = ExcelImportPreviewDialog(preview, parent=parent)
        return dlg.exec() == int(QDialog.DialogCode.Accepted)


class StockAdjustDialog(QDialog):
    """Modal dialog for physical stock count / warehouse inventory adjustment (ADJUST)."""

    def __init__(self, product: ProductDTO, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._product = product
        self._result: tuple[Decimal, str] | None = None
        self.setObjectName("stockAdjustDialog")
        self.setWindowTitle(f"Kiểm kê / Điều chỉnh tồn kho — {product.name}")
        self.resize(460, 270)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.lbl_current = QLabel(f"{fmt_qty(product.stock_qty)} {product.base_unit}")
        self.actual_input = QLineEdit(fmt_qty(product.stock_qty))
        self.actual_input.setObjectName("adjustActualInput")
        self.lbl_delta = QLabel("0")
        self.actual_input.textChanged.connect(self._update_delta)

        self.reason_input = QLineEdit()
        self.reason_input.setObjectName("adjustReasonInput")
        self.reason_input.setPlaceholderText("VD: Kiểm kê cuối tháng, hàng hỏng cắt bỏ...")

        form.addRow("Tồn hệ thống hiện tại:", self.lbl_current)
        form.addRow(f"Tồn thực tế đếm được ({product.base_unit}):", self.actual_input)
        form.addRow("Chênh lệch (+/-):", self.lbl_delta)
        form.addRow("Lý do kiểm kê (*):", self.reason_input)
        layout.addLayout(form)

        btn_row = QHBoxLayout()
        btn_cancel = QPushButton("Hủy")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Xác nhận điều chỉnh")
        btn_ok.setObjectName("btnConfirmStockAdjust")
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(self._on_accept)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_ok)
        layout.addLayout(btn_row)

    def _update_delta(self) -> None:
        from src.ui.formatting import parse_qty

        try:
            actual = parse_qty(self.actual_input.text())
            delta = actual - self._product.stock_qty
            sign = "+" if delta > Decimal("0") else ""
            self.lbl_delta.setText(f"{sign}{fmt_qty(delta)} {self._product.base_unit}")
        except Exception:
            self.lbl_delta.setText("Số không hợp lệ")

    def _on_accept(self) -> None:
        from src.ui.formatting import parse_qty

        try:
            actual = parse_qty(self.actual_input.text())
        except Exception:
            messages.show_warning(self, "Sai định dạng", "Số lượng tồn thực tế phải là số hợp lệ.")
            return
        reason = self.reason_input.text().strip()
        if not reason:
            messages.show_warning(self, "Thiếu lý do", "Vui lòng nhập lý do kiểm kê / điều chỉnh.")
            self.reason_input.setFocus()
            return
        self._result = (actual, reason)
        self.accept()

    @staticmethod
    def ask(parent: QWidget | None, product: ProductDTO) -> tuple[Decimal, str] | None:
        dlg = StockAdjustDialog(product, parent=parent)
        if dlg.exec() == int(QDialog.DialogCode.Accepted):
            return dlg._result
        return None


class StockCardDialog(QDialog):
    """Read-only Stock Card dialog showing full IN/OUT/ADJUST movement history for a product."""

    _TYPE_VI = {
        "IMPORT": "Nhập kho",
        "SALE": "Xuất bán",
        "ADJUST": "Kiểm kê / Điều chỉnh",
        "INVOICE_EDIT": "Sửa hóa đơn",
        "INVOICE_CANCEL": "Hủy hóa đơn",
    }

    def __init__(
        self,
        product: ProductDTO,
        movements: list[StockMovementDTO],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("stockCardDialog")
        self.setWindowTitle(f"Thẻ kho (Lịch sử Nhập–Xuất–Tồn) — {product.name}")
        self.resize(860, 480)

        layout = QVBoxLayout(self)
        info = QLabel(
            f"Vật tư: {product.name}  •  ĐVT cơ sở: {product.base_unit}  •  "
            f"Tồn hiện tại: {fmt_qty(product.stock_qty)} {product.base_unit}"
        )
        layout.addWidget(info)

        table = QTableWidget(len(movements), 6)
        table.setObjectName("stockCardTable")
        table.setHorizontalHeaderLabels(
            ["Thời gian", "Loại giao dịch", "Thay đổi (+/-)", "Giá vốn", "Mã chứng từ", "Ghi chú"]
        )
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        for ci, w in ((0, 145), (1, 150), (2, 115), (3, 120), (4, 155)):
            table.setColumnWidth(ci, w)

        for idx, mv in enumerate(movements):
            dt_str = mv.created_at.strftime("%d/%m/%Y %H:%M") if mv.created_at else "-"
            sign = "+" if mv.qty_delta > Decimal("0") else ""
            vals = (
                dt_str,
                self._TYPE_VI.get(mv.movement_type, mv.movement_type),
                f"{sign}{fmt_qty(mv.qty_delta)}",
                fmt_vnd(mv.unit_cost) if mv.unit_cost is not None else "-",
                mv.ref_code or "-",
                mv.note or "-",
            )
            for c_idx, txt in enumerate(vals):
                table.setItem(idx, c_idx, QTableWidgetItem(txt))
        layout.addWidget(table, stretch=1)

        btn_close = QPushButton("Đóng")
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close)

    @staticmethod
    def show_for(
        parent: QWidget | None,
        product: ProductDTO,
        movements: list[StockMovementDTO],
    ) -> None:
        dlg = StockCardDialog(product, movements, parent=parent)
        dlg.exec()
