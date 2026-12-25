"""F4 Inventory catalog, low-stock highlights, stock import, and 7-column Excel import."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from src.core.errors import AppError
from src.core.models import ProductDTO
from src.core.pricing import round_vnd
from src.ui.app_context import AppServices
from src.ui.components import messages
from src.ui.components.product_dialog import (
    ExcelImportPreviewDialog,
    ProductEditDialog,
    StockAdjustDialog,
    StockCardDialog,
    StockImportDialog,
)
from src.ui.components.purchase_panels import PurchaseReceiptPanel
from src.ui.formatting import fmt_qty, fmt_vnd


class InventoryScreen(QWidget):
    """F4 Inventory screen with catalog/audit/stock-card tab and supplier import sub-tab."""

    receipt_saved = Signal(str)

    def __init__(self, services: AppServices, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._services = services
        self._read_only = False
        self._low_stock_only = False
        self._products: list[ProductDTO] = []

        self.setObjectName("inventoryScreen")
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        title = QLabel("KHO HÀNG & NHẬP KHO VẬT TƯ (F4)")
        title.setObjectName("screenTitle")
        root.addWidget(title)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("inventoryTabs")

        catalog_tab = QWidget()
        cat_layout = QVBoxLayout(catalog_tab)
        cat_layout.setContentsMargins(6, 8, 6, 6)
        cat_layout.setSpacing(8)

        toolbar = QHBoxLayout()
        self.inv_search = QLineEdit()
        self.inv_search.setObjectName("invSearch")
        self.inv_search.setPlaceholderText("Tìm tên vật tư (không dấu)...")
        self.inv_search.textChanged.connect(self._refresh_catalog)

        self.btn_low_stock = QPushButton("Hàng sắp hết")
        self.btn_low_stock.setObjectName("btnLowStock")
        self.btn_low_stock.setCheckable(True)
        self.btn_low_stock.clicked.connect(self._on_toggle_low_stock)

        self.chk_show_cost = QCheckBox("Hiện giá vốn")
        self.chk_show_cost.setObjectName("chkInvShowCost")
        self.chk_show_cost.toggled.connect(self._on_toggle_cost)

        toolbar.addWidget(self.inv_search, stretch=1)
        toolbar.addWidget(self.btn_low_stock)
        toolbar.addWidget(self.chk_show_cost)
        cat_layout.addLayout(toolbar)

        actions = QHBoxLayout()
        self.btn_add_product = QPushButton("Thêm vật tư")
        self.btn_add_product.setObjectName("btnAddProduct")
        self.btn_add_product.clicked.connect(self._on_add_product)

        self.btn_edit_product = QPushButton("Sửa vật tư")
        self.btn_edit_product.setObjectName("btnEditProduct")
        self.btn_edit_product.clicked.connect(self._on_edit_product)

        self.btn_import_stock = QPushButton("Nhập lô && Tính giá vốn")
        self.btn_import_stock.setObjectName("btnImportStock")
        self.btn_import_stock.clicked.connect(self._on_import_stock)

        self.btn_import_excel = QPushButton("Nhập Excel 7 cột")
        self.btn_import_excel.setObjectName("btnImportExcel")
        self.btn_import_excel.clicked.connect(self._on_import_excel)

        self.btn_adjust_stock = QPushButton("Kiểm kê / Điều chỉnh tồn")
        self.btn_adjust_stock.setObjectName("btnAdjustStock")
        self.btn_adjust_stock.clicked.connect(self._on_adjust_stock)

        self.btn_stock_card = QPushButton("Xem thẻ kho (N-X-T)")
        self.btn_stock_card.setObjectName("btnStockCard")
        self.btn_stock_card.clicked.connect(self._on_view_stock_card)

        self.btn_export_inventory = QPushButton("Xuất báo cáo tồn kho")
        self.btn_export_inventory.setObjectName("btnExportInventory")
        self.btn_export_inventory.clicked.connect(self._on_export_inventory)

        for btn in (
            self.btn_add_product,
            self.btn_edit_product,
            self.btn_import_stock,
            self.btn_import_excel,
            self.btn_adjust_stock,
            self.btn_stock_card,
            self.btn_export_inventory,
        ):
            actions.addWidget(btn)
        actions.addStretch()
        cat_layout.addLayout(actions)

        self.lbl_inventory_kpi = QLabel("Tổng vật tư: 0  •  Hàng sắp hết: 0")
        self.lbl_inventory_kpi.setObjectName("inventoryKpiLabel")
        cat_layout.addWidget(self.lbl_inventory_kpi)

        self.product_table = QTableWidget(0, 8)
        self.product_table.setObjectName("productTable")
        self.product_table.setAlternatingRowColors(True)
        self.product_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.product_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.product_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.product_table.verticalHeader().setVisible(False)
        self.product_table.setHorizontalHeaderLabels(
            [
                "Tên hàng",
                "ĐVT",
                "Giá bán",
                "Tồn kho",
                "Tồn tối thiểu",
                "Vị trí",
                "Trạng thái",
                "Giá vốn",
            ]
        )
        phdr = self.product_table.horizontalHeader()
        phdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        phdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col_i, width in (
            (1, 70),
            (2, 114),
            (3, 88),
            (4, 116),
            (5, 92),
            (6, 112),
            (7, 114),
        ):
            self.product_table.setColumnWidth(col_i, width)
        self.product_table.setColumnHidden(7, True)
        cat_layout.addWidget(self.product_table, stretch=1)

        self.purchase_panel = PurchaseReceiptPanel(self._services, parent=self)
        self.purchase_panel.receipt_saved.connect(self._on_purchase_receipt_saved)

        self.tabs.addTab(catalog_tab, "Danh mục vật tư && Tồn kho")
        self.tabs.addTab(self.purchase_panel, "Nhập kho từ Nhà cung cấp")
        root.addWidget(self.tabs, stretch=1)

    def _on_purchase_receipt_saved(self, receipt_code: str) -> None:
        self._refresh_catalog()
        self.receipt_saved.emit(receipt_code)

    def set_read_only(self, flag: bool) -> None:
        """Disable catalog & stock mutations when in Read-Only license mode."""
        self._read_only = flag
        for btn in (
            self.btn_add_product,
            self.btn_edit_product,
            self.btn_import_stock,
            self.btn_import_excel,
            self.btn_adjust_stock,
        ):
            btn.setEnabled(not flag)
        self.purchase_panel.set_read_only(flag)

    def _on_toggle_low_stock(self, checked: bool) -> None:
        self._low_stock_only = checked
        self.refresh()

    def _on_toggle_cost(self, checked: bool) -> None:
        self.product_table.setColumnHidden(7, not checked)
        self._update_kpi_label()

    def _update_kpi_label(self) -> None:
        total_items = len(self._products)
        low_count = sum(
            1 for p in self._products if p.status == "ACTIVE" and p.stock_qty <= p.min_stock_alert
        )
        out_count = sum(1 for p in self._products if p.stock_qty <= Decimal("0"))
        text = (
            f"Tổng mặt hàng hiển thị: {total_items}  •  "
            f"Sắp hết (<= định mức): {low_count}  •  Hết/Âm kho: {out_count}"
        )
        if self.chk_show_cost.isChecked():
            total_val = sum(
                (
                    round_vnd(max(Decimal("0"), p.stock_qty) * p.current_cost)
                    for p in self._products
                ),
                Decimal("0"),
            )
            text += f"  •  Tổng giá trị tồn kho: {fmt_vnd(total_val)}"
        self.lbl_inventory_kpi.setText(text)

    def refresh(self) -> None:
        """Reload both catalog rows and supplier purchase receipt sub-panel."""
        self._refresh_catalog()
        self.purchase_panel.refresh()

    def _refresh_catalog(self) -> None:
        """Reload product rows from ProductService."""
        if self._low_stock_only:
            self._products = self._services.product.list_low_stock()
        else:
            self._products = self._services.product.list_products(
                query=self.inv_search.text().strip(),
                limit=500,
                active_only=False,
            )

        self.product_table.setRowCount(len(self._products))
        for idx, p in enumerate(self._products):
            is_low = p.status == "ACTIVE" and p.stock_qty <= p.min_stock_alert
            status_vi = {
                "ACTIVE": "Đang bán",
                "OUT_OF_STOCK": "Hết hàng",
                "DISCONTINUED": "Ngừng bán",
            }.get(p.status, p.status)
            cells = [
                QTableWidgetItem(p.name),
                QTableWidgetItem(p.base_unit),
                QTableWidgetItem(fmt_vnd(p.selling_price)),
                QTableWidgetItem(fmt_qty(p.stock_qty)),
                QTableWidgetItem(fmt_qty(p.min_stock_alert)),
                QTableWidgetItem(p.location_note or "-"),
                QTableWidgetItem(status_vi),
                QTableWidgetItem(fmt_vnd(p.current_cost)),
            ]
            for c_idx, cell in enumerate(cells):
                cell.setData(Qt.ItemDataRole.UserRole, p.product_id)
                if is_low:
                    cell.setBackground(QColor("#fee2e2"))
                    cell.setForeground(QColor("#b91c1c"))
                self.product_table.setItem(idx, c_idx, cell)
        self._update_kpi_label()

    def _selected_product(self) -> ProductDTO | None:
        row = self.product_table.currentRow()
        if row < 0 or row >= len(self._products):
            messages.show_warning(
                self,
                "Chưa chọn vật tư",
                "Vui lòng chọn một mặt hàng trong bảng trước.",
            )
            return None
        return self._products[row]

    def _on_add_product(self) -> None:
        if self._read_only:
            return
        cats = self._services.product.list_categories()
        dto = ProductEditDialog.ask(
            self,
            cats,
            product=None,
            on_add_category=self._services.product.create_category,
        )
        if dto is None:
            return
        try:
            saved = self._services.product.upsert_product(dto)
            messages.show_info(self, "Thành công", f"Đã thêm vật tư {saved.name}.")
            self.refresh()
        except AppError as exc:
            messages.show_error(self, exc)

    def _on_edit_product(self) -> None:
        if self._read_only:
            return
        prod = self._selected_product()
        if prod is None:
            return
        cats = self._services.product.list_categories()
        dto = ProductEditDialog.ask(
            self,
            cats,
            product=prod,
            on_add_category=self._services.product.create_category,
        )
        if dto is None:
            return
        try:
            saved = self._services.product.upsert_product(dto)
            messages.show_info(self, "Thành công", f"Đã cập nhật vật tư {saved.name}.")
            self.refresh()
        except AppError as exc:
            messages.show_error(self, exc)

    def _on_import_stock(self) -> None:
        if self._read_only:
            return
        prod = self._selected_product()
        if prod is None or prod.product_id is None:
            return
        res = StockImportDialog.ask(self, prod)
        if res is None:
            return
        unit_name, qty, cost, ref_code = res
        try:
            imported = self._services.product.import_stock(
                product_id=prod.product_id,
                quantity=qty,
                import_unit_cost=cost,
                unit_name=unit_name,
                ref_code=ref_code or None,
            )
            messages.show_info(
                self,
                "Nhập kho thành công",
                f"Đã nhập +{fmt_qty(imported.added_base_qty)} {prod.base_unit} ({prod.name}).\n"
                f"Tồn mới: {fmt_qty(imported.product.stock_qty)} {prod.base_unit}",
            )
            self.refresh()
        except AppError as exc:
            messages.show_error(self, exc)

    def _on_import_excel(self) -> None:
        if self._read_only:
            return
        xlsx_path = messages.choose_open_file(
            self,
            "Chọn file Excel 7 cột nhập kho",
            "Excel Files (*.xlsx)",
        )
        if xlsx_path is None:
            return
        try:
            preview = self._services.product.preview_excel_import_7col(xlsx_path)
            if not ExcelImportPreviewDialog.ask(self, preview):
                return
            summary = self._services.product.commit_excel_import_7col(list(preview.valid_rows))
            messages.show_info(
                self,
                "Nhập Excel thành công",
                f"Đã nhập {summary.total_rows_imported} dòng "
                f"(Tạo mới: {summary.created_products}, Cập nhật: {summary.updated_products}).",
            )
            self.refresh()
        except AppError as exc:
            messages.show_error(self, exc)

    def _on_adjust_stock(self) -> None:
        if self._read_only:
            return
        prod = self._selected_product()
        if prod is None or prod.product_id is None:
            return
        res = StockAdjustDialog.ask(self, prod)
        if res is None:
            return
        actual_qty, reason = res
        try:
            adj = self._services.product.reconcile_stock_count(
                product_id=prod.product_id,
                actual_stock_qty=actual_qty,
                reason=reason,
            )
            sign = "+" if adj.qty_delta > Decimal("0") else ""
            messages.show_info(
                self,
                "Đã kiểm kê tồn kho",
                f"Vật tư: {prod.name}\n"
                f"Tồn cũ: {fmt_qty(adj.previous_qty)} -> Tồn mới: {fmt_qty(adj.actual_qty)} "
                f"{prod.base_unit} (Chênh lệch: {sign}{fmt_qty(adj.qty_delta)}).",
            )
            self.refresh()
        except AppError as exc:
            messages.show_error(self, exc)

    def _on_view_stock_card(self) -> None:
        prod = self._selected_product()
        if prod is None or prod.product_id is None:
            return
        movements = self._services.product.list_stock_movements(prod.product_id, limit=200)
        StockCardDialog.show_for(self, prod, movements)

    def _on_export_inventory(self) -> None:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_path = self._services.config.export_dir / f"BaoCao_TonKho_{stamp}.xlsx"
        out_path = messages.choose_save_file(
            self,
            "Lưu báo cáo tồn kho Excel",
            str(default_path),
            "Excel Files (*.xlsx)",
        )
        if out_path is None:
            return
        try:
            saved, warning = self._services.product.export_inventory_excel(
                out_path,
                include_cost=self.chk_show_cost.isChecked(),
            )
            if warning:
                messages.show_warning(self, "Lưu bản dự phòng", warning)
            if self._services.config.auto_open_exported_file:
                messages.open_file_external(saved)
            else:
                messages.show_info(self, "Xuất báo cáo tồn kho", f"Đã lưu tại:\n{saved}")
        except AppError as exc:
            messages.show_error(self, exc)
