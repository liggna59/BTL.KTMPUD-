"""F3 Gross profit, 2-sheet Excel/XML tax exports, and FIFO customer debt management."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Literal

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDateEdit,
    QGroupBox,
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
from src.core.models import CustomerDTO
from src.ui.app_context import AppServices
from src.ui.components import messages
from src.ui.components.purchase_panels import SupplierPayablePanel
from src.ui.formatting import PAYMENT_VI, fmt_vnd, parse_money


class ReportTaxScreen(QWidget):
    """F3 screen for profit summary, tax exports, and two-way FIFO debt (Customer + Supplier)."""

    supplier_data_changed = Signal()

    def __init__(self, services: AppServices, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._services = services
        self._read_only = False
        self._debt_customers: list[CustomerDTO] = []

        self.setObjectName("reportTaxScreen")
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        title = QLabel("THỐNG KÊ DOANH THU, THUẾ & CÔNG NỢ FIFO (F3)")
        title.setObjectName("screenTitle")
        root.addWidget(title)

        # Report & tax export section
        rpt_box = QGroupBox("Thống kê Doanh thu - Lợi nhuận gộp && Bảng kê Thuế")
        rpt_layout = QVBoxLayout(rpt_box)

        ctrl = QHBoxLayout()
        today = date.today()
        first_day = today.replace(day=1)
        self.date_from_edit = QDateEdit(QDate(first_day.year, first_day.month, first_day.day))
        self.date_from_edit.setObjectName("rptDateFrom")
        self.date_from_edit.setCalendarPopup(True)
        self.date_from_edit.setDisplayFormat("dd/MM/yyyy")
        self.date_from_edit.setMinimumWidth(148)

        self.date_to_edit = QDateEdit(QDate(today.year, today.month, today.day))
        self.date_to_edit.setObjectName("rptDateTo")
        self.date_to_edit.setCalendarPopup(True)
        self.date_to_edit.setDisplayFormat("dd/MM/yyyy")
        self.date_to_edit.setMinimumWidth(148)

        self.btn_load_report = QPushButton("Xem báo cáo")
        self.btn_load_report.setObjectName("btnLoadReport")
        self.btn_load_report.clicked.connect(self.load_report)

        self.chk_show_profit = QCheckBox("Hiện giá vốn && lợi nhuận nội bộ")
        self.chk_show_profit.setObjectName("chkShowProfit")
        self.chk_show_profit.toggled.connect(self._on_toggle_profit)

        self.btn_export_tax_excel = QPushButton("Xuất Excel Thuế (2 Sheet)")
        self.btn_export_tax_excel.setObjectName("btnExportTaxExcel")
        self.btn_export_tax_excel.clicked.connect(self._on_export_tax_excel)

        self.btn_export_tax_xml = QPushButton("Xuất XML Thuế")
        self.btn_export_tax_xml.setObjectName("btnExportTaxXml")
        self.btn_export_tax_xml.clicked.connect(self._on_export_tax_xml)

        ctrl.addWidget(QLabel("Từ:"))
        ctrl.addWidget(self.date_from_edit)
        ctrl.addWidget(QLabel("Đến:"))
        ctrl.addWidget(self.date_to_edit)
        ctrl.addWidget(self.btn_load_report)
        ctrl.addWidget(self.chk_show_profit)
        ctrl.addStretch()
        ctrl.addWidget(self.btn_export_tax_excel)
        ctrl.addWidget(self.btn_export_tax_xml)
        rpt_layout.addLayout(ctrl)

        kpi_row = QHBoxLayout()
        self.lbl_revenue = QLabel("Doanh thu: 0 đ")
        self.lbl_revenue.setObjectName("lblRevenue")
        self.lbl_cogs = QLabel("Giá vốn: 0 đ")
        self.lbl_cogs.setObjectName("lblCogs")
        self.lbl_profit = QLabel("Lãi gộp: 0 đ")
        self.lbl_profit.setObjectName("lblProfit")
        self.lbl_margin = QLabel("Tỷ suất: 0%")
        self.lbl_margin.setObjectName("lblMargin")
        self.lbl_vat = QLabel("Thuế GTGT 1%: 0 đ")
        self.lbl_vat.setObjectName("lblVat")
        self.lbl_pit = QLabel("Thuế TNCN 0,5%: 0 đ")
        self.lbl_pit.setObjectName("lblPit")

        self.lbl_cogs.setVisible(False)
        self.lbl_profit.setVisible(False)
        self.lbl_margin.setVisible(False)

        for lbl in (
            self.lbl_revenue,
            self.lbl_cogs,
            self.lbl_profit,
            self.lbl_margin,
            self.lbl_vat,
            self.lbl_pit,
        ):
            kpi_row.addWidget(lbl)
        rpt_layout.addLayout(kpi_row)

        self.daily_table = QTableWidget(0, 5)
        self.daily_table.setObjectName("dailyTable")
        self.daily_table.setAlternatingRowColors(True)
        self.daily_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.daily_table.verticalHeader().setVisible(False)
        self.daily_table.setHorizontalHeaderLabels(
            ["Ngày bán", "Số HĐ", "Doanh thu", "Giá vốn", "Lợi nhuận gộp"]
        )
        self.daily_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.daily_table.setColumnHidden(3, True)
        self.daily_table.setColumnHidden(4, True)
        rpt_layout.addWidget(self.daily_table)
        root.addWidget(rpt_box, stretch=1)

        # Two-way Debt FIFO Tabs (Customer Receivable + Supplier Payable)
        self.debt_tabs = QTabWidget()
        self.debt_tabs.setObjectName("debtTabs")

        cust_debt_tab = QWidget()
        debt_layout = QVBoxLayout(cust_debt_tab)
        debt_layout.setContentsMargins(6, 6, 6, 6)
        debt_layout.setSpacing(6)

        debt_tables = QHBoxLayout()
        self.debt_customer_table = QTableWidget(0, 4)
        self.debt_customer_table.setObjectName("debtCustomerTable")
        self.debt_customer_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.debt_customer_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.debt_customer_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.debt_customer_table.verticalHeader().setVisible(False)
        self.debt_customer_table.setHorizontalHeaderLabels(
            ["Khách hàng / Thợ", "SĐT", "Loại", "Tổng dư nợ"]
        )
        chdr = self.debt_customer_table.horizontalHeader()
        chdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        chdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col_i, width in ((1, 102), (2, 82), (3, 98)):
            self.debt_customer_table.setColumnWidth(col_i, width)
        self.debt_customer_table.itemSelectionChanged.connect(self._on_debt_customer_selected)

        self.unpaid_table = QTableWidget(0, 5)
        self.unpaid_table.setObjectName("unpaidTable")
        self.unpaid_table.verticalHeader().setVisible(False)
        self.unpaid_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.unpaid_table.setHorizontalHeaderLabels(
            ["Số HĐ", "Ngày lập", "Tổng tiền", "Đã trả", "Trạng thái"]
        )
        uhdr = self.unpaid_table.horizontalHeader()
        uhdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        uhdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col_i, width in ((1, 102), (2, 106), (3, 98), (4, 114)):
            self.unpaid_table.setColumnWidth(col_i, width)

        debt_tables.addWidget(self.debt_customer_table, stretch=9)
        debt_tables.addWidget(self.unpaid_table, stretch=11)
        debt_layout.addLayout(debt_tables)

        pay_row = QHBoxLayout()
        self.debt_pay_input = QLineEdit()
        self.debt_pay_input.setObjectName("debtPayInput")
        self.debt_pay_input.setPlaceholderText("Số tiền trả đợt này (VNĐ)...")

        self.btn_pay_fifo = QPushButton("Gạch nợ FIFO")
        self.btn_pay_fifo.setObjectName("btnPayFifo")
        self.btn_pay_fifo.clicked.connect(self._on_pay_fifo)

        self.btn_debt_docx = QPushButton("Xuất đối chiếu Word")
        self.btn_debt_docx.setObjectName("btnDebtStatementDocx")
        self.btn_debt_docx.clicked.connect(lambda: self._on_export_debt("docx"))

        self.btn_debt_xlsx = QPushButton("Xuất đối chiếu Excel")
        self.btn_debt_xlsx.setObjectName("btnDebtStatementXlsx")
        self.btn_debt_xlsx.clicked.connect(lambda: self._on_export_debt("xlsx"))

        pay_row.addWidget(QLabel("Thu nợ:"))
        pay_row.addWidget(self.debt_pay_input, stretch=1)
        pay_row.addWidget(self.btn_pay_fifo)
        pay_row.addWidget(self.btn_debt_docx)
        pay_row.addWidget(self.btn_debt_xlsx)
        debt_layout.addLayout(pay_row)

        self.supplier_payable_panel = SupplierPayablePanel(self._services, parent=self)
        self.supplier_payable_panel.payable_changed.connect(self.supplier_data_changed.emit)

        self.debt_tabs.addTab(cust_debt_tab, "Công nợ Khách hàng / Thợ thầu (FIFO)")
        self.debt_tabs.addTab(self.supplier_payable_panel, "Công nợ Nhà cung cấp (FIFO)")
        root.addWidget(self.debt_tabs, stretch=1)

    def set_read_only(self, flag: bool) -> None:
        """Disable FIFO debt payment mutations when Read-Only mode is active."""
        self._read_only = flag
        self.btn_pay_fifo.setEnabled(not flag)
        self.supplier_payable_panel.set_read_only(flag)

    def refresh(self) -> None:
        """Reload financial report, customer debt, and supplier payable tables."""
        self.load_report()
        self.load_debt_customers()
        self.supplier_payable_panel.refresh()

    def _date_window(self) -> tuple[datetime, datetime]:
        qd_from = self.date_from_edit.date()
        qd_to = self.date_to_edit.date()
        dt_from = datetime(qd_from.year(), qd_from.month(), qd_from.day(), 0, 0, 0)
        dt_to = datetime(qd_to.year(), qd_to.month(), qd_to.day(), 0, 0, 0) + timedelta(days=1)
        return dt_from, dt_to

    def _on_toggle_profit(self, checked: bool) -> None:
        self.lbl_cogs.setVisible(checked)
        self.lbl_profit.setVisible(checked)
        self.lbl_margin.setVisible(checked)
        self.daily_table.setColumnHidden(3, not checked)
        self.daily_table.setColumnHidden(4, not checked)

    def load_report(self) -> None:
        """Fetch ProfitSummaryDTO from ReportTaxService and populate KPI labels/table."""
        dt_from, dt_to = self._date_window()
        summary = self._services.report_tax.get_profit_summary(date_from=dt_from, date_to=dt_to)
        self.lbl_revenue.setText(f"Doanh thu: {fmt_vnd(summary.total_revenue)}")
        self.lbl_cogs.setText(f"Giá vốn: {fmt_vnd(summary.total_cogs)}")
        self.lbl_profit.setText(f"Lãi gộp: {fmt_vnd(summary.gross_profit)}")
        margin_vn = f"{summary.gross_margin_pct}".replace(".", ",")
        self.lbl_margin.setText(f"Tỷ suất: {margin_vn}%")
        self.lbl_vat.setText(f"Thuế GTGT 1%: {fmt_vnd(summary.estimated_vat_1pct)}")
        self.lbl_pit.setText(f"Thuế TNCN 0,5%: {fmt_vnd(summary.estimated_pit_05pct)}")

        self.daily_table.setRowCount(len(summary.daily_rows))
        for idx, row in enumerate(summary.daily_rows):
            try:
                sale_date_str = date.fromisoformat(row.sale_date).strftime("%d/%m/%Y")
            except ValueError:
                sale_date_str = row.sale_date
            vals = (
                sale_date_str,
                str(row.invoice_count),
                fmt_vnd(row.revenue),
                fmt_vnd(row.cogs),
                fmt_vnd(row.gross_profit),
            )
            for c_idx, txt in enumerate(vals):
                self.daily_table.setItem(idx, c_idx, QTableWidgetItem(txt))

    def load_debt_customers(self) -> None:
        """Reload customers with positive debt."""
        self._debt_customers = self._services.debt.list_customers_with_debt()
        self.debt_customer_table.setRowCount(len(self._debt_customers))
        for idx, cust in enumerate(self._debt_customers):
            kind = "Thợ thầu" if cust.customer_type == "CONTRACTOR" else "Khách lẻ"
            vals = (
                cust.full_name,
                cust.phone or "-",
                kind,
                fmt_vnd(cust.total_debt),
            )
            for c_idx, txt in enumerate(vals):
                cell = QTableWidgetItem(txt)
                cell.setData(Qt.ItemDataRole.UserRole, cust.customer_id)
                self.debt_customer_table.setItem(idx, c_idx, cell)
        self.unpaid_table.setRowCount(0)
        if self._debt_customers:
            self.debt_customer_table.selectRow(0)

    def _selected_debt_customer(self) -> CustomerDTO | None:
        row = self.debt_customer_table.currentRow()
        if row < 0 or row >= len(self._debt_customers):
            return None
        return self._debt_customers[row]

    def _on_debt_customer_selected(self) -> None:
        cust = self._selected_debt_customer()
        if cust is None or cust.customer_id is None:
            self.unpaid_table.setRowCount(0)
            return
        detail = self._services.debt.get_customer_debt_detail(cust.customer_id)
        self.unpaid_table.setRowCount(len(detail.unpaid_invoices))
        for idx, inv in enumerate(detail.unpaid_invoices):
            dt_str = inv.created_at.strftime("%d/%m/%Y") if inv.created_at else "-"
            vals = (
                inv.invoice_code,
                dt_str,
                fmt_vnd(inv.total_amount),
                fmt_vnd(inv.paid_amount),
                PAYMENT_VI.get(inv.payment_status, inv.payment_status),
            )
            for c_idx, txt in enumerate(vals):
                self.unpaid_table.setItem(idx, c_idx, QTableWidgetItem(txt))

    def _on_pay_fifo(self) -> None:
        if self._read_only:
            return
        cust = self._selected_debt_customer()
        if cust is None or cust.customer_id is None:
            messages.show_warning(self, "Chưa chọn khách", "Vui lòng chọn khách cần thu nợ.")
            return
        try:
            amount = parse_money(self.debt_pay_input.text())
            res = self._services.debt.pay_debt_fifo(cust.customer_id, amount)
            self.debt_pay_input.clear()
            messages.show_info(
                self,
                "Gạch nợ FIFO thành công",
                f"Đã thu {fmt_vnd(res.payment.amount)} từ {res.customer.full_name}.\n"
                f"Dư nợ còn lại: {fmt_vnd(res.customer.total_debt)}",
            )
            self.load_debt_customers()
        except AppError as exc:
            messages.show_error(self, exc)

    def _on_export_tax_excel(self) -> None:
        dt_from, dt_to = self._date_window()
        default_name = str(self._services.config.export_dir / "BangKe_BanRa_Thue.xlsx")
        out_path = messages.choose_save_file(
            self,
            "Lưu bảng kê thuế Excel (2 Sheet)",
            default_name,
            "Excel Files (*.xlsx)",
        )
        if out_path is None:
            return
        try:
            saved_path, warn = self._services.report_tax.export_tax_excel(
                dt_from,
                dt_to,
                out_path,
            )
            if self._services.config.auto_open_exported_file:
                messages.open_file_external(saved_path)
            else:
                messages.show_info(self, "Xuất Excel thuế thành công", f"Đã lưu: {saved_path}")
            if warn:
                messages.show_warning(self, "Cảnh báo xuất file", warn)
        except AppError as exc:
            messages.show_error(self, exc)

    def _on_export_tax_xml(self) -> None:
        qd = self.date_from_edit.date()
        default_name = str(
            self._services.config.export_dir / f"BangKeBanRa_{qd.year():04d}_{qd.month():02d}.xml"
        )
        out_path = messages.choose_save_file(
            self,
            "Lưu bảng kê thuế XML",
            default_name,
            "XML Files (*.xml)",
        )
        if out_path is None:
            return
        try:
            saved_path, warn = self._services.report_tax.export_tax_xml(
                qd.year(),
                qd.month(),
                out_path,
            )
            messages.show_info(self, "Xuất XML thuế thành công", f"Đã lưu: {saved_path}")
            if warn:
                messages.show_warning(self, "Cảnh báo xuất file", warn)
        except AppError as exc:
            messages.show_error(self, exc)

    def _on_export_debt(self, fmt: Literal["docx", "xlsx"]) -> None:
        cust = self._selected_debt_customer()
        if cust is None or cust.customer_id is None:
            messages.show_warning(self, "Chưa chọn khách", "Vui lòng chọn khách hàng/thợ thầu.")
            return
        try:
            saved_path, warn = self._services.debt.export_debt_statement(
                cust.customer_id,
                self._services.config.export_dir / "CongNo",
                fmt=fmt,
            )
            if self._services.config.auto_open_exported_file:
                messages.open_file_external(saved_path)
            else:
                messages.show_info(self, "Xuất đối chiếu công nợ", f"Đã lưu: {saved_path}")
            if warn:
                messages.show_warning(self, "Cảnh báo xuất file", warn)
        except AppError as exc:
            messages.show_error(self, exc)
