from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QLabel, QLineEdit, QTableWidgetItem, QVBoxLayout

from modules.auth_infra_billing.client.controllers.cash_collection import CashCollectionController
from modules.auth_infra_billing.client.views.bills_payment_view import BILL_STATUS, BILLS_THEME, _fmt_vnd, bill_card
from modules.monitoring_notify_stats.client.theme.components import FittedTable
from modules.monitoring_notify_stats.client.theme.resident_media import invoice_icon, search_icon
from modules.monitoring_notify_stats.client.theme.role_shell import ArrivalPage
from modules.monitoring_notify_stats.client.theme.tokens import Colors


_STATUS_COLORS = {
    "chua_thanh_toan": Colors.WARNING_TEXT,
    "qua_han": Colors.ERROR_TEXT,
    "da_thanh_toan": Colors.SUCCESS_TEXT,
}


class CashCollectionView(ArrivalPage):
    """Tra cứu hóa đơn cư dân và ghi nhận tiền mặt tại quầy."""

    def __init__(self, socket_client=None, parent=None):
        super().__init__(BILLS_THEME, parent)
        self.setObjectName("StaffCashCollection")
        self.controller = CashCollectionController(self, socket_client)
        self.invoices = []
        self.invoice_detail = None
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        card = bill_card("Hóa đơn cư dân", icon=invoice_icon())

        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Tìm theo mã hóa đơn hoặc căn hộ")
        self.txt_search.setAccessibleName("Tìm hóa đơn cư dân")
        search = self.txt_search.addAction(search_icon(), QLineEdit.ActionPosition.LeadingPosition)
        search.setText("Tìm hóa đơn")
        search.triggered.connect(self.controller.search)
        self.txt_search.returnPressed.connect(self.controller.search)
        card.body_layout.addWidget(self.txt_search)

        self.empty = QLabel("Không tìm thấy hóa đơn phù hợp.")
        self.empty.hide()
        card.body_layout.addWidget(self.empty)
        self.table = FittedTable(["Mã hóa đơn", "Căn hộ", "Kỳ thu", "Tổng phải thu", "Trạng thái"])
        self.table.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        self.table.cellClicked.connect(lambda row, _column: self.controller.open_invoice(row))
        self.table.itemActivated.connect(lambda item: self.controller.open_invoice(item.row()))
        card.body_layout.addWidget(self.table, 1)
        root.addWidget(card, 1)

    def refresh_data(self) -> None:
        self.controller.refresh_data()
        self.controller.refresh_invoice_detail()

    def set_invoices(self, invoices, *, searched=False) -> None:
        self.invoices = invoices
        self.empty.setVisible(searched and not invoices)
        self.table.setRowCount(len(invoices))
        for row, invoice in enumerate(invoices):
            status = invoice.get("trang_thai_hoa_don")
            values = (invoice["ma_hoa_don"], invoice.get("ma_can_ho") or "—", invoice.get("ky_thu_thang_nam") or "—",
                      _fmt_vnd(invoice.get("tong_tien_phai_thu")), BILL_STATUS.get(status, "—"))
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 4:
                    item.setForeground(QColor(_STATUS_COLORS.get(status, Colors.TEXT_SECONDARY)))
                self.table.setItem(row, column, item)
        self.table.fit_columns()
