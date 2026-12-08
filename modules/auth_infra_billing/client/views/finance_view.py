"""Theo dõi thanh toán của quản lý và giao diện chỉ đọc của admin."""

from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QDate, QDateTime, QLocale, QSignalBlocker, QSize, Qt
from PySide6.QtWidgets import (
    QCalendarWidget,
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from modules.core_network.client.network.socket_client import SocketClient
from modules.auth_infra_billing.client.controllers.finance import FinanceController
from modules.auth_infra_billing.client.views.bills_payment_view import (
    BILL_STATUS, InvoiceDetailDialog, _PAYMENT_METHODS, _fmt_vnd, _transaction_label, _transaction_time,
)
from modules.monitoring_notify_stats.client.theme.components import FittedTable, SectionCard, StatCard, StatusBadge, set_button_variant
from modules.monitoring_notify_stats.client.theme.resident_media import invoice_icon, search_icon
from modules.monitoring_notify_stats.client.theme.role_shell import ArrivalBackdrop, apply_resident_emerald_stylesheet
from modules.monitoring_notify_stats.client.theme.tokens import Colors


_RECEIVABLE_VARIANTS = {"chua_thanh_toan": "warning", "qua_han": "danger", "da_thanh_toan": "success"}
_FINANCE_THEME = Path(__file__).resolve().parents[1] / "assets" / "manager-finance.qss"
_FINANCE_STATUS_STYLES = {
    "neutral": {"bg": "#F0F3EF", "border": "#D0DCD4", "text": "#465E52"},
    "warning": {"bg": "#F3E7CB", "border": "#D9B061", "text": "#694515"},
    "success": {"bg": "#D8E4DF", "border": "#A8BFB2", "text": "#1F6F54"},
    "danger": {"bg": "#F4D8D4", "border": "#DDA49C", "text": "#842F2B"},
}


class FinanceView(QWidget):
    """Hóa đơn phải thu, giao dịch đã thu và biên lai theo kỳ."""

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        read_only: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.controller = FinanceController(self, socket_client)
        self.read_only = read_only
        self.setObjectName("ManagerFinance")
        self.setProperty("managerFinance", True)
        self._backdrop = ArrivalBackdrop()
        apply_resident_emerald_stylesheet(self, _FINANCE_THEME)
        self._receivables: List[Dict[str, Any]] = []
        if self.read_only:
            self._collected: List[Dict[str, Any]] = []
        self.invoice_detail: Optional[InvoiceDetailDialog] = None
        self._build_ui()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._backdrop is not None:
            self._backdrop.paint(self)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(*(0, 12, 0, 0) if self.read_only else (20, 16, 20, 16))
        root.setSpacing(10)

        today = self._today()
        first = QDate(today.year(), today.month(), 1)
        toolbar = SectionCard(parent=self)
        toolbar.setStyleSheet("")
        filters = QHBoxLayout()
        self.dt_receivable_from = self._date_edit(first, toolbar)
        self.dt_receivable_to = self._date_edit(first.addDays(first.daysInMonth() - 1), toolbar)
        for label, edit in (("Từ", self.dt_receivable_from), ("Đến", self.dt_receivable_to)):
            edit.setAccessibleName(f"{label} ngày")
            edit.dateChanged.connect(lambda _date, control=edit: self._range_changed(control))
            filters.addWidget(QLabel(label))
            filters.addWidget(edit)
        self.btn_today = set_button_variant(QPushButton("Hôm nay"), "default", "sm")
        self.btn_today.setObjectName("FinanceToday")
        self.btn_today.setCheckable(True)
        self.btn_today.clicked.connect(self._show_today)
        filters.addWidget(self.btn_today)
        filters.addStretch()
        if not self.read_only:
            self.btn_export = set_button_variant(QPushButton("Xuất hóa đơn"), "primary", "sm")
            self.btn_export.setProperty("is_mutation", True)
            self.btn_export.setToolTip("Xuất PDF các hóa đơn đã thanh toán trong phạm vi lọc")
            self.btn_export.setObjectName("FinanceExport")
            self.btn_export.setIcon(invoice_icon())
            self.btn_export.setIconSize(QSize(18, 18))
            self.btn_export.clicked.connect(self.controller.export_invoices)
            filters.addWidget(self.btn_export)
        toolbar.body_layout.addLayout(filters)
        root.addWidget(toolbar)

        # 3 thẻ KPI tổng hợp 1.7.3
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self.card_total_due = StatCard("Tổng phải thu", "0 đ", "0 hóa đơn", accent_color=Colors.ROYAL_BLUE)
        self.card_total_paid = StatCard("Tổng đã thu", "0 đ", "0 đã thanh toán", accent_color=Colors.SUCCESS)
        self.card_total_debt = StatCard("Tổng chưa thanh toán", "0 đ", "0 chưa thanh toán", accent_color=Colors.ERROR)
        for card, kind in ((self.card_total_due, "due"), (self.card_total_paid, "paid"), (self.card_total_debt, "debt")):
            card.setStyleSheet("")
            card.setProperty("financeStat", kind)
            for label, name in ((card.lbl_title, "FinanceStatTitle"), (card.lbl_value, "FinanceStatValue"),
                                (card.lbl_sub, "FinanceStatCaption")):
                label.setStyleSheet("")
                label.setObjectName(name)
            card.lbl_title.setWordWrap(True)
            card.lbl_sub.setWordWrap(True)
            kpi_row.addWidget(card, 1)
        root.addLayout(kpi_row)

        receivables = self._build_receivables()
        if self.read_only:
            self.tabs = QTabWidget()
            self.tabs.addTab(receivables, "Khoản phải thu")
            self.tabs.addTab(self._build_collected_tab(), "Đã thanh toán && Biên lai")
            root.addWidget(self.tabs, 1)
        else:
            root.addWidget(receivables, 1)

    @staticmethod
    def _today() -> QDate:
        return QDateTime.currentDateTimeUtc().toOffsetFromUtc(7 * 60 * 60).date()

    @staticmethod
    def _date_edit(date: QDate, parent: QWidget) -> QDateEdit:
        field = QDateEdit(date, parent)
        field.setDisplayFormat("dd-MM-yyyy")
        field.setCalendarPopup(True)
        field.setKeyboardTracking(False)
        field.lineEdit().setStyleSheet("padding: 0; border: none; min-height: 0; background: transparent;")
        field.setToolTip("Khoản chưa thu đã lập đến ngày cuối. Khoản đã thu lọc theo ngày thanh toán.")
        calendar = field.calendarWidget()
        calendar.setLocale(QLocale("vi_VN"))
        calendar.setFirstDayOfWeek(Qt.DayOfWeek.Monday)
        calendar.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        calendar.setStyleSheet("QAbstractItemView::item { padding: 0; border: none; }")
        calendar.setMinimumHeight(36 + 7 * (calendar.fontMetrics().height() + 8))
        return field

    def invoice_filters(self) -> Dict[str, str]:
        return {"tu_ngay": self.dt_receivable_from.date().toString("yyyy-MM-dd"),
                "den_ngay": self.dt_receivable_to.date().toString("yyyy-MM-dd")}

    def _set_dates(self, first: QDate, last: QDate) -> None:
        with QSignalBlocker(self.dt_receivable_from), QSignalBlocker(self.dt_receivable_to):
            self.dt_receivable_from.setDate(first)
            self.dt_receivable_to.setDate(last)

    def _range_changed(self, control: QDateEdit) -> None:
        if self.dt_receivable_from.date() > self.dt_receivable_to.date():
            self._set_dates(control.date(), control.date())
        self.btn_today.setChecked(False)
        self.refresh_data()

    def _show_today(self) -> None:
        today = self._today()
        self.btn_today.setChecked(True)
        self._set_dates(today, today)
        with QSignalBlocker(self.cbo_recv_status):
            self.cbo_recv_status.setCurrentIndex(0)
        self.refresh_data()

    def _build_receivables(self) -> QWidget:
        card = SectionCard()
        card.setStyleSheet("")
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.txt_recv_kw = QLineEdit()
        self.txt_recv_kw.setPlaceholderText("Tìm theo mã căn hộ / mã hóa đơn...")
        self.txt_recv_kw.setAccessibleName("Tìm hóa đơn phải thu")
        search = self.txt_recv_kw.addAction(search_icon(), QLineEdit.ActionPosition.LeadingPosition)
        search.setText("Tìm hóa đơn phải thu")
        search.triggered.connect(self.controller.refresh_receivables)
        self.txt_recv_kw.returnPressed.connect(self.controller.refresh_receivables)
        self.cbo_recv_status = QComboBox()
        self.cbo_recv_status.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.cbo_recv_status.addItem("Tất cả trạng thái", "")
        for status in _RECEIVABLE_VARIANTS:
            self.cbo_recv_status.addItem(BILL_STATUS[status], status)

        self.cbo_recv_status.currentIndexChanged.connect(self.controller.refresh_receivables)
        bar.addWidget(self.txt_recv_kw, 1)
        bar.addWidget(self.cbo_recv_status)
        card.body_layout.addLayout(bar)

        self.tbl_receivables = FittedTable(
            ["Mã hóa đơn", "Căn hộ", "Kỳ thu", "Ô tô mặc định", "Ô tô mua thêm", "Xe máy", "Tổng tiền", "Trạng thái"]
        )
        for column in range(self.tbl_receivables.columnCount()):
            alignment = (Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                         if column == 6 else Qt.AlignmentFlag.AlignCenter)
            self.tbl_receivables.horizontalHeaderItem(column).setTextAlignment(alignment)
        self.tbl_receivables.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        self.tbl_receivables.cellClicked.connect(lambda row, _column: self.controller._open_invoice_detail(row))
        self.tbl_receivables.itemActivated.connect(lambda item: self.controller._open_invoice_detail(item.row()))
        card.body_layout.addWidget(self.tbl_receivables, 1)
        return card

    def _build_collected_tab(self) -> QWidget:
        card = SectionCard()
        card.setStyleSheet("")
        filters = QHBoxLayout()
        filters.setSpacing(8)
        self.cbo_method = QComboBox()
        self.cbo_method.setAccessibleName("Hình thức thanh toán")
        self.cbo_method.addItem("Tất cả hình thức", "")
        self.cbo_method.addItem("Chuyển khoản", "chuyen_khoan_qr")
        self.cbo_method.addItem("Tiền mặt", "tien_mat")
        self.cbo_method.currentIndexChanged.connect(self.controller.refresh_collected)
        filters.addWidget(self.cbo_method)
        filters.addStretch(1)
        card.body_layout.addLayout(filters)

        self.tbl_collected = FittedTable([
            "Mã giao dịch", "Mã hóa đơn", "Căn hộ", "Kỳ thu", "Hình thức",
            "Số tiền", "Thời gian thu", "Mã biên lai", "Người thu",
        ])
        self.tbl_collected.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        self.tbl_collected.cellClicked.connect(lambda row, _column: self.controller._open_tx_detail(row))
        self.tbl_collected.itemActivated.connect(lambda item: self.controller._open_tx_detail(item.row()))
        card.body_layout.addWidget(self.tbl_collected, 1)
        return card

    def refresh_data(self) -> None:
        self.refresh_summary()
        self.refresh_receivables()
        if self.read_only:
            self.refresh_collected()
        self.controller.refresh_invoice_detail()

    def refresh_summary(self) -> None:
        return self.controller.refresh_summary()

    def apply_summary(self, data: Dict[str, Any]) -> None:
        self.card_total_due.set_value(
            _fmt_vnd(data.get("tong_phai_thu")),
            f"{data.get('tong_hoa_don', 0)} hóa đơn",
        )
        self.card_total_paid.set_value(
            _fmt_vnd(data.get("tong_da_thu")),
            f"{data.get('so_da_thu', 0)} hóa đơn đã thanh toán",
        )
        self.card_total_debt.set_value(
            _fmt_vnd(data.get("tong_con_no")),
            f"{data.get('so_con_no', 0)} hóa đơn chưa thanh toán",
        )

    def refresh_receivables(self) -> None:
        return self.controller.refresh_receivables()

    def set_receivables(self, items: List[Dict[str, Any]]) -> None:
        self._receivables = items
        table = self.tbl_receivables
        table.setRowCount(len(items))
        for idx, r in enumerate(items):
            status = str(r.get("trang_thai_hoa_don") or "chua_thanh_toan")
            values = (r.get("ma_hoa_don") or "", r.get("ma_can_ho") or "", r.get("ky_thu_thang_nam") or "",
                      r.get("so_cho_oto_mac_dinh") or 0, r.get("so_cho_oto_mua_them") or 0,
                      r.get("so_luong_xe_may") or 0, _fmt_vnd(r.get("tong_tien_phai_thu")))
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setTextAlignment(Qt.AlignmentFlag(table.horizontalHeaderItem(column).textAlignment()))
                table.setItem(idx, column, item)

            label = BILL_STATUS.get(status, "—")
            badge = StatusBadge(label, _RECEIVABLE_VARIANTS.get(status, "neutral"),
                                variants=_FINANCE_STATUS_STYLES)
            cell = QWidget()
            cell.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout = QHBoxLayout(cell)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignCenter)
            table.setCellWidget(idx, 7, cell)
            badge.ensurePolished()
            item = QTableWidgetItem()
            item.setData(Qt.ItemDataRole.AccessibleTextRole, label)
            item.setSizeHint(QSize(badge.sizeHint().width() + 24, 0))
            table.setItem(idx, 7, item)
        table.fit_columns()

    def refresh_collected(self) -> None:
        return self.controller.refresh_collected()

    def set_collected(self, items: List[Dict[str, Any]]) -> None:
        self._collected = items
        table = self.tbl_collected
        table.setRowCount(len(items))
        for index, transaction in enumerate(items):
            fields = (
                transaction.get("ma_giao_dich"), transaction.get("ma_hoa_don"), transaction.get("ma_can_ho"),
                transaction.get("ky_thu_thang_nam"),
                _transaction_label(transaction.get("hinh_thuc_thanh_toan"), _PAYMENT_METHODS),
                _fmt_vnd(transaction.get("so_tien_thanh_toan")),
                _transaction_time(transaction.get("thoi_gian_giao_dich")),
                transaction.get("ma_bien_lai"), transaction.get("ten_nhan_vien_thu"),
            )
            for column, value in enumerate(fields):
                table.setItem(index, column, QTableWidgetItem(str(value or "—")))
        table.fit_columns()
