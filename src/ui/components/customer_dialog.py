"""Customer / contractor picker and quick-create dialog for POS and Invoice Edit."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.errors import ElectroFlowError
from src.core.models import CustomerDTO
from src.ui.app_context import AppServices
from src.ui.components import messages
from src.ui.formatting import fmt_vnd


class CustomerPickerDialog(QDialog):
    """Modal dialog to search existing customers or quick-create a debtor/contractor."""

    def __init__(self, services: AppServices, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._services = services
        self._selected: CustomerDTO | None = None
        self.setObjectName("customerPickerDialog")
        self.setWindowTitle("Chọn hoặc tạo nhanh khách hàng / thợ thầu")
        self.resize(520, 500)

        layout = QVBoxLayout(self)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("custSearch")
        self.search_input.setPlaceholderText("Tìm theo tên hoặc số điện thoại...")
        self.search_input.textChanged.connect(self._reload_list)
        layout.addWidget(self.search_input)

        self.cust_list = QListWidget()
        self.cust_list.setObjectName("custList")
        self.cust_list.itemDoubleClicked.connect(lambda _: self._accept_selected())
        layout.addWidget(self.cust_list)

        quick_box = QGroupBox("Tạo nhanh khách hàng / thợ thầu mới")
        form = QFormLayout(quick_box)
        self.new_name = QLineEdit()
        self.new_name.setObjectName("custNewName")
        self.new_phone = QLineEdit()
        self.new_phone.setObjectName("custNewPhone")
        self.new_type = QComboBox()
        self.new_type.setObjectName("custNewType")
        self.new_type.addItem("Khách lẻ", "RETAIL")
        self.new_type.addItem("Thợ thầu", "CONTRACTOR")

        self.btn_quick_create = QPushButton("Tạo & Chọn")
        self.btn_quick_create.setObjectName("btnCustQuickCreate")
        self.btn_quick_create.clicked.connect(self._create_and_accept)

        form.addRow("Họ tên (*):", self.new_name)
        form.addRow("Số điện thoại:", self.new_phone)
        form.addRow("Loại khách:", self.new_type)
        form.addRow(self.btn_quick_create)
        layout.addWidget(quick_box)

        btn_row = QHBoxLayout()
        self.btn_cancel = QPushButton("Hủy")
        self.btn_cancel.setObjectName("btnCustCancel")
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_choose = QPushButton("Chọn khách đang highlight")
        self.btn_choose.setObjectName("btnCustSelect")
        self.btn_choose.setDefault(True)
        self.btn_choose.clicked.connect(self._accept_selected)

        btn_row.addWidget(self.btn_cancel)
        btn_row.addWidget(self.btn_choose)
        layout.addLayout(btn_row)

        self._reload_list("")

    def _reload_list(self, query: str) -> None:
        self.cust_list.clear()
        customers = self._services.debt.search_customers(query, limit=30)
        for cust in customers:
            phone_str = cust.phone or "Không có SĐT"
            kind = "Thợ thầu" if cust.customer_type == "CONTRACTOR" else "Khách lẻ"
            item = QListWidgetItem(
                f"{cust.full_name} ({kind}) | SĐT: {phone_str} | Nợ: {fmt_vnd(cust.total_debt)}"
            )
            item.setData(Qt.ItemDataRole.UserRole, cust)
            self.cust_list.addItem(item)
        if self.cust_list.count() > 0:
            self.cust_list.setCurrentRow(0)

    def _accept_selected(self) -> None:
        item = self.cust_list.currentItem()
        if item is None:
            messages.show_warning(self, "Chưa chọn khách", "Vui lòng chọn một khách hàng.")
            return
        self._selected = item.data(Qt.ItemDataRole.UserRole)
        self.accept()

    def _create_and_accept(self) -> None:
        name = self.new_name.text().strip()
        if not name:
            messages.show_warning(self, "Thiếu thông tin", "Vui lòng nhập họ tên khách hàng.")
            return
        phone = self.new_phone.text().strip() or None
        ctype = str(self.new_type.currentData() or "RETAIL")
        try:
            dto = CustomerDTO(
                full_name=name,
                phone=phone,
                customer_type=ctype,  # type: ignore[arg-type]
            )
            self._selected = self._services.debt.upsert_customer(dto)
            self.accept()
        except (ElectroFlowError, ValueError) as exc:
            messages.show_error(self, exc if isinstance(exc, ElectroFlowError) else str(exc))

    @staticmethod
    def ask(parent: QWidget | None, services: AppServices) -> CustomerDTO | None:
        """Open customer picker/creator and return chosen CustomerDTO or None."""
        dlg = CustomerPickerDialog(services, parent=parent)
        if dlg.exec() == int(QDialog.DialogCode.Accepted):
            return dlg._selected
        return None
