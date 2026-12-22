"""F4 Inventory catalog, low-stock highlights, stock import, and 7-column Excel import."""

from __future__ import annotations

from PySide6.QtCore import Qt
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
    QVBoxLayout,
    QWidget,
)

from src.core.errors import AppError
from src.core.models import ProductDTO
from src.ui.app_context import AppServices
from src.ui.components import messages
from src.ui.components.product_dialog import (
    ExcelImportPreviewDialog,
    ProductEditDialog,
    StockImportDialog,
)
from src.ui.formatting import fmt_qty, fmt_vnd


class InventoryScreen(QWidget):
    """F4 Inventory screen with low-stock filter, weighted-average import, and Excel 7-col."""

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

        title = QLabel("KHO HÀNG & VẬT TƯ ĐIỆN NƯỚC (F4)")
        title.setObjectName("screenTitle")
        root.addWidget(title)

        toolbar = QHBoxLayout()
        self.inv_search = QLineEdit()
        self.inv_search.setObjectName("invSearch")
        self.inv_search.setPlaceholderText("Tìm tên vật tư (không dấu)...")
        self.inv_search.textChanged.connect(self.refresh)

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
        root.addLayout(toolbar)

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

        for btn in (
            self.btn_add_product,
            self.btn_edit_product,
            self.btn_import_stock,
            self.btn_import_excel,
        ):
            actions.addWidget(btn)
        actions.addStretch()
        root.addLayout(actions)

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
        root.addWidget(self.product_table, stretch=1)

    def set_read_only(self, flag: bool) -> None:
        """Disable catalog & stock mutations when in Read-Only license mode."""
        self._read_only = flag
        for btn in (
            self.btn_add_product,
            self.btn_edit_product,
            self.btn_import_stock,
            self.btn_import_excel,
        ):
            btn.setEnabled(not flag)

    def _on_toggle_low_stock(self, checked: bool) -> None:
        self._low_stock_only = checked
        self.refresh()

    def _on_toggle_cost(self, checked: bool) -> None:
        self.product_table.setColumnHidden(7, not checked)

    def refresh(self) -> None:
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
