"""F5 Invoice history search, Overwrite vs Revision (-R1), Cancel, and 1-click re-export."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDateEdit,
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
from src.core.models import InvoiceExportFormat, InvoiceRecordDTO, RecordStatus
from src.ui.app_context import AppServices
from src.ui.components import messages
from src.ui.components.edit_mode_dialog import EditModeDialog
from src.ui.components.invoice_edit_dialog import InvoiceEditDialog
from src.ui.formatting import PAYMENT_VI, STATUS_VI, fmt_qty, fmt_vnd


class HistoryScreen(QWidget):
    """F5 screen for searching, inspecting, revising (-R1), cancelling, and re-exporting."""

    def __init__(self, services: AppServices, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._services = services
        self._read_only = False
        self._invoices: list[InvoiceRecordDTO] = []
        self._customer_names: dict[int, str] = {}

        self.setObjectName("historyScreen")
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        title = QLabel("TRA CỨU & CHỈNH SỬA HÓA ĐƠN CŨ (F5)")
        title.setObjectName("screenTitle")
        root.addWidget(title)

        filters = QHBoxLayout()
        self.code_or_cust_input = QLineEdit()
        self.code_or_cust_input.setObjectName("histCodeOrCustomer")
        self.code_or_cust_input.setPlaceholderText("Mã HĐ, tên hoặc SĐT khách...")

        self.product_filter_input = QLineEdit()
        self.product_filter_input.setObjectName("histProduct")
        self.product_filter_input.setPlaceholderText("Tên hàng hóa đã mua...")

        today = date.today()
        first_day = today.replace(day=1)
        self.date_from_edit = QDateEdit(QDate(first_day.year, first_day.month, first_day.day))
        self.date_from_edit.setObjectName("histDateFrom")
        self.date_from_edit.setCalendarPopup(True)
        self.date_from_edit.setDisplayFormat("dd/MM/yyyy")
        self.date_from_edit.setMinimumWidth(148)

        self.date_to_edit = QDateEdit(QDate(today.year, today.month, today.day))
        self.date_to_edit.setObjectName("histDateTo")
        self.date_to_edit.setCalendarPopup(True)
        self.date_to_edit.setDisplayFormat("dd/MM/yyyy")
        self.date_to_edit.setMinimumWidth(148)

        self.status_combo = QComboBox()
        self.status_combo.setObjectName("histStatus")
        self.status_combo.addItem("Tất cả", None)
        self.status_combo.addItem("Hiệu lực", "ACTIVE")
        self.status_combo.addItem("Đã thay thế", "REPLACED")
        self.status_combo.addItem("Đã hủy", "CANCELLED")

        self.btn_search = QPushButton("Tìm hóa đơn")
        self.btn_search.setObjectName("btnHistSearch")
        self.btn_search.clicked.connect(self.refresh)

        filters.addWidget(self.code_or_cust_input, stretch=2)
        filters.addWidget(self.product_filter_input, stretch=2)
        filters.addWidget(QLabel("Từ:"))
        filters.addWidget(self.date_from_edit)
        filters.addWidget(QLabel("Đến:"))
        filters.addWidget(self.date_to_edit)
        filters.addWidget(self.status_combo)
        filters.addWidget(self.btn_search)
        root.addLayout(filters)

        self.invoice_table = QTableWidget(0, 7)
        self.invoice_table.setObjectName("invoiceTable")
        self.invoice_table.setAlternatingRowColors(True)
        self.invoice_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.invoice_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.invoice_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.invoice_table.verticalHeader().setVisible(False)
        self.invoice_table.setHorizontalHeaderLabels(
            ["Mã HĐ", "Ngày lập", "Khách hàng", "Tổng tiền", "Đã trả", "Thanh toán", "Trạng thái"]
        )
        ihdr = self.invoice_table.horizontalHeader()
        ihdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        ihdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        for col_i, width in ((0, 210), (1, 152), (3, 126), (4, 120), (5, 132), (6, 118)):
            self.invoice_table.setColumnWidth(col_i, width)
        self.invoice_table.itemSelectionChanged.connect(self._on_selection_changed)
        root.addWidget(self.invoice_table, stretch=2)

        actions = QHBoxLayout()
        self.btn_edit_invoice = QPushButton("Sửa hóa đơn (Lưu đè / -R1)")
        self.btn_edit_invoice.setObjectName("btnEditInvoice")
        self.btn_edit_invoice.clicked.connect(self._on_edit_invoice)

        self.btn_cancel_invoice = QPushButton("Hủy hóa đơn")
        self.btn_cancel_invoice.setObjectName("btnCancelInvoice")
        self.btn_cancel_invoice.clicked.connect(self._on_cancel_invoice)

        self.btn_reexport_docx = QPushButton("Xuất lại Word")
        self.btn_reexport_docx.setObjectName("btnReexportDocx")
        self.btn_reexport_docx.clicked.connect(lambda: self._on_reexport("docx"))

        self.btn_reexport_xlsx = QPushButton("Xuất lại Excel")
        self.btn_reexport_xlsx.setObjectName("btnReexportXlsx")
        self.btn_reexport_xlsx.clicked.connect(lambda: self._on_reexport("xlsx"))

        for btn in (
            self.btn_edit_invoice,
            self.btn_cancel_invoice,
            self.btn_reexport_docx,
            self.btn_reexport_xlsx,
        ):
            actions.addWidget(btn)
        actions.addStretch()
        root.addLayout(actions)

        detail_lbl = QLabel("Chi tiết mặt hàng của hóa đơn đang chọn:")
        root.addWidget(detail_lbl)

        self.item_table = QTableWidget(0, 5)
        self.item_table.setObjectName("historyItemTable")
        self.item_table.setAlternatingRowColors(True)
        self.item_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.item_table.verticalHeader().setVisible(False)
        self.item_table.setHorizontalHeaderLabels(
            ["Tên hàng (lưu lúc bán)", "ĐVT", "Số lượng", "Đơn giá", "Thành tiền"]
        )
        dhdr = self.item_table.horizontalHeader()
        dhdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        dhdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col_i, width in ((1, 80), (2, 95), (3, 135), (4, 145)):
            self.item_table.setColumnWidth(col_i, width)
        root.addWidget(self.item_table, stretch=1)

        self._update_action_buttons()

    def set_read_only(self, flag: bool) -> None:
        """Disable edit/cancel in Read-Only mode while always allowing 1-click re-export."""
        self._read_only = flag
        self._update_action_buttons()

    def refresh(self) -> None:
        """Reload matching invoices using current filter widgets."""
        qd_from = self.date_from_edit.date()
        qd_to = self.date_to_edit.date()
        dt_from = datetime(qd_from.year(), qd_from.month(), qd_from.day(), 0, 0, 0)
        dt_to = datetime(qd_to.year(), qd_to.month(), qd_to.day(), 0, 0, 0) + timedelta(days=1)
        status_val = self.status_combo.currentData()
        rec_status: RecordStatus | None = status_val if status_val else None

        self._customer_names = {
            c.customer_id: c.full_name
            for c in self._services.debt.search_customers("", limit=5000)
            if c.customer_id is not None
        }
        self._invoices = self._services.invoice.search_history(
            code_or_customer=self.code_or_cust_input.text().strip(),
            product_query=self.product_filter_input.text().strip(),
            date_from=dt_from,
            date_to=dt_to,
            record_status=rec_status,
            limit=200,
        )

        self.invoice_table.setRowCount(len(self._invoices))
        for idx, inv in enumerate(self._invoices):
            cust_name = (
                self._customer_names.get(inv.customer_id, f"Khách #{inv.customer_id}")
                if inv.customer_id is not None
                else "Khách lẻ"
            )
            created_str = inv.created_at.strftime("%d/%m/%Y %H:%M") if inv.created_at else "-"
            vals = (
                inv.invoice_code,
                created_str,
                cust_name,
                fmt_vnd(inv.total_amount),
                fmt_vnd(inv.paid_amount),
                PAYMENT_VI.get(inv.payment_status, inv.payment_status),
                STATUS_VI.get(inv.record_status, inv.record_status),
            )
            for c_idx, txt in enumerate(vals):
                cell = QTableWidgetItem(txt)
                cell.setData(Qt.ItemDataRole.UserRole, inv.invoice_id)
                self.invoice_table.setItem(idx, c_idx, cell)

        self.item_table.setRowCount(0)
        if self._invoices:
            self.invoice_table.selectRow(0)
        self._update_action_buttons()

    def _selected_header(self) -> InvoiceRecordDTO | None:
        row = self.invoice_table.currentRow()
        if row < 0 or row >= len(self._invoices):
            return None
        return self._invoices[row]

    def _on_selection_changed(self) -> None:
        inv_hdr = self._selected_header()
        if inv_hdr is None or inv_hdr.invoice_id is None:
            self.item_table.setRowCount(0)
            self._update_action_buttons()
            return
        full_inv = self._services.invoice.get_invoice(inv_hdr.invoice_id)
        if full_inv is None:
            self.item_table.setRowCount(0)
        else:
            self.item_table.setRowCount(len(full_inv.items))
            for idx, item in enumerate(full_inv.items):
                vals = (
                    item.product_name_snapshot,
                    item.unit_name_snapshot,
                    fmt_qty(item.quantity),
                    fmt_vnd(item.unit_price),
                    fmt_vnd(item.line_total),
                )
                for c_idx, txt in enumerate(vals):
                    self.item_table.setItem(idx, c_idx, QTableWidgetItem(txt))
        self._update_action_buttons()

    def _update_action_buttons(self) -> None:
        inv = self._selected_header()
        has_sel = inv is not None
        is_active = has_sel and inv is not None and inv.record_status == "ACTIVE"
        can_mutate = is_active and (not self._read_only)

        self.btn_edit_invoice.setEnabled(can_mutate)
        self.btn_cancel_invoice.setEnabled(can_mutate)
        self.btn_reexport_docx.setEnabled(has_sel)
        self.btn_reexport_xlsx.setEnabled(has_sel)

        if has_sel and not is_active:
            tip = (
                "[ERR_INVOICE_NOT_ACTIVE] Chỉ được sửa/hủy hóa đơn hiệu lực (ACTIVE)."
            )
            self.btn_edit_invoice.setToolTip(tip)
            self.btn_cancel_invoice.setToolTip(tip)
        else:
            self.btn_edit_invoice.setToolTip("")
            self.btn_cancel_invoice.setToolTip("")

    def _on_edit_invoice(self) -> None:
        hdr = self._selected_header()
        if hdr is None or hdr.invoice_id is None:
            return
        full_inv = self._services.invoice.get_invoice(hdr.invoice_id)
        if full_inv is None:
            return
        mode = EditModeDialog.ask(self, full_inv.invoice_code, full_inv.created_at)
        if mode is None:
            return
        req = InvoiceEditDialog.ask(self, self._services, full_inv, mode)
        if req is None:
            return
        reason = messages.ask_text(
            self,
            "Lý do chỉnh sửa",
            "Nhập lý do chỉnh sửa (tùy chọn):",
        )
        if reason is None:
            reason = ""
        try:
            if mode == "revision":
                res = self._services.invoice.edit_revision(
                    full_inv.invoice_id,
                    req,
                    reason=reason,
                )
            else:
                res = self._services.invoice.edit_overwrite(
                    full_inv.invoice_id,
                    req,
                    reason=reason,
                )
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
                messages.show_info(
                    self,
                    "Cập nhật hóa đơn thành công",
                    f"Hóa đơn hiệu lực: {res.invoice.invoice_code}",
                )
            self.refresh()
        except AppError as exc:
            messages.show_error(self, exc)

    def _on_cancel_invoice(self) -> None:
        hdr = self._selected_header()
        if hdr is None or hdr.invoice_id is None:
            return
        reason = messages.ask_text(
            self,
            "Hủy hóa đơn",
            f"Nhập lý do bắt buộc để hủy hóa đơn {hdr.invoice_code}:",
        )
        if reason is None:
            return
        if not reason.strip():
            messages.show_warning(
                self,
                "Thiếu lý do hủy",
                "Vui lòng nhập lý do hủy hóa đơn (không được để trống).",
            )
            return
        if not messages.confirm(
            self,
            "Xác nhận hủy hóa đơn",
            f"Hủy hóa đơn {hdr.invoice_code} sẽ hoàn lại 100% tồn kho và trừ dư nợ.\n"
            "Bản ghi vẫn được lưu vết kiểm toán (không xóa). Tiếp tục?",
        ):
            return
        try:
            cancelled = self._services.invoice.cancel_invoice(
                hdr.invoice_id,
                reason=reason.strip(),
            )
            messages.show_info(
                self,
                "Đã hủy hóa đơn",
                f"Hóa đơn {cancelled.invoice_code} đã chuyển sang trạng thái Đã hủy.",
            )
            self.refresh()
        except AppError as exc:
            messages.show_error(self, exc)

    def _on_reexport(self, fmt: InvoiceExportFormat) -> None:
        hdr = self._selected_header()
        if hdr is None or hdr.invoice_id is None:
            return
        try:
            res = self._services.invoice.reexport_invoice(hdr.invoice_id, fmt)
            out_path = res.docx_path if fmt == "docx" else res.xlsx_path
            should_auto_open = (
                out_path is not None and self._services.config.auto_open_exported_file
            )
            if should_auto_open and out_path is not None:
                messages.open_file_external(out_path)
            if res.export_warning:
                messages.show_warning(self, "Cảnh báo xuất file", res.export_warning)
            if not should_auto_open:
                messages.show_info(
                    self,
                    "Xuất lại hóa đơn thành công",
                    f"Đã xuất lại hóa đơn {res.invoice.invoice_code}:\n{out_path}",
                )
        except AppError as exc:
            messages.show_error(self, exc)
